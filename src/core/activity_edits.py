"""Apply one explicitly authorized edit to an existing catalog activity."""

import re
import unicodedata
from copy import deepcopy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from core.ops_store import compute_config_diff


EDIT_SYSTEM_PROMPT = """解析运营对当前活动的一项局部修改。活动现值仅用于定位；用户描述是唯一的授权范围。
只返回 JSON 对象 {"status":"modified","changes":[{"path":"…","operation":"set","value":2}]}。
changes 必须恰有一项，只使用下列路径：
- limits.per_user_draws 使用 set，value 是整数。旧次数用于确认，value 填目标次数。
- tiers[从 0 开始的序号].stock_total 使用 set 或 add，value 是整数。追加时填增加量。
- time_window.start 或 time_window.end 使用 set，value 是活动当地时间 YYYY-MM-DDTHH:MM:SS，不附偏移量。
需要澄清时返回 {"status":"clarification_required","questions":["请确认…"]}。
不得输出完整配置、额外改动、代码或替代建议。"""

DRAW_FIELD = "limits.per_user_draws"
DRAW = re.compile(
    r"每人(?:的)?(?:参与次数|抽奖次数|抽取次数|次数)?"
    r"(?:从(?P<before>[0-9]{1,9})次)?(?:改为|改成|调整为|设为|修改为|可参与|可以参加)"
    r"(?P<value>[0-9]{1,9})次(?:机会)?"
)
STOCK = re.compile(
    r"(?P<tier>头奖|(?:第)?[一二三四五]等奖|第[0-9]{1,3}档|第[一二三四五]档|[A-Za-z0-9_-]+?)的?库存"
    r"(?P<action>追加|增加|加|调高|改为|改成|调整为|设为|修改为)(?P<value>[0-9]{1,9})[份张个件]"
)
TIME = re.compile(
    r"(?:活动)?(?P<field>开始|结束)时间(?:改为|改成|调整为|设为|修改为)"
    r"(?P<zone>当地时间|活动当地时间|英国时间|英国当地时间)?"
    r"(?P<year>[0-9]{4})(?:年|-)(?P<month>[0-9]{1,2})(?:月|-)"
    r"(?P<day>[0-9]{1,2})(?:日|T| +)(?P<hour>[0-9]{1,2}):(?P<minute>[0-9]{2})(?::(?P<second>[0-9]{2}))?"
)


def _result(status, *, issues=(), questions=()):
    return {"status": status, "config": None, "changes": [], "issues": list(issues),
            "questions": list(questions), "validation": {"passed": status == "no_change", "errors": []}}


def _question(message, *extra):
    return _result("clarification_required", questions=(message, *extra))


def _block(path, message):
    return _result("blocked", issues=({"path": path, "message": message},))


def _scope(text):
    source = unicodedata.normalize("NFKC", text).strip().rstrip("。.!！?？")
    source = re.sub(r"(?<![0-9])\s+|\s+(?![0-9])", "", source)
    source = re.sub(r"^(?:麻烦|请|帮我)?(?:只)?(?:把|将)?(?:当前活动(?:的)?)?", "", source)
    return re.sub(r",(?:其它|其他|其余)(?:保持原样|保持不变|不变)$", "", source)


def _draw_edit(base, match):
    # Older configurations can carry a flat value that takes precedence at runtime.
    current = base.get("per_user_draws", base.get("limits", {}).get("per_user_draws"))
    prior = match["before"]
    if prior is not None and int(prior) != current:
        return _question(f"当前草稿是每人 {current} 次，请确认要改成多少次。")
    return {"path": DRAW_FIELD, "operation": "set", "value": int(match["value"])}


def _stock_edit(base, match):
    name = match["tier"]
    ranks = {"头奖": 1, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
    if name == "头奖":
        index = 0
    elif name.endswith("等奖") or (name.startswith("第") and name.endswith("档")):
        rank = name.removeprefix("第").removesuffix("等奖").removesuffix("档")
        index = (int(rank) if rank.isascii() and rank.isdecimal() else ranks[rank]) - 1
    else:
        index = next((i for i, tier in enumerate(base["tiers"]) if tier["prize_id"] == name), -1)
    if not 0 <= index < len(base["tiers"]):
        return _question(f"当前活动没有「{name}」，请确认要调整的奖档。")
    return {"path": f"tiers[{index}].stock_total",
            "operation": "add" if match["action"] in ("追加", "增加", "加", "调高") else "set",
            "value": int(match["value"])}


def _time_edit(base, match):
    path = "time_window." + ("start" if match["field"] == "开始" else "end")
    zone = base["time_window"]["timezone"]
    if (match["zone"] or "").startswith("英国") and zone != "Europe/London":
        return _question(f"当前活动时区是 {zone}，请补充该时区下的完整日期和时间。")
    try:
        local = datetime(*(int(match[field] or 0) for field in ("year", "month", "day", "hour", "minute", "second")))
        converted = _local_instant(local, ZoneInfo(zone))
    except (ValueError, OverflowError):
        return _block(path, "日期或时刻无效，请检查后重试。")
    if converted is None:
        return _question(f"该时刻在 {zone} 的时钟切换中不存在或出现两次，请选择一个明确的当地时刻。")
    return {"path": path, "operation": "set", "value": local.isoformat()}


def _local_instant(local, zone):
    offsets = {
        candidate.utcoffset()
        for fold in (0, 1)
        if (candidate := local.replace(tzinfo=zone, fold=fold)).astimezone(timezone.utc)
        .astimezone(zone).replace(tzinfo=None) == local
    }
    return local.replace(tzinfo=zone).isoformat() if len(offsets) == 1 else None


def _requested_edit(base, text):
    source = _scope(text)
    for pattern, parse in ((DRAW, _draw_edit), (STOCK, _stock_edit), (TIME, _time_edit)):
        match = pattern.fullmatch(source)
        if match:
            return parse(base, match)
    if re.search(r"库存|奖品|奖档", source):
        return _question("请说明要改哪个奖档的库存、要增加多少份，或直接改成多少份。")
    if re.search(r"时间|开始|结束", source):
        return _question("请指出要改开始还是结束时间，并提供活动当地的完整年月日和时刻。")
    if re.search(r"次数|每人", source):
        return _question("请每次只修改一项，例如「把每人参与次数改为 2 次」。")
    return _question("一句话修改支持每人参与次数、指定奖档库存、开始或结束时间。请选一项并填写目标值。")


def _review_model(raw, expected, base):
    if not isinstance(raw, dict):
        return _block(expected["path"], "模型未返回一项可校验的修改，请重试。")
    if raw.get("status") == "clarification_required" and set(raw) == {"status", "questions"}:
        questions = raw["questions"]
        if isinstance(questions, list) and questions and all(isinstance(q, str) and q.strip() for q in questions):
            return _question(*(q[:300] for q in questions[:3]))
    changes = raw.get("changes")
    if raw.get("status") == "modified" and set(raw) == {"status", "changes"} and isinstance(changes, list):
        paths = [c["path"] for c in changes if isinstance(c, dict) and isinstance(c.get("path"), str)]
        extra = next((path for path in paths if path != expected["path"]), None)
        if extra:
            return _block(extra[:160], "模型建议改动了需求范围之外的字段。请核对修改范围后重新生成。")
        if (changes == [expected] and type(changes[0]["value"]) is type(expected["value"])):
            return None
        return _block(expected["path"], "模型建议的操作或取值与需求不一致。请核对后重新生成。")
    if isinstance(raw.get("config"), dict):
        extra = next((d["path"] for d in compute_config_diff(base, raw["config"]) if d["path"] != expected["path"]), None)
        if extra:
            return _block(extra[:160], "模型返回了范围之外的配置改动。请核对修改范围后重新生成。")
    return _block(expected["path"], "模型未返回一项可校验的修改，请重试。")


def preview_activity_edit(base, text, extract=None):
    requested = _requested_edit(base, text)
    if "status" in requested:
        return requested
    path, action, value = (requested[field] for field in ("path", "operation", "value"))
    if extract:
        context = {
            "region": base["region"], "time_window": base["time_window"],
            "per_user_draws": base.get("per_user_draws", base.get("limits", {}).get("per_user_draws")),
            "tiers_in_order": [{k: tier[k] for k in ("prize_id", "stock_total")} for tier in base["tiers"]],
        }
        rejected = _review_model(extract(text, context), requested, base)
        if rejected:
            return rejected
    config = deepcopy(base)
    if path == DRAW_FIELD:
        if "per_user_draws" in config:
            config["per_user_draws"] = value
        else:
            config["limits"]["per_user_draws"] = value
    elif path.startswith("tiers["):
        tier = config["tiers"][int(path.split("[", 1)[1].split("]", 1)[0])]
        tier["stock_total"] = tier["stock_total"] + value if action == "add" else value
    else:
        window = config["time_window"]
        field = path.split(".", 1)[1]
        new_time = _local_instant(datetime.fromisoformat(value), ZoneInfo(window["timezone"]))
        if datetime.fromisoformat(window[field]) != datetime.fromisoformat(new_time):
            window[field] = new_time
    if not compute_config_diff(base, config):
        return _result("no_change")
    return {"status": "modified", "config": config, "issues": [], "questions": []}
