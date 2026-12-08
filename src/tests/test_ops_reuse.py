"""Same-site campaign reuse and cross-site regression cases."""

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from core.activity_catalog import ActivityCatalog
from core.site_kb import SiteKnowledgeBase


DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def source_activity():
    base = json.loads((DATA / "default_config.json").read_text(encoding="utf-8"))
    zone = ZoneInfo("Europe/London")
    instant = datetime.now(timezone.utc)
    base["time_window"].update(start=(instant - timedelta(hours=1)).astimezone(zone).isoformat(timespec="seconds"),
                               end=(instant + timedelta(hours=3)).astimezone(zone).isoformat(timespec="seconds"))
    for index, tier in enumerate(base["tiers"]):
        tier["probability"] = int(index == 0)
    catalog = ActivityCatalog(":memory:", SiteKnowledgeBase(DATA), {})
    draft = catalog.save({"name": "英国站年末活动", "config": base, "audience": {"mode": "users", "users": ["test-member"]}})
    live = catalog.change_status(draft["id"], "publish", draft["revision"])
    yield catalog, live
    catalog.db.close()


def spring_template(start=None, end=None, title="Spring Style Quest"):
    year = datetime.now(timezone.utc).year + 1
    return "\n".join(["活动名称：英国站春节活动", f"消费者标题：{title}", "每人次数：2",
                      f"开始时间：{start if start is not None else f'{year}-02-05 10:00'}",
                      f"结束时间：{end if end is not None else f'{year}-02-12 23:00'}"])


def test_same_site_template_reuses_rules_and_requests_new_campaign_details(source_activity):
    catalog, live = source_activity
    template = catalog.template(live["id"], "GB")
    assert "活动名称：英国站年末活动 · 新节点" in template
    assert "每人次数：3" in template
    assert "消费者标题：" in template.splitlines()
    assert "开始时间：" in template.splitlines()
    assert "结束时间：" in template.splitlines()


def test_saved_spring_draft_is_independent_and_source_data_is_preserved(source_activity):
    catalog, live = source_activity
    assert catalog.participate(live["id"], "test-member", "first")[0] == 200
    before = catalog.detail(live["id"])
    proposal = catalog.clone(live["id"], "GB", spring_template())
    assert proposal["validation"]["passed"]
    assert len(catalog.list()) == 1
    expected = deepcopy(before["active_config"])
    config = proposal["config"]
    assert expected["activity_id"] != config["activity_id"]
    expected["activity_id"] = config["activity_id"]
    expected["limits"]["per_user_draws"] = 2
    expected["copy"]["en"]["title"] = "Spring Style Quest"
    year = datetime.now(timezone.utc).year + 1
    expected["time_window"].update(start=f"{year}-02-05T10:00:00+00:00", end=f"{year}-02-12T23:00:00+00:00")
    assert config == expected
    assert proposal["audience"] == before["audience_settings"]
    draft = catalog.save(proposal)
    assert draft["name"] == "英国站春节活动"
    assert draft["id"] != live["id"]
    assert draft["status"] == "draft"
    assert draft["total_draws"] == draft["unique_users"] == draft["issued"] == 0
    assert draft["audit"] == []
    assert catalog.detail(live["id"]) == before
    assert catalog.participate(live["id"], "test-member", "second")[0] == 200


def test_same_site_copy_uses_live_configuration_during_pending_edit(source_activity):
    catalog, live = source_activity
    config = deepcopy(live["config"])
    config["limits"]["per_user_draws"] = 7
    config["tiers"][0]["stock_total"] = 333
    catalog.save({"id": live["id"], "revision": live["revision"], "name": live["name"],
                  "config": config, "audience": {"mode": "all"}})
    template = catalog.template(live["id"], "GB")
    assert "每人次数：3" in template
    proposal = catalog.clone(live["id"], "GB", spring_template())
    assert proposal["config"]["tiers"][0]["stock_total"] == live["active_config"]["tiers"][0]["stock_total"]
    assert proposal["audience"] == live["audience_settings"]


def test_missing_campaign_fields_and_backwards_dates_are_rejected(source_activity):
    catalog, live = source_activity
    with pytest.raises(ValueError, match="消费者标题"):
        catalog.clone(live["id"], "GB", spring_template(title=""))
    with pytest.raises(ValueError, match="开始时间"):
        catalog.clone(live["id"], "GB", spring_template(start=""))
    year = datetime.now(timezone.utc).year + 1
    proposal = catalog.clone(live["id"], "GB", spring_template(start=f"{year}-02-17 10:00"))
    assert not proposal["validation"]["passed"]
    assert any(issue["path"] == "time_window" for issue in proposal["validation"]["errors"])
    assert len(catalog.list()) == 1


def test_unpublished_source_preserves_its_custom_timezone_and_locales(source_activity):
    catalog, live = source_activity
    config = deepcopy(live["config"])
    config["locales"] = ["en", "fr"]
    config["default_locale"] = "fr"
    config["copy"]["fr"] = {"title": "Événement initial"}
    config["limits"]["per_user_draws"] = 5
    zone = ZoneInfo("Europe/Paris")
    window = config["time_window"]
    for field in ("start", "end"):
        window[field] = datetime.fromisoformat(window[field]).astimezone(zone).isoformat()
    window["timezone"] = zone.key
    source = catalog.save({"name": "英国站未上线草稿", "config": config, "audience": {"mode": "percent", "percent": 25}})
    assert "每人次数：5" in catalog.template(source["id"], "GB")
    proposal = catalog.clone(source["id"], "GB", spring_template(title="Événement de printemps"))
    assert proposal["validation"]["passed"]
    result = proposal["config"]
    assert result["locales"] == ["en", "fr"]
    assert result["default_locale"] == "fr"
    assert result["copy"]["fr"]["title"] == "Événement de printemps"
    assert result["copy"]["en"] == config["copy"]["en"]
    assert result["time_window"]["timezone"] == "Europe/Paris"
    assert result["time_window"]["start"].endswith("+01:00")
    assert proposal["audience"] == {"mode": "percent", "percent": 25}


def test_cross_site_reuse_still_localizes_target(source_activity):
    catalog, live = source_activity
    template = catalog.template(live["id"], "DE")
    assert "消费者标题" not in template
    proposal = catalog.clone(live["id"], "DE", template)
    assert proposal["validation"]["passed"]
    config = proposal["config"]
    assert config["region"] == "DE"
    assert config["time_window"]["timezone"] == "Europe/Berlin"
    assert config["default_locale"] == "de"
    assert config["tiers"][0]["reward"]["currency"] == "EUR"


def test_mislabeled_saved_activity_is_flagged_and_can_be_copied_to_the_intended_site(source_activity):
    catalog, live = source_activity
    name = "荷兰站 · 年末穿搭活动"
    with pytest.raises(ValueError, match="实际配置为英国站"):
        catalog.save({"name": name, "config": live["config"], "audience": {"mode": "all"}})

    record = catalog.records[live["id"]]
    catalog._write({**record, "name": name})
    original = catalog.detail(live["id"])
    assert original["release_review"]["issues"][0]["path"] == "name"
    assert original["region"] == "GB" and original["active_config"]["region"] == "GB"
    template = catalog.template(live["id"], "NL")
    assert template.splitlines()[0] == "活动名称：荷兰站 · 年末穿搭活动"
    clone = catalog.save(catalog.clone(live["id"], "NL", template))
    assert clone["name"] == name and clone["region"] == "NL" and clone["status"] == "draft"
    assert clone["config"]["time_window"]["timezone"] == "Europe/Amsterdam"
    assert clone["config"]["tiers"][0]["reward"]["currency"] == "EUR"
    assert catalog.detail(live["id"]) == original


@pytest.mark.parametrize("source_name", ["英国站浏览器验收", "浏览器验收 · 英国站"])
def test_cross_site_template_names_the_target_and_keeps_local_clock_values(source_activity, source_name):
    catalog, live = source_activity
    source = catalog.save({"id": live["id"], "revision": live["revision"], "name": source_name,
                           "config": live["config"], "audience": live["audience_settings"]})
    template = catalog.template(source["id"], "JP")
    assert template.splitlines()[0] == "活动名称：日本站 · 浏览器验收"
    proposal = catalog.clone(source["id"], "JP", template)
    assert proposal["validation"]["passed"]
    assert proposal["name"] == "日本站 · 浏览器验收"
    config = proposal["config"]
    assert config["default_locale"] == "ja"
    assert config["time_window"]["timezone"] == "Asia/Tokyo"
    source_start = datetime.fromisoformat(source["config"]["time_window"]["start"])
    target_start = datetime.fromisoformat(config["time_window"]["start"])
    assert target_start.replace(tzinfo=None) == source_start.replace(tzinfo=None)
    assert target_start.utcoffset() == timedelta(hours=9)
    reward = config["tiers"][0]["reward"]
    assert reward["currency"] == "JPY"
    assert reward["value"] == source["config"]["tiers"][0]["reward"]["value"]
