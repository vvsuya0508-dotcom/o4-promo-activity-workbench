"""Temporary consumer preview sessions backed by isolated draw engines."""

import copy
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from core.draw_engine import DrawEngine


class PlayPreviews:
    def __init__(self, lifetime_seconds=1800, capacity=32):
        self.lifetime_seconds = lifetime_seconds
        self.capacity = capacity
        self.lock = threading.Lock()
        self.sessions = OrderedDict()

    def _discard_expired(self, instant):
        while self.sessions:
            first = next(iter(self.sessions.values()))
            if first[0] > instant:
                break
            self.sessions.popitem(last=False)

    def create(self, config):
        display = copy.deepcopy(config)
        runtime = copy.deepcopy(config)
        zone = ZoneInfo(runtime["time_window"]["timezone"])
        instant = datetime.now(timezone.utc)
        runtime["time_window"].update(
            start=(instant - timedelta(hours=1)).astimezone(zone).isoformat(),
            end=(instant + timedelta(seconds=self.lifetime_seconds, hours=1)).astimezone(zone).isoformat(),
        )
        engine = DrawEngine(runtime)
        token = secrets.token_urlsafe(24)
        with self.lock:
            instant = time.monotonic()
            self._discard_expired(instant)
            if len(self.sessions) >= self.capacity:
                self.sessions.popitem(last=False)
            self.sessions[token] = (instant + self.lifetime_seconds, display, engine)
        return token

    def _session(self, token):
        with self.lock:
            self._discard_expired(time.monotonic())
            if token not in self.sessions:
                raise KeyError("预览已失效，请从运营台重新打开")
            return self.sessions[token]

    def activity(self, token):
        _, config, engine = self._session(token)
        return {**engine.get_public_activity(), "config": config}

    def user_state(self, token, user):
        _, _, engine = self._session(token)
        return engine.user_state(user)

    def draw(self, token, user, request_id):
        _, _, engine = self._session(token)
        return engine.draw(user, request_id, scope_retry=True)

    def share(self, token, user):
        _, _, engine = self._session(token)
        return engine.grant_share_bonus(user)
