"""Atomic JSON persistence for Flow 2 subtitle review drafts."""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

from app.config import get_drafts_dir
from app.models.schemas import Flow2Draft, Flow2DraftSummary

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")


def _draft_path(draft_id: str) -> Path:
    if not _SAFE_ID_RE.match(draft_id):
        raise ValueError(f"Invalid draft_id: {draft_id}")
    return get_drafts_dir() / f"{draft_id}.json"


def new_draft_id() -> str:
    return f"draft_{uuid.uuid4().hex[:12]}"


def save_draft(draft: Flow2Draft) -> Flow2Draft:
    """Persist a Flow 2 draft atomically to %LOCALAPPDATA%\\SubForge\\drafts."""
    now = time.time()
    path = _draft_path(draft.draft_id)
    created = draft.created_at or now
    if path.exists() and not draft.created_at:
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            created = float(old.get("created_at") or now)
        except Exception:
            pass

    updated = draft.model_copy(update={"created_at": created, "updated_at": now})
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(updated.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return updated


def load_draft(draft_id: str) -> Flow2Draft:
    path = _draft_path(draft_id)
    if not path.exists():
        raise FileNotFoundError(f"Draft not found: {draft_id}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Flow2Draft(**data)


def list_drafts() -> list[Flow2DraftSummary]:
    drafts_dir = get_drafts_dir()
    items: list[Flow2DraftSummary] = []
    for file_path in drafts_dir.glob("*.json"):
        try:
            raw = json.loads(file_path.read_text(encoding="utf-8"))
            draft = Flow2Draft(**raw)
            translated_count = sum(1 for c in draft.cues if c.translated_text.strip())
            items.append(
                Flow2DraftSummary(
                    draft_id=draft.draft_id,
                    title=draft.title or Path(draft.video_path).name,
                    video_path=draft.video_path,
                    video_exists=Path(draft.video_path).exists(),
                    source_language=draft.source_language,
                    target_language=draft.target_language,
                    cue_count=len(draft.cues),
                    translated_count=translated_count,
                    created_at=draft.created_at,
                    updated_at=draft.updated_at,
                )
            )
        except Exception:
            continue
    items.sort(key=lambda d: d.updated_at, reverse=True)
    return items[:40]


def delete_draft(draft_id: str) -> bool:
    path = _draft_path(draft_id)
    if not path.exists():
        return False
    path.unlink(missing_ok=True)
    return True
