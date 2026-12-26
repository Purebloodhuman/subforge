"""SubForge FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_flow1 import router as flow1_router
from app.api.routes_flow2 import router as flow2_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_media import router as media_router
from app.api.routes_models import router as models_router
from app.api.routes_settings import router as settings_router
from app.config import get_app_token
from app.services.ffmpeg_service import detect_available_encoders
from app.services.job_manager import job_manager
from app.services.ocr.surya_gguf import surya_burmese_server


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Pre-warm encoder list at startup
    detect_available_encoders()
    try:
        yield
    finally:
        job_manager.cancel_all()
        await surya_burmese_server.stop()


app = FastAPI(
    title="SubForge Local Engine",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def token_auth_middleware(request: Request, call_next):
    expected = get_app_token()
    if expected and request.method != "OPTIONS" and request.url.path != "/api/health":
        provided = request.headers.get("X-App-Token") or request.query_params.get("token")
        if provided != expected:
            return JSONResponse(status_code=401, content={"detail": "Invalid session token"})
    try:
        return await call_next(request)
    except Exception as exc:
        return JSONResponse(status_code=500, content={"detail": f"Internal error: {exc}"})


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": "SubForge",
        "version": "0.1.0",
        "encoders": detect_available_encoders(),
    }


app.include_router(media_router)
app.include_router(flow1_router)
app.include_router(flow2_router)
app.include_router(jobs_router)
app.include_router(models_router)
app.include_router(settings_router)
