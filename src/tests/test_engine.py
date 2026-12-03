"""Tests for atomic draw engine, validator, ops hot-update/rollback, and AI config pipeline."""

from __future__ import annotations

import copy
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from core.ai_config import AIConfigService, clone_config_to_site  # noqa: E402
from core.draw_engine import DrawEngine  # noqa: E402
from core.ops_store import OpsStore  # noqa: E402
from core.site_kb import SiteKnowledgeBase  # noqa: E402
from core.validator import validate_activity_config  # noqa: E402
from main import INITIAL_CONFIG, app  # noqa: E402


def _open_config(per_user_draws=3, per_user_wins=1, stock=5, prob=1.0, reset_period="none"):
    now = datetime.now(timezone.utc)
    cfg = copy.deepcopy(INITIAL_CONFIG)
    cfg["time_window"] = {
        "start": (now - timedelta(hours=1)).isoformat(),
        "end": (now + timedelta(hours=5)).isoformat(),
        "timezone": "UTC",
    }
    cfg["limits"] = {
        "per_user_draws": per_user_draws,
        "per_user_wins": per_user_wins,
        "reset_period": reset_period,
    }
    cfg["tiers"] = [
        {
            "prize_id": "T1_TEST",
            "probability": prob,
            "stock_total": stock,
            "reward": {"type": "coupon", "value": 10, "currency": "GBP"},
        }
    ]
    return cfg


def test_atomic_draw_no_oversell_or_over_limit():
    eng = DrawEngine(_open_config(per_user_draws=3, per_user_wins=2, stock=5, prob=1.0))

    def worker(uid):
        return eng.draw(uid)

    # 20 users * 5 concurrent requests = 100 requests racing for 5 stock and 3 draws/user
    uids = [f"u_{i // 5}" for i in range(100)]
    with ThreadPoolExecutor(max_workers=32) as pool:
        results = list(pool.map(worker, uids))

    ok_200 = [r for r in results if r[0] == 200]
    rej_429 = [r for r in results if r[0] == 429]
    assert len(ok_200) == 60
    assert len(rej_429) == 40
    wins = sum(1 for _, body in ok_200 if body["prize_id"] == "T1_TEST")
    assert wins == 5
    st = eng.stats()
    assert st["total_draws"] == 60
    assert st["unique_users"] == 20
    assert st["tiers"][0]["issued"] == 5


def test_idempotency_and_user_state_reconcile():
    eng = DrawEngine(_open_config(per_user_draws=2, per_user_wins=1, stock=10, prob=0.5))
    s1, b1 = eng.draw("alice", request_id="req-1")
    s2, b2 = eng.draw("alice", request_id="req-1")
    assert s1 == 200 and s2 == 200
    assert b1 == b2
    assert eng.stats()["total_draws"] == 1
    ust = eng.user_state("alice")
    assert ust["used_draws"] == 1
    assert ust["remaining_chances"] == 1


def test_hot_update_preserves_issued_and_user_draws():
    kb = SiteKnowledgeBase(os.path.join(APP_DIR, "data"))
    cfg = _open_config(per_user_draws=1, per_user_wins=1, stock=20, prob=0.5)
    eng = DrawEngine(cfg)
    store = OpsStore(eng, kb, cfg)

    assert eng.draw("u1")[0] == 200
    assert eng.draw("u1")[0] == 429
    before = eng.stats()

    cfg2 = copy.deepcopy(cfg)
    cfg2["limits"]["per_user_draws"] = 2
    cfg2["tiers"][0]["stock_total"] = 50
    res = store.confirm_draft(override_config=cfg2, apply_mode="hot_update")
    assert res["snapshots"]["before"]["stats"]["total_draws"] == before["total_draws"]
    assert res["snapshots"]["after"]["stats"]["total_draws"] == before["total_draws"]
    assert res["snapshots"]["after"]["stats"]["tiers"][0]["stock_total"] == 50

    # u1 now gets 1 more draw (2 - 1 = 1 remaining -> 0 after drawing)
    st, body = eng.draw("u1")
    assert st == 200
    assert body["remaining_chances"] == 0
    assert eng.draw("u1")[0] == 429

    # Rollback to v1
    rb = store.rollback(1)
    assert rb["rolled_back_to"] == 1
    assert eng.stats()["total_draws"] == 2


def test_validator_and_clone_and_fallback_ai():
    kb = SiteKnowledgeBase(os.path.join(APP_DIR, "data"))
    bad_cfg = copy.deepcopy(INITIAL_CONFIG)
    bad_cfg["tiers"][0]["probability"] = 0.95
    val = validate_activity_config(bad_cfg, kb)
    assert not val["passed"]

    cloned = clone_config_to_site(INITIAL_CONFIG, kb, "SA", start_date="2026-12-01", end_date="2026-12-07")
    assert cloned["region"] == "SA"
    assert cloned["tiers"][0]["reward"]["currency"] == "SAR"
    assert cloned["theme"]["rtl"] is True
    assert validate_activity_config(cloned, kb)["passed"]

    ai = AIConfigService(kb)
    x1 = ai.run_prompt(task_id="X01", input_text="德国站双12做转盘，头奖60%、二等奖30%、三等奖20%。", api_key="")
    assert x1["eval_output"]["status"] == "blocked"
    x2 = ai.run_prompt(task_id="X02", input_text="加拿大和法国站都做一个黑五转盘。", api_key="")
    assert x2["eval_output"]["status"] == "clarification_required"


def test_fastapi_http_contract_errors():
    client = TestClient(app)
    r_bad = client.post("/api/draw", content=b"{}", headers={"Content-Type": "application/json"})
    assert r_bad.status_code == 400
    r_bad_json = client.post("/api/draw", content=b"not-json", headers={"Content-Type": "application/json"})
    assert r_bad_json.status_code == 400
    r_stats = client.get("/api/stats")
    assert r_stats.status_code == 200
    assert "tiers" in r_stats.json()


def test_end_to_end_consumer_and_ops_routes():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/ops").status_code == 200
    assert client.get("/static/consumer.js").status_code == 200
    assert client.get("/static/ops.js").status_code == 200

    # Consumer quiz match returns real catalog.csv items
    match_res = client.post("/api/gameplay/match", json={"occasion": "party", "palette": "rich", "vibe": "apparel"})
    assert match_res.status_code == 200
    picks = match_res.json()["recommendations"]
    assert len(picks) == 3
    assert all(item["item_id"].startswith("C") for item in picks)

    # Draw + share bonus
    draw_res = client.post("/api/draw", json={"user_id": "e2e_user_1", "request_id": "e2e_req_1"})
    assert draw_res.status_code == 200
    assert draw_res.json()["remaining_chances"] == 2
    bonus_res = client.post("/api/gameplay/share_bonus", json={"user_id": "e2e_user_1"})
    assert bonus_res.status_code == 200
    assert bonus_res.json()["granted"] is True
    assert bonus_res.json()["remaining_chances"] == 3

    # Ops prompt -> preview -> confirm -> rollback
    gen = client.post("/api/ops/prompt", json={
        "mode": "modify",
        "input_text": "把当前活动头奖库存追加 10 份，其他不变。",
    })
    assert gen.status_code == 200
    draft = gen.json()
    assert draft["validation"]["passed"] is True
    assert len(draft["changes"]) >= 1

    conf = client.post("/api/ops/confirm", json={
        "draft_id": draft["draft_id"],
        "apply_mode": "hot_update",
        "note": "e2e test hot update",
    })
    assert conf.status_code == 200
    assert conf.json()["snapshots"]["before"]["stats"]["total_draws"] == conf.json()["snapshots"]["after"]["stats"]["total_draws"]

    # Clone to SA
    cloned = client.post("/api/ops/clone", json={"target_region": "SA", "campaign_name": "Year End"})
    assert cloned.status_code == 200
    assert cloned.json()["config"]["region"] == "SA"
    assert cloned.json()["config"]["theme"]["rtl"] is True

