"""Local AI coding CLI providers (Codex, Claude Code, Gemini CLI, Antigravity / Custom CLI)."""

from __future__ import annotations

import asyncio
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.services.translation.base import TranslatorProvider, extract_json_object


def _resolve_executable(cmd_name: str, override_path: str = "") -> str:
    if override_path.strip() and Path(override_path.strip()).exists():
        return override_path.strip()
    found = shutil.which(cmd_name)
    if not found:
        raise FileNotFoundError(
            f"CLI '{cmd_name}' was not found on PATH. Install it or set its path in Settings."
        )
    return found


async def _run_cli(
    argv: list[str],
    *,
    stdin_text: str | None = None,
    timeout_sec: float = 180.0,
) -> str:
    """Execute a local CLI command safely on Windows (including .cmd/.bat npm shims)."""
    exec_argv = list(argv)
    if os.name == "nt" and exec_argv:
        first = exec_argv[0].lower()
        if first.endswith(".cmd") or first.endswith(".bat"):
            exec_argv = ["cmd", "/c", *exec_argv]

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    proc = await asyncio.create_subprocess_exec(
        *exec_argv,
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        creationflags=creationflags,
    )
    try:
        stdout_b, stderr_b = await asyncio.wait_for(
            proc.communicate(stdin_text.encode("utf-8") if stdin_text is not None else None),
            timeout=timeout_sec,
        )
    except asyncio.TimeoutError:
        try:
            if os.name == "nt" and proc.pid:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                proc.kill()
        except Exception:
            pass
        raise RuntimeError(f"CLI command timed out after {timeout_sec:.0f}s")

    stdout = stdout_b.decode("utf-8", errors="replace").strip()
    stderr = stderr_b.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0 and not stdout:
        raise RuntimeError(f"CLI exited with code {proc.returncode}: {stderr[:400]}")
    return stdout or stderr


class CodexCLIProvider(TranslatorProvider):
    name = "codex_cli"

    def __init__(self, executable_path: str = "", model: str = "") -> None:
        self.executable_path = executable_path
        self.model = model.strip()

    async def generate_json(self, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("codex", self.executable_path)
        with tempfile.TemporaryDirectory(prefix="subforge_codex_") as tmp:
            out_file = Path(tmp) / "last_msg.txt"
            argv = [exe, "exec", "--skip-git-repo-check", "-o", str(out_file)]
            if self.model:
                argv += ["-m", self.model]
            argv.append("-")
            stdout = await _run_cli(argv, stdin_text=prompt)
            raw = out_file.read_text(encoding="utf-8").strip() if out_file.exists() else stdout
            return extract_json_object(raw or stdout)

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("codex", self.executable_path)
        with tempfile.TemporaryDirectory(prefix="subforge_codex_v_") as tmp:
            out_file = Path(tmp) / "last_msg.txt"
            argv = [
                exe,
                "exec",
                "--skip-git-repo-check",
                "-i",
                str(image_path),
                "-o",
                str(out_file),
            ]
            if self.model:
                argv += ["-m", self.model]
            argv.append("-")
            stdout = await _run_cli(argv, stdin_text=prompt)
            raw = out_file.read_text(encoding="utf-8").strip() if out_file.exists() else stdout
            return extract_json_object(raw or stdout)


class ClaudeCodeCLIProvider(TranslatorProvider):
    name = "claude_cli"

    def __init__(self, executable_path: str = "", model: str = "") -> None:
        self.executable_path = executable_path
        self.model = model.strip()

    async def generate_json(self, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("claude", self.executable_path)
        argv = [exe, "-p", "--output-format", "json"]
        if self.model:
            argv += ["--model", self.model]
        stdout = await _run_cli(argv, stdin_text=prompt)
        return extract_json_object(stdout)

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("claude", self.executable_path)
        full_prompt = (
            f"Inspect the local PNG image file at: {image_path.resolve()}\n\n{prompt}"
        )
        argv = [exe, "-p", "--output-format", "json"]
        if self.model:
            argv += ["--model", self.model]
        stdout = await _run_cli(argv, stdin_text=full_prompt)
        return extract_json_object(stdout)


class GeminiCLIProvider(TranslatorProvider):
    name = "gemini_cli"

    def __init__(self, executable_path: str = "", model: str = "") -> None:
        self.executable_path = executable_path
        self.model = model.strip()

    async def generate_json(self, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("gemini", self.executable_path)
        argv = [exe, "-p"]
        if self.model:
            argv += ["-m", self.model]
        stdout = await _run_cli(argv, stdin_text=prompt)
        return extract_json_object(stdout)

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        exe = _resolve_executable("gemini", self.executable_path)
        full_prompt = f"@{image_path.resolve()}\n\n{prompt}"
        argv = [exe, "-p"]
        if self.model:
            argv += ["-m", self.model]
        stdout = await _run_cli(argv, stdin_text=full_prompt)
        return extract_json_object(stdout)


class CustomCLIProvider(TranslatorProvider):
    """Configurable CLI adapter for Antigravity or any custom local agent CLI."""

    name = "custom_cli"

    def __init__(self, command_template: str, vision_command_template: str = "") -> None:
        self.command_template = command_template.strip()
        self.vision_command_template = vision_command_template.strip()

    async def _run_template(self, template: str, prompt: str, image_path: Path | None = None) -> dict[str, str]:
        if not template:
            raise ValueError(
                "Custom / Antigravity CLI command template is empty. Configure it in Settings."
            )
        with tempfile.TemporaryDirectory(prefix="subforge_cli_") as tmp:
            prompt_file = Path(tmp) / "prompt.txt"
            prompt_file.write_text(prompt, encoding="utf-8")

            rendered = template
            uses_prompt_file = "{prompt_file}" in rendered
            rendered = rendered.replace("{prompt_file}", str(prompt_file))
            if image_path is not None:
                rendered = rendered.replace("{image_path}", str(image_path.resolve()))

            argv = shlex.split(rendered, posix=(os.name != "nt"))
            # Strip wrapping quotes left by Windows shlex split
            argv = [a.strip('"') for a in argv]
            stdin_text = None if uses_prompt_file else prompt
            stdout = await _run_cli(argv, stdin_text=stdin_text)
            return extract_json_object(stdout)

    async def generate_json(self, prompt: str) -> dict[str, str]:
        return await self._run_template(self.command_template, prompt)

    async def vision_ocr_json(self, image_path: Path, prompt: str) -> dict[str, str]:
        tpl = self.vision_command_template or self.command_template
        effective_prompt = (
            prompt
            if "{image_path}" in tpl
            else f"Image file path: {image_path.resolve()}\n\n{prompt}"
        )
        return await self._run_template(tpl, effective_prompt, image_path=image_path)
