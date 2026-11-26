"""Playwright Trace Viewer manager automatically saving .zip traces for all outcomes."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from playwright.sync_api import BrowserContext

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRACES_ROOT = PROJECT_ROOT / "traces"


def _sanitize_name(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("_") or "trace"


class TraceManager:
    """Controls Playwright tracing and saves .zip archives on PASS/FAIL/ERROR/TIMEOUT."""

    def __init__(self, mode: str, identifier: str, attempt: int = 1) -> None:
        if mode not in {"tests", "scripts"}:
            raise ValueError(f"Unsupported trace mode '{mode}'. Expected 'tests' or 'scripts'.")

        self.mode = mode
        self.identifier = _sanitize_name(identifier)
        self.attempt = attempt
        self.date_str = datetime.now().strftime("%Y-%m-%d")
        self.time_str = datetime.now().strftime("%H%M%S")
        self._active = False
        self.trace_path: Path | None = None

        if self.mode == "tests":
            self.output_dir = TRACES_ROOT / "tests"
        else:
            self.output_dir = TRACES_ROOT / "scripts" / self.date_str

        self.output_dir.mkdir(parents=True, exist_ok=True)

    def start(self, context: BrowserContext) -> None:
        """Start Playwright tracing with screenshots, DOM snapshots, and sources."""
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        self._active = True

    def stop_and_save(self, context: BrowserContext, outcome: str = "DONE") -> Path | None:
        """Stop tracing and save a .zip archive regardless of execution outcome."""
        if not self._active:
            return None

        clean_outcome = outcome.upper()
        if self.mode == "tests":
            filename = f"{self.identifier}_attempt{self.attempt}_{clean_outcome}.zip"
        else:
            filename = f"{self.identifier}_{self.date_str}_{self.time_str}_{clean_outcome}.zip"

        target = self.output_dir / filename
        try:
            context.tracing.stop(path=str(target))
            self.trace_path = target
            return target
        except Exception:
            return None
        finally:
            self._active = False
