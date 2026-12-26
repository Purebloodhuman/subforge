"""OpenRouter API provider (OpenAI-compatible Text Translation + Vision OCR)."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path
from typing import Any

import httpx

from app.services.translation.base import TranslatorProvider, extract_json_object

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterAPIProvider(TranslatorProvider):
    name = "openrouter_api"

    def __init__(self, api_key: str, model: str = "google/gemini-2.5-flash") -> None:
        if not api_key.strip():
            raise ValueError("OpenRouter API key is not configured. Add it in Settings.")
        self.api_key = api_key.strip()
        self.model = model.strip() or "google/gemini-2.5-flash"

    async def _call(self, content: Any) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://subforge.local",
            "X-Title": "SubForge",
        }
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": content}],
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            for attempt in range(3):
                resp = await client.post(OPENROUTER_URL, headers=headers, json=payload)
                if resp.status_code == 429 and attempt < 2:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"OpenRouter API error ({resp.status_code}): {resp.text[:300]}")
                data = resp.json()
                raw = str(data["choices"][0]["message"]["content"] or "")
                return extract_json_object(raw)

        raise RuntimeError("OpenRouter API rate limited after retries.")

    async def generate_json(self, prompt: str) -> dict[str, str]:
        return await self._call(prompt)

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]
        return await self._call(content)
