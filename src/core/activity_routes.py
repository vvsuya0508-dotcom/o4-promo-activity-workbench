"""Operator catalog routes and per-activity consumer routes."""

from functools import lru_cache, partial
from pathlib import Path
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from core.activity_catalog import ActivityCatalog, preferred_title
from core.activity_edits import preview_activity_edit
from core.play_preview import PlayPreviews


def create_activity_router(kb, initial_config, ai_service, read_json_body):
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
            "sites": [
                {"region": site.region, "name": site.name_zh, "currency": site.currency,
                 "timezone": site.default_timezone, "locales": site.locales}
                for site in kb.sites.values()
            ],
        }

    @router.get(prefix + "/{key}")
    async def activity_detail(key: str):
        return perform(catalog().detail, key)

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
            extract = partial(ai_service.extract_activity_edit, explicit_key=session_key) if ai_service.is_llm_configured(session_key) else None
            try:
                proposal = await run_in_threadpool(preview_activity_edit, record["config"], text.strip(), extract)
            except Exception:
                raise HTTPException(502, "生成失败，请重试或在活动设置和技术配置中编辑") from None
            if proposal["config"] is not None:
                proposal.update(perform(catalog().prepare_edit, key, revision, proposal["config"]))
            proposal.update(used_fallback=extract is None, current_status=record["status"], current_version=record["version"])
            return proposal
        try:
            result = await run_in_threadpool(
                ai_service.run_prompt, task_id="OPS_PREVIEW", input_text=text.strip(), mode=mode,
                api_key=session_key, allow_fallback=True,
            )
        except Exception:
            raise HTTPException(502, "生成失败，请检查模型连接或在技术配置中编辑现有草稿") from None
        output = result["eval_output"]
        config = output.get("config")
        proposal = {
            "status": output["status"], "config": config, "issues": output.get("issues", []),
            "questions": output.get("questions", []), "used_fallback": result["used_fallback"],
        }
        if config:
            proposal.update(perform(catalog().prepare, {
                "name": preferred_title(config), "config": config, "audience": {"mode": "all"},
            }))
        return proposal

    @router.post(prefix + "/{key}/status")
    async def update_status(key: str, request: Request):
        data = await payload(request)
        return perform(catalog().change_status, key, data.get("action"), data.get("revision"))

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

