"""Optional, explicitly chosen model routes for consumers without their own.

Milcah selects no provider by default. A host such as Abigail passes its own
``submit(prompt) -> text``. For running the consult contract directly, this
module offers one opt-in route: the caller's already-authorised headless Claude
Code CLI, isolated per call (fresh empty working directory, no tools, no MCP
servers, no slash commands, no setting sources, no session persistence). It
uses whatever login the CLI already has; it acquires and transfers no credential.
"""

from __future__ import annotations

import json
import subprocess
import tempfile

ISOLATION_FLAGS = ("--output-format", "json", "--tools", "", "--strict-mcp-config",
                   "--disable-slash-commands", "--no-session-persistence", "--setting-sources", "")
EXTRACTION_SYSTEM = "Reply with one JSON array only, with no prose and no code fences. Use only the text provided."


class ClaudeCliRoute:
    """``submit`` for the consult contract through ``claude -p``; records each call."""

    def __init__(self, model: str, *, timeout: float = 600, system_prompt: str = EXTRACTION_SYSTEM,
                 executable: str = "claude") -> None:
        self.model, self.timeout, self.system_prompt, self.executable = model, timeout, system_prompt, executable
        self.calls: list[dict] = []

    def command(self) -> list[str]:
        return [self.executable, "-p", "--model", self.model, *ISOLATION_FLAGS, "--system-prompt", self.system_prompt]

    def __call__(self, prompt: str) -> str:
        with tempfile.TemporaryDirectory(prefix="milcah-consult-") as cwd:
            done = subprocess.run(self.command(), input=prompt, capture_output=True, text=True,
                                  cwd=cwd, timeout=self.timeout)
        if done.returncode != 0:
            raise OSError(f"claude exit {done.returncode}: {(done.stderr or done.stdout)[-300:]}")
        raw = json.loads(done.stdout)
        if raw.get("is_error"):
            raise OSError(f"claude error: {str(raw.get('result'))[-300:]}")
        usage = raw.get("usage") or {}
        self.calls.append({"model": self.model, "served_models": sorted(raw.get("modelUsage") or {}),
                           "input_tokens": sum(usage.get(k) or 0 for k in (
                               "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                           "output_tokens": usage.get("output_tokens"), "cost_usd": raw.get("total_cost_usd"),
                           "prompt": prompt, "raw": raw.get("result")})
        return raw.get("result") or ""
