"""Multi-SIP Payment Preview Page Object (ROTM / Bank Mandate)."""

from __future__ import annotations

import re
from typing import Callable

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class MultiSipPaymentPage(BasePage):
    """Handles New One-Time Mandate expansion, bank selection, amount input, and Proceed."""

    @property
    def outer_mandate_section(self) -> Locator:
        return self.page.get_by_text("One Time Mandate", exact=True).first

    @property
    def inner_mandate_section(self) -> Locator:
        return self.page.get_by_text("Quick and easy SIP payments", exact=True).first

    @property
    def mandate_amount_input(self) -> Locator:
        return self.page.locator("input[inputmode='numeric'][maxlength='7']").first

    @property
    def proceed_button(self) -> Locator:
        return self.page.get_by_role("button", name=re.compile(r"Proceed", re.I)).first

    def expand_new_one_time_mandate(self, timeout: int = 15000) -> None:
        """Expand outer One Time Mandate accordion if not already expanded."""
        self.log_step("Expanding outter One Time Mandate (ROTM)")
        if self.inner_mandate_section.is_visible():
            return
        outer = self.outer_mandate_section
        expect(outer).to_be_visible(timeout=timeout)
        outer.scroll_into_view_if_needed()
        outer.click()

    def expand_new_one_time_mandate_inner(self, timeout: int = 15000) -> None:
        """Expand inner New One-Time Mandate section."""
        self.log_step("Expanding inner New One-Time Mandate (ROTM)")
        inner = self.inner_mandate_section
        expect(inner).to_be_visible(timeout=timeout)
        inner.scroll_into_view_if_needed()
        inner.click()

    def _select_bank_once(self, bank_name: str, timeout: int = 10000) -> None:
        """Wait for the bank button to appear and click it once."""
        self.log_step(f"Selecting mandate bank: {bank_name}")
        bank_btn = self.page.get_by_role("button", name=re.compile(re.escape(bank_name), re.I)).first
        expect(bank_btn).to_be_visible(timeout=timeout)
        bank_btn.scroll_into_view_if_needed()
        bank_btn.click()

    def _expand_and_select_bank_once(
        self,
        bank_name: str | None = None,
        inner_timeout: int = 15000,
        bank_timeout: int = 10000,
    ) -> None:
        """Run one attempt from outer ROTM expansion through optional bank selection."""
        self.expand_new_one_time_mandate()
        self.expand_new_one_time_mandate_inner(timeout=inner_timeout)
        if bank_name:
            self._select_bank_once(bank_name, timeout=bank_timeout)

    def _retry_rotm_flow(
        self,
        initial_step: Callable[[], None],
        retry_step: Callable[[], None],
        retries: int,
        context_label: str,
    ) -> None:
        """Execute an initial ROTM step and retry from expand_new_one_time_mandate() on failure."""
        max_attempts = max(1, retries + 1)
        for attempt in range(max_attempts):
            try:
                if attempt == 0:
                    initial_step()
                else:
                    self.log_step(
                        f"{context_label} not reached/visible; retrying from "
                        f"expand_new_one_time_mandate() ({attempt}/{retries})"
                    )
                    retry_step()
                return
            except Exception as exc:
                if attempt >= max_attempts - 1:
                    raise
                if self.logger:
                    self.logger.warn(
                        f"{context_label} attempt {attempt + 1} failed ({type(exc).__name__}); retrying",
                        tc_id=self.tc_id,
                    )

    def select_bank(
        self,
        bank_name: str = "STATE BANK OF INDIA",
        retries: int = 2,
        timeout: int = 10000,
    ) -> None:
        """Select the bank entry from the mandate dropdown, retrying from ROTM expansion on failure."""
        self._retry_rotm_flow(
            initial_step=lambda: self._select_bank_once(bank_name, timeout=timeout),
            retry_step=lambda: self._expand_and_select_bank_once(bank_name, bank_timeout=timeout),
            retries=retries,
            context_label=f"select_bank({bank_name})",
        )

    def _resolve_mandate_amount_field(self) -> Locator:
        """Return the visible numeric mandate amount input."""
        field = self.mandate_amount_input
        if not field.is_visible():
            field = self.page.locator("input[inputmode='numeric']").last
        expect(field).to_be_visible(timeout=10000)
        return field

    def enter_mandate_amount(self, amount: str) -> None:
        """Enter the mandate maximum amount."""
        self.log_step(f"Entering mandate amount: {amount}")
        field = self._resolve_mandate_amount_field()
        field.fill(str(amount))
        self.capture_step_screenshot("payment_mandate_filled")

    def configure_rotm_mandate(
        self,
        bank_name: str | None = None,
        mandate_amount: str | None = None,
        retries: int = 2,
    ) -> None:
        """Expand ROTM and optionally select bank (with retry from outer expand) and enter mandate amount."""
        self._retry_rotm_flow(
            initial_step=lambda: self._expand_and_select_bank_once(bank_name),
            retry_step=lambda: self._expand_and_select_bank_once(bank_name),
            retries=retries,
            context_label=f"configure_rotm_mandate({bank_name or 'no_bank'})",
        )
        if mandate_amount is not None:
            self.enter_mandate_amount(mandate_amount)

    def click_proceed(self) -> None:
        """Click the Proceed button to launch BillDesk simulation gateway."""
        self.log_step("Clicking Proceed to payment")
        expect(self.proceed_button).to_be_enabled(timeout=10000)
        self.capture_step_screenshot("payment_before_proceed")
        self.proceed_button.click()

    def expect_proceed_enabled(self, timeout: int = 10000) -> None:
        """Assert 'Proceed' button is enabled on the Payment Preview page."""
        self.log_step("Verifying 'Proceed' button is enabled")
        expect(self.proceed_button).to_be_enabled(timeout=timeout)

    def expect_mandate_amount_truncated_to_max(self, max_len: int = 7) -> None:
        """Assert numeric mandate amount input enforces maxlength attribute."""
        value = self._resolve_mandate_amount_field().input_value()
        assert len(value) <= max_len, f"Expected mandate amount length <= {max_len}, got {len(value)}"

    def expect_proceed_disabled_or_validation(self) -> None:
        """Assert invalid mandate amount blocks progression away from payment page."""
        if self.proceed_button.is_disabled():
            expect(self.proceed_button).to_be_disabled()
        else:
            self.proceed_button.click()
            self.expect_url_contains("/multi-sip/payment", timeout=5000)
