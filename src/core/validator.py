"""Deterministic validation for O4 activity configurations, assumptions, and safe copy."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.site_kb import SiteKnowledgeBase

REWARD_TYPES = ("coupon", "free_shipping", "points", "gift", "product")
RULE_KEYS = {
    "group_size": 2,
    "leader_bonus_draws": 0,
    "share_bonus_draws": 0,
    "checkin_days_required": 1,
    "invite_required": 1,
}
TOKEN_RE = re.compile(r"([^.\[\]]+)|\[(\d+)\]")
WILD_PATH_RE = re.compile(r"^[^.\[\]\s]+(\[(\d+|\*)\])*(\.[^.\[\]\s]+(\[(\d+|\*)\])*)*$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

# All stock in an activity is finite under the configuration schema.
UNSAFE_PROMISE_RE = re.compile(
    r"(100%\s*中奖|必中|人人有奖|保证中奖|一定能中|\bguaranteed\s+(?:to\s+)?win\b|100%\s*win\b|\beveryone\s+wins\b)",
    re.IGNORECASE,
)
PROMISE_NEGATION_RE = re.compile(r"(?:(?:不|不是|不一定|不能|无法)|\b(?:not|no|never)\s+(?:a\s+)?)\s*$", re.IGNORECASE)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _nonempty_str(v: Any) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _has_unsafe_promise(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = unicodedata.normalize("NFKC", value)
    return any(not PROMISE_NEGATION_RE.search(text[:match.start()]) for match in UNSAFE_PROMISE_RE.finditer(text))


def get_by_path(obj: Any, path: str) -> Tuple[bool, Any]:
    cur = obj
    for key, idx in TOKEN_RE.findall(path):
        if key:
            if not isinstance(cur, dict) or key not in cur:
                return False, None
            cur = cur[key]
        else:
            i = int(idx)
            if not isinstance(cur, list) or i >= len(cur):
                return False, None
            cur = cur[i]
    return True, cur


def _parse_iso(s: Any) -> Optional[datetime]:
    if not isinstance(s, str) or not s.strip():
        return None
    raw = s.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return dt if dt.utcoffset() is not None else None


def _fmt_offset(td) -> str:
    minutes = int(td.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    return f"{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def validate_activity_config(
    cfg: Any,
    kb: Optional[SiteKnowledgeBase] = None,
) -> Dict[str, Any]:
    """Validate config against config_schema 3.1/3.2 and safety rules.

    Returns {"passed": bool, "errors": [{"path": ..., "message": ...}], "warnings": [...]}.
    """
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []

    if not isinstance(cfg, dict):
        return {
            "passed": False,
            "errors": [{"path": "$", "message": "活动配置必须是 JSON 对象"}],
            "warnings": [],
        }

    for key in ("activity_id", "gameplay", "region", "default_locale"):
        if not _nonempty_str(cfg.get(key)):
            errors.append({"path": key, "message": f"{key} 必须是非空字符串"})

    locales = cfg.get("locales")
    if not isinstance(locales, list) or not locales or not all(_nonempty_str(x) for x in locales):
        errors.append({"path": "locales", "message": "locales 必须是非空字符串数组"})
        locales = []

    if _nonempty_str(cfg.get("default_locale")) and locales and cfg["default_locale"] not in locales:
        errors.append({
            "path": "default_locale",
            "message": f"default_locale ({cfg['default_locale']}) 必须在 locales {locales} 中",
        })

    # Limits
    lim = cfg.get("limits")
    if not isinstance(lim, dict):
        errors.append({"path": "limits", "message": "缺少 limits 对象"})
        lim = {}
    pud = cfg.get("per_user_draws", lim.get("per_user_draws"))
    puw = cfg.get("per_user_wins", lim.get("per_user_wins"))
    if not _is_int(pud) or pud < 1:
        errors.append({"path": "limits.per_user_draws", "message": "per_user_draws 必须是 >= 1 的整数"})
    if "per_user_wins" not in lim and "per_user_wins" not in cfg:
        errors.append({"path": "limits.per_user_wins", "message": "必须显式写出 limits.per_user_wins（不限时写 null）"})
    elif puw is not None and (not _is_int(puw) or puw < 0):
        errors.append({"path": "limits.per_user_wins", "message": "per_user_wins 必须是 >= 0 的整数或 null"})
    elif _is_int(pud) and _is_int(puw) and puw > pud:
        errors.append({"path": "limits.per_user_wins", "message": "per_user_wins 不能大于 per_user_draws"})

    rp = lim.get("reset_period")
    if rp not in ("none", "daily"):
        errors.append({"path": "limits.reset_period", "message": "limits.reset_period 只能是 none 或 daily"})

    # Gameplay rules
    rules = cfg.get("gameplay_rules")
    if rules is not None:
        if not isinstance(rules, dict):
            errors.append({"path": "gameplay_rules", "message": "gameplay_rules 必须是对象"})
        else:
            for rkey, min_val in RULE_KEYS.items():
                if rkey in rules and (not _is_int(rules[rkey]) or rules[rkey] < min_val):
                    errors.append({
                        "path": f"gameplay_rules.{rkey}",
                        "message": f"gameplay_rules.{rkey} 必须是 >= {min_val} 的整数",
                    })

    # Time window
    tw = cfg.get("time_window")
    if not isinstance(tw, dict):
        errors.append({"path": "time_window", "message": "缺少 time_window 对象"})
    else:
        start_dt = _parse_iso(tw.get("start"))
        end_dt = _parse_iso(tw.get("end"))
        if start_dt is None:
            errors.append({"path": "time_window.start", "message": "start 必须是带时区偏移的 ISO 8601 时间"})
        if end_dt is None:
            errors.append({"path": "time_window.end", "message": "end 必须是带时区偏移的 ISO 8601 时间"})
        if start_dt and end_dt and start_dt >= end_dt:
            errors.append({"path": "time_window", "message": "time_window.start 必须早于 end"})
        tz_name = tw.get("timezone")
        if not _nonempty_str(tz_name):
            errors.append({"path": "time_window.timezone", "message": "缺少有效的 IANA 时区名"})
        else:
            try:
                zone = ZoneInfo(tz_name.strip())
                for k, dt in (("start", start_dt), ("end", end_dt)):
                    if dt is not None and dt.utcoffset() != dt.astimezone(zone).utcoffset():
                        errors.append({
                            "path": f"time_window.{k}",
                            "message": (
                                f"偏移 {_fmt_offset(dt.utcoffset())} 与 {tz_name} 当时实际偏移 "
                                f"{_fmt_offset(dt.astimezone(zone).utcoffset())} 不一致"
                            ),
                        })
            except (ZoneInfoNotFoundError, ValueError, OSError):
                errors.append({"path": "time_window.timezone", "message": f"无效的 IANA 时区名：{tz_name}"})

    # Tiers & probabilities
    tiers = cfg.get("tiers")
    total_prob = 0.0
    if not isinstance(tiers, list) or not tiers:
        errors.append({"path": "tiers", "message": "tiers 必须是非空数组"})
        tiers = []
    else:
        seen_ids = set()
        for idx, t in enumerate(tiers):
            if not isinstance(t, dict):
                errors.append({"path": f"tiers[{idx}]", "message": "档位必须是对象"})
                continue
            pid = t.get("prize_id")
            if not _nonempty_str(pid):
                errors.append({"path": f"tiers[{idx}].prize_id", "message": "prize_id 必须是非空字符串"})
            elif pid in seen_ids:
                errors.append({"path": f"tiers[{idx}].prize_id", "message": f"prize_id 重复：{pid}"})
            else:
                seen_ids.add(pid)

            prob = t.get("probability")
            if not _is_num(prob) or prob < 0 or prob > 1:
                errors.append({"path": f"tiers[{idx}].probability", "message": "probability 必须是 [0, 1] 之间的数字"})
            else:
                total_prob += float(prob)

            st = t.get("stock_total")
            if not _is_int(st) or st < 0:
                errors.append({"path": f"tiers[{idx}].stock_total", "message": "stock_total 必须是 >= 0 的整数"})

            rw = t.get("reward")
            if not isinstance(rw, dict) or rw.get("type") not in REWARD_TYPES or not _is_num(rw.get("value")):
                errors.append({
                    "path": f"tiers[{idx}].reward",
                    "message": f"reward 必须包含合法 type ({'/'.join(REWARD_TYPES)}) 和数值 value",
                })
            else:
                rtype = rw["type"]
                if rw["value"] < 0:
                    errors.append({"path": f"tiers[{idx}].reward.value", "message": "奖品面额、价格或数量不能为负数"})
                cur = rw.get("currency")
                if rtype in ("coupon", "product"):
                    if not isinstance(cur, str) or not CURRENCY_RE.match(cur):
                        errors.append({
                            "path": f"tiers[{idx}].reward.currency",
                            "message": f"{rtype} 奖品必须填写 3 位大写 ISO 4217 币种代码",
                        })
                    elif kb and _nonempty_str(cfg.get("region")):
                        site = kb.get_site(cfg["region"])
                        if site and cur != site.currency:
                            errors.append({
                                "path": f"tiers[{idx}].reward.currency",
                                "message": f"站点 {site.region} 的币种应为 {site.currency}，当前为 {cur}",
                            })
                elif "currency" in rw and rw["currency"] is not None:
                    warnings.append({
                        "path": f"tiers[{idx}].reward.currency",
                        "message": f"{rtype} 类奖品通常不需要填写 currency",
                    })

        if total_prob > 1.0 + 1e-9:
            errors.append({
                "path": "tiers[*].probability",
                "message": f"各档中奖概率合计 {total_prob * 100:.12g}%，超过 100%。请调整各档概率，使合计不超过 100%。",
            })

    # Check the language and actual consumer-facing text on each localized surface.
    localized = [("copy", cfg.get("copy")), ("no_prize.i18n", get_by_path(cfg, "no_prize.i18n")[1])]
    localized.extend((f"tiers[{idx}].i18n", tier.get("i18n")) for idx, tier in enumerate(tiers) if isinstance(tier, dict))
    used_locales = set()
    for path, translations in localized:
        if not isinstance(translations, dict):
            continue
        used_locales.update(translations)
        for locale, fields in translations.items():
            if not isinstance(fields, dict):
                continue
            for field, value in fields.items():
                if _has_unsafe_promise(value):
                    errors.append({
                        "path": f"{path}.{locale}.{field}",
                        "message": "文案包含保证中奖的承诺。请改成与实际中奖结果一致的说明。",
                    })
    extra_locales = sorted(used_locales - set(locales))
    if locales and extra_locales:
        errors.append({
            "path": "locales",
            "message": f"copy / i18n 中出现了未在 locales 声明的语言：{', '.join(extra_locales)}",
        })

    # Assumptions structure check
    assumptions = cfg.get("assumptions")
    if assumptions is not None:
        if not isinstance(assumptions, list):
            errors.append({"path": "assumptions", "message": "assumptions 必须是数组"})
        else:
            for idx, item in enumerate(assumptions):
                if not isinstance(item, dict):
                    errors.append({"path": f"assumptions[{idx}]", "message": "每条 assumption 必须是对象"})
                    continue
                for fk in ("path", "value", "reason"):
                    if not _nonempty_str(item.get(fk)):
                        errors.append({"path": f"assumptions[{idx}].{fk}", "message": f"assumptions[{idx}].{fk} 不能为空"})
                if _nonempty_str(item.get("path")) and not WILD_PATH_RE.match(item["path"]):
                    errors.append({"path": f"assumptions[{idx}].path", "message": f"路径格式不合法：{item['path']}"})

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }
