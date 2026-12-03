"""Thread-safe atomic prize draw engine supporting hot updates, daily reset, and stats."""

from __future__ import annotations

import os
import random
import threading
from collections import OrderedDict, deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def parse_iso_aware(value: Any) -> datetime:
    """Parse an ISO-8601 datetime string with explicit timezone offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("time_window.start / end 必须是非空时间字符串")
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("time_window.start / end 必须带时区偏移")
    return dt


def parse_runtime_config(cfg: Any, force_reset_period_none: bool = False) -> Dict[str, Any]:
    """Validate and normalize full or minimal activity configuration for runtime execution."""
    if not isinstance(cfg, dict):
        raise ValueError("配置必须是 JSON 对象")

    lim = cfg.get("limits") if isinstance(cfg.get("limits"), dict) else {}
    pud = cfg.get("per_user_draws", lim.get("per_user_draws"))
    puw = cfg.get("per_user_wins", lim.get("per_user_wins"))

    if not isinstance(pud, int) or isinstance(pud, bool) or pud < 1:
        raise ValueError("per_user_draws 必须是 >= 1 的整数")
    if puw is not None and (not isinstance(puw, int) or isinstance(puw, bool) or puw < 0):
        raise ValueError("per_user_wins 必须是 >= 0 的整数或 null")

    reset_period = "none" if force_reset_period_none else lim.get("reset_period", "none")
    if reset_period not in ("none", "daily"):
        raise ValueError("limits.reset_period 只能是 none 或 daily")

    raw_tiers = cfg.get("tiers")
    if not isinstance(raw_tiers, list) or not raw_tiers:
        raise ValueError("tiers 必须是非空数组")

    tiers: List[Dict[str, Any]] = []
    seen_ids = set()
    total_prob = 0.0
    for idx, raw_t in enumerate(raw_tiers):
        if not isinstance(raw_t, dict):
            raise ValueError(f"tiers[{idx}] 必须是对象")
        pid = raw_t.get("prize_id")
        if not isinstance(pid, str) or not pid.strip():
            raise ValueError(f"tiers[{idx}].prize_id 必须是非空字符串")
        prob_raw = raw_t.get("probability")
        stock_raw = raw_t.get("stock_total")
        if isinstance(prob_raw, bool) or not isinstance(prob_raw, (int, float)):
            raise ValueError(f"tiers[{idx}].probability 必须是数字")
        if isinstance(stock_raw, bool) or not isinstance(stock_raw, int):
            raise ValueError(f"tiers[{idx}].stock_total 必须是整数")
        prob = float(prob_raw)
        if prob < 0.0 or prob > 1.0:
            raise ValueError(f"tiers[{idx}].probability 必须在 [0, 1] 范围内")
        if stock_raw < 0:
            raise ValueError(f"tiers[{idx}].stock_total 不能为负数")
        if pid in seen_ids:
            raise ValueError("tiers[].prize_id 必须唯一")
        seen_ids.add(pid)
        total_prob += prob
        tiers.append({
            "prize_id": pid,
            "probability": prob,
            "stock_total": stock_raw,
        })

    if total_prob > 1.0 + 1e-9:
        raise ValueError(f"各档 probability 之和 ({total_prob:.4f}) 不能超过 1")

    tw = cfg.get("time_window")
    if not isinstance(tw, dict):
        raise ValueError("缺少 time_window 对象")
    try:
        start_dt = parse_iso_aware(tw.get("start"))
        end_dt = parse_iso_aware(tw.get("end"))
    except ValueError as exc:
        raise ValueError(f"time_window 不合法：{exc}") from exc

    if start_dt >= end_dt:
        raise ValueError("time_window.start 必须早于 end")

    tz_name = tw.get("timezone")
    tz_obj: Any = start_dt.tzinfo
    if isinstance(tz_name, str) and tz_name.strip():
        try:
            tz_obj = ZoneInfo(tz_name.strip())
        except (ZoneInfoNotFoundError, ValueError, OSError):
            tz_obj = start_dt.tzinfo

    cum_tiers: List[Tuple[float, Dict[str, Any]]] = []
    acc = 0.0
    for t in tiers:
        acc += t["probability"]
        cum_tiers.append((acc, t))

    rules = cfg.get("gameplay_rules") if isinstance(cfg.get("gameplay_rules"), dict) else {}
    share_bonus_max = rules.get("share_bonus_draws", 0)
    if not isinstance(share_bonus_max, int) or isinstance(share_bonus_max, bool) or share_bonus_max < 0:
        share_bonus_max = 0

    return {
        "activity_id": str(cfg.get("activity_id") or "unnamed"),
        "per_user_draws": pud,
        "per_user_wins": puw,
        "reset_period": reset_period,
        "tz_obj": tz_obj,
        "start_utc": start_dt.astimezone(timezone.utc),
        "end_utc": end_dt.astimezone(timezone.utc),
        "tiers": tiers,
        "cum_tiers": cum_tiers,
        "share_bonus_max": share_bonus_max,
    }


class DrawEngine:
    """In-process atomic draw state machine with lock-protected check-and-deduct."""

    def __init__(self, initial_config: Dict[str, Any]) -> None:
        self._lock = threading.RLock()
        self._rng = random.Random()
        self._raw_config: Dict[str, Any] = {}
        self._conf: Dict[str, Any] = {}
        self._issued: Dict[str, int] = {}
        self._user_draws: Dict[Tuple[str, str], int] = {}
        self._user_wins: Dict[str, int] = {}
        self._user_bonus: Dict[str, int] = {}
        self._unique_users: set[str] = set()
        self._total_draws: int = 0
        self._user_history: Dict[str, deque] = {}
        self._idempotency: OrderedDict[str, Tuple[int, Dict[str, Any]]] = OrderedDict()
        self.reset(initial_config, force_reset_period_none=False)

    def _period_key(self, now_utc: datetime) -> str:
        if self._conf["reset_period"] == "daily":
            return now_utc.astimezone(self._conf["tz_obj"]).strftime("%Y-%m-%d")
        return "all"

    def _pick_tier(self) -> Optional[Dict[str, Any]]:
        r = self._rng.random()
        for threshold, tier in self._conf["cum_tiers"]:
            if r < threshold:
                return tier
        return None

    def reset(self, raw_config: Dict[str, Any], force_reset_period_none: bool = True) -> Dict[str, Any]:
        """Replace active activity configuration and wipe all counters and user records."""
        conf = parse_runtime_config(raw_config, force_reset_period_none=force_reset_period_none)
        with self._lock:
            self._raw_config = raw_config
            self._conf = conf
            self._issued = {t["prize_id"]: 0 for t in conf["tiers"]}
            self._user_draws = {}
            self._user_wins = {}
            self._user_bonus = {}
            self._unique_users = set()
            self._total_draws = 0
            self._user_history = {}
            self._idempotency = OrderedDict()
        return conf

    def hot_update(self, raw_config: Dict[str, Any], *, keep_retries: bool = False) -> Dict[str, Any]:
        """Update activity config mid-campaign while preserving issued counts and user history."""
        conf = parse_runtime_config(raw_config, force_reset_period_none=False)
        with self._lock:
            old_period = self._conf.get("reset_period", "none")
            new_period = conf["reset_period"]
            if old_period != new_period:
                remapped: Dict[Tuple[str, str], int] = {}
                today_key = datetime.now(timezone.utc).astimezone(conf["tz_obj"]).strftime("%Y-%m-%d")
                for (uid, _pkey), cnt in self._user_draws.items():
                    target_key = today_key if new_period == "daily" else "all"
                    remapped[(uid, target_key)] = remapped.get((uid, target_key), 0) + cnt
                self._user_draws = remapped

            new_issued: Dict[str, int] = {}
            for t in conf["tiers"]:
                pid = t["prize_id"]
                new_issued[pid] = self._issued.get(pid, 0)

            self._raw_config = raw_config
            self._conf = conf
            self._issued = new_issued
            if not keep_retries:
                self._idempotency.clear()
        return conf

    def checkpoint(self) -> Dict[str, Any]:
        """Return a JSON-compatible copy of this activity's participation state."""
        with self._lock:
            return {
                "issued": dict(self._issued),
                "draws": [[uid, period, count] for (uid, period), count in self._user_draws.items()],
                "wins": dict(self._user_wins),
                "bonus": dict(self._user_bonus),
                "users": sorted(self._unique_users),
                "total": self._total_draws,
                "history": {uid: list(history) for uid, history in self._user_history.items()},
                "retries": list(self._idempotency.items()),
            }

    @classmethod
    def from_checkpoint(cls, config: Dict[str, Any], state: Dict[str, Any]) -> "DrawEngine":
        engine = cls(config)
        engine._issued.update(state["issued"])
        engine._user_draws = {(uid, period): count for uid, period, count in state["draws"]}
        engine._user_wins = state["wins"]
        engine._user_bonus = state["bonus"]
        engine._unique_users = set(state["users"])
        engine._total_draws = state["total"]
        engine._user_history = {uid: deque(history, maxlen=20) for uid, history in state["history"].items()}
        engine._idempotency = OrderedDict((key, tuple(result)) for key, result in state["retries"])
        return engine

    def draw(self, user_id: str, request_id: Optional[str] = None, *, scope_retry: bool = False) -> Tuple[int, Dict[str, Any]]:
        """Execute one atomic participation: check window, user quota, probability, win cap, and stock."""
        retry_key = f"{len(user_id)}:{user_id}{request_id}" if request_id and scope_retry else request_id
        with self._lock:
            if retry_key and retry_key in self._idempotency:
                return self._idempotency[retry_key]

            conf = self._conf
            now_utc = datetime.now(timezone.utc)
            if not (conf["start_utc"] <= now_utc <= conf["end_utc"]):
                return 403, {
                    "error": "activity_not_open",
                    "message": "活动尚未开始或已结束",
                }

            pkey = self._period_key(now_utc)
            used = self._user_draws.get((user_id, pkey), 0)
            bonus = self._user_bonus.get(user_id, 0)
            eff_limit = conf["per_user_draws"] + bonus
            if used >= eff_limit:
                return 429, {
                    "error": "no_chances_left",
                    "remaining_chances": 0,
                }

            tier = self._pick_tier()
            wins = self._user_wins.get(user_id, 0)
            if tier is not None:
                wlim = conf["per_user_wins"]
                if wlim is not None and wins >= wlim:
                    tier = None
                elif self._issued[tier["prize_id"]] >= tier["stock_total"]:
                    tier = None

            new_used = used + 1
            self._user_draws[(user_id, pkey)] = new_used
            self._unique_users.add(user_id)
            self._total_draws += 1

            prize_id: Optional[str] = None
            if tier is not None:
                prize_id = tier["prize_id"]
                self._user_wins[user_id] = wins + 1
                self._issued[prize_id] += 1

            remaining = max(0, eff_limit - new_used)
            resp: Dict[str, Any] = {
                "prize_id": prize_id,
                "remaining_chances": remaining,
            }

            if request_id:
                hist = self._user_history.setdefault(user_id, deque(maxlen=20))
                hist.appendleft({
                    "request_id": request_id,
                    "prize_id": prize_id,
                    "remaining_chances": remaining,
                    "drawn_at": now_utc.isoformat(),
                })
                self._idempotency[retry_key] = (200, resp)
                if len(self._idempotency) > 5000:
                    self._idempotency.popitem(last=False)

            return 200, resp

    def grant_share_bonus(self, user_id: str) -> Dict[str, Any]:
        """Grant share bonus draws up to configured gameplay_rules.share_bonus_draws."""
        with self._lock:
            conf = self._conf
            max_bonus = conf["share_bonus_max"]
            cur_bonus = self._user_bonus.get(user_id, 0)
            if max_bonus <= 0:
                return {"granted": False, "bonus_draws": cur_bonus, "reason": "当前活动未开启分享加次数"}
            if cur_bonus >= max_bonus:
                return {"granted": False, "bonus_draws": cur_bonus, "reason": "已领取过分享奖励次数"}
            self._user_bonus[user_id] = cur_bonus + 1
            now_utc = datetime.now(timezone.utc)
            pkey = self._period_key(now_utc)
            used = self._user_draws.get((user_id, pkey), 0)
            eff_limit = conf["per_user_draws"] + self._user_bonus[user_id]
            return {
                "granted": True,
                "bonus_draws": self._user_bonus[user_id],
                "remaining_chances": max(0, eff_limit - used),
            }

    def stats(self) -> Dict[str, Any]:
        """Return consistent activity statistics matching issued prizes and total draws."""
        with self._lock:
            conf = self._conf
            return {
                "activity_id": conf["activity_id"],
                "tiers": [
                    {
                        "prize_id": t["prize_id"],
                        "stock_total": t["stock_total"],
                        "issued": self._issued[t["prize_id"]],
                    }
                    for t in conf["tiers"]
                ],
                "total_draws": self._total_draws,
                "unique_users": len(self._unique_users),
            }

    def user_state(self, user_id: str) -> Dict[str, Any]:
        """Return reconciled user draw status, remaining chances, and recent wins for C-end UI."""
        with self._lock:
            conf = self._conf
            now_utc = datetime.now(timezone.utc)
            pkey = self._period_key(now_utc)
            used = self._user_draws.get((user_id, pkey), 0)
            bonus = self._user_bonus.get(user_id, 0)
            eff_limit = conf["per_user_draws"] + bonus
            remaining = max(0, eff_limit - used)
            status = "open"
            if now_utc < conf["start_utc"]:
                status = "not_started"
            elif now_utc > conf["end_utc"]:
                status = "ended"
            hist = list(self._user_history.get(user_id, ()))
            return {
                "activity_id": conf["activity_id"],
                "user_id": user_id,
                "activity_status": status,
                "used_draws": used,
                "per_user_draws": conf["per_user_draws"],
                "bonus_draws": bonus,
                "remaining_chances": remaining,
                "user_wins": self._user_wins.get(user_id, 0),
                "per_user_wins": conf["per_user_wins"],
                "share_bonus_max": conf["share_bonus_max"],
                "history": hist,
            }

    def get_public_activity(self) -> Dict[str, Any]:
        """Return full public config paired with live stock remaining per tier."""
        with self._lock:
            now_utc = datetime.now(timezone.utc)
            conf = self._conf
            status = "open"
            if now_utc < conf["start_utc"]:
                status = "not_started"
            elif now_utc > conf["end_utc"]:
                status = "ended"
            live_tiers = []
            raw_tiers = self._raw_config.get("tiers") or conf["tiers"]
            for idx, rt in enumerate(raw_tiers):
                pid = rt["prize_id"]
                st = conf["tiers"][idx]["stock_total"]
                iss = self._issued.get(pid, 0)
                item = dict(rt)
                item["issued"] = iss
                item["remaining_stock"] = max(0, st - iss)
                live_tiers.append(item)
            return {
                "config": self._raw_config,
                "activity_status": status,
                "tiers_live": live_tiers,
                "total_draws": self._total_draws,
                "unique_users": len(self._unique_users),
            }


def get_reset_token() -> Optional[str]:
    return os.environ.get("O4_RESET_TOKEN") or None
