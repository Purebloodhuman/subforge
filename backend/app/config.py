"""Configuration, path resolution, settings persistence, and system probing for SubForge."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

try:
    import keyring
except Exception:  # pragma: no cover - optional fallback if keyring backend unavailable
    keyring = None

APP_NAME = "SubForge"
KEYRING_SERVICE = "SubForge.App"


def get_repo_root() -> Path:
    """Resolve the application root directory (works in dev and PyInstaller)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    # backend/app/config.py -> repo root is 3 levels up
    return Path(__file__).resolve().parents[2]


def get_app_data_dir() -> Path:
    """Return persistent user data directory (%LOCALAPPDATA%\\SubForge on Windows)."""
    override = os.environ.get("SUBFORGE_DATA_DIR")
    if override:
        path = Path(override)
    elif os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        path = Path(local_app) / APP_NAME
    else:
        path = Path.home() / ".local" / "share" / APP_NAME.lower()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_models_dir() -> Path:
    d = get_app_data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_sessions_dir() -> Path:
    d = get_app_data_dir() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_drafts_dir() -> Path:
    d = get_app_data_dir() / "drafts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_fonts_dir() -> Path:
    """Resolve bundled fonts directory (dev and packaged Tauri/PyInstaller installs)."""
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    candidates = [
        get_repo_root() / "assets" / "fonts",
        Path(__file__).resolve().parents[1] / "assets" / "fonts",
        get_app_data_dir() / "fonts",
    ]
    if exe_dir is not None:
        candidates = [
            exe_dir / "assets" / "fonts",
            exe_dir.parent / "assets" / "fonts",
            *candidates,
        ]
    for c in candidates:
        if c.exists():
            return c
    default = get_repo_root() / "assets" / "fonts"
    default.mkdir(parents=True, exist_ok=True)
    return default


def resolve_binary(name: str, env_var: str | None = None) -> str | None:
    """Locate a binary from env var, bundled bin dir, or system PATH."""
    if env_var and os.environ.get(env_var):
        candidate = Path(os.environ[env_var])
        if candidate.exists():
            return str(candidate)

    exe = f"{name}.exe" if os.name == "nt" and not name.endswith(".exe") else name
    exe_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    bundled_candidates = [
        get_repo_root() / "bin" / exe,
        get_repo_root() / "src-tauri" / "binaries" / exe,
        get_app_data_dir() / "bin" / exe,
    ]
    if exe_dir is not None:
        bundled_candidates = [
            exe_dir / "bin" / exe,
            exe_dir.parent / "bin" / exe,
            *bundled_candidates,
        ]
    for path in bundled_candidates:
        if path.exists():
            return str(path)

    return shutil.which(name)


def get_ffmpeg_path() -> str:
    return resolve_binary("ffmpeg", "SUBFORGE_FFMPEG_PATH") or "ffmpeg"


def get_ffprobe_path() -> str:
    return resolve_binary("ffprobe", "SUBFORGE_FFPROBE_PATH") or "ffprobe"


def get_app_token() -> str | None:
    """Return optional per-session auth token set by Tauri host."""
    token = os.environ.get("SUBFORGE_AUTH_TOKEN", "").strip()
    return token or None


class ProviderSettings(BaseModel):
    gemini_model: str = "gemini-2.5-flash"
    openrouter_model: str = "google/gemini-2.5-flash"
    codex_path: str = ""
    codex_model: str = ""
    claude_path: str = ""
    claude_model: str = ""
    gemini_cli_path: str = ""
    gemini_cli_model: str = ""
    custom_cli_command: str = ""
    custom_cli_vision_command: str = ""
    default_translation_provider: str = "gemini_api"
    default_ocr_engine: str = "auto"
    encoder_preference: str = "auto"
    quality_preset: str = "match_source"
    surya_use_gpu: bool = True
    surya_preprocess_crops: bool = True


SETTINGS_FILE = "settings.json"


def _secret_get(key_name: str) -> str:
    if keyring is not None:
        try:
            val = keyring.get_password(KEYRING_SERVICE, key_name)
            if val:
                return val
        except Exception:
            pass
    # Fallback to local secrets file (protected in user profile)
    secrets_path = get_app_data_dir() / ".secrets.json"
    if secrets_path.exists():
        try:
            data = json.loads(secrets_path.read_text(encoding="utf-8"))
            return str(data.get(key_name, ""))
        except Exception:
            return ""
    return ""


def _secret_set(key_name: str, value: str) -> None:
    saved_in_keyring = False
    if keyring is not None:
        try:
            if value:
                keyring.set_password(KEYRING_SERVICE, key_name, value)
            else:
                try:
                    keyring.delete_password(KEYRING_SERVICE, key_name)
                except Exception:
                    pass
            saved_in_keyring = True
        except Exception:
            saved_in_keyring = False

    if not saved_in_keyring:
        secrets_path = get_app_data_dir() / ".secrets.json"
        data: dict[str, str] = {}
        if secrets_path.exists():
            try:
                data = json.loads(secrets_path.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        if value:
            data[key_name] = value
        else:
            data.pop(key_name, None)
        secrets_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_api_key(provider: str) -> str:
    env_map = {
        "gemini_api": "GEMINI_API_KEY",
        "openrouter_api": "OPENROUTER_API_KEY",
    }
    stored = _secret_get(f"{provider}_key")
    if stored:
        return stored
    env_name = env_map.get(provider)
    return os.environ.get(env_name, "") if env_name else ""


def set_api_key(provider: str, value: str) -> None:
    _secret_set(f"{provider}_key", value.strip())


def load_settings() -> ProviderSettings:
    path = get_app_data_dir() / SETTINGS_FILE
    if not path.exists():
        return ProviderSettings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ProviderSettings(**data)
    except Exception:
        return ProviderSettings()


def save_settings(settings: ProviderSettings) -> ProviderSettings:
    path = get_app_data_dir() / SETTINGS_FILE
    path.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
    return settings


def detect_local_clis(settings: ProviderSettings | None = None) -> dict[str, dict[str, Any]]:
    """Probe availability of local AI coding CLIs on the system."""
    cfg = settings or load_settings()
    specs = {
        "codex_cli": ("codex", cfg.codex_path),
        "claude_cli": ("claude", cfg.claude_path),
        "gemini_cli": ("gemini", cfg.gemini_cli_path),
        "antigravity_cli": ("agy", ""),
    }
    result: dict[str, dict[str, Any]] = {}
    for key, (default_cmd, override) in specs.items():
        resolved = None
        if override and Path(override).exists():
            resolved = override
        else:
            resolved = shutil.which(default_cmd)
        result[key] = {
            "available": bool(resolved),
            "path": resolved or "",
            "command": default_cmd,
        }
    result["custom_cli"] = {
        "available": bool(cfg.custom_cli_command.strip()),
        "path": cfg.custom_cli_command.strip(),
        "command": "custom",
    }
    return result
