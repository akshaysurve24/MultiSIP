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

    def _bank_button(self, bank_name: str) -> Locator:
        """Return the locator for the bank selection button inside ROTM."""
        return self.page.get_by_role("button", name=re.compile(re.escape(bank_name), re.I)).first

    def _is_numeric_mandate_visible(self) -> bool:
        """Return True when a numeric mandate amount input is already visible."""
        return (
            self.mandate_amount_input.is_visible()
            or self.page.locator("input[inputmode='numeric']").last.is_visible()
        )

    @staticmethod
    def _is_trigger_expanded(trigger: Locator) -> bool:
        """Return True if trigger or its closest button role ancestor is marked expanded."""
        button = trigger.locator(
            "xpath=ancestor-or-self::button[1] | ancestor-or-self::*[@role='button'][1]"
        ).first
        for candidate in (trigger, button):
            try:
                if candidate.count() == 0:
                    continue
                if (
                    candidate.get_attribute("aria-expanded") == "true"
                    or candidate.get_attribute("data-state") == "open"
                ):
                    return True
            except Exception:
                continue
        return False

    def _wait_for_rotm_container(self, timeout: int = 15000) -> None:
        """Wait for the Payment Preview ROTM container (collapsed or expanded) to render."""
        container = (
            self.outer_mandate_section.or_(self.inner_mandate_section)
            .or_(self.mandate_amount_input)
            .first
        )
        expect(container).to_be_visible(timeout=timeout)

    def _is_outer_mandate_expanded(self) -> bool:
        """Return True if the outer One Time Mandate accordion is already expanded."""
        return (
            self.inner_mandate_section.is_visible()
            or self._is_numeric_mandate_visible()
            or self._is_trigger_expanded(self.outer_mandate_section)
        )

    def _is_inner_mandate_expanded(self, bank_name: str | None = None) -> bool:
        """Return True if the inner New One-Time Mandate form is already expanded."""
        if self._is_numeric_mandate_visible() or self._is_trigger_expanded(self.inner_mandate_section):
            return True
        return bool(bank_name and self._bank_button(bank_name).is_visible())

    def _run_with_retries(
        self,
        initial_step: Callable[[], None],
        retry_step: Callable[[], None],
        retries: int,
        context_label: str,
        retry_message: Callable[[int], str] | None = None,
    ) -> None:
        """Execute an initial step and retry up to `retries` times on failure."""
        max_attempts = max(1, retries + 1)
        for attempt in range(max_attempts):
            try:
                if attempt == 0:
                    initial_step()
                else:
                    message = (
                        retry_message(attempt)
                        if retry_message is not None
                        else (
                            f"{context_label} not reached/visible; retrying from "
                            f"expand_new_one_time_mandate() ({attempt}/{retries})"
                        )
                    )
                    self.log_step(message)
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

    def _expand_accordion_section(
        self,
        *,
        trigger: Locator,
        is_expanded: Callable[[], bool],
        expand_label: str,
        skip_label: str,
        retry_context: str,
        verify_locator: Locator | None = None,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 5000,
    ) -> bool:
        """Skip clicking when already expanded; otherwise click with verification and retries."""
        if is_expanded():
            self.log_step(skip_label)
            return False

        def _click_and_verify() -> None:
            # Re-check right before clicking so late async rendering does not toggle open state closed.
            if is_expanded():
                return
            expect(trigger).to_be_visible(timeout=timeout)
            trigger.scroll_into_view_if_needed()
            trigger.click()
            if verify_locator is not None:
                expect(verify_locator).to_be_visible(timeout=verify_timeout)

        def _initial_expand() -> None:
            self.log_step(expand_label)
            _click_and_verify()

        self._run_with_retries(
            initial_step=_initial_expand,
            retry_step=_click_and_verify,
            retries=retries,
            context_label=retry_context,
            retry_message=lambda attempt: f"{expand_label} not expanded; retrying ({attempt}/{retries})",
        )
        return True

    def expand_new_one_time_mandate(
        self,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 8000,
    ) -> bool:
        """Skip if outer One Time Mandate is already expanded; otherwise expand with retry logic."""
        self._wait_for_rotm_container(timeout=timeout)
        return self._expand_accordion_section(
            trigger=self.outer_mandate_section,
            is_expanded=self._is_outer_mandate_expanded,
            expand_label="Expanding outer One Time Mandate (ROTM)",
            skip_label="One Time Mandate (ROTM) already expanded; skipping",
            retry_context="expand_new_one_time_mandate",
            verify_locator=self.inner_mandate_section.or_(self.mandate_amount_input).first,
            timeout=timeout,
            retries=retries,
            verify_timeout=verify_timeout,
        )

    def expand_new_one_time_mandate_inner(
        self,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 10000,
        bank_name: str | None = None,
    ) -> bool:
        """Skip if inner New One-Time Mandate is already expanded; otherwise expand with retry logic."""
        expect(self.inner_mandate_section.or_(self.mandate_amount_input).first).to_be_visible(
            timeout=timeout
        )
        verify_target = (
            self._bank_button(bank_name).or_(self.mandate_amount_input).first if bank_name else None
        )
        return self._expand_accordion_section(
            trigger=self.inner_mandate_section,
            is_expanded=lambda: self._is_inner_mandate_expanded(bank_name=bank_name),
            expand_label="Expanding inner New One-Time Mandate (ROTM)",
            skip_label="Inner New One-Time Mandate (ROTM) already expanded; skipping",
            retry_context="expand_new_one_time_mandate_inner",
            verify_locator=verify_target,
            timeout=timeout,
            retries=retries,
            verify_timeout=verify_timeout,
        )

    def _select_bank_once(self, bank_name: str, timeout: int = 10000) -> None:
        """Wait for the bank button to appear and click it once."""
        self.log_step(f"Selecting mandate bank: {bank_name}")
        bank_btn = self._bank_button(bank_name)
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
        # Inner retry count stays 0 here because _retry_rotm_flow owns outer retries.
        self.expand_new_one_time_mandate(retries=0)
        self.expand_new_one_time_mandate_inner(
            timeout=inner_timeout,
            retries=0,
            verify_timeout=bank_timeout,
            bank_name=bank_name,
        )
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
        self._run_with_retries(
            initial_step=initial_step,
            retry_step=retry_step,
            retries=retries,
            context_label=context_label,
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
