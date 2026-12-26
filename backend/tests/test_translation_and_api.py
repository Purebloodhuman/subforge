"""Tests for JSON extraction, chunked translation, vision contact sheets, and FastAPI routes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import SubtitleCue
from app.services.ocr.frame_sampler import SampledSegment
from app.services.ocr.vision_ocr import build_contact_sheet
from app.services.translation.base import (
    TranslatorProvider,
    extract_json_object,
    translate_cues_chunked,
)


class _DummyProvider(TranslatorProvider):
    name = "dummy"

    def __init__(self) -> None:
        self.calls = 0

    async def generate_json(self, prompt: str) -> dict[str, str]:
        self.calls += 1
        # Parse input IDs from prompt JSON block and echo mocked translations
        import json

        start = prompt.rfind("{")
        end = prompt.rfind("}")
        src = json.loads(prompt[start : end + 1])
        return {k: f"TR:{v}" for k, v in src.items()}

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        assert image_path.exists()
        return {"1": "Line A", "2": "Line B"}


def test_extract_json_object_variants():
    assert extract_json_object('{"1": "Hi"}') == {"1": "Hi"}
    assert extract_json_object('Here you go:\n```json\n{"1": "Hello"}\n```') == {"1": "Hello"}
    # Claude CLI JSON envelope
    assert extract_json_object('{"type": "result", "result": "{\\"1\\": \\"OK\\"}"}') == {"1": "OK"}


@pytest.mark.asyncio
async def test_translate_cues_chunked_and_selective():
    provider = _DummyProvider()
    cues = [
        SubtitleCue(index=i, start_sec=float(i), end_sec=float(i + 1), original_text=f"Line {i}")
        for i in range(1, 6)
    ]
    out = await translate_cues_chunked(
        provider,
        cues,
        source_language="en",
        target_language="my",
        batch_size=2,
    )
    assert provider.calls == 3
    assert [c.translated_text for c in out] == [f"TR:Line {i}" for i in range(1, 6)]

    # Selective re-translate of index 3 only
    out2 = await translate_cues_chunked(
        provider,
        cues,
        source_language="en",
        target_language="ja",
        cue_indices=[3],
    )
    assert out2[2].translated_text == "TR:Line 3"
    assert out2[0].translated_text == ""


def test_build_contact_sheet(tmp_path: Path):
    segs = [
        SampledSegment(index=1, start_sec=0.0, end_sec=1.0, image_bgr=np.zeros((60, 400, 3), dtype=np.uint8)),
        SampledSegment(index=2, start_sec=1.5, end_sec=2.5, image_bgr=np.full((80, 500, 3), 120, dtype=np.uint8)),
    ]
    sheet = tmp_path / "sheet.png"
    ids = build_contact_sheet(segs, sheet)
    assert ids == [1, 2]
    assert sheet.exists() and sheet.stat().st_size > 200


def test_fastapi_health_settings_and_models_routes():
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert "libx264" in body["encoders"]

    r_settings = client.get("/api/settings")
    assert r_settings.status_code == 200
    s_body = r_settings.json()
    assert "detected_clis" in s_body
    assert "Noto Sans Myanmar" in s_body["fonts"]

    r_models = client.get("/api/models/status")
    assert r_models.status_code == 200
    assert "surya_burmese_gguf" in r_models.json()


def test_flow1_encode_endpoint_submits_job(tmp_path: Path):
    """Regression test: job-submitting endpoints must be async so asyncio.create_task works."""
    import subprocess
    from app.config import get_ffmpeg_path

    vid = tmp_path / "tiny.mp4"
    subprocess.run(
        [
            get_ffmpeg_path(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x180:d=1:r=24",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(vid),
        ],
        check=True,
    )
    out = tmp_path / "out.mp4"
    client = TestClient(app)
    resp = client.post(
        "/api/flow1/encode",
        json={
            "video_path": str(vid),
            "cues": [{"index": 1, "start_sec": 0.1, "end_sec": 0.8, "original_text": "Hello"}],
            "output_path": str(out),
            "encoder": "libx264",
            "quality": "fast",
        },
    )
    assert resp.status_code == 200, resp.text
    job = resp.json()
    assert "job_id" in job
    assert job["kind"] == "flow1_encode"


def test_flow2_draft_crud_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SUBFORGE_DATA_DIR", str(tmp_path / "data"))
    vid = tmp_path / "clip.mp4"
    vid.write_bytes(b"fake")
    client = TestClient(app)

    payload = {
        "draft_id": "draft_test1234",
        "title": "clip.mp4",
        "video_path": str(vid),
        "source_language": "en",
        "target_language": "my",
        "cues": [
            {"index": 1, "start_sec": 0.5, "end_sec": 2.0, "original_text": "Hello", "translated_text": "မင်္ဂလာပါ"}
        ],
    }
    r_put = client.put("/api/flow2/drafts/draft_test1234", json=payload)
    assert r_put.status_code == 200, r_put.text
    saved = r_put.json()
    assert saved["updated_at"] > 0

    r_list = client.get("/api/flow2/drafts")
    assert r_list.status_code == 200
    items = r_list.json()
    assert len(items) == 1
    assert items[0]["draft_id"] == "draft_test1234"
    assert items[0]["translated_count"] == 1
    assert items[0]["video_exists"] is True

    r_get = client.get("/api/flow2/drafts/draft_test1234")
    assert r_get.status_code == 200
    assert r_get.json()["cues"][0]["translated_text"] == "မင်္ဂလာပါ"

    r_del = client.delete("/api/flow2/drafts/draft_test1234")
    assert r_del.status_code == 200
    assert client.get("/api/flow2/drafts").json() == []
