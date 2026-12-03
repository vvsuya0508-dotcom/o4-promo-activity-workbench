"""Consumer trial sessions keep draft data separate from actual participation."""

from types import SimpleNamespace

import pytest

from core import play_preview
from core.draw_engine import DrawEngine


def future_config():
    return {
        "activity_id": "preview_future_activity",
        "per_user_draws": 2,
        "time_window": {
            "start": "2099-01-01T00:00:00+00:00",
            "end": "2099-01-02T00:00:00+00:00",
            "timezone": "Etc/UTC",
        },
        "tiers": [{"prize_id": "P1", "probability": 1.0, "stock_total": 1}],
        "gameplay_rules": {"share_bonus_draws": 1},
    }


def test_trials_use_independent_stock_and_keep_the_displayed_schedule():
    config = future_config()
    live = DrawEngine(config)
    previews = play_preview.PlayPreviews()
    first = previews.create(config)
    second = previews.create(config)

    assert previews.activity(first)["config"]["time_window"] == config["time_window"]
    assert previews.activity(first)["activity_status"] == "open"
    status, result = previews.draw(first, "test_player", "one")
    assert status == 200 and result["prize_id"] == "P1"
    assert previews.draw(first, "test_player", "one") == (status, result)
    assert previews.share(first, "test_player")["granted"]
    assert previews.activity(first)["total_draws"] == 1
    assert previews.activity(first)["tiers_live"][0]["remaining_stock"] == 0
    assert previews.activity(second)["tiers_live"][0]["remaining_stock"] == 1
    assert previews.user_state(second, "test_player")["remaining_chances"] == 2
    assert live.stats()["total_draws"] == 0
    assert live.get_public_activity()["activity_status"] == "not_started"


def test_expired_preview_cannot_take_draws(monkeypatch):
    instant = [100.0]
    monkeypatch.setattr(play_preview, "time", SimpleNamespace(monotonic=lambda: instant[0]))
    previews = play_preview.PlayPreviews(lifetime_seconds=5)
    token = previews.create(future_config())
    instant[0] += 5

    with pytest.raises(KeyError):
        previews.draw(token, "test_player", "one")
