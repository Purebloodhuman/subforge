"""Gemini API provider (Text Translation + Vision OCR via REST API)."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx

from app.services.translation.base import TranslatorProvider, extract_json_object

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiAPIProvider(TranslatorProvider):
    name = "gemini_api"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key.strip():
            raise ValueError("Gemini API key is not configured. Add it in Settings.")
        self.api_key = api_key.strip()
        self.model = model.strip() or "gemini-2.5-flash"

    async def _call(self, parts: list[dict[str, Any]]) -> dict[str, str]:
        url = GEMINI_ENDPOINT.format(model=self.model)
        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, params={"key": self.api_key}, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"Gemini API error ({resp.status_code}): {resp.text[:300]}")
            data = resp.json()

        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Gemini API returned no candidates: {data}")
        text_parts = [
            p.get("text", "")
            for p in candidates[0].get("content", {}).get("parts", [])
            if "text" in p
        ]
        return extract_json_object("\n".join(text_parts))

    async def generate_json(self, prompt: str) -> dict[str, str]:
        return await self._call([{"text": prompt}])

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        parts = [
            {"text": prompt},
            {"inlineData": {"mimeType": "image/png", "data": b64}},
        ]
        return await self._call(parts)
