"""Operator catalog routes and per-activity consumer routes."""

from functools import lru_cache, partial
from html import escape
from pathlib import Path
from string import Template
import os
import re
import unicodedata

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from core.activity_catalog import ActivityCatalog, normalize_audience, preferred_title
from core.activity_edits import preview_activity_edit
from core.ai_config import GeneratedConfigError, generation_rejection, probability_request_rejection
from core.play_preview import PlayPreviews
from core.site_kb import STANDARD_GAMEPLAYS


GAMEPLAY_NAMES_EN = {
    "wheel": "Prize wheel", "scratch": "Scratch card", "checkin": "Check-in",
    "group_buy": "Group buy", "quiz": "Style quiz", "mystery_box": "Mystery box",
    "calendar": "Countdown calendar", "assist": "Friend assist",
}


AUDIENCE_RESTRICTION_RE = re.compile(
    r"用户\s*ID|白名单|黑名单|(?:人群|人群标签|用户标签|会员层级|会员分层)\s*(?:是|为|[:：]|参与|参加|投放|开放|筛选)|"
    r"(?:仅|只|面向|限定|排除|不向|不对|投放给|开放给)[^。；，,！!？?]{0,30}(?:用户|会员|新人|新客|老客|登录者|访客|人群|分层|标签)|"
    r"(?:给|针对)\s*(?:高价值会员|付费会员|VIP\s*会员|老客|新客|老用户|新用户)|"
    r"(?:新用户|老用户|新客|老客|会员)[^。；，,！!？?]{0,8}(?:专享|才可参与|才能参与)", re.IGNORECASE,
)
AUDIENCE_PERCENT_RE = re.compile(
    r"(?:覆盖|投放给|开放给|随机选取|按|仅\s*(?:向|对|开放给)?|只\s*(?:向|对|开放给)?)\s*"
    r"(?P<percent>[+\-−]?[0-9]{1,5}(?:\.[0-9]+)?)\s*%\s*(?:的\s*)?(?:全部\s*)?用户",
)
USER_ID_TOKEN = r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,127}"
AUDIENCE_USERS_RE = re.compile(
    rf"(?:仅限|仅允许|只允许|只给|仅向|指定|参与)\s*用户\s*ID\s*[:：]?\s*"
    rf"(?P<users>{USER_ID_TOKEN}(?:\s*[,，、]\s*{USER_ID_TOKEN})*)\s*"
    r"(?:参与|参加|开放)?(?=[。；;，,！!？?]|$)", re.IGNORECASE,
)
AUDIENCE_NEGATION_RE = re.compile(r"(?:不|不要|不应|不再|不需要|避免|禁止)\s*$")
AUDIENCE_EXCLUSION_RE = re.compile(r"\s*(?:以外|之外|除外|外的)")


def _generation_audience(text):
    text = unicodedata.normalize("NFKC", text)
    percent_rules = list(AUDIENCE_PERCENT_RE.finditer(text))
    user_rules = list(AUDIENCE_USERS_RE.finditer(text))
    rules = percent_rules + user_rules
    unparsed = text
    for match in sorted(rules, key=lambda item: item.start(), reverse=True):
        unparsed = unparsed[:match.start()] + "。" + unparsed[match.end():]

    negated = any(AUDIENCE_NEGATION_RE.search(text[:match.start()]) or AUDIENCE_EXCLUSION_RE.match(text[match.end():]) for match in rules)
    if AUDIENCE_RESTRICTION_RE.search(unparsed) or len(rules) > 1 or negated:
        return None, generation_rejection("audience", "参与范围存在限制，请明确可执行的投放人群。",
            "请选择一条活动人群规则。可以写「覆盖 20% 用户」或「仅允许用户 ID vip_01、vip_02 参与」。如果用会员分层，请先按该分层导出用户 ID。")
    if percent_rules:
        raw_percent = percent_rules[0]["percent"].replace("−", "-")
        if "." in raw_percent or not 1 <= int(raw_percent) <= 100:
            return None, generation_rejection("audience.percent", f"参与人群比例为 {raw_percent}%，请填写 1 到 100 的整数。")
        return normalize_audience({"mode": "percent", "percent": int(raw_percent)}), None
    if user_rules:
        users = [item.strip() for item in re.split(r"[,，、]", user_rules[0]["users"])]
        try:
            return normalize_audience({"mode": "users", "users": users}), None
        except ValueError as error:
            return None, generation_rejection("audience.users", str(error))
    return {"mode": "all"}, None


def create_activity_router(kb, initial_config, ai_service, read_json_body, *,
                           static_dir=None, default_public_activity=None):
    router = APIRouter()
    previews = PlayPreviews()
    prefix = "/api/ops/catalog"

    @lru_cache(maxsize=1)
    def catalog():
        data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "O4"
        store = os.environ.get("O4_ACTIVITY_STORE") or str(data_dir / "activities.sqlite3")
        return ActivityCatalog(store, kb, initial_config)

    async def payload(request):
        data, error = await read_json_body(request)
        if error or not isinstance(data, dict):
            raise HTTPException(400, error or "请求体必须为 JSON 对象")
        return data

    def perform(action, *args, **kwargs):
        try:
            return action(*args, **kwargs)
        except KeyError as exc:
            raise HTTPException(404, exc.args[0]) from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    if static_dir is not None:
        notice_template = Template((static_dir.parent / "templates" / "consumer-notice.html").read_text(encoding="utf-8"))

        def consumer_response(load_activity, *args, preview=False):
            headers = {"Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow"} if preview else None
            try:
                config = load_activity(*args)["config"]
            except KeyError:
                config = None
            gameplay = (config or {}).get("gameplay")
            if gameplay == "quiz":
                return FileResponse(static_dir / "style-edit" / "index.html", headers=headers)
            gameplay = gameplay if isinstance(gameplay, str) else ""
            config_locale = (config or {}).get("default_locale")
            locales = (config or {}).get("locales")
            locale = config_locale or (locales[0] if isinstance(locales, list) and locales else "en")
            locale = locale if isinstance(locale, str) else "en"
            language = locale.split("-", 1)[0].lower()
            chinese = preview or language == "zh"
            if config is None:
                heading = "试玩已失效" if preview else "Activity unavailable"
                summary = "请从运营台重新打开这场活动的试玩页。" if preview else "Check your activity link and try again."
                title = context = ""
            else:
                heading = "玩法正在制作，敬请期待"
                summary = ""
                title = preferred_title(config)
                region = config.get("region")
                site = kb.get_site(region) if isinstance(region, str) else None
                name = (STANDARD_GAMEPLAYS if chinese else GAMEPLAY_NAMES_EN).get(gameplay)
                context = " · ".join(part for part in (site.name_zh if chinese and site else region, name)
                                     if isinstance(part, str) and part)
            values = {"lang": "zh-CN" if config is not None or chinese else "en",
                      "heading": heading, "summary": summary,
                      "title": title, "title_lang": locale, "context": context,
                      "translations_hidden": "hidden" if config is None else "",
                      "preview_label": "运营预览" if preview else "",
                      "return_hidden": "" if preview else "hidden"}
            return HTMLResponse(notice_template.substitute({key: escape(value) for key, value in values.items()}),
                                headers=headers)

        @router.get("/")
        def consumer_page(activity: str = ""):
            if activity:
                return consumer_response(catalog().public, activity)
            return consumer_response(default_public_activity)

        @router.get("/preview")
        def consumer_preview_page(session: str = ""):
            return consumer_response(previews.activity, session, preview=True)

    def user_id(value):
        if not isinstance(value, str) or not 1 <= len(value) <= 128:
            raise HTTPException(400, "用户 ID 必须为 1 到 128 字符")
        return value

    async def draw_input(request):
        data = await payload(request)
        req_id = data.get("request_id")
        if req_id is not None and (not isinstance(req_id, str) or len(req_id) > 128):
            raise HTTPException(400, "request_id 不合法")
        return user_id(data.get("user_id")), req_id

    @router.get(prefix)
    async def list_activities():
        return {
            "items": catalog().list(),
            "llm_configured": ai_service.is_llm_configured(),
            "can_delete_drafts": True,
            "sites": [
                {"region": site.region, "name": site.name_zh, "currency": site.currency,
                 "timezone": site.default_timezone, "locales": site.locales}
                for site in kb.sites.values()
            ],
        }

    @router.get(prefix + "/{key}")
    async def activity_detail(key: str):
        return perform(catalog().detail, key)

    @router.delete(prefix + "/{key}")
    async def delete_draft(key: str, revision: int):
        perform(catalog().delete_draft, key, revision)
        return {"ok": True}

    @router.post(prefix)
    async def save_activity(request: Request):
        return perform(catalog().save, await payload(request))

    @router.post(prefix + "/validate")
    async def validate_activity(request: Request):
        data = await payload(request)
        return perform(catalog().prepare, data, data.get("id"))

    @router.post(prefix + "/play-preview")
    async def create_play_preview(request: Request):
        data = await payload(request)
        draft = perform(catalog().prepare, data, data.get("id"))
        if not draft["validation"]["passed"]:
            errors = draft["validation"]["errors"]
            raise HTTPException(400, "；".join(f"{item['path']}：{item['message']}" for item in errors))
        token = previews.create(draft["config"])
        return {"url": "/preview?session=" + token}

    @router.post(prefix + "/preview")
    async def preview_activity(request: Request):
        data = await payload(request)
        mode = data.get("mode", "generate")
        text = data.get("input_text")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
            raise HTTPException(400, "请输入 1 到 4000 字的活动需求")
        if mode not in ("generate", "modify"):
            raise HTTPException(400, "请选择新建或修改")
        session_key = (request.headers.get("X-DeepSeek-Api-Key") or "").strip() or None
        if mode == "modify":
            key = data.get("id")
            if not isinstance(key, str) or not key:
                raise HTTPException(400, "请选择要修改的活动")
            record = perform(catalog().detail, key)
            revision = data.get("revision", record["revision"])
            if type(revision) is not int or revision != record["revision"]:
                raise HTTPException(400, "活动已被更新，请刷新详情后重试")
            if rejection := probability_request_rejection(text):
                return {**rejection, "used_fallback": False}
            extract = partial(ai_service.extract_activity_edit, explicit_key=session_key) if ai_service.is_llm_configured(session_key) else None
            try:
                proposal = await run_in_threadpool(preview_activity_edit, record["config"], text.strip(), extract,
                                                   kb=kb, stats=record["stats"])
            except Exception:
                raise HTTPException(502, "生成失败，请重试或在活动设置和技术配置中编辑") from None
            if proposal["config"] is not None:
                proposal.update(perform(catalog().prepare_edit, key, revision, proposal["config"]))
            proposal.update(used_fallback=extract is None, current_status=record["status"], current_version=record["version"])
            return proposal
        if rejection := ai_service.generation_preflight(text.strip()):
            return {**rejection, "used_fallback": False}
        audience, rejection = _generation_audience(text.strip())
        if rejection:
            return {**rejection, "used_fallback": False}
        draft_region = data.get("draft_region")
        draft_site = None
        if draft_region is not None:
            draft_site = kb.get_site(draft_region) if isinstance(draft_region, str) else None
            if draft_site is None:
                raise HTTPException(400, "当前草稿的站点无效，请重新生成草稿。")
            if ai_service.mentioned_sites(text):
                draft_site = None
        try:
            result = await run_in_threadpool(
                ai_service.run_prompt, task_id="OPS_PREVIEW", input_text=text.strip(), mode=mode,
                api_key=session_key, allow_fallback=True, draft_site=draft_site,
            )
        except GeneratedConfigError as error:
            return {"status": "blocked", "config": None, "issues": error.errors, "questions": [],
                    "used_fallback": not ai_service.is_llm_configured(session_key)}
        except Exception:
            raise HTTPException(502, "生成失败，请检查模型连接或在技术配置中编辑现有草稿") from None
        output = result["eval_output"]
        config = output.get("config")
        if config and draft_site and config["region"] != draft_site.region:
            return {**generation_rejection("region", f"生成结果未沿用当前草稿的{draft_site.name_zh}，请重新生成。"),
                    "used_fallback": result["used_fallback"]}
        proposal = {
            "status": output["status"], "config": config, "issues": output.get("issues", []),
            "questions": output.get("questions", []), "used_fallback": result["used_fallback"],
        }
        if config:
            proposal.update(perform(catalog().prepare, {
                "name": preferred_title(config), "config": config, "audience": audience,
            }))
        return proposal

    @router.post(prefix + "/{key}/status")
    async def update_status(key: str, request: Request):
        data = await payload(request)
        return perform(catalog().change_status, key, data.get("action"), data.get("revision"),
                       target_version=data.get("target_version"))

    @router.get(prefix + "/{key}/versions/{version}")
    async def preview_version_restore(key: str, version: int):
        return perform(catalog().preview_restore, key, version)

    @router.get(prefix + "/{key}/template")
    async def get_template(key: str, target_region: str = ""):
        return {"template": perform(catalog().template, key, target_region)}

    @router.post(prefix + "/{key}/clone")
    async def clone_activity(key: str, request: Request):
        data = await payload(request)
        template = data.get("template")
        target = data.get("target_region")
        if not isinstance(template, str) or len(template) > 2000 or not isinstance(target, str):
            raise HTTPException(400, "请选择目标站点并填写复用模板")
        return perform(catalog().clone, key, target, template)

    @router.get("/api/play/{key}/activity")
    async def scoped_activity(key: str):
        return perform(catalog().public, key)

    @router.get("/api/play/{key}/user_state")
    async def scoped_user_state(key: str, user: str):
        return perform(catalog().public, key, user_id(user))

    @router.post("/api/play/{key}/draw")
    async def scoped_draw(key: str, request: Request):
        user, req_id = await draw_input(request)
        status, body = perform(catalog().participate, key, user, req_id)
        return JSONResponse(status_code=status, content=body)

    @router.post("/api/play/{key}/share_bonus")
    async def scoped_share(key: str, request: Request):
        data = await payload(request)
        status, body = perform(catalog().participate, key, user_id(data.get("user_id")), share=True)
        return JSONResponse(status_code=status, content=body)

    @router.get("/api/preview/{token}/activity")
    async def preview_public_activity(token: str):
        return perform(previews.activity, token)

    @router.get("/api/preview/{token}/user_state")
    async def preview_user_state(token: str, user: str):
        return perform(previews.user_state, token, user_id(user))

    @router.post("/api/preview/{token}/draw")
    async def preview_draw(token: str, request: Request):
        user, req_id = await draw_input(request)
        status, body = perform(previews.draw, token, user, req_id)
        return JSONResponse(status_code=status, content=body)

    @router.post("/api/preview/{token}/share_bonus")
    async def preview_share(token: str, request: Request):
        data = await payload(request)
        return perform(previews.share, token, user_id(data.get("user_id")))

    return router

