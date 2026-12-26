"""Base provider interface, prompt builders, JSON extraction, and context-aware batch translation."""

from __future__ import annotations

import abc
import json
import re
from pathlib import Path
from typing import Any

from app.models.schemas import LanguageCode, SubtitleCue
from app.services.job_manager import JobContext

LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "zh": "Simplified Chinese",
    "ja": "Japanese",
    "my": "Burmese (Myanmar Unicode)",
}

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_object(raw: str) -> dict[str, str]:
    """Extract a flat JSON object {str: str} from LLM or CLI text output."""
    text = raw.strip()
    if not text:
        raise ValueError("Provider returned an empty response")

    # 1. Direct JSON parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            # Handle Claude CLI --output-format json envelope {"result": "..."}
            if "result" in parsed and isinstance(parsed["result"], str) and len(parsed) <= 6:
                return extract_json_object(parsed["result"])
            return {str(k): str(v) for k, v in parsed.items() if v is not None}
    except json.JSONDecodeError:
        pass

    # 2. Markdown code fence
    m = _FENCE_RE.search(text)
    if m:
        parsed = json.loads(m.group(1))
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if v is not None}

    # 3. Balanced brace fallback (last complete JSON object in output)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if v is not None}

    raise ValueError(f"Could not parse JSON object from provider response: {text[:240]}")


def build_translation_prompt(
    items: list[tuple[int, str]],
    *,
    context_lines: list[str],
    source_language: LanguageCode,
    target_language: LanguageCode,
) -> str:
    src_name = LANGUAGE_NAMES.get(source_language, source_language)
    tgt_name = LANGUAGE_NAMES.get(target_language, target_language)

    extra_rules = ""
    if target_language == "my":
        extra_rules = "- Output strictly in standard Myanmar Unicode (NOT Zawgyi).\n"

    context_block = ""
    if context_lines:
        joined = "\n".join(f"  - {ln}" for ln in context_lines[-3:])
        context_block = f"Previous subtitle lines (for pronoun/tone context only — DO NOT translate these):\n{joined}\n\n"

    payload = {str(idx): text for idx, text in items}
    return (
        f"You are a professional video subtitle translator.\n"
        f"Translate every subtitle line from {src_name} into natural, concise {tgt_name} suitable for on-screen subtitles.\n"
        f"Rules:\n"
        f"- Return ONLY a valid JSON object mapping each string ID to its translated text.\n"
        f"- Keep the exact same keys as the input JSON.\n"
        f"- Preserve intentional line breaks (\\n) where helpful, and do not add explanations or markdown.\n"
        f"{extra_rules}\n"
        f"{context_block}"
        f"Input subtitles JSON:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def build_vision_ocr_prompt(strip_ids: list[int], source_language: LanguageCode) -> str:
    src_name = LANGUAGE_NAMES.get(source_language, source_language)
    extra = (
        "- Transcribe Burmese strictly in standard Myanmar Unicode (NOT Zawgyi).\n"
        if source_language == "my"
        else ""
    )
    keys_hint = ", ".join(f'"{i}"' for i in strip_ids)
    return (
        f"This image is a vertical contact sheet containing numbered subtitle strips cropped from a video.\n"
        f"Each strip has a label like [1], [2], etc. on the left.\n"
        f"Transcribe the burned-in {src_name} subtitle text shown in each numbered strip.\n"
        f"Rules:\n"
        f"- Return ONLY a valid JSON object with keys: {keys_hint}.\n"
        f"- If a strip has no readable subtitle text, set its value to \"\".\n"
        f"- Do not translate; transcribe the exact original text.\n"
        f"{extra}"
    )


class TranslatorProvider(abc.ABC):
    """Abstract interface implemented by Gemini API, OpenRouter, and Local CLI providers."""

    name: str = "base"

    @abc.abstractmethod
    async def generate_json(self, prompt: str) -> dict[str, str]:
        """Send a text prompt and return a parsed JSON dict[str, str]."""

    @abc.abstractmethod
    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        """Send an image + prompt for Vision OCR and return parsed JSON dict[str, str]."""

    async def test_connection(self) -> dict[str, Any]:
        prompt = 'Reply with ONLY this exact JSON object: {"status": "ok", "pong": "hello"}'
        data = await self.generate_json(prompt)
        return {"ok": True, "provider": self.name, "response": data}


async def translate_cues_chunked(
    provider: TranslatorProvider,
    cues: list[SubtitleCue],
    *,
    source_language: LanguageCode,
    target_language: LanguageCode,
    cue_indices: list[int] | None = None,
    batch_size: int = 30,
    ctx: JobContext | None = None,
    progress_start: float = 0.0,
    progress_end: float = 100.0,
) -> list[SubtitleCue]:
    """Translate cues in context-aware chunks while preserving cue order and timestamps."""
    target_set = set(cue_indices) if cue_indices is not None else None
    to_translate = [
        c for c in cues if c.original_text.strip() and (target_set is None or c.index in target_set)
    ]
    if not to_translate:
        return cues

    translated_map: dict[int, str] = {c.index: c.translated_text for c in cues}
    total = len(to_translate)
    batches = [to_translate[i : i + batch_size] for i in range(0, total, batch_size)]

    context_history: list[str] = []
    processed = 0

    for b_idx, batch in enumerate(batches):
        if ctx:
            ctx.check_cancelled()
            pct = progress_start + (processed / total) * (progress_end - progress_start)
            ctx.update(
                stage=f"Translating ({provider.name})",
                progress=pct,
                message=f"Translating batch {b_idx + 1}/{len(batches)} ({processed}/{total} lines)",
            )

        items = [(c.index, c.original_text) for c in batch]
        prompt = build_translation_prompt(
            items,
            context_lines=context_history,
            source_language=source_language,
            target_language=target_language,
        )
        result = await provider.generate_json(prompt)

        missing: list[tuple[int, str]] = []
        for idx, orig in items:
            val = result.get(str(idx))
            if val is not None and val.strip():
                translated_map[idx] = val.strip()
            else:
                missing.append((idx, orig))

        # Single automatic retry for any missing IDs
        if missing:
            retry_prompt = build_translation_prompt(
                missing,
                context_lines=context_history,
                source_language=source_language,
                target_language=target_language,
            )
            try:
                retry_res = await provider.generate_json(retry_prompt)
                for idx, orig in missing:
                    val = retry_res.get(str(idx))
                    translated_map[idx] = val.strip() if (val and val.strip()) else orig
            except Exception:
                for idx, orig in missing:
                    translated_map.setdefault(idx, orig)

        context_history = [f"{c.original_text} => {translated_map.get(c.index, '')}" for c in batch[-3:]]
        processed += len(batch)

    if ctx:
        ctx.update(
            stage=f"Translating ({provider.name})",
            progress=progress_end,
            message=f"Translated {total} subtitle lines",
        )

    return [
        c.model_copy(update={"translated_text": translated_map.get(c.index, c.translated_text)})
        for c in cues
    ]
