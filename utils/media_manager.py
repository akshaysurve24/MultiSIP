"""Full-page screenshot manager for tests/ (TC_ID_OUTCOME_TIMESTAMP + archive) and scripts/."""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEDIA_ROOT = PROJECT_ROOT / "screenshots"
TESTS_MEDIA_DIR = MEDIA_ROOT / "tests"
TESTS_ARCHIVE_DIR = TESTS_MEDIA_DIR / "archive"
SCRIPTS_MEDIA_DIR = MEDIA_ROOT / "scripts"


def _sanitize_name(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("_") or "artifact"


def archive_old_test_screenshots() -> int:
    """Move existing TC screenshot folders from screenshots/tests/ into screenshots/tests/archive/.

    Intended to be called once on the master controller (for pytest-xdist)
    before test workers start executing.
    """
    TESTS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    TESTS_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    moved = 0
    for entry in list(TESTS_MEDIA_DIR.iterdir()):
        if not entry.is_dir() or entry.name == TESTS_ARCHIVE_DIR.name:
            continue
        target = TESTS_ARCHIVE_DIR / entry.name
        if target.exists():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = TESTS_ARCHIVE_DIR / f"{entry.name}_{stamp}"
        shutil.move(str(entry), str(target))
        moved += 1
    return moved


class MediaManager:
    """Manages full-page screenshots for tests/ and scripts/."""

    def __init__(
        self,
        mode: str,
        identifier: str,
        attempt: int = 1,
    ) -> None:
        if mode not in {"tests", "scripts"}:
            raise ValueError(f"Unsupported media mode '{mode}'. Expected 'tests' or 'scripts'.")

        now = datetime.now()
        self.mode = mode
        self.identifier = _sanitize_name(identifier)
        self.attempt = attempt
        self.date_str = now.strftime("%Y-%m-%d")
        self.time_str = now.strftime("%H%M%S")
        self._step_counter = 0
        self._finalized = False

        if self.mode == "tests":
            staging_stamp = now.strftime("%Y%m%d_%H%M%S_%f")
            TESTS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
            self.output_dir = (
                TESTS_MEDIA_DIR
                / f".staging_{self.identifier}_attempt{self.attempt}_{staging_stamp}"
            )
        else:
            self.output_dir = SCRIPTS_MEDIA_DIR / self.date_str / f"{self.identifier}_{self.time_str}"

        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.screenshots: list[Path] = []
        self.allure_screenshot: Path | None = None

    def capture_screenshot(
        self,
        page: Page,
        step_name: str,
        outcome: str | None = None,
        mark_for_allure: bool = False,
    ) -> Path | None:
        """Capture a full-page screenshot with animations disabled."""
        if page.is_closed():
            return None

        self._step_counter += 1
        clean_step = _sanitize_name(step_name)
        if self.mode == "tests":
            suffix = f"_{outcome.upper()}" if outcome else ""
            filename = f"{self.identifier}_attempt{self.attempt}_{self._step_counter:02d}_{clean_step}{suffix}.png"
        else:
            filename = f"{self._step_counter:02d}_{clean_step}_{self.date_str}.png"

        target_path = self.output_dir / filename
        try:
            page.screenshot(
                path=str(target_path),
                full_page=True,
                animations="disabled",
            )
            self.screenshots.append(target_path)
            if mark_for_allure:
                self.allure_screenshot = target_path
            return target_path
        except Exception:
            return None

    def finalize(self, outcome: str) -> Path:
        """Rename the staged test folder to <identifier>_<OUTCOME>_<YYYYMMDD_HHMMSS>."""
        if self.mode != "tests" or self._finalized:
            return self.output_dir

        normalized_outcome = _sanitize_name(outcome).upper() or "UNKNOWN"
        finish_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        TESTS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)

        target_dir = TESTS_MEDIA_DIR / f"{self.identifier}_{normalized_outcome}_{finish_stamp}"
        if target_dir.exists():
            target_dir = (
                TESTS_MEDIA_DIR
                / f"{self.identifier}_{normalized_outcome}_{finish_stamp}_attempt{self.attempt}"
            )
        if target_dir.exists():
            micro_stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target_dir = TESTS_MEDIA_DIR / f"{self.identifier}_{normalized_outcome}_{micro_stamp}"
        if target_dir.exists():
            counter = 1
            while True:
                candidate = (
                    TESTS_MEDIA_DIR
                    / f"{self.identifier}_{normalized_outcome}_{finish_stamp}_{counter}"
                )
                if not candidate.exists():
                    target_dir = candidate
                    break
                counter += 1

        old_dir = self.output_dir
        if old_dir.exists() and old_dir != target_dir:
            shutil.move(str(old_dir), str(target_dir))
        elif not target_dir.exists():
            target_dir.mkdir(parents=True, exist_ok=True)

        self.output_dir = target_dir
        self.screenshots = [
            (target_dir / shot.name) if shot.parent == old_dir else shot
            for shot in self.screenshots
        ]
        if self.allure_screenshot is not None and self.allure_screenshot.parent == old_dir:
            self.allure_screenshot = target_dir / self.allure_screenshot.name
        self._finalized = True
        return target_dir
