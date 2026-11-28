"""BillDesk Payment Simulation Gateway Page Object."""

from __future__ import annotations

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class BilldeskSimulationPage(BasePage):
    """Handles selecting simulation outcome ('Success' / 'Failure') and submitting."""

    @property
    def status_dropdown(self) -> Locator:
        return self.page.locator("#status")

    @property
    def submit_button(self) -> Locator:
        return self.page.get_by_role("button", name="Submit")

    def expect_loaded(self, timeout: int = 25000) -> None:
        """Assert the BillDesk simulation gateway has opened."""
        self.log_step("Verifying BillDesk simulation gateway opened")
        expect(self.status_dropdown).to_be_visible(timeout=timeout)
        self.capture_step_screenshot("billdesk_gateway_opened")

    def select_status(self, status: str = "Success") -> None:
        """Choose Success or Failure from the BillDesk status dropdown."""
        self.log_step(f"Selecting BillDesk simulation status: {status}")
        expect(self.status_dropdown).to_be_visible(timeout=25000)
        self.status_dropdown.select_option(status)
        self.capture_step_screenshot(f"billdesk_status_{status.lower()}")

    def submit(self, expected_url_fragment: str = "/multi-sip/success") -> None:
        """Click Submit and wait for redirect back to portal outcome page."""
        self.log_step("Submitting BillDesk simulation")
        expect(self.submit_button).to_be_enabled(timeout=10000)
        if expected_url_fragment:
            self.submit_button.click()
            self.expect_url_contains(expected_url_fragment, timeout=25000)
        else:
            with self.page.expect_navigation(wait_until="domcontentloaded", timeout=25000):
                self.submit_button.click()

    def complete_simulation(
        self,
        status: str = "Success",
        expected_url_fragment: str = "/multi-sip/success",
    ) -> None:
        """Select simulation status and submit."""
        self.select_status(status)
        self.submit(expected_url_fragment=expected_url_fragment)
