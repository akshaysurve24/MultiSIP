"""Multi-SIP Order Success Page Object."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class MultiSipSuccessPage(BasePage):
    """Handles success verification, 'Track Status', and 'Back to Home' actions."""

    @property
    def track_status_button(self) -> Locator:
        return self.page.get_by_role("button", name="Track Status").first

    @property
    def track_popup_close(self) -> Locator:
        return self.page.get_by_role("button", name="Close dialog").first

    @property
    def back_to_home_button(self) -> Locator:
        return self.page.get_by_role("button", name="Back to Home").first

    def verify_success_page(self) -> None:
        """Assert Multi-SIP success URL and primary action buttons are visible."""
        self.expect_url_contains("/multi-sip/success", timeout=20000)
        expect(self.track_status_button).to_be_visible(timeout=15000)
        self.capture_step_screenshot("multisip_success_page")

    def click_track_status(self) -> None:
        """Click 'Track Status' button on the success page."""
        self.log_step("Clicking 'Track Status'")
        expect(self.track_status_button).to_be_enabled(timeout=15000)
        self.track_status_button.click()
        self.capture_step_screenshot("multisip_track_status")

    def close_track_status(self) -> None:
        """Click 'close Track Status popup' button on the success page."""
        self.log_step("closing 'Track Status popup'")
        expect(self.track_popup_close).to_be_enabled(timeout=15000)
        self.track_popup_close.click()
        self.capture_step_screenshot("track_status_popup_close")

    def click_back_to_home(self) -> None:
        """Click 'Back to Home' button to complete the journey."""
        self.log_step("Clicking 'Back to Home'")
        expect(self.back_to_home_button).to_be_enabled(timeout=15000)
        self.back_to_home_button.click()
        self.capture_step_screenshot("multisip_back_to_home")
