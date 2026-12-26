"""Settings, API key management, hardware/CLI detection, and live provider testing."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.config import (
    detect_local_clis,
    get_api_key,
    get_fonts_dir,
    load_settings,
    save_settings,
    set_api_key,
)
from app.models.schemas import ProviderTestRequest, SettingsUpdateRequest
from app.services.ffmpeg_service import detect_available_encoders
from app.services.model_manager import get_models_status
from app.services.translation.registry import get_provider

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _list_bundled_fonts() -> list[str]:
    fonts_dir = get_fonts_dir()
    bundled = sorted({p.stem for p in fonts_dir.glob("*.ttf")} | {p.stem for p in fonts_dir.glob("*.otf")})
    presets = ["Noto Sans Myanmar", "Noto Sans SC", "Noto Sans JP", "Noto Sans", "Segoe UI", "Arial"]
    return presets + [f for f in bundled if f not in presets]


@router.get("")
def api_get_settings() -> dict[str, Any]:
    cfg = load_settings()
    return {
        "settings": cfg.model_dump(),
        "has_gemini_api_key": bool(get_api_key("gemini_api")),
        "has_openrouter_api_key": bool(get_api_key("openrouter_api")),
        "detected_clis": detect_local_clis(cfg),
        "available_encoders": detect_available_encoders(),
        "fonts": _list_bundled_fonts(),
        "models": get_models_status(),
    }


@router.put("")
def api_update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
    cfg = load_settings()
    data = cfg.model_dump()
    patch = req.model_dump(exclude_none=True)

    if "gemini_api_key" in patch:
        set_api_key("gemini_api", patch.pop("gemini_api_key"))
    if "openrouter_api_key" in patch:
        set_api_key("openrouter_api", patch.pop("openrouter_api_key"))

    data.update(patch)
    updated = save_settings(cfg.__class__(**data))
    return {
        "settings": updated.model_dump(),
        "has_gemini_api_key": bool(get_api_key("gemini_api")),
        "has_openrouter_api_key": bool(get_api_key("openrouter_api")),
        "detected_clis": detect_local_clis(updated),
        "available_encoders": detect_available_encoders(),
    }


@router.post("/test-provider")
async def api_test_provider(req: ProviderTestRequest) -> dict[str, Any]:
    try:
        provider = get_provider(req.provider)
        return await provider.test_connection()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
