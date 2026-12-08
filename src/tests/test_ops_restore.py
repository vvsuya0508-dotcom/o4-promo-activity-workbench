"""Single-activity version recovery preserves live participation data."""

from copy import deepcopy

import pytest

from core.activity_catalog import ActivityCatalog
from test_ops_release_review import publish, save, setup_activity, time_window  # noqa: F401


def update(catalog, current, **limits):
    config = deepcopy(current["config"])
    config["limits"].update(limits)
    return publish(catalog, save(catalog, config, current=current))


def restore(catalog, item, version):
    return catalog.change_status(item["id"], "restore", item["revision"], target_version=version)


def test_preview_and_restore_rules_audience_and_history(setup_activity):
    catalog, config = setup_activity
    audience = {"mode": "users", "users": ["old-member", "kept-member"]}
    first = publish(catalog, save(catalog, config, audience))
    next_config = deepcopy(config)
    next_config["limits"]["per_user_draws"] -= 1
    second = publish(catalog, save(catalog, next_config, {"mode": "users", "users": ["new-member", "kept-member"]}, first))
    status, draw = catalog.participate(first["id"], "kept-member", "first-draw")
    assert status == 200
    before = catalog.detail(first["id"])

    preview = catalog.preview_restore(first["id"], 1)
    assert [row["path"] for row in preview["changes"]] == ["limits.per_user_draws"]
    assert preview["release_review"]["audience_delta"] == {"added": 1, "removed": 1}
    assert preview["release_review"]["issues"] == []
    assert catalog.detail(first["id"]) == before

    result = restore(catalog, second, 1)
    assert result["version"] == 3
    assert result["active_config"] == config and result["audience_settings"] == audience
    assert result["stats"] == before["stats"]
    entry = result["audit"][0]
    assert entry["type"] == "restore" and entry["restored_from"] == 1
    assert entry["before"] == entry["after"] == before["stats"]
    assert len(catalog.public(first["id"], "kept-member")["history"]) == 1
    assert catalog.participate(first["id"], "kept-member", "first-draw") == (200, draw)
    assert catalog.public(first["id"], "new-member")["activity_status"] == "ineligible"


def test_restore_blocks_inventory_below_already_issued(setup_activity):
    catalog, config = setup_activity
    current = deepcopy(config)
    config["tiers"][0]["stock_total"] = 0
    first = publish(catalog, save(catalog, config))
    second = publish(catalog, save(catalog, current, current=first))
    assert catalog.preview_restore(first["id"], 1)["release_review"]["issues"] == []
    catalog.participate(first["id"], "test-user", "first-draw")
    assert "已发 1" in catalog.preview_restore(first["id"], 1)["release_review"]["issues"][0]["message"]
    with pytest.raises(ValueError, match="库存"):
        restore(catalog, second, 1)
    assert catalog.detail(first["id"])["stats"]["tiers"][0]["issued"] == 1


def test_restore_blocks_expired_historical_window(setup_activity):
    catalog, config = setup_activity
    old = deepcopy(config)
    old["time_window"] = time_window(-4, -2)
    first = save(catalog, old)
    first = catalog.change_status(first["id"], "publish", first["revision"], allow_ended=True)
    second = publish(catalog, save(catalog, config, current=first))
    review = catalog.preview_restore(first["id"], 1)["release_review"]
    assert [issue["path"] for issue in review["issues"]] == ["time_window.end"]
    with pytest.raises(ValueError, match="已结束"):
        restore(catalog, second, 1)


def test_restore_respects_new_revision_and_saved_pending_changes(setup_activity):
    catalog, config = setup_activity
    first = publish(catalog, save(catalog, config))
    second = update(catalog, first, per_user_draws=2)
    preview = catalog.preview_restore(first["id"], 1)
    assert preview["revision"] == second["revision"]
    changed = deepcopy(config)
    changed["limits"]["per_user_draws"] = 4
    pending = save(catalog, changed, current=second)
    with pytest.raises(ValueError, match="刷新"):
        restore(catalog, second, 1)
    with pytest.raises(ValueError, match="待生效草稿"):
        restore(catalog, pending, 1)
    assert catalog.detail(first["id"])["config"] == changed


def test_restore_keeps_an_offline_activity_offline(setup_activity):
    catalog, config = setup_activity
    first = publish(catalog, save(catalog, config))
    second = update(catalog, first, per_user_draws=2)
    offline = catalog.change_status(first["id"], "offline", second["revision"])
    result = restore(catalog, offline, 1)
    assert result["status"] == "offline" and result["version"] == 3
    assert result["active_config"] == config
    assert catalog.participate(first["id"], "test-user")[0] == 403


def test_legacy_records_backfill_only_the_known_active_version(setup_activity):
    catalog, config = setup_activity
    first = publish(catalog, save(catalog, config))
    second = update(catalog, first, per_user_draws=2)
    record = deepcopy(catalog.records[first["id"]])
    for entry in record["audit"]:
        entry.pop("snapshot", None)
    catalog._write(record)
    third = update(catalog, second, per_user_draws=4)
    version_entries = {entry["version"]: entry for entry in third["audit"]}
    assert version_entries[3]["snapshot_available"] and version_entries[2]["snapshot_available"]
    assert not version_entries[1]["snapshot_available"]
    assert all("snapshot" not in entry for entry in third["audit"])
    with pytest.raises(ValueError, match="完整配置"):
        catalog.preview_restore(first["id"], 1)
    result = restore(catalog, third, 2)
    assert result["active_config"]["limits"]["per_user_draws"] == 2


def test_restore_snapshot_and_audit_survive_reopening_database(setup_activity, tmp_path):
    memory, config = setup_activity
    path = tmp_path / "restore-test.sqlite3"
    catalog = ActivityCatalog(path, memory.kb, {})
    try:
        first = publish(catalog, save(catalog, config))
        second = update(catalog, first, per_user_draws=2)
    finally:
        catalog.db.close()
    reopened = ActivityCatalog(path, memory.kb, {})
    try:
        assert reopened.preview_restore(first["id"], 1)["release_review"]["issues"] == []
        result = restore(reopened, second, 1)
        assert result["active_config"] == config
        assert result["audit"][0]["restored_from"] == 1
    finally:
        reopened.db.close()
