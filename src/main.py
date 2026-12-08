"""Unified FastAPI application: reliable draw APIs, DeepSeek AI config workbench, and consumer gameplay."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from core.activity_routes import create_activity_router
from core.ai_config import AIConfigService, clone_config_to_site
from core.draw_engine import DrawEngine, get_reset_token
from core.ops_store import OpsStore
from core.site_kb import SiteKnowledgeBase
from core.validator import validate_activity_config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
STATIC_DIR = os.path.join(BASE_DIR, "static")
DEFAULT_CONFIG_PATH = os.environ.get("O4_CONFIG_PATH") or os.path.join(DATA_DIR, "default_config.json")

with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as _f:
    INITIAL_CONFIG = json.load(_f)

kb = SiteKnowledgeBase(DATA_DIR)
engine = DrawEngine(INITIAL_CONFIG)
ops_store = OpsStore(engine, kb, INITIAL_CONFIG)
ai_service = AIConfigService(kb)

os.makedirs(STATIC_DIR, exist_ok=True)
app = FastAPI(title="O4 Style Quest & AI Ops Workbench", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def _no_cache_frontend(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in ("/", "/ops", "/preview") or request.url.path.startswith(("/static/", "/api/preview/")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.exception_handler(RequestValidationError)
async def _validation_exception_handler(request: Request, exc: RequestValidationError):
    # Ensure malformed requests return HTTP 400 (required by checker X1), never 422
    return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请求格式不合法"})


async def _read_json_body(request: Request) -> tuple[Optional[Any], Optional[str]]:
    raw = await request.body()
    if len(raw) > 256 * 1024:
        return None, "请求体过大"
    try:
        return json.loads(raw.decode("utf-8")), None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "请求体必须是 UTF-8 编码的合法 JSON"


app.include_router(create_activity_router(
    kb, INITIAL_CONFIG, ai_service, _read_json_body,
    static_dir=Path(STATIC_DIR), default_public_activity=engine.get_public_activity,
))


# ----------------------------------------------------------------------------- Consumer UI & Pages
@app.get("/ops")
async def ops_page():
    return FileResponse(os.path.join(STATIC_DIR, "ops.html"))


@app.get("/health")
async def health():
    return {"ok": True, "llm_configured": ai_service.is_llm_configured()}


# ----------------------------------------------------------------------------- Unified Prize Draw Protocol
@app.post("/api/draw")
async def api_draw(request: Request):
    body, err = await _read_json_body(request)
    if err:
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": err})
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请求体必须是 JSON 对象"})
    uid = body.get("user_id")
    if not isinstance(uid, str) or not (1 <= len(uid) <= 128):
        return JSONResponse(
            status_code=400,
            content={"error": "bad_request", "message": "user_id 必须是 1–128 个字符的字符串"},
        )
    req_id = body.get("request_id")
    if req_id is not None and (not isinstance(req_id, str) or len(req_id) > 128):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "request_id 不合法"})

    try:
        status, payload = engine.draw(uid, request_id=req_id)
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})
    return JSONResponse(status_code=status, content=payload)


@app.get("/api/stats")
async def api_stats():
    return engine.stats()


@app.post("/api/reset")
async def api_reset(request: Request):
    token = get_reset_token()
    if token and request.headers.get("X-Reset-Token") != token:
        return JSONResponse(status_code=401, content={"error": "unauthorized"})
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": err or "请求体必须是 JSON 对象"})
    try:
        conf = engine.reset(body, force_reset_period_none=True)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": "invalid_config", "message": str(exc)})
    return {"ok": True, "activity_id": conf["activity_id"]}


# ----------------------------------------------------------------------------- Consumer Gameplay Support APIs
@app.get("/api/activity")
async def api_activity():
    data = engine.get_public_activity()
    data["llm_configured"] = ai_service.is_llm_configured()
    return data


@app.get("/api/user_state")
async def api_user_state(user_id: str):
    if not user_id or len(user_id) > 128:
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "user_id 不合法"})
    return engine.user_state(user_id)


@app.get("/api/gameplay/wardrobe")
async def api_gameplay_wardrobe():
    fields = ("item_id", "name_en", "name_zh", "color", "price_usd")
    return {"items": [{field: item[field] for field in fields} for item in kb.catalog]}


@app.post("/api/gameplay/match")
async def api_gameplay_match(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "参数不合法"})

    occasion = str(body.get("occasion", "party"))
    palette = str(body.get("palette", "neutral"))
    vibe = str(body.get("vibe", "apparel"))
    items = kb.match_catalog_items(occasion=occasion, palette=palette, vibe=vibe, limit=3)

    persona_map = {
        ("party", "rich"): (
            "Velvet Spotlight Icon",
            "天鹅绒焦点玩家",
            "Drawn to rich textures and spotlight glamour, made for festive parties and evening soirées.",
            "偏爱浓郁质感与聚光灯氛围，适合节日派对与晚宴场合。",
        ),
        ("party", "warm"): (
            "Golden Hour Muse",
            "暖金微醺氛围家",
            "Radiant, warm, and playfully luminous — effortlessly steals the room at every celebration.",
            "明快热烈又带一点俏皮光泽，轻松成为全场亮点。",
        ),
        ("work", "neutral"): (
            "Effortless Minimalist",
            "松弛感极简主义者",
            "Clean tailoring meets calm neutral tones for seamless transitions from desk to dinner.",
            "偏爱利落剪裁与低饱和高级灰调，通勤与日常自由切换。",
        ),
        ("cozy", "pastel"): (
            "Soft Cloud Curator",
            "柔雾云朵生活家",
            "Wraps everyday moments in soft silhouettes and soothing hues for unhurried comfort.",
            "把温柔与舒适穿在身上、放进家里，享受松弛慢节奏。",
        ),
        ("travel", "neutral"): (
            "Breezy Nomad",
            "轻盈漫游探索者",
            "Light, packable, and endlessly versatile — ready for your next getaway in style.",
            "注重透气、便携与高实用度，随时准备开启下一站旅程。",
        ),
    }
    title_en, title_zh, desc_en, desc_zh = persona_map.get(
        (occasion, palette),
        (
            "Curated Style Explorer",
            "质感灵感探索家",
            "Balances everyday wearability with standout details to build your signature sale edit.",
            "在实用与审美之间找到恰到好处的平衡，打造属于自己的大促胶囊清单。",
        ),
    )
    return {
        "persona": {
            "title_en": title_en,
            "title_zh": title_zh,
            "summary_en": desc_en,
            "summary": desc_zh,
        },
        "recommendations": items,
    }


@app.post("/api/gameplay/share_bonus")
async def api_share_bonus(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict) or not isinstance(body.get("user_id"), str):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "缺少 user_id"})
    return engine.grant_share_bonus(body["user_id"])


# ----------------------------------------------------------------------------- Ops Workbench APIs (OPS-01 ~ OPS-08)
@app.get("/api/ops/overview")
async def api_ops_overview():
    cfg = ops_store.current_config()
    return {
        "active_config": cfg,
        "rule_summary": ops_store.versions[-1]["rule_summary"],
        "stats": engine.stats(),
        "versions": ops_store.list_versions(),
        "sites": [
            {
                "region": s.region,
                "name_zh": s.name_zh,
                "currency": s.currency,
                "locales": s.locales,
                "main_locale": s.main_locale,
                "default_timezone": s.default_timezone,
            }
            for s in kb.sites.values()
        ],
        "llm_configured": ai_service.is_llm_configured(),
        "last_snapshots": ops_store.last_snapshots,
    }


@app.post("/api/ops/prompt")
async def api_ops_prompt(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请求体必须是 JSON"})
    input_text = str(body.get("input_text") or "").strip()
    if not input_text:
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请输入一句话需求"})
    mode = str(body.get("mode") or "generate")
    if mode not in ("generate", "modify", "reuse"):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "mode 不合法"})

    session_key = request.headers.get("X-DeepSeek-Api-Key") or None
    base_cfg = ops_store.current_config() if mode in ("modify", "reuse") else None
    task_id = str(body.get("task_id") or ("LIVE_" + uuid.uuid4().hex[:6].upper()))

    try:
        res = ai_service.run_prompt(
            task_id=task_id,
            input_text=input_text,
            mode=mode,
            base_config=base_cfg,
            api_key=session_key,
            allow_fallback=True,
        )
    except Exception as exc:
        return JSONResponse(status_code=502, content={"error": "ai_call_failed", "message": f"模型调用失败：{exc}"})

    eval_out = res["eval_output"]
    draft = ops_store.create_draft(
        status=eval_out["status"],
        mode=mode,
        input_text=input_text,
        config=eval_out.get("config"),
        ai_log=res["ai_log"],
        issues=eval_out.get("issues"),
        questions=eval_out.get("questions"),
        changes=eval_out.get("changes"),
    )
    draft["used_fallback"] = res["used_fallback"]
    return draft


@app.post("/api/ops/validate")
async def api_ops_validate(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict) or not isinstance(body.get("config"), dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请提供 config 对象"})
    return validate_activity_config(body["config"], kb)


@app.post("/api/ops/confirm")
async def api_ops_confirm(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请求体不合法"})
    try:
        res = ops_store.confirm_draft(
            draft_id=body.get("draft_id"),
            override_config=body.get("config"),
            apply_mode=body.get("apply_mode", "hot_update"),
            note=str(body.get("note") or "运营预览确认生效"),
        )
        return res
    except KeyError as exc:
        return JSONResponse(status_code=404, content={"error": "not_found", "message": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": "validation_blocked", "message": str(exc)})


@app.post("/api/ops/clone")
async def api_ops_clone(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "请求体不合法"})
    target_region = str(body.get("target_region") or "").strip()
    if not target_region:
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "缺少目标站点 target_region"})
    try:
        base_cfg = ops_store.current_config()
        cloned = clone_config_to_site(
            base_cfg,
            kb,
            target_region=target_region,
            target_campaign_name=body.get("campaign_name"),
            start_date=body.get("start_date"),
            end_date=body.get("end_date"),
        )
        draft = ops_store.create_draft(
            status="reused",
            mode="clone",
            input_text=f"跨站点复制到 {target_region}",
            config=cloned,
            ai_log={"note": "deterministic cross-site localization clone"},
        )
        return draft
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": str(exc)})


@app.post("/api/ops/rollback")
async def api_ops_rollback(request: Request):
    body, err = await _read_json_body(request)
    if err or not isinstance(body, dict) or not isinstance(body.get("version"), int):
        return JSONResponse(status_code=400, content={"error": "bad_request", "message": "缺少整数 version"})
    try:
        return ops_store.rollback(body["version"])
    except KeyError as exc:
        return JSONResponse(status_code=404, content={"error": "not_found", "message": str(exc)})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")), backlog=2048)
