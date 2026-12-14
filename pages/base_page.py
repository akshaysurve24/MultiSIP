"""Shared base page object providing logging, screenshots, and reusable UI widgets."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from playwright.sync_api import Locator, Page, expect

from utils.cookie_handler import dismiss_cookie_popup_if_present

if TYPE_CHECKING:
    from utils.logger import ExecutionLogger
    from utils.media_manager import MediaManager


class BasePage:
    """Base class for domain page objects using Playwright inbuilt locators and expect()."""

    def __init__(
        self,
        page: Page,
        logger: ExecutionLogger | None = None,
        media: MediaManager | None = None,
        tc_id: str | None = None,
    ) -> None:
        self.page = page
        self.logger = logger
        self.media = media
        self.tc_id = tc_id

    def log_step(self, message: str) -> None:
        """Record an execution step in the step logger when attached."""
        if self.logger:
            self.logger.step(message, tc_id=self.tc_id)

    def capture_step_screenshot(self, label: str, mark_for_allure: bool = False) -> Path | None:
        """Capture a full-page screenshot via MediaManager if available."""
        if self.media:
            return self.media.capture_screenshot(
                self.page,
                step_name=label,
                mark_for_allure=mark_for_allure,
            )
        return None

    def open_url(self, url: str) -> None:
        """Navigate directly to a target URL and reject/remove any visible cookie popup."""
        self.log_step(f"Navigating to {url}")
        self.page.goto(url, wait_until="domcontentloaded")
        dismiss_cookie_popup_if_present(self.page, logger=self.logger, tc_id=self.tc_id)

    def expect_url_contains(self, fragment: str, timeout: int = 20000) -> None:
        """Assert using web-first expect() that the active page URL contains fragment."""
        expect(self.page).to_have_url(re.compile(re.escape(fragment)), timeout=timeout)

    def set_aria_checkbox(self, checkbox: Locator, checked: bool = True) -> None:
        """Toggle a Radix/ARIA checkbox only when its checked state differs from target."""
        expect(checkbox).to_be_visible()
        checkbox.scroll_into_view_if_needed()
        current_aria = checkbox.get_attribute("aria-checked")
        current_data = checkbox.get_attribute("data-state")
        is_checked = current_aria == "true" or current_data == "checked"

        if is_checked != checked:
            checkbox.click()
            expected_aria = "true" if checked else "false"
            expect(checkbox).to_have_attribute("aria-checked", expected_aria)

    def enter_otp_digits(self, otp: str, timeout: int = 45000) -> None:
        """Fill the 4-digit OTP input widget shared across Login and DIY confirmation modals."""
        digits = str(otp).strip()
        if not digits:
            raise ValueError("OTP cannot be empty when entering OTP digits.")

        first_digit = self.page.get_by_label("OTP digit 1").first
        expect(first_digit).to_be_visible(timeout=timeout)

        for index, char in enumerate(digits[:4], start=1):
            digit_input = self.page.get_by_label(f"OTP digit {index}").first
            expect(digit_input).to_be_visible()
            digit_input.fill(char)

        self.capture_step_screenshot("otp_entered")
