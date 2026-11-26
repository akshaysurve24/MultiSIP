"""Multi-SIP Landing Page Object."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class MultiSipLandingPage(BasePage):
    """Handles 'Invest now' CTA and selecting 'Do it yourself' flow."""

    @property
    def invest_now_button(self) -> Locator:
        return self.page.get_by_role("button", name="Invest now").first

    @property
    def do_it_yourself_heading(self) -> Locator:
        return self.page.get_by_role("heading", name="Do it yourself").first

    def click_invest_now(self) -> None:
        """Click the 'Invest now' button on the Multi-SIP landing page."""
        self.log_step("Clicking 'Invest now' on Multi-SIP landing page")
        expect(self.invest_now_button).to_be_visible(timeout=15000)
        self.capture_step_screenshot("multisip_landing")
        self.invest_now_button.click()

    def click_do_it_yourself(self) -> None:
        """Select 'Do it yourself' and wait for /multi-sip/diy."""
        self.log_step("Selecting 'Do it yourself'")
        expect(self.do_it_yourself_heading).to_be_visible(timeout=15000)
        self.capture_step_screenshot("multisip_choose_diy")
        self.do_it_yourself_heading.click()
        self.expect_url_contains("/multi-sip/diy", timeout=20000)

    def proceed_to_diy(self) -> None:
        """Navigate from Multi-SIP landing page into the DIY configuration page."""
        self.click_invest_now()
        self.click_do_it_yourself()
