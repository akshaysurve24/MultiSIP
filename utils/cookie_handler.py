"""Browser launch flags and automatic cookie-popup rejection/removal helpers."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from playwright.sync_api import Locator, Page

if TYPE_CHECKING:
    from utils.logger import ExecutionLogger

_COOKIE_REJECT_BTN_RE = re.compile(
    r"^(reject(\s+all)?|decline(\s+all)?|deny(\s+all)?|"
    r"only\s+necessary|necessary\s+only|use\s+necessary(\s+cookies)?|refuse(\s+all)?|Accept All)$",
    re.IGNORECASE,
)

_COOKIE_PREFER_REJECT_RE = re.compile(
    r"(reject|decline|deny|necessary|refuse|disagree|Accept All)",
    re.IGNORECASE,
)

_COOKIE_FALLBACK_BTN_RE = re.compile(
    r"(close|dismiss|got\s+it|Accept All|ok|Accept All)",
    re.IGNORECASE,
)

_COOKIE_BANNER_SELECTOR = (
    "#onetrust-banner-sdk, #CybotCookiebotDialog, "
    "[id*='cookie' i]:has(button), [class*='cookie' i]:has(button), "
    "[aria-label*='cookie' i]:has(button), "
    "[role='dialog']:has-text('cookie'), [role='alertdialog']:has-text('cookie')"
)

_KNOWN_REJECT_SELECTOR = "#onetrust-reject-all-handler, #CybotCookiebotDialogBodyButtonDecline"


def get_chromium_launch_args(headless: bool) -> list[str]:
    """Return Chromium/Edge launch flags suppressing first-run, notifications, and choice popups."""
    args: list[str] = [
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-notifications",
        "--disable-popup-blocking",
        "--disable-search-engine-choice-screen",
    ]
    if not headless:
        args.insert(0, "--start-maximized")
    return args


def _reject_button_locator(page: Page) -> Locator:
    """Return a combined locator for explicit Reject/Decline cookie-consent buttons."""
    return (
        page.locator(_KNOWN_REJECT_SELECTOR)
        .or_(page.get_by_role("button", name=_COOKIE_REJECT_BTN_RE))
        .first
    )


def _cookie_banner_locator(page: Page) -> Locator:
    """Return a locator targeting visible cookie-consent containers/dialogs."""
    return page.locator(_COOKIE_BANNER_SELECTOR).first


def _remove_banner_element(banner: Locator) -> bool:
    """Remove a blocking cookie banner from DOM if clicking its action did not dismiss it."""
    try:
        if banner.is_visible():
            banner.evaluate("el => el.remove()")
            return True
    except Exception:
        pass
    return False


def _dismiss_banner(
    banner: Locator,
    logger: ExecutionLogger | None = None,
    tc_id: str | None = None,
) -> bool:
    """Click a reject/dismiss button inside a visible cookie banner, or remove the banner."""
    try:
        if not banner.is_visible():
            return False
    except Exception:
        return False

    for btn_pattern in (_COOKIE_PREFER_REJECT_RE, _COOKIE_FALLBACK_BTN_RE):
        try:
            btn = banner.get_by_role("button", name=btn_pattern).first
            if btn.is_visible():
                btn.click(timeout=2000)
                if logger:
                    logger.step("Dismissed cookie consent popup", tc_id=tc_id)
                if not banner.is_visible():
                    return True
        except Exception:
            continue

    removed = _remove_banner_element(banner)
    if removed and logger:
        logger.step("Removed cookie consent overlay from DOM", tc_id=tc_id)
    return removed


def dismiss_cookie_popup_if_present(
    page: Page,
    logger: ExecutionLogger | None = None,
    tc_id: str | None = None,
) -> bool:
    """Immediately reject or remove a visible cookie popup without waiting if absent."""
    reject_btn = _reject_button_locator(page)
    try:
        if reject_btn.is_visible():
            reject_btn.click(timeout=2000)
            if logger:
                logger.step("Rejected cookie consent popup", tc_id=tc_id)
            return True
    except Exception:
        pass

    return _dismiss_banner(_cookie_banner_locator(page), logger=logger, tc_id=tc_id)


def register_cookie_popup_handler(
    page: Page,
    logger: ExecutionLogger | None = None,
    tc_id: str | None = None,
) -> None:
    """Register Playwright locator handlers to reject/remove cookie popups before test actions."""

    def _on_reject_button(btn: Locator) -> None:
        try:
            btn.click(timeout=2000)
            if logger:
                logger.step("Rejected cookie consent popup", tc_id=tc_id)
        except Exception:
            pass

    def _on_cookie_banner(banner: Locator) -> None:
        _dismiss_banner(banner, logger=logger, tc_id=tc_id)

    page.add_locator_handler(
        _reject_button_locator(page),
        _on_reject_button,
        no_wait_after=True,
        times=3,
    )
    page.add_locator_handler(
        _cookie_banner_locator(page),
        _on_cookie_banner,
        no_wait_after=True,
        times=3,
    )
