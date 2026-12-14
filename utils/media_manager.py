"""Full-page screenshot manager for tests/ (TC_ID) and scripts/ (date/page-wise)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEDIA_ROOT = PROJECT_ROOT / "screenshots_videos"
TESTS_MEDIA_DIR = MEDIA_ROOT / "tests"
SCRIPTS_MEDIA_DIR = MEDIA_ROOT / "scripts"


def _sanitize_name(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("_") or "artifact"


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

        self.mode = mode
        self.identifier = _sanitize_name(identifier)
        self.attempt = attempt
        self.date_str = datetime.now().strftime("%Y-%m-%d")
        self.time_str = datetime.now().strftime("%H%M%S")
        self._step_counter = 0

        if self.mode == "tests":
            self.output_dir = TESTS_MEDIA_DIR / self.identifier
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
