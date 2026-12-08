"""Apply one explicitly authorized edit to an existing catalog activity."""

import re
import unicodedata
from copy import deepcopy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.ops_store import compute_config_diff


EDIT_SYSTEM_PROMPT = """解析运营对当前活动的一项局部修改。活动现值仅用于定位；用户描述是唯一的授权范围。
只返回 JSON 对象 {"status":"modified","changes":[{"path":"…","operation":"set","value":2}]}。
changes 必须恰有一项，只使用下列路径：
- limits.per_user_draws 使用 set，value 是整数。旧次数用于确认，value 填目标次数。
- tiers[从 0 开始的序号].stock_total 使用 set 或 add，value 是整数。追加时填增加量。
- time_window.start 或 time_window.end 使用 set，value 照录需求里的年月日和钟点为 YYYY-MM-DDTHH:MM:SS。即使写了日本时间等时区，也不换算、不附偏移量。
需要澄清时返回 {"status":"clarification_required","questions":["请确认…"]}。
不得输出完整配置、额外改动、代码或替代建议。"""

DRAW_FIELD = "limits.per_user_draws"
DRAW = re.compile(
    r"每人(?:的)?(?:基础参与机会|参与机会|参与次数|抽奖次数|抽取次数|次数)?"
    r"(?:从(?P<before>[0-9]{1,9})次)?(?:改为|改成|调整为|设为|修改为|可参与|可以参加)"
    r"(?P<value>[0-9]{1,9})次(?:机会)?"
)
STOCK_FIELD = r"(?P<tier>头奖|(?:第)?[一二三四五]等奖|第[0-9]{1,3}档|第[一二三四五]档|[A-Za-z0-9_-]+?)的?总?库存"
SET_ACTION = r"改为|改成|调整为|设为|修改为"
SITE_CHANGE = re.compile(r"(?:(?:当前)?(?:活动)?站点(?:改到|换到|切换到|换成|" + SET_ACTION + r")|(?:改到|换到|切换到|换成|改成))(?P<site>.+)")
STOCK = re.compile(rf"{STOCK_FIELD}(?:再)?(?P<action>追加|增加|加|调高|{SET_ACTION})(?P<value>[0-9]{{1,9}})[份张个件]?")
STOCK_TARGET = re.compile(STOCK_FIELD)
ISSUED_AMOUNT = r"(?:当前)?(?:已发(?:放)?|已经发放)(?:的)?(?:数量|份数|量)?"
STOCK_BELOW_ISSUED = re.compile(rf"{STOCK_FIELD}(?:{SET_ACTION})?(?:比{ISSUED_AMOUNT}(?:还)?少|(?:低于|小于){ISSUED_AMOUNT})")
TIME = re.compile(
    r"(?:活动)?(?P<field>开始|结束)时间(?:改为|改成|调整为|设为|修改为)"
    r"(?P<zone>[A-Za-z][\w+.-]*(?:/[\w+.-]+)+(?:时间)?|[^\W\d_][\w.-]*?时间)?"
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
    source = unicodedata.normalize("NFKC", text)
    source = re.sub(r"^[\s「『“‘\"'\[【]+|[\s。.!?」』”’\"'\]】]+$", "", source)
    source = re.sub(r"(?<![0-9])\s+|\s+(?![0-9])", "", source)
    source = re.sub(r"^(?:麻烦|请|帮我)?(?:只)?(?:把|将)?(?:当前活动(?:的)?)?", "", source)
    source = re.sub(r"^[^,;。!?]{1,100}?正在进行中,(?:现在)?(?:把|将)(?=每人)", "", source)
    source = re.sub(
        rf"^[^,;。!?]{{1,100}}?(?:转盘|刮刮卡|签到活动|拼团活动|导购测试|盲盒|活动)(?:的)?(?={STOCK_FIELD})",
        "", source,
    )
    return re.sub(r",(?:其它|其他|其余)(?:保持原样|保持不变|不变)$", "", source)


def _draw_edit(base, match):
    # Older configurations can carry a flat value that takes precedence at runtime.
    current = base.get("per_user_draws", base.get("limits", {}).get("per_user_draws"))
    prior = match["before"]
    if prior is not None and int(prior) != current:
        return _question(f"当前草稿是每人 {current} 次，请确认要改成多少次。")
    return {"path": DRAW_FIELD, "operation": "set", "value": int(match["value"])}


def _stock_index(base, name):
    ranks = {"头奖": 1, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
    if name == "头奖":
        return 0
    if name.endswith("等奖") or (name.startswith("第") and name.endswith("档")):
        rank = name.removeprefix("第").removesuffix("等奖").removesuffix("档")
        return (int(rank) if rank.isascii() and rank.isdecimal() else ranks[rank]) - 1
    return next((i for i, tier in enumerate(base["tiers"]) if tier["prize_id"] == name), -1)


def _stock_edit(base, source, stats):
    target = STOCK_TARGET.match(source)
    if not target:
        return _question("请说明要改哪个奖档的库存、要增加多少份，或直接改成多少份。")
    name = target["tier"]
    index = _stock_index(base, name)
    if not 0 <= index < len(base["tiers"]):
        return _question(f"当前活动没有「{name}」，请确认要调整的奖档。")
    path = f"tiers[{index}].stock_total"
    if STOCK_BELOW_ISSUED.fullmatch(source):
        prize_id = base["tiers"][index]["prize_id"]
        issued = next((tier["issued"] for tier in stats.get("tiers", []) if tier["prize_id"] == prize_id), 0)
        return _block(path, f"「{name}」当前已发 {issued} 份，总库存必须至少为 {issued} 份，且不能为负数。请填写具体库存数量。")
    if match := STOCK.fullmatch(source):
        action = "add" if match["action"] in ("追加", "增加", "加", "调高") else "set"
        return {"path": path, "operation": action, "value": int(match["value"])}
    if STOCK.match(source):
        return _question(f"已识别奖档「{name}」和库存数量。请把其他改动另写一次。")
    return _question(f"已识别奖档「{name}」。请说明要增加多少份，或把总库存改成多少份。")


def _time_edit(base, match, kb):
    path = "time_window." + ("start" if match["field"] == "开始" else "end")
    activity_zone = ZoneInfo(base["time_window"]["timezone"])
    source_label = (match["zone"] or "").removesuffix("时间").removesuffix("当地").removesuffix("本地")
    source_zone = activity_zone
    if source_label not in ("", "活动"):
        site = kb.get_site(source_label)
        if site and site.multi_timezone:
            return _question(f"「{source_label}」有多个时区，请写明具体时区，例如 {site.default_timezone}。")
        try:
            source_zone = ZoneInfo(site.default_timezone if site else source_label)
        except ZoneInfoNotFoundError:
            return _question(f"无法识别「{source_label}」所指的时区，请写明具体时区，例如 {activity_zone.key}。")
    try:
        local = datetime(*(int(match[field] or 0) for field in ("year", "month", "day", "hour", "minute", "second")))
        instant = _local_instant(local, source_zone)
        converted = instant.astimezone(activity_zone).isoformat() if instant is not None else None
    except (ValueError, OverflowError):
        return _block(path, "日期或时刻无效，请检查后重试。")
    if converted is None:
        return _question(f"该时刻在 {source_zone.key} 的时钟切换中不存在或出现两次，请选择一个明确的当地时刻。")
    return {"path": path, "operation": "set", "value": local.isoformat(), "timestamp": converted}


def _local_instant(local, zone):
    offsets = {
        candidate.utcoffset()
        for fold in (0, 1)
        if (candidate := local.replace(tzinfo=zone, fold=fold)).astimezone(timezone.utc)
        .astimezone(zone).replace(tzinfo=None) == local
    }
    return local.replace(tzinfo=zone) if len(offsets) == 1 else None


def _requested_edit(base, text, kb, stats):
    source = _scope(text)
    if match := SITE_CHANGE.fullmatch(source):
        target = kb.get_site(match["site"])
        current = kb.get_site(base["region"])
        if target and target.region == base["region"]:
            return _block("region", f"当前活动已经是{target.name_zh}（{target.region}）。如活动名称有误，请在「活动设置」中更正。")
        if target:
            return _block("region", f"当前活动是{current.name_zh}（{current.region}）。请到「活动复用」选择「跨站点复用」，为{target.name_zh}创建独立草稿。")
    if match := DRAW.fullmatch(source):
        return _draw_edit(base, match)
    if match := TIME.fullmatch(source):
        return _time_edit(base, match, kb)
    if re.search(r"库存|奖品|奖档", source):
        return _stock_edit(base, source, stats)
    if re.search(r"概率|中奖率", source):
        return _block("tiers[*].probability", "请在「技术配置」中修改各档概率，再重新校验。")
    if re.search(r"时间|开始|结束", source):
        fields = set(re.findall(r"(开始|结束)时间", source))
        if len(fields) == 1:
            field = fields.pop()
            return _question(f"已识别要修改{field}时间。请按「2027年1月1日 23:00」填写完整日期和时刻。")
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


def preview_activity_edit(base, text, extract=None, *, kb, stats=None):
    requested = _requested_edit(base, text, kb, stats or {})
    if "status" in requested:
        return requested
    timestamp = requested.pop("timestamp", None)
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
        if datetime.fromisoformat(window[field]) != datetime.fromisoformat(timestamp):
            window[field] = timestamp
    if not compute_config_diff(base, config):
        return _result("no_change")
    return {"status": "modified", "config": config, "issues": [], "questions": []}
