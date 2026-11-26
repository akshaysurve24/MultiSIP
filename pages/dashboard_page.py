"""Investor Dashboard Page Object for popup handling and Transact -> Multi SIP navigation."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class DashboardPage(BasePage):
    """Handles regulatory nominee popup dismissal, Transact menu, and Multi SIP launch."""

    @property
    def dismiss_nominee_button(self) -> Locator:
        return self.page.get_by_role("button", name="I don't want to add a nominee")

    @property
    def transact_button(self) -> Locator:
        return self.page.get_by_role("button", name="Transact").first

    @property
    def multi_sip_menuitem(self) -> Locator:
        return self.page.get_by_role("menuitem", name="Multi SIP")

    def dismiss_nominee_popup_if_present(self, timeout: int = 8000) -> None:
        """Dismiss the nominee regulatory popup if shown after login."""
        self.log_step("Checking for nominee regulatory popup")
        try:
            self.dismiss_nominee_button.wait_for(state="visible", timeout=timeout)
            self.capture_step_screenshot("dashboard_nominee_popup")
            self.dismiss_nominee_button.click()
            expect(self.dismiss_nominee_button).to_be_hidden(timeout=5000)
        except Exception:
            self.log_step("Nominee regulatory popup not displayed; continuing")

    def click_transact(self) -> None:
        """Open the Transact action dialog/menu."""
        self.log_step("Clicking Transact button")
        expect(self.transact_button).to_be_enabled(timeout=15000)
        self.transact_button.click()

    def click_multi_sip(self) -> None:
        """Select Multi SIP from the Transact menu and wait for /multi-sip landing page."""
        self.log_step("Clicking Multi SIP option")
        target = self.multi_sip_menuitem
        if not target.is_visible():
            target = self.page.get_by_role("button", name="Multi SIP").first
        expect(target).to_be_visible(timeout=10000)
        self.capture_step_screenshot("dashboard_transact_menu")
        target.click()
        self.expect_url_contains("/multi-sip", timeout=20000)

    def navigate_to_multisip(self) -> None:
        """Dismiss nominee modal if present and open Multi SIP via Transact menu."""
        self.dismiss_nominee_popup_if_present()
        self.click_transact()
        self.click_multi_sip()
        self.capture_step_screenshot("dashboard_navigated_multisip")
