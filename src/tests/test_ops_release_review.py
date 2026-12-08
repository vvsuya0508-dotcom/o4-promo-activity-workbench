"""Operator release cases with concrete expectations for review and live behavior."""

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from core.activity_catalog import ActivityCatalog
from core.site_kb import SiteKnowledgeBase


DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def time_window(start_hours, end_hours):
    instant = datetime.now(timezone.utc)
    return {
        "start": (instant + timedelta(hours=start_hours)).isoformat(),
        "end": (instant + timedelta(hours=end_hours)).isoformat(),
        "timezone": "Etc/UTC",
    }


@pytest.fixture
def setup_activity():
    config = json.loads((DATA_DIR / "default_config.json").read_text(encoding="utf-8"))
    config["time_window"] = time_window(-2, 3)
    # Assign a guaranteed win so the inventory case is reproducible.
    for index, tier in enumerate(config["tiers"]):
        tier["probability"] = 1 if index == 0 else 0
    catalog = ActivityCatalog(":memory:", SiteKnowledgeBase(DATA_DIR), {})
    yield catalog, config
    catalog.db.close()


def save(catalog, config, audience=None, current=None):
    payload = {"name": "英国站运营评测", "config": config, "audience": audience or {"mode": "all"}}
    if current:
        payload.update(id=current["id"], revision=current["revision"])
    return catalog.save(payload)


def publish(catalog, draft):
    return catalog.change_status(draft["id"], "publish", draft["revision"])


def test_same_size_audience_swap_is_visible_before_and_after_release(setup_activity):
    catalog, config = setup_activity
    first = {"mode": "users", "users": ["demo-user-a", "demo-user-b"]}
    second = {"mode": "users", "users": ["demo-user-a", "demo-user-c"]}
    live = publish(catalog, save(catalog, config, first))
    draft = save(catalog, config, second, live)

    assert draft["audience"]["size"] == draft["planned_audience"]["size"] == 2
    assert draft.get("release_review", {}).get("audience_delta") == {"added": 1, "removed": 1}
    assert catalog.participate(live["id"], "demo-user-c")[0] == 403
    released = publish(catalog, draft)
    assert released["audit"][0]["audience_delta"] == {"added": 1, "removed": 1}
    assert catalog.participate(live["id"], "demo-user-b")[0] == 403
    assert catalog.participate(live["id"], "demo-user-c")[0] == 200


def test_reordering_the_same_audience_does_not_require_release(setup_activity):
    catalog, config = setup_activity
    first = {"mode": "users", "users": ["demo-user-a", "demo-user-b"]}
    same_members = {"mode": "users", "users": ["demo-user-b", "demo-user-a"]}
    live = publish(catalog, save(catalog, config, first))
    draft = save(catalog, config, same_members, live)

    assert not draft["pending"], "An allowlist order change does not change eligibility"
    assert draft["release_review"]["audience_delta"] is None
    assert draft["version"] == live["version"]


def test_stock_below_issued_is_reported_before_confirmation(setup_activity):
    catalog, config = setup_activity
    live = publish(catalog, save(catalog, config))
    _, outcome = catalog.participate(live["id"], "demo-user-a", "initial")
    assert outcome["prize_id"] == config["tiers"][0]["prize_id"]

    reduced = deepcopy(config)
    reduced["tiers"][0]["stock_total"] = 0
    draft = save(catalog, reduced, current=live)
    issues = draft.get("release_review", {}).get("issues", [])
    assert issues and issues[0]["path"] == "tiers[0].stock_total"
    assert "已发 1" in issues[0]["message"]
    with pytest.raises(ValueError, match="库存"):
        publish(catalog, draft)
    assert catalog.detail(live["id"])["stats"]["tiers"][0]["issued"] == 1


def test_expired_window_is_explained_before_confirmation(setup_activity):
    catalog, config = setup_activity
    config["time_window"] = time_window(-4, -2)
    draft = save(catalog, config)
    issues = draft.get("release_review", {}).get("issues", [])

    assert [item["path"] for item in issues] == ["time_window.end"]
    with pytest.raises(ValueError, match="时间已结束"):
        publish(catalog, draft)


def test_saving_draft_preserves_live_rules_until_confirmed(setup_activity):
    catalog, config = setup_activity
    live = publish(catalog, save(catalog, config))
    changed = deepcopy(config)
    changed["limits"]["per_user_draws"] += 1
    catalog.participate(live["id"], "demo-user-a", "initial")
    draft = save(catalog, changed, current=live)

    assert draft["config"]["limits"]["per_user_draws"] != draft["active_config"]["limits"]["per_user_draws"]
    released = publish(catalog, draft)
    assert released["stats"] == draft["stats"]
    assert released["active_config"]["limits"] == changed["limits"]


def test_old_revision_cannot_confirm_a_changed_draft(setup_activity):
    catalog, config = setup_activity
    draft = save(catalog, config)
    changed = deepcopy(config)
    changed["limits"]["per_user_draws"] += 1
    save(catalog, changed, current=draft)

    with pytest.raises(ValueError, match="活动已被更新"):
        publish(catalog, draft)
    assert catalog.detail(draft["id"])["status"] == "draft"


def test_publish_rechecks_copy_safety_of_draft_saved_under_older_rules(setup_activity):
    catalog, config = setup_activity
    live = publish(catalog, save(catalog, config))
    old_draft = deepcopy(catalog.records[live["id"]])
    old_draft["config"]["no_prize"]["i18n"]["en"]["text"] = "A guaranteed win for everyone."
    old_draft["revision"] += 1
    catalog._write(old_draft)

    latest = catalog.detail(live["id"])
    assert latest["release_review"]["issues"][0]["path"] == "no_prize.i18n.en.text"
    with pytest.raises(ValueError, match="保证中奖"):
        publish(catalog, latest)
    assert catalog.detail(live["id"])["active_config"] == live["active_config"]
