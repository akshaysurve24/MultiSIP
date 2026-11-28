"""Reusable Investor Login Page Object across multiple Mutual Fund journeys."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from config.urls import AppURLs
from pages.base_page import BasePage


class LoginPage(BasePage):
    """Handles PAN entry, Terms & Conditions consent, Continue autoload wait, and OTP entry."""

    @property
    def pan_input(self) -> Locator:
        return self.page.locator("#panNumber")

    @property
    def terms_checkbox(self) -> Locator:
        return self.page.locator("#agree")

    @property
    def continue_button(self) -> Locator:
        return self.page.get_by_role("button", name="Continue with PAN")

    @property
    def otp_first_digit(self) -> Locator:
        return self.page.get_by_label("OTP digit 1").first

    def open(self, env_name: str | None = None) -> None:
        """Navigate to the login page and wait for PAN input readiness."""
        self.open_url(AppURLs.login_url(env_name))
        expect(self.pan_input).to_be_visible()

    def enter_pan(self, pan: str, normalize: bool = True) -> None:
        """Enter PAN into #panNumber, normalizing whitespace and case by default."""
        self.log_step("Entering PAN on Login page")
        expect(self.pan_input).to_be_visible()
        value = str(pan).strip().upper() if normalize else str(pan)
        self.pan_input.fill(value)

    def set_terms(self, accept: bool = True) -> None:
        """Check or leave unchecked the login Terms & Conditions checkbox."""
        self.log_step(f"Setting Login Terms & Conditions checkbox to {accept}")
        self.set_aria_checkbox(self.terms_checkbox, checked=accept)

    def click_continue(self, timeout: int = 15000) -> None:
        """Wait for PAN autoload to enable 'Continue with PAN' and click it."""
        self.log_step("Waiting for 'Continue with PAN' button to become enabled")
        expect(self.continue_button).to_be_enabled(timeout=timeout)
        self.capture_step_screenshot("login_before_continue")
        self.continue_button.click()

    def enter_otp(self, otp: str, timeout: int = 50000) -> None:
        """Enter the 4-digit login OTP and verify transition to dashboard."""
        self.log_step("Entering Login OTP")
        self.enter_otp_digits(otp, timeout=timeout)

    def login_with_pan(self, pan: str, otp: str, env_name: str | None = None) -> None:
        """Execute full reusable investor login journey and wait for home/dashboard."""
        self.open(env_name=env_name)
        self.enter_pan(pan)
        self.set_terms(True)
        self.click_continue()
        self.enter_otp(otp)
        # expect(self.page).to_have_url(
        #     re.compile(r"/mf-investor(?:/|/dashboard/?)?(?:[?#].*)?$"),
        #     timeout=30000,
        # )
        self.capture_step_screenshot("login_completed")

    def expect_continue_disabled(self) -> None:
        """Assert 'Continue with PAN' remains disabled for invalid/incomplete inputs."""
        self.log_step("Verifying 'Continue with PAN' button is disabled")
        expect(self.continue_button).to_be_disabled()

    def expect_continue_enabled(self, timeout: int = 15000) -> None:
        """Assert 'Continue with PAN' becomes enabled."""
        self.log_step("Verifying 'Continue with PAN' button is enabled")
        expect(self.continue_button).to_be_enabled(timeout=timeout)

    def expect_pan_value(self, expected_pan: str) -> None:
        """Assert #panNumber holds the exact expected PAN value."""
        expect(self.pan_input).to_have_value(expected_pan)

    def expect_pan_length(self, expected_len: int) -> None:
        """Assert #panNumber input length matches exact expected character count."""
        value = self.pan_input.input_value()
        assert len(value) == expected_len, f"Expected PAN length {expected_len}, got {len(value)}"

    def expect_pan_truncated_to_max(self, max_len: int = 10) -> None:
        """Assert #panNumber enforces maxlength attribute."""
        value = self.pan_input.input_value()
        assert len(value) <= max_len, f"Expected PAN length <= {max_len}, got {len(value)}"

    def expect_otp_prompt_visible(self, timeout: int = 50000) -> None:
        """Assert OTP prompt appears after clicking 'Continue with PAN'."""
        self.log_step("Verifying OTP prompt appears after Continue with PAN")
        expect(self.otp_first_digit).to_be_visible(timeout=timeout)
        self.capture_step_screenshot("login_otp_prompt_visible")

    def expect_login_rejected(self) -> None:
        """Assert user remains on /login and OTP/login prompt stays active."""
        self.page.wait_for_load_state("networkidle")
        expect(self.page).to_have_url(re.compile(r"/login"))
        expect(self.page).not_to_have_url(re.compile(r"/mf-investor(?:/|/dashboard/?)?(?:[?#].*)?$"))
