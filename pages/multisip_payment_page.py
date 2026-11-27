"""Multi-SIP Payment Preview Page Object (ROTM / Bank Mandate)."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class MultiSipPaymentPage(BasePage):
    """Handles New One-Time Mandate expansion, bank selection, amount input, and Proceed."""

    @property
    def outer_otm_accordion(self) -> Locator:
        return self.page.locator("button[data-radix-collection-item]").filter(
            has_text=re.compile(r"One Time Mandate", re.I)
        ).first

    @property
    def rotm_accordion(self) -> Locator:
        return self.page.locator("button[data-radix-collection-item]").filter(
            has_text=re.compile(r"New One-Time Mandate", re.I)
        ).first

    @property
    def rotm_button_fallback(self) -> Locator:
        return self.page.get_by_role(
            "button", name=re.compile(r"New One-Time Mandate|One Time Mandate", re.I)
        ).first

    @property
    def mandate_amount_input(self) -> Locator:
        return self.page.locator("input[inputmode='numeric'][maxlength='7']").first

    @property
    def proceed_button(self) -> Locator:
        return self.page.get_by_role("button", name=re.compile(r"Proceed", re.I)).first

    def expand_new_one_time_mandate(self) -> None:
        """Expand outer One Time Mandate (if present) and New One-Time Mandate (ROTM) accordion."""
        self.log_step("Expanding New One-Time Mandate (ROTM)")
        if self.outer_otm_accordion.count() > 0 and self.outer_otm_accordion.is_visible():
            if self.outer_otm_accordion.get_attribute("aria-expanded") != "true":
                self.outer_otm_accordion.click()

    
        accordion = self.rotm_accordion if self.rotm_accordion.count() > 0 else self.rotm_button_fallback
        expect(accordion).to_be_visible(timeout=15000)
        if accordion.get_attribute("aria-expanded") != "true":
         accordion.click()

    def expand_new_one_time_mandate_inner(self):
        self.page.get_by_text("New One-Time Mandate", exact=True
        ).click()

    def select_bank(self, bank_name: str = "STATE BANK OF INDIA") -> None:
        """Select the bank entry from the mandate bank dropdown."""
        self.log_step(f"Selecting mandate bank: {bank_name}")
        bank_btn = self.page.get_by_role("button", name=re.compile(re.escape(bank_name), re.I)).first
        expect(bank_btn).to_be_visible(timeout=10000)
        bank_btn.click()

    def enter_mandate_amount(self, amount: str) -> None:
        """Enter the mandate maximum amount."""
        self.log_step(f"Entering mandate amount: {amount}")
        field = self.mandate_amount_input
        if not field.is_visible():
            field = self.page.locator("input[inputmode='numeric']").last
        expect(field).to_be_visible(timeout=10000)
        field.fill(str(amount))
        self.capture_step_screenshot("payment_mandate_filled")

    def click_proceed(self) -> None:
        """Click the Proceed button to launch BillDesk simulation gateway."""
        self.log_step("Clicking Proceed to payment")
        expect(self.proceed_button).to_be_enabled(timeout=10000)
        self.capture_step_screenshot("payment_before_proceed")
        self.proceed_button.click()

    def expect_proceed_disabled_or_validation(self) -> None:
        """Assert invalid mandate amount blocks progression away from payment page."""
        if self.proceed_button.is_disabled():
            expect(self.proceed_button).to_be_disabled()
        else:
            self.proceed_button.click()
            self.expect_url_contains("/multi-sip/payment", timeout=5000)
