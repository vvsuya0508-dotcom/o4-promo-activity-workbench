"""The workbench shares one consumer UI across isolated trial and live links."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from core.ai_config import clone_config_to_site
from main import INITIAL_CONFIG, app, kb
from test_ops_release_review import time_window


CATALOG = "/api/ops/catalog"
STYLE_EDIT = "/static/style-edit/consumer.js"


def post(client, path, payload):
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_consumer_dispatch_follows_draft_and_published_gameplay(monkeypatch):
    monkeypatch.setenv("O4_ACTIVITY_STORE", ":memory:")
    config = deepcopy(INITIAL_CONFIG)
    config["time_window"] = time_window(-1, 2)
    for index, tier in enumerate(config["tiers"]):
        tier["probability"] = 1 if index == 0 else 0
    config["tiers"][0]["stock_total"] = 2
    payload = {"name": "Style Edit integration", "config": config,
               "audience": {"mode": "users", "users": ["allowed"]}}

    with TestClient(app) as client:
        draft = post(client, CATALOG, payload)
        key = draft["id"]
        publish_url = f"{CATALOG}/{key}/status"
        live = post(client, publish_url, {"action": "publish", "revision": draft["revision"]})
        live_scope = f"/api/play/{key}"
        preview = post(client, CATALOG + "/play-preview", payload)["url"]
        trial_scope = "/api/preview/" + preview.split("=", 1)[1]

        assert STYLE_EDIT in client.get("/").text
        assert STYLE_EDIT in client.get("/", params={"activity": key}).text
        trial_page = client.get(preview)
        assert STYLE_EDIT in trial_page.text
        assert trial_page.headers["referrer-policy"] == "no-referrer"
        assert "noindex" in trial_page.headers["x-robots-tag"]

        wardrobe = client.get("/api/gameplay/wardrobe").json()["items"]
        assert len(wardrobe) >= 16
        assert set(wardrobe[0]) == {"item_id", "name_en", "name_zh", "color", "price_usd"}
        assert client.get("/static/style-edit/wardrobe-atlas.png").headers["content-type"] == "image/png"

        draw = {"user_id": "allowed", "request_id": "one"}
        trial_result = post(client, trial_scope + "/draw", draw)
        assert trial_result["prize_id"] == config["tiers"][0]["prize_id"]
        assert client.get(trial_scope + "/activity").json()["tiers_live"][0]["remaining_stock"] == 1
        assert client.get(live_scope + "/activity").json()["tiers_live"][0]["remaining_stock"] == 2
        assert client.get(live_scope + "/user_state", params={"user": "outside"}).json()["activity_status"] == "ineligible"
        assert post(client, live_scope + "/draw", draw) == post(client, live_scope + "/draw", draw)
        stats = client.get(f"{CATALOG}/{key}").json()["stats"]
        assert (stats["total_draws"], stats["unique_users"]) == (1, 1)
        assert sum(tier["issued"] for tier in stats["tiers"]) == 1

        config["gameplay"] = "wheel"
        config["copy"]["en"]["title"] = "Summer & Winter Prize Wheel"
        wheel = {**payload, "id": key, "revision": live["revision"]}
        saved = post(client, CATALOG, wheel)
        wheel["revision"] = saved["revision"]
        wheel_preview = post(client, CATALOG + "/play-preview", wheel)["url"]
        upcoming_trial = client.get(wheel_preview)
        assert "玩法正在制作，敬请期待" in upcoming_trial.text
        assert "英国站 · 转盘" in upcoming_trial.text
        assert "Summer &amp; Winter Prize Wheel" in upcoming_trial.text
        assert "返回运营台" in upcoming_trial.text
        assert "<script" not in upcoming_trial.text
        assert STYLE_EDIT in client.get("/", params={"activity": key}).text

        post(client, publish_url, {"action": "publish", "revision": saved["revision"]})
        upcoming_live = client.get("/", params={"activity": key})
        assert "玩法正在制作，敬请期待" in upcoming_live.text
        assert "This gameplay is coming soon" in upcoming_live.text
        assert "GB · Prize wheel" in upcoming_live.text
        assert "Summer &amp; Winter Prize Wheel" in upcoming_live.text
        assert 'href="/ops" hidden' in upcoming_live.text
        assert "<script" not in upcoming_live.text
        assert client.get(f"{CATALOG}/{key}").json()["stats"] == stats

        expired = client.get("/preview", params={"session": "invalid"})
        assert "试玩已失效" in expired.text and "noindex" in expired.headers["x-robots-tag"]
        assert "Activity unavailable" in client.get("/", params={"activity": "invalid"}).text


def test_evaluation_prompts_open_only_their_supported_consumer_ui(monkeypatch):
    monkeypatch.setenv("O4_ACTIVITY_STORE", ":memory:")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    submission = Path(__file__).resolve().parents[2]
    requirements = submission.parent / "06_需求评测集" / "inputs.json"
    entries = json.loads(requirements.read_text(encoding="utf-8")) if requirements.is_file() else []
    prompts = {entry["task_id"]: entry["input_text"] for entry in entries}
    examples = [
        ("G01", "给中东与北非站做个年末大促转盘", "wheel"),
        ("G02", "日本站签到，连续签到 7 天后获得 1 次抽奖机会", "checkin"),
        ("G04", "巴西站周年庆做一个三人拼团开奖", "group_buy"),
        ("G07", "新加坡站做一个导购测试，答完穿搭题后抽一次奖", "quiz"),
        ("G08", "墨西哥站返校季做一个惊喜盲盒", "mystery_box"),
        ("Japan quiz", "给日本站做风格测试盲盒", "quiz"),
        ("Quiz shorthand", "给日本站做一个测试活动", "quiz"),
        ("Style tone", "给巴西站做一个风格热烈的活动", "other"),
        ("Inventory test", "给英国站做转盘以测试库存", "wheel"),
    ]
    with TestClient(app) as client:
        for name, prompt, gameplay in examples:
            proposal = post(client, CATALOG + "/preview", {"input_text": prompts.get(name, prompt)})
            config = proposal["config"]
            assert config["gameplay"] == gameplay, name
            archived = submission / "eval_outputs" / (name + ".json")
            if archived.is_file():
                config = json.loads(archived.read_text(encoding="utf-8"))["config"]
                assert config["gameplay"] == gameplay, name
            zone = config["time_window"]["timezone"]
            now = datetime.now(ZoneInfo(zone))
            config["time_window"] = {"timezone": zone,
                                     "start": (now - timedelta(days=1)).isoformat(timespec="seconds"),
                                     "end": (now + timedelta(days=1)).isoformat(timespec="seconds")}
            payload = {"name": name, "config": config, "audience": {"mode": "all"}}
            preview_url = post(client, CATALOG + "/play-preview", payload)["url"]
            draft = post(client, CATALOG, payload)
            key = draft["id"]
            post(client, f"{CATALOG}/{key}/status", {"action": "publish", "revision": draft["revision"]})
            for page in (client.get(preview_url), client.get("/", params={"activity": key})):
                assert page.status_code == 200
                if gameplay == "quiz":
                    assert STYLE_EDIT in page.text, name
                else:
                    assert STYLE_EDIT not in page.text, name
                    assert "玩法正在制作，敬请期待" in page.text
                    assert all(f'lang="{lang}"' in page.text for lang in ("en", "ja", "ko", "ar"))


def test_every_site_can_open_its_style_quiz_in_preview_and_live(monkeypatch):
    monkeypatch.setenv("O4_ACTIVITY_STORE", ":memory:")
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=1)).isoformat()
    end = (today + timedelta(days=2)).isoformat()
    with TestClient(app) as client:
        for site in kb.sites.values():
            config = clone_config_to_site(INITIAL_CONFIG, kb, site.region, start_date=start, end_date=end)
            payload = {"name": f"Style quiz {site.region}", "config": config, "audience": {"mode": "all"}}
            preview = post(client, CATALOG + "/play-preview", payload)["url"]
            assert STYLE_EDIT in client.get(preview).text, site.region

            draft = post(client, CATALOG, payload)
            key = draft["id"]
            post(client, f"{CATALOG}/{key}/status", {"action": "publish", "revision": draft["revision"]})
            assert STYLE_EDIT in client.get("/", params={"activity": key}).text, site.region
            live = client.get(f"/api/play/{key}/activity").json()
            assert live["config"]["default_locale"] == site.main_locale
            assert live["config"]["time_window"]["timezone"] == site.default_timezone
