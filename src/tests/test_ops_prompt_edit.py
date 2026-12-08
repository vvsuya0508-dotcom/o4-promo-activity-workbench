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
from core.ai_config import AIConfigService, clone_config_to_site
from core.site_kb import SiteKnowledgeBase
from core.validator import validate_activity_config


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PREVIEW = "/api/ops/catalog/preview"
CATALOG = "/api/ops/catalog"
DRAWS = "只把每人参与次数从 3 次改为 2 次"
LONDON_SUMMER_YEAR = datetime.now(timezone.utc).year + 1
JAPAN_END = "结束时间改为日本时间 2027年1月1日 23:00"


def post(client, path, data):
    response = client.post(path, json=data)
    assert response.status_code == 200, response.text
    return response.json()


def save(client, config, current=None):
    data = {"name": "活动修改验收", "config": config, "audience": {"mode": "all"}}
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


def test_stock_edit_can_refer_to_the_selected_activity_before_the_prize(scenario):
    client, _, live, config = scenario
    proposal = edit(client, live, "当前的中东转盘头奖库存再追加 30 份，其他不变。")
    expected = deepcopy(config)
    expected["tiers"][0]["stock_total"] += 30
    assert proposal["validation"]["passed"]
    assert proposal["config"] == expected


def test_in_progress_prompt_preserves_the_same_users_draw(scenario):
    client, _, _, config = scenario
    config["limits"]["per_user_draws"] = 1
    live = publish(client, save(client, config))
    public = f"/api/play/{live['id']}"
    result = draw(client, public, "continuing-user")
    assert result["prize_id"] == config["tiers"][0]["prize_id"]
    assert result["remaining_chances"] == 0
    before = client.get(f"{CATALOG}/{live['id']}").json()["stats"]
    proposal = edit(client, live, "新加坡导购测试正在进行中，现在把每人基础参与机会从 1 次改为 2 次。")
    assert proposal["validation"]["passed"]
    assert proposal["changes"] == [{"path": "limits.per_user_draws", "before": 1, "after": 2}]
    after = publish(client, save(client, proposal["config"], live))
    assert after["stats"] == before
    player = client.get(public + "/user_state?user=continuing-user").json()
    assert player["remaining_chances"] == 1
    assert player["history"][-1]["prize_id"] == result["prize_id"]


def test_batch_edit_preserves_copy_and_original_model_response(scenario):
    _, ai, _, config = scenario
    proposed = deepcopy(config)
    proposed["limits"]["per_user_draws"] = 2
    proposed["copy"]["en"]["title"] = "Unexpected new title"
    response = {
        "called_at": "2026-12-01T12:00:00+08:00",
        "model": "qwen-plus",
        "raw_output": json.dumps({"status": "modified", "config": proposed}),
    }
    result = ai.run_prompt(
        task_id="local-batch-edit", input_text=DRAWS, mode="modify",
        base_config=config, recorded_call=response,
    )
    assert result["eval_output"]["config"]["copy"] == config["copy"]
    assert result["eval_output"]["config"]["limits"]["per_user_draws"] == 2
    assert result["ai_log"]["calls"] == [response]
    assert "reprocessed_at" in result["ai_log"]


def test_end_time_uses_the_activity_timezone_and_keeps_other_fields(scenario):
    client, _, live, config = scenario
    # Use July to distinguish London summer time from a fixed UTC offset.
    year = LONDON_SUMMER_YEAR
    proposal = edit(client, live, f"结束时间改为英国时间 {year} 年 7 月 15 日 23:00")
    expected = deepcopy(config)
    expected["time_window"]["end"] = f"{year}-07-15T23:00:00+01:00"
    assert proposal["config"] == expected
    assert [change["path"] for change in proposal["changes"]] == ["time_window.end"]


@pytest.mark.parametrize("region,end", [
    ("JP", "2027-01-01T23:00:00+09:00"),
    ("NL", "2027-01-01T15:00:00+01:00"),
])
def test_explicit_japanese_time_sets_only_the_end_in_the_activity_zone(scenario, region, end):
    client, _, _, config = scenario
    config = clone_config_to_site(config, SiteKnowledgeBase(DATA_DIR), region,
                                  start_date="2026-12-07", end_date="2026-12-31")
    draft = save(client, config)
    config = draft["config"]
    proposal = edit(client, draft, JAPAN_END)
    expected = deepcopy(config)
    expected["time_window"]["end"] = end
    for item in expected["assumptions"]:
        if item["path"] == "time_window.end":
            item["value"] = end
    assert proposal["status"] == "modified" and proposal["validation"]["passed"], proposal
    assert proposal["config"] == expected
    assert proposal["changes"] == [{"path": "time_window.end", "before": config["time_window"]["end"], "after": end}]
    assert client.get(f"{CATALOG}/{draft['id']}").json()["config"] == config


def test_named_timezone_is_resolved_by_program_after_model_extracts_original_clock(scenario, monkeypatch):
    client, ai, _, config = scenario
    config["time_window"].update(start="2026-12-07T00:00:00+00:00", end="2026-12-31T23:59:00+00:00")
    draft = save(client, config)
    operation = {"path": "time_window.end", "operation": "set", "value": "2027-01-01T23:00:00"}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: (
        "test-double", json.dumps({"status": "modified", "changes": [operation]})
    ))
    proposal = edit(client, draft, JAPAN_END)
    assert proposal["status"] == "modified" and not proposal["used_fallback"]
    assert proposal["config"]["time_window"]["end"] == "2027-01-01T14:00:00+00:00"


def test_country_with_multiple_timezones_asks_only_about_the_zone(scenario):
    client, _, live, _ = scenario
    proposal = edit(client, live, "结束时间改为加拿大时间 2027年1月1日 23:00")
    assert proposal["status"] == "clarification_required"
    assert proposal["config"] is None
    assert "加拿大" in proposal["questions"][0] and "多个时区" in proposal["questions"][0]


def test_explicit_timezone_identifier_resolves_multi_timezone_country(scenario):
    client, _, _, config = scenario
    config["time_window"].update(start="2026-12-07T00:00:00+00:00", end="2026-12-31T23:59:00+00:00")
    proposal = edit(client, save(client, config), "结束时间改为 America/Toronto 2027年1月1日 23:00")
    assert proposal["status"] == "modified"
    assert proposal["config"]["time_window"]["end"] == "2027-01-02T04:00:00+00:00"


@pytest.mark.parametrize("phrase,gameplay", [
    ("给日本站做风格测试盲盒", "quiz"),
    ("给日本站做穿搭小测，答完后开盲盒", "quiz"),
    ("给日本站做盲盒抽奖", "mystery_box"),
])
def test_style_quiz_with_an_optional_box_uses_the_primary_gameplay(scenario, phrase, gameplay):
    client, _, _, _ = scenario
    draft = post(client, PREVIEW, {"input_text": phrase})
    assert draft["validation"]["passed"]
    assert draft["config"]["gameplay"] == gameplay
    assert draft["config"]["default_locale"] == "ja"


def test_regenerating_after_cross_site_clone_keeps_the_draft_site(scenario):
    client, _, live, _ = scenario
    template = client.get(f"{CATALOG}/{live['id']}/template", params={"target_region": "NL"}).json()["template"]
    clone = post(client, f"{CATALOG}/{live['id']}/clone", {"target_region": "NL", "template": template})
    result = post(client, PREVIEW, {"draft_region": clone["config"]["region"], "input_text": "颜色清新一点"})
    assert result["validation"]["passed"]
    config = result["config"]
    assert config["region"] == "NL" and config["default_locale"] == "nl"
    assert config["time_window"]["timezone"] == "Europe/Amsterdam"
    assert config["tiers"][0]["reward"]["currency"] == "EUR"
    assert config["source_prompt"] == "颜色清新一点"
    switched = post(client, PREVIEW, {"draft_region": "NL", "input_text": "给法国站做风格测试"})
    assert switched["config"]["region"] == "FR"


@pytest.mark.parametrize("target,message", [("英国站", "已经是英国站"), ("荷兰站", "跨站点复用")])
def test_site_change_prompt_explains_the_actual_site_and_reuse_route(scenario, target, message):
    client, _, live, _ = scenario
    proposal = edit(client, live, f"站点改成{target}")
    assert proposal["status"] == "blocked" and proposal["config"] is None
    assert proposal["issues"][0]["path"] == "region"
    assert message in proposal["issues"][0]["message"]


def test_ambiguous_prize_request_asks_which_tier_and_how_much(scenario):
    client, _, live, _ = scenario
    proposal = edit(client, live, "把奖品加一点")
    assert proposal["status"] == "clarification_required"
    assert not proposal.get("config")
    assert any("档" in question and "多少" in question for question in proposal["questions"])


def test_recognized_stock_tier_only_asks_for_missing_amount(scenario):
    client, _, live, _ = scenario
    proposal = edit(client, live, "把头奖总库存调整一下")
    assert proposal["status"] == "clarification_required"
    assert "已识别奖档「头奖」" in proposal["questions"][0]
    assert "多少份" in proposal["questions"][0]


@pytest.mark.parametrize("count", [0, 1])
def test_relative_stock_below_issued_is_blocked_with_actual_count(scenario, count):
    client, _, live, _ = scenario
    if count:
        draw(client, f"/api/play/{live['id']}", "prior-user")
    proposal = edit(client, live, "把头奖总库存改成比当前已发数量还少")
    assert proposal["status"] == "blocked" and not proposal["config"]
    assert not proposal["questions"]
    issue = proposal["issues"][0]
    assert issue["path"] == "tiers[0].stock_total"
    assert f"当前已发 {count} 份" in issue["message"]
    assert f"至少为 {count} 份" in issue["message"]


def test_head_prize_total_stock_accepts_exact_target(scenario):
    client, _, live, _ = scenario
    proposal = edit(client, live, "把头奖总库存改成 120")
    assert proposal["status"] == "modified" and proposal["validation"]["passed"]
    assert proposal["changes"] == [{"path": "tiers[0].stock_total", "before": 100, "after": 120}]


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


@pytest.mark.parametrize("prefix,suffix", [("「", ""), ("[", ""), ("“", "”。")])
def test_copied_quote_does_not_trigger_unnecessary_time_question(scenario, prefix, suffix):
    client, _, _, config = scenario
    config = clone_config_to_site(config, SiteKnowledgeBase(DATA_DIR), "JP",
                                  start_date="2026-12-07", end_date="2026-12-31")
    draft = save(client, config)
    proposal = edit(client, draft, prefix + "把结束时间改为当地时间 2027年1月1日 23:00" + suffix)
    assert proposal["status"] == "modified" and proposal["validation"]["passed"]
    assert proposal["changes"] == [{
        "path": "time_window.end", "before": draft["config"]["time_window"]["end"],
        "after": "2027-01-01T23:00:00+09:00",
    }]


def test_unqualified_and_nonexistent_local_times_request_clarification(scenario):
    client, _, live, _ = scenario
    incomplete = edit(client, live, "结束时间改为英国时间 12 月 31 日 23:00")
    assert incomplete["status"] == "clarification_required"
    assert "已识别要修改结束时间" in incomplete["questions"][0]
    assert "开始" not in incomplete["questions"][0]
    assert edit(client, live, "结束时间改为英国时间 2027 年 3 月 28 日 01:30")["status"] == "clarification_required"


def test_stale_edit_revision_requires_reload(scenario):
    client, _, live, config = scenario
    save(client, config, live)
    response = client.post(PREVIEW, json={"id": live["id"], "revision": live["revision"], "mode": "modify", "input_text": DRAWS})
    assert response.status_code == 400
    assert "刷新详情" in response.json()["detail"]


@pytest.mark.parametrize("text", ["加拿大和法国站都做一个黑五转盘。", "给 CA 站和 FR 站做活动", "英国站和 KSA 站做活动"])
def test_generation_asks_about_multiple_sites_before_calling_model(scenario, monkeypatch, text):
    client, ai, _, config = scenario
    calls = []

    def misleading_model(*args, **kwargs):
        calls.append(True)
        return "synthetic-test", json.dumps({"status": "generated", "config": config})

    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", misleading_model)
    result = post(client, PREVIEW, {"input_text": text})
    assert result["status"] == "clarification_required"
    assert result["config"] is None and result["questions"]
    assert calls == []


@pytest.mark.parametrize("input_text,region", [
    ("给法国站做活动，只用加拿大法语，折扣60%，覆盖80%用户。", "FR"),
    ("给英国站做活动，默认英文，活动 ID 用 summer_wheel。", "GB"),
    ("给英国站做活动，参考加拿大站的旧文案。", "GB"),
])
def test_non_target_references_do_not_block_single_site_generation(scenario, input_text, region):
    client, _, _, _ = scenario
    result = post(client, PREVIEW, {"input_text": input_text})
    assert result["status"] == "generated"
    assert result["validation"]["passed"] and result["config"]["region"] == region


def test_explicit_overfull_probability_is_checked_before_the_model(scenario, monkeypatch):
    client, ai, _, config = scenario
    calls = []

    def misleading_model(*args, **kwargs):
        calls.append(True)
        return "synthetic-test", json.dumps({"status": "generated", "config": config})

    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", misleading_model)
    result = post(client, PREVIEW, {"input_text": "给英国站做活动，头奖中奖率60%、二等奖30%、三等奖20%。"})
    assert result["status"] == "blocked" and result["config"] is None
    assert "110" in result["issues"][0]["message"]
    assert calls == []


def test_probability_list_uses_same_guard_for_new_and_existing_activities(scenario, monkeypatch):
    client, ai, live, _ = scenario
    phrase = "三档中奖概率设为 60%、30%、20%"
    calls = []
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: calls.append(True))
    for result in (
        post(client, PREVIEW, {"input_text": "给英国站做活动，" + phrase}),
        edit(client, live, phrase),
    ):
        assert result["status"] == "blocked" and result["config"] is None
        assert result["issues"][0]["path"] == "tiers[*].probability"
        assert "110%" in result["issues"][0]["message"]
    assert not calls
    assert ai.generation_preflight("各档中奖概率设为 50%、30%、20%，覆盖80%用户") is None
    explicit = edit(client, live, "三档中奖概率设为 50%、30%、20%")
    assert "技术配置" in explicit["issues"][0]["message"]


def test_delete_only_unpublished_draft_and_check_latest_revision(scenario):
    client, _, live, config = scenario
    draft = save(client, config)
    path = f"{CATALOG}/{draft['id']}"
    updated = save(client, config, draft)
    assert client.delete(path, params={"revision": draft["revision"]}).status_code == 400
    assert client.get(path).status_code == 200
    assert client.delete(path, params={"revision": updated["revision"]}).json() == {"ok": True}
    assert client.get(path).status_code == 404
    assert draft["id"] not in {item["id"] for item in client.get(CATALOG).json()["items"]}
    draw(client, f"/api/play/{live['id']}", "recipient")
    live_path = f"{CATALOG}/{live['id']}"
    offline = post(client, live_path + "/status", {"action": "offline", "revision": live["revision"]})
    denied = client.delete(live_path, params={"revision": offline["revision"]})
    assert denied.status_code == 400 and "发布历史" in denied.json()["detail"]
    assert client.get(live_path).json()["stats"] == offline["stats"]


@pytest.mark.parametrize("text,path", [
    ("头奖库存为 -10 份。", "tiers[*].stock_total"),
    ("每人 -1 次。", "limits.per_user_draws"),
    ("每人参与次数为 0 次。", "limits.per_user_draws"),
    ("每人最多中 -1 次。", "limits.per_user_wins"),
    ("奖品面额为负5。", "tiers[*].reward.value"),
    ("从2026年12月10日开始，到2026年12月1日结束。", "time_window"),
    ("12月10日开始，12月1日结束。", "time_window"),
    ("开始时间2026年12月10日，结束时间2026年12月1日。", "time_window"),
    ("活动从2027年2月29日到2027年3月1日。", "time_window"),
    ("覆盖120%用户。", "audience.percent"),
])
def test_explicit_invalid_requirements_are_blocked_before_provider(scenario, monkeypatch, text, path):
    client, ai, _, _ = scenario
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    calls = []
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: calls.append(True))
    result = post(client, PREVIEW, {"input_text": "英国站做转盘，" + text})
    assert result["status"] == "blocked"
    assert result["config"] is None and result["issues"][0]["path"] == path
    assert result["issues"][0]["message"]
    assert calls == []


def test_corrected_schedule_counts_and_stock_are_kept_in_generated_draft(scenario):
    client, _, _, _ = scenario
    result = post(client, PREVIEW, {"input_text": "英国站做转盘，从2027年12月1日到2027年12月10日结束。头奖库存为10份，每人2次。"})
    assert result["status"] == "generated" and result["validation"]["passed"]
    config = result["config"]
    assert config["time_window"]["start"] == "2027-12-01T00:00:00+00:00"
    assert config["time_window"]["end"] == "2027-12-10T23:59:59+00:00"
    assert config["tiers"][0]["stock_total"] == 10 and config["limits"]["per_user_draws"] == 2


def test_schedule_that_may_cross_years_asks_for_dates(scenario):
    client, _, _, _ = scenario
    result = post(client, PREVIEW, {"input_text": "英国站做转盘，从12月30日到1月2日。"})
    assert result["status"] == "clarification_required" and result["config"] is None
    assert "年份" in result["questions"][0] or "哪一年" in result["questions"][0]
    corrected = post(client, PREVIEW, {"input_text": "英国站做转盘，从2026年12月30日到2027年1月2日。"})
    assert corrected["config"]["time_window"]["end"].startswith("2027-01-02")


@pytest.mark.parametrize("text", ["仅高价值会员参加。", "按用户 ID 分流。", "仅会员专享，覆盖20%用户。",
                                  "不向新客开放。", "覆盖20%用户，同时仅允许用户ID vip_01 参与。",
                                  "不覆盖20%用户。", "仅向20%用户以外的人开放。"])
def test_ambiguous_targeting_cannot_become_an_all_user_draft(scenario, monkeypatch, text):
    client, ai, _, _ = scenario
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    calls = []
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: calls.append(True))
    result = post(client, PREVIEW, {"input_text": "英国站做会员日转盘，" + text})
    assert result["status"] == "clarification_required" and result["config"] is None
    assert result["issues"][0]["path"] == "audience" and result["questions"]
    assert not calls


def test_supported_audiences_stay_restricted_after_save_and_publish(scenario):
    client, _, _, _ = scenario
    ratio = post(client, PREVIEW, {"input_text": "英国站做转盘，折扣60%，覆盖20%用户。"})
    assert ratio["audience"] == {"mode": "percent", "percent": 20}
    zone = ZoneInfo("Europe/London")
    now = datetime.now(zone)
    start = (now - timedelta(hours=1)).strftime("%Y年%m月%d日%H:%M")
    end = (now + timedelta(hours=1)).strftime("%Y年%m月%d日%H:%M")
    request = f"英国站做转盘，从{start}到{end}，仅允许用户 ID vip_01、vip_02 参与。"
    approved = post(client, PREVIEW, {"input_text": request})
    audience = {"mode": "users", "users": ["vip_01", "vip_02"]}
    assert approved["audience"] == audience
    draft = post(client, CATALOG, {"name": approved["name"], "config": approved["config"], "audience": approved["audience"]})
    live = publish(client, draft)
    assert live["audience_settings"] == audience
    play_path = f"/api/play/{live['id']}"
    response = client.post(play_path + "/draw", json={"user_id": "other_user"})
    assert response.status_code == 403 and response.json()["error"] == "audience_restricted"
    assert draw(client, play_path, "vip_01")["remaining_chances"] == 2


def test_negative_reward_value_cannot_be_saved_or_previewed(scenario):
    client, _, _, config = scenario
    config = deepcopy(config)
    config["tiers"][0]["reward"]["value"] = -5
    data = {"name": "测试负面额", "config": config}
    result = post(client, CATALOG + "/validate", data)
    assert [issue["path"] for issue in result["validation"]["errors"]] == ["tiers[0].reward.value"]
    assert client.post(CATALOG, json=data).status_code == 400
    assert client.post(CATALOG + "/play-preview", json=data).status_code == 400


def test_offline_preview_keeps_group_size_and_uses_the_requested_palette(scenario):
    client, _, _, _ = scenario
    original = client.get(CATALOG).json()["items"]
    hot = post(client, PREVIEW, {"input_text": "给巴西站做个周年庆三人拼团，主色调热烈一点"})
    cool = post(client, PREVIEW, {"input_text": "给巴西站做个周年庆三人拼团，主色调清新一点"})

    for proposal in (hot, cool):
        assert proposal["status"] == "generated" and proposal["validation"]["passed"]
        assert proposal["used_fallback"]
        config = proposal["config"]
        assert (config["region"], config["gameplay"], config["gameplay_rules"]["group_size"]) == ("BR", "group_buy", 3)
        assert "3 人成团" in proposal["rule_summary"]
        assert all(item["path"] != "gameplay_rules.group_size" for item in config["assumptions"])

    hot_config = hot["config"]
    cool_config = cool["config"]
    assert hot_config["theme"]["style"] == "热烈庆典"
    assert cool_config["theme"]["style"] == "清新自然"
    assert hot_config["theme"]["primary"] != cool_config["theme"]["primary"]
    assert all(value == cool_config[field] for field, value in hot_config.items() if field not in ("theme", "source_prompt"))
    trial = post(client, CATALOG + "/play-preview", {"name": "巴西周年庆主题验收", "config": hot_config})
    token = trial["url"].split("session=")[-1]
    public = client.get(f"/api/preview/{token}/activity").raise_for_status().json()
    assert public["config"]["theme"] == hot_config["theme"]
    assert client.get(CATALOG).json()["items"] == original


def test_declares_missing_schedule_and_rewards_and_keeps_assumptions_current(scenario):
    client, _, _, _ = scenario
    proposal = post(client, PREVIEW, {"input_text": "给巴西站办周年庆，做三人拼团。"})
    config = proposal["config"]
    assumptions = {entry["path"]: entry for entry in config["assumptions"]}
    assert "未给开始日期" in assumptions["time_window.start"]["reason"]
    assert json.loads(assumptions["tiers[0].reward"]["value"]) == config["tiers"][0]["reward"]
    assert assumptions["limits.per_user_draws"]["value"] == str(config["limits"]["per_user_draws"])
    item = save(client, config)

    edited = edit(client, item, "头奖库存追加 30 份，其他不变。")
    assert edited["changes"] == [{"path": "tiers[0].stock_total", "before": 20, "after": 50}]
    assert edited["config"]["theme"] == config["theme"] and edited["config"]["copy"] == config["copy"]
    current = {entry["path"]: entry["value"] for entry in edited["config"]["assumptions"]}
    assert current["tiers[*].stock_total"] == "50 / 150 / 800"
    assert client.get(f"{CATALOG}/{item['id']}").json()["config"] == config


def test_generated_assumptions_skip_explicit_schedule_and_reward(scenario, monkeypatch):
    client, ai, _, _ = scenario
    partial = post(client, PREVIEW, {"input_text": "给巴西站办周年庆，做三人拼团。"})["config"]
    partial["time_window"].update(start="2027-12-01T10:00:00-03:00", end="2027-12-07T18:30:00-03:00")
    partial["tiers"] = partial["tiers"][:1]
    partial["tiers"][0]["stock_total"] = 50
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: (
        "synthetic-test", json.dumps({"status": "generated", "config": partial})))

    prompt = "给巴西站做三人拼团，从2027年12月1日10:00到2027年12月7日18:30，圣保罗时间。只发50巴西雷亚尔优惠券50张。"
    result = post(client, PREVIEW, {"input_text": prompt})
    assert result["validation"]["passed"]
    paths = {entry["path"] for entry in result["config"]["assumptions"]}
    assert not paths.intersection({"time_window.start", "time_window.end", "time_window.timezone",
                                   "tiers[0].reward", "tiers[*].stock_total", "gameplay_rules.group_size"})
    assert "tiers[*].probability" in paths


def test_batch_modify_keeps_fields_omitted_by_provider(scenario, monkeypatch):
    client, ai, _, _ = scenario
    base = post(client, PREVIEW, {"input_text": "给巴西站办周年庆，做三人拼团。"})["config"]
    incomplete = {key: deepcopy(value) for key, value in base.items() if key not in {"theme", "copy", "no_prize"}}
    incomplete.update(activity_id="unexpected_replacement", schema_version="unexpected_schema")
    incomplete["tiers"][0]["stock_total"] += 30
    incomplete["tiers"][0].pop("i18n")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: (
        "synthetic-test", json.dumps({"status": "modified", "config": incomplete})))

    result = ai.run_prompt(task_id="LOCAL-EDIT-REPLAY", input_text="头奖库存追加30份，其他不变。",
                           mode="modify", base_config=base, allow_fallback=False)["eval_output"]
    expected = deepcopy(base)
    expected["tiers"][0]["stock_total"] += 30
    next(item for item in expected["assumptions"] if item["path"] == "tiers[*].stock_total")["value"] = "50 / 150 / 800"
    assert result["config"] == expected
    assert result["changes"] == [{"path": "tiers[0].stock_total", "before": 20, "after": 50}]


def test_model_validation_failure_reports_field_and_supports_retry(scenario, monkeypatch):
    client, ai, _, config = scenario
    invalid = deepcopy(config)
    legal = deepcopy(config)
    for tier, correct in zip(legal["tiers"], (.6, .3, .1, 0), strict=True):
        tier["probability"] = correct
    for tier, value in zip(invalid["tiers"], (.6, .3, .2, 0), strict=True):
        tier["probability"] = value
    replies = iter((invalid, legal))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-test-placeholder")
    monkeypatch.setattr(ai, "_call_deepseek", lambda *args, **kwargs: (
        "synthetic-test", json.dumps({"status": "generated", "config": next(replies)})))
    request = {"input_text": "给英国站做活动，头奖中奖率60%、二等奖30%、三等奖10%。"}
    blocked = post(client, PREVIEW, request)
    assert blocked["status"] == "blocked" and blocked["config"] is None
    assert blocked["issues"][0]["path"] == "tiers[*].probability"
    assert "110" in blocked["issues"][0]["message"]
    corrected = post(client, PREVIEW, request)
    assert corrected["status"] == "generated" and corrected["validation"]["passed"]
    assert len(client.get(CATALOG).json()["items"]) == 1


@pytest.mark.parametrize("location,expected_path", [
    ("title", "copy.en.title"), ("no_prize", "no_prize.i18n.en.text"),
    ("prize_name", "tiers[0].i18n.en.name"), ("instructions", "tiers[0].i18n.en.how_to_use"),
])
def test_unconditional_prize_promises_are_blocked_on_each_consumer_surface(scenario, location, expected_path):
    client, _, _, config = scenario
    for tier in config["tiers"]:
        tier["stock_total"] = 100_000
    unsafe = "１００％ guaranteed win"
    if location == "title":
        config["copy"]["en"]["title"] = unsafe
    elif location == "no_prize":
        config["no_prize"]["i18n"]["en"]["text"] = unsafe
    else:
        key = "name" if location == "prize_name" else "how_to_use"
        config["tiers"][0]["i18n"]["en"][key] = unsafe
    data = {"name": "消费者文案测试", "config": config}
    report = post(client, CATALOG + "/validate", data)["validation"]
    assert not report["passed"]
    assert [issue["path"] for issue in report["errors"]] == [expected_path]
    assert client.post(CATALOG, json=data).status_code == 400
    assert client.post(CATALOG + "/play-preview", json=data).status_code == 400


def test_non_promissory_copy_still_passes(scenario):
    _, ai, _, config = scenario
    config["copy"]["en"]["rules"] = "A prize is not a guaranteed win."
    config["no_prize"]["i18n"]["en"]["text"] = "本活动不保证中奖，结果以页面为准。"
    config["tiers"][0]["i18n"]["en"]["name"] = "100% windproof shell"
    assert validate_activity_config(config, ai.kb)["passed"]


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
