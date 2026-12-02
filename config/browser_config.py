"""JSON-driven browser configuration, parsing, and session-level browser pool."""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import Browser, Playwright

SUPPORTED_BROWSERS: tuple[str, ...] = ("chrome", "edge")
BROWSER_DISPLAY_NAMES: dict[str, str] = {
    "chrome": "Chrome",
    "edge": "Edge",
}
_BROWSER_ALIASES: dict[str, str] = {
    "chrome": "chrome",
    "chromium": "chrome",
    "edge": "edge",
    "msedge": "edge",
}


def normalize_browser_mode(raw_mode: str | None) -> str:
    """Validate and normalize CLI/env browser mode ('json', 'chrome', or 'edge')."""
    cleaned = (raw_mode or "json").strip().lower()
    if cleaned == "json":
        return "json"
    if cleaned in _BROWSER_ALIASES:
        return _BROWSER_ALIASES[cleaned]
    valid = "json, chrome, chromium, edge, msedge"
    raise ValueError(f"Unsupported browser option '{raw_mode}'. Valid options: {valid}.")


def get_browser_display_name(browser_name: str) -> str:
    """Return human-readable browser name ('Chrome' or 'Edge') for logs and Allure."""
    cleaned = str(browser_name).strip().lower()
    canonical = _BROWSER_ALIASES.get(cleaned, cleaned)
    return BROWSER_DISPLAY_NAMES.get(canonical, str(browser_name).title())


def _expand_browser_token(token: Any, tc_id: str | None = None) -> list[str]:
    """Normalize a single browser token into canonical list ('chrome'/'edge')."""
    if not isinstance(token, str):
        raise ValueError(
            f"Unsupported browser entry {token!r} for test case '{tc_id or 'unknown'}'. "
            "Expected 'chromium', 'chrome', 'edge', 'msedge', or 'both'."
        )
    cleaned = token.strip().lower()
    if cleaned in {"both", "all"}:
        return list(SUPPORTED_BROWSERS)
    if cleaned in _BROWSER_ALIASES:
        return [_BROWSER_ALIASES[cleaned]]
    raise ValueError(
        f"Unsupported browser '{token}' for test case '{tc_id or 'unknown'}'. "
        "Valid values: 'chromium', 'chrome', 'edge', 'msedge', 'both', or ['chromium', 'edge']."
    )


def parse_case_browsers(
    raw_browser: Any,
    default: str = "chrome",
    tc_id: str | None = None,
) -> list[str]:
    """Parse a JSON test case's 'browser' field into deduplicated canonical browser names."""
    if raw_browser is None:
        return [default]

    tokens: list[Any]
    if isinstance(raw_browser, str):
        cleaned = raw_browser.strip()
        if not cleaned:
            return [default]
        if "," in cleaned:
            tokens = [part.strip() for part in cleaned.split(",") if part.strip()]
        else:
            tokens = [cleaned]
    elif isinstance(raw_browser, (list, tuple)):
        if not raw_browser:
            raise ValueError(
                f"Browser list cannot be empty for test case '{tc_id or 'unknown'}'."
            )
        tokens = list(raw_browser)
    else:
        raise ValueError(
            f"Unsupported browser value {raw_browser!r} for test case '{tc_id or 'unknown'}'. "
            "Expected 'chromium', 'edge', 'both', or a list of browsers."
        )

    resolved: list[str] = []
    for token in tokens:
        for browser in _expand_browser_token(token, tc_id=tc_id):
            if browser not in resolved:
                resolved.append(browser)

    return resolved or [default]


def resolve_item_browser(item: pytest.Item, mode: str = "json") -> str:
    """Resolve the concrete browser ('chrome' or 'edge') for a pytest test item."""
    normalized_mode = normalize_browser_mode(mode)
    if normalized_mode in {"chrome", "edge"}:
        return normalized_mode

    callspec = getattr(item, "callspec", None)
    if callspec is not None and isinstance(getattr(callspec, "params", None), dict):
        test_case = callspec.params.get("test_case")
        if isinstance(test_case, dict):
            if "_target_browser" in test_case:
                target = str(test_case["_target_browser"]).strip().lower()
                if target in _BROWSER_ALIASES:
                    return _BROWSER_ALIASES[target]
            if "browser" in test_case:
                tc_id = str(test_case.get("tc_id") or item.name)
                return parse_case_browsers(test_case["browser"], tc_id=tc_id)[0]

    return "chrome"


class BrowserPool:
    """Session-scoped lazy Playwright browser pool reusing Chrome and Edge per worker."""

    def __init__(
        self,
        playwright: Playwright,
        headless: bool,
        slow_mo: int = 0,
        chrome_channel: str | None = None,
    ) -> None:
        self._playwright = playwright
        self._headless = headless
        self._slow_mo = slow_mo
        self._chrome_channel = chrome_channel
        self._browsers: dict[str, Browser] = {}

    def _build_launch_kwargs(self, browser_name: str) -> dict[str, Any]:
        """Build Playwright launch arguments for Chrome (Chromium) or Microsoft Edge."""
        launch_args = ["--start-maximized"] if not self._headless else []
        kwargs: dict[str, Any] = {
            "headless": self._headless,
            "slow_mo": self._slow_mo,
            "args": launch_args,
        }
        if browser_name == "edge":
            kwargs["channel"] = "msedge"
        elif browser_name == "chrome" and self._chrome_channel:
            kwargs["channel"] = self._chrome_channel
        return kwargs

    def get_browser(self, browser_name: str) -> Browser:
        """Return a connected Browser for 'chrome' or 'edge', launching lazily once."""
        normalized = normalize_browser_mode(browser_name)
        if normalized not in {"chrome", "edge"}:
            raise ValueError(
                f"Expected concrete browser 'chrome' or 'edge', got '{browser_name}'."
            )

        existing = self._browsers.get(normalized)
        if existing is not None and existing.is_connected():
            return existing

        launch_kwargs = self._build_launch_kwargs(normalized)
        try:
            launched = self._playwright.chromium.launch(**launch_kwargs)
        except Exception as exc:
            display = get_browser_display_name(normalized)
            hint = (
                "Ensure Microsoft Edge is installed or run 'playwright install msedge', "
                "or pass '--run-browser=chrome' for Chrome-only execution."
                if normalized == "edge"
                else "Run 'playwright install chromium' to install the Chromium browser binary."
            )
            raise RuntimeError(
                f"Failed to launch {display} browser (headless={self._headless}). {hint}"
            ) from exc

        self._browsers[normalized] = launched
        return launched

    def close_all(self) -> None:
        """Close all launched browser instances safely on session teardown."""
        for browser in list(self._browsers.values()):
            try:
                if browser.is_connected():
                    browser.close()
            except Exception:
                pass
        self._browsers.clear()
