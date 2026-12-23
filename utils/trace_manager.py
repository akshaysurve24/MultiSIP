"""Playwright Trace Viewer manager automatically saving .zip traces for all outcomes."""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from playwright.sync_api import BrowserContext

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRACES_ROOT = PROJECT_ROOT / "traces"
TESTS_TRACES_DIR = TRACES_ROOT / "tests"
TESTS_TRACES_ARCHIVE_DIR = TESTS_TRACES_DIR / "archive"
SCRIPTS_TRACES_DIR = TRACES_ROOT / "scripts"
SCRIPTS_TRACES_ARCHIVE_DIR = SCRIPTS_TRACES_DIR / "archive"


def _sanitize_name(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("_") or "trace"


def _move_to_archive(zip_file: Path, archive_dir: Path) -> Path:
    """Move a .zip trace into archive_dir, appending a timestamp on name collision."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = archive_dir / zip_file.name
    if target.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = archive_dir / f"{zip_file.stem}_{stamp}{zip_file.suffix}"
    shutil.move(str(zip_file), str(target))
    return target


def archive_old_test_traces() -> int:
    """Move existing .zip traces from traces/tests/ into traces/tests/archive/.

    Intended to be called once on the master controller (for pytest-xdist)
    before test workers start executing.
    """
    TESTS_TRACES_DIR.mkdir(parents=True, exist_ok=True)
    TESTS_TRACES_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    moved = 0
    for zip_file in list(TESTS_TRACES_DIR.glob("*.zip")):
        if not zip_file.is_file():
            continue
        _move_to_archive(zip_file, TESTS_TRACES_ARCHIVE_DIR)
        moved += 1
    return moved


def archive_old_script_traces() -> int:
    """Move existing .zip traces from traces/scripts/ into traces/scripts/archive/.

    Intended to be called once at startup by standalone scripts before new tracing begins.
    """
    SCRIPTS_TRACES_DIR.mkdir(parents=True, exist_ok=True)
    SCRIPTS_TRACES_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    moved = 0

    for zip_file in list(SCRIPTS_TRACES_DIR.glob("*.zip")):
        if zip_file.is_file():
            _move_to_archive(zip_file, SCRIPTS_TRACES_ARCHIVE_DIR)
            moved += 1

    for entry in list(SCRIPTS_TRACES_DIR.iterdir()):
        if not entry.is_dir() or entry.name == SCRIPTS_TRACES_ARCHIVE_DIR.name:
            continue
        for zip_file in list(entry.rglob("*.zip")):
            if zip_file.is_file():
                _move_to_archive(zip_file, SCRIPTS_TRACES_ARCHIVE_DIR)
                moved += 1
        try:
            if not any(entry.iterdir()):
                entry.rmdir()
        except OSError:
            pass

    return moved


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
            self.output_dir = TESTS_TRACES_DIR
            self.archive_dir = TESTS_TRACES_ARCHIVE_DIR
        else:
            self.output_dir = SCRIPTS_TRACES_DIR / self.date_str
            self.archive_dir = SCRIPTS_TRACES_ARCHIVE_DIR

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir.mkdir(parents=True, exist_ok=True)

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
            if target.exists():
                _move_to_archive(target, self.archive_dir)
            context.tracing.stop(path=str(target))
            self.trace_path = target
            return target
        except Exception:
            return None
        finally:
            self._active = False
