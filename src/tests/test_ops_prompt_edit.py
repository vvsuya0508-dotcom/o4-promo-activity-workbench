"""Reproducible acceptance cases for the catalog's one-sentence edit workflow."""

import json
import os
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.activity_routes import create_activity_router
from core.ai_config import AIConfigService
from core.site_kb import SiteKnowledgeBase


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PREVIEW = "/api/ops/catalog/preview"
CATALOG = "/api/ops/catalog"
DRAWS = "只把每人参与次数从 3 次改为 2 次"
LONDON_SUMMER_YEAR = datetime.now(timezone.utc).year + 1


def post(client, path, data):
    response = client.post(path, json=data)
    assert response.status_code == 200, response.text
    return response.json()


def save(client, config, current=None):
    data = {"name": "英国站修改验收", "config": config, "audience": {"mode": "all"}}
    if current:
        data.update(id=current["id"], revision=current["revision"])
    return post(client, CATALOG, data)


def publish(client, item):
    return post(client, f"{CATALOG}/{item['id']}/status", {"action": "publish", "revision": item["revision"]})


@pytest.fixture
def scenario(monkeypatch):
    monkeypatch.setenv("O4_ACTIVITY_STORE", ":memory:")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = json.loads((DATA_DIR / "default_config.json").read_text(encoding="utf-8"))
    zone = ZoneInfo("Europe/London")
    instant = datetime.now(timezone.utc)
    config["time_window"].update(
        start=(instant - timedelta(hours=2)).astimezone(zone).isoformat(timespec="seconds"),
        end=(instant + timedelta(days=2)).astimezone(zone).isoformat(timespec="seconds"),
    )
    for index, tier in enumerate(config["tiers"]):
        tier["probability"] = int(index == 0)
    config["tiers"][0]["stock_total"] = 100
    kb = SiteKnowledgeBase(DATA_DIR)
    ai = AIConfigService(kb)

    async def read_body(request):
        return await request.json(), None

    app = FastAPI()
    app.include_router(create_activity_router(kb, {}, ai, read_body))
    with TestClient(app) as client:
        yield client, ai, publish(client, save(client, config)), config


def edit(client, live, text):
    return post(client, PREVIEW, {"id": live["id"], "revision": live["revision"], "mode": "modify", "input_text": text})


def draw(client, path, user):
    return post(client, path + "/draw", {"user_id": user, "request_id": "first"})


def test_only_draw_limit_changes_and_trial_is_isolated(scenario):
    client, _, live, config = scenario
    proposal = edit(client, live, DRAWS)
    expected = deepcopy(config)
    expected["limits"]["per_user_draws"] = 2
    assert proposal["config"] == expected
    assert proposal["changes"] == [{"path": "limits.per_user_draws", "before": 3, "after": 2}]
    assert proposal["validation"]["passed"]
    trial = post(client, CATALOG + "/play-preview", {**proposal, "id": live["id"]})
    token = trial["url"].split("=", 1)[1]
    preview = f"/api/preview/{token}"
    public = f"/api/play/{live['id']}"
    assert draw(client, preview, "trial-user")["remaining_chances"] == 1
    assert client.get(public + "/user_state?user=trial-user").json()["remaining_chances"] == 3
    assert client.get(f"{CATALOG}/{live['id']}").json()["stats"] == live["stats"]


def test_stock_addition_only_changes_named_tier(scenario):
    client, _, live, config = scenario
    first = edit(client, live, "头奖库存追加 30 份")
    expected = deepcopy(config)
    expected["tiers"][0]["stock_total"] = 130
    assert first["config"] == expected
    assert first["changes"] == [{"path": "tiers[0].stock_total", "before": 100, "after": 130}]
    second = edit(client, live, "二等奖库存增加 30 份")
    expected = deepcopy(config)
    expected["tiers"][1]["stock_total"] += 30
    assert second["config"] == expected


def test_end_time_uses_the_activity_timezone_and_keeps_other_fields(scenario):
    client, _, live, config = scenario
    # Use July to distinguish London summer time from a fixed UTC offset.
    year = LONDON_SUMMER_YEAR
    proposal = edit(client, live, f"结束时间改为英国时间 {year} 年 7 月 15 日 23:00")
    expected = deepcopy(config)
    expected["time_window"]["end"] = f"{year}-07-15T23:00:00+01:00"
    assert proposal["config"] == expected
    assert [change["path"] for change in proposal["changes"]] == ["time_window.end"]


def test_ambiguous_prize_request_asks_which_tier_and_how_much(scenario):
    client, _, live, _ = scenario
    proposal = edit(client, live, "把奖品加一点")
    assert proposal["status"] == "clarification_required"
    assert not proposal.get("config")
    assert any("档" in question and "多少" in question for question in proposal["questions"])


def test_inventory_below_issued_is_visible_before_confirmation(scenario):
    client, _, live, config = scenario
    draw(client, f"/api/play/{live['id']}", "prior-user")
    proposal = edit(client, live, "头奖库存改为 0 份")
    assert proposal["validation"]["passed"]
    assert proposal["config"]["tiers"][0]["stock_total"] == 0
    assert "已发 1" in proposal["release_review"]["issues"][0]["message"]
    draft = save(client, proposal["config"], live)
    path = f"{CATALOG}/{live['id']}/status"
    response = client.post(path, json={"action": "publish", "revision": draft["revision"]})
    assert response.status_code == 400
    assert "已发 1" in response.json()["detail"]
    assert client.get(f"{CATALOG}/{live['id']}").json()["active_config"] == config


def test_identical_draw_limit_reports_no_changes(scenario):
    client, _, live, config = scenario
    config["limits"]["per_user_draws"] = 2
    live = publish(client, save(client, config, live))
    proposal = edit(client, live, "每人参与次数改为 2 次")
    assert proposal["status"] == "no_change"
    assert proposal["changes"] == []
    assert client.get(f"{CATALOG}/{live['id']}").json()["revision"] == live["revision"]


def test_constructed_model_response_cannot_add_an_unrequested_field(scenario, monkeypatch):
    client, ai, live, config = scenario
    changed = deepcopy(config)
    changed["limits"]["per_user_draws"] = 2
    changed["copy"]["en"]["title"] = "Unexpected title"
    fake = {"status": "modified", "config": changed}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: ("test-double", json.dumps(fake)))
    proposal = edit(client, live, DRAWS)
    assert proposal["status"] == "blocked"
    assert not proposal.get("config")
    assert any("copy.en.title" in issue["path"] for issue in proposal["issues"])
    assert client.get(f"{CATALOG}/{live['id']}").json()["active_config"] == config


def test_confirmed_update_preserves_existing_draws_and_wins(scenario):
    client, _, live, _ = scenario
    public = f"/api/play/{live['id']}"
    draw(client, public, "prior-user")
    proposal = edit(client, live, DRAWS)
    draft = save(client, proposal["config"], live)
    assert client.get(public + "/user_state?user=prior-user").json()["remaining_chances"] == 2
    updated = publish(client, draft)
    assert client.get(public + "/user_state?user=prior-user").json()["remaining_chances"] == 1
    audit = updated["audit"][0]
    assert audit["before"] == audit["after"]
    assert audit["after"]["total_draws"] == audit["after"]["unique_users"] == audit["after"]["tiers"][0]["issued"] == 1
    assert audit["changes"] == proposal["changes"]


@pytest.mark.parametrize("value, status", [(2, "modified"), (4, "blocked"), (2.0, "blocked")])
def test_structured_model_proposal_requires_the_explicit_value(scenario, monkeypatch, value, status):
    client, ai, live, config = scenario
    fake = {"status": "modified", "changes": [{"path": "limits.per_user_draws", "operation": "set", "value": value}]}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: ("test-double", json.dumps(fake)))
    proposal = edit(client, live, DRAWS)
    assert proposal["status"] == status
    assert not proposal["used_fallback"]
    if status == "modified":
        config["limits"]["per_user_draws"] = 2
        assert proposal["config"] == config
    else:
        assert proposal["config"] is None


def test_unqualified_and_nonexistent_local_times_request_clarification(scenario):
    client, _, live, _ = scenario
    assert edit(client, live, "结束时间改为英国时间 12 月 31 日 23:00")["status"] == "clarification_required"
    assert edit(client, live, "结束时间改为英国时间 2027 年 3 月 28 日 01:30")["status"] == "clarification_required"


def test_stale_edit_revision_requires_reload(scenario):
    client, _, live, config = scenario
    save(client, config, live)
    response = client.post(PREVIEW, json={"id": live["id"], "revision": live["revision"], "mode": "modify", "input_text": DRAWS})
    assert response.status_code == 400
    assert "刷新详情" in response.json()["detail"]


REAL_MODEL_KEY = os.getenv("DEEPSEEK_API_KEY") if os.getenv("O4_TEST_LIVE_MODEL") == "1" else None


@pytest.mark.skipif(not REAL_MODEL_KEY, reason="requires explicit live-model opt-in and an environment API key")
@pytest.mark.parametrize("text, path, operation, value", [
    (DRAWS, "limits.per_user_draws", "set", 2),
    ("把第二档库存增加 30 份", "tiers[1].stock_total", "add", 30),
    (f"结束时间改为英国时间 {LONDON_SUMMER_YEAR} 年 7 月 15 日 23:00",
     "time_window.end", "set", f"{LONDON_SUMMER_YEAR}-07-15T23:00:00"),
])
def test_real_model_baseline(scenario, monkeypatch, text, path, operation, value):
    client, ai, live, _ = scenario
    monkeypatch.setenv("DEEPSEEK_API_KEY", REAL_MODEL_KEY)
    original_call = ai._call_deepseek
    raw_outputs = []

    def capture(*args, **kwargs):
        model, raw = original_call(*args, **kwargs)
        safe_output = raw.replace(REAL_MODEL_KEY, "[REDACTED]")
        raw_outputs.append(safe_output)
        print(json.dumps({"input": text, "model": model, "raw_output": safe_output}, ensure_ascii=False))
        return model, raw

    monkeypatch.setattr(ai, "_call_deepseek", capture)
    proposal = edit(client, live, text)
    expected = {"status": "modified", "changes": [{"path": path, "operation": operation, "value": value}]}
    print(json.dumps({"expected_model_output": expected, "final_status": proposal["status"],
                      "final_changes": proposal["changes"]}, ensure_ascii=False))
    assert len(raw_outputs) == 1
    assert not proposal["used_fallback"]
    assert proposal["validation"]["passed"]
    assert [item["path"] for item in proposal["changes"]] == [path]
