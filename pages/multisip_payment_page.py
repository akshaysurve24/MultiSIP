"""Multi-SIP Payment Preview Page Object (ROTM / UPI Autopay / Biller Mandate)."""

from __future__ import annotations

import re
from typing import Callable

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage


class MultiSipPaymentPage(BasePage):
    """Handles ROTM / UPI Autopay / Biller mandate expansion, bank selection, amount input, Proceed, and QR wait."""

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

    @property
    def upi_autopay_button(self) -> Locator:
        exact_btn = self.page.get_by_role("button", name="UPI Autopay", exact=True).first
        text_btn = (
            self.page.locator("button")
            .filter(has=self.page.get_by_text("UPI Autopay", exact=True))
            .first
        )
        return exact_btn.or_(text_btn).first

    @property
    def new_upi_autopay_button(self) -> Locator:
        exact_btn = self.page.get_by_role("button", name="New UPI autopay", exact=True).first
        exact_text_btn = (
            self.page.locator("button")
            .filter(has=self.page.get_by_text("New UPI autopay", exact=True))
            .first
        )
        ci_text = self.page.get_by_text(re.compile(r"^\s*New\s+UPI\s+autopay\s*$", re.I)).first
        return exact_btn.or_(exact_text_btn).or_(ci_text).first

    @property
    def upi_select_bank_label(self) -> Locator:
        return self.page.get_by_text("Select Bank Account", exact=True).first

    @property
    def biller_button(self) -> Locator:
        pattern = re.compile(r"\bBiller\b", re.I)
        exact_btn = self.page.get_by_role("button", name=pattern).first
        text_btn = self.page.locator("button").filter(has_text=pattern).first
        text_match = self.page.get_by_text(pattern).first
        return exact_btn.or_(text_btn).or_(text_match).first

    @property
    def upi_qr_indicator(self) -> Locator:
        qr_text = self.page.get_by_text(
            re.compile(
                r"(?:Scan.*QR|UPI\s*QR|QR\s*Code|Pay\s*(?:using|with|via)\s*UPI|Approve.*UPI|\b\d{1,2}:\d{2}\b)",
                re.I,
            )
        )
        qr_media = self.page.locator(
            "canvas, img[src*='qr' i], img[alt*='qr' i], [aria-label*='qr' i]"
        )
        return qr_text.or_(qr_media).first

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

    def _resolve_proceed_button(self) -> Locator:
        """Return the visible Proceed button labeled for payment submission."""
        labeled_visible = self.page.locator("button[aria-label='Proceed to payment']:visible")
        labeled_role = self.page.get_by_role("button", name="Proceed to payment")
        return labeled_visible.or_(labeled_role).or_(self.proceed_button).last

    def expect_proceed_disabled(self, timeout: int = 10000) -> None:
        """Assert 'Proceed' button is disabled without triggering submission."""
        self.log_step("Verifying 'Proceed' button is disabled")
        expect(self._resolve_proceed_button()).to_be_disabled(timeout=timeout)

    def expect_proceed_disabled_or_validation(self) -> None:
        """Assert invalid mandate amount blocks progression away from payment page."""
        proceed_btn = self._resolve_proceed_button()
        if proceed_btn.is_disabled():
            expect(proceed_btn).to_be_disabled()
        else:
            proceed_btn.click()
            self.expect_url_contains("/multi-sip/payment", timeout=5000)

    def _wait_for_upi_container(self, timeout: int = 15000) -> None:
        """Wait for the Payment Preview UPI Autopay section (collapsed or expanded) to render."""
        container = (
            self.upi_autopay_button.or_(self.new_upi_autopay_button)
            .or_(self.upi_select_bank_label)
            .first
        )
        expect(container).to_be_visible(timeout=timeout)

    def _is_upi_outer_expanded(self) -> bool:
        """Return True when the outer UPI Autopay section is already expanded."""
        return (
            self.new_upi_autopay_button.is_visible()
            or self.upi_select_bank_label.is_visible()
            or self._is_trigger_expanded(self.upi_autopay_button)
        )

    def _is_upi_inner_expanded(self) -> bool:
        """Return True when the inner New UPI autopay section is already expanded."""
        return (
            self.upi_select_bank_label.is_visible()
            or self._is_trigger_expanded(self.new_upi_autopay_button)
        )

    def _resolve_upi_select_bank_trigger(self) -> Locator:
        """Return the interactive wrapper around the pointer-events-none Select Bank Account label."""
        label = self.upi_select_bank_label
        interactive = label.locator(
            "xpath=ancestor::button[1] | ancestor::*[@role='button' or @role='combobox'][1]"
        ).first
        if interactive.count() > 0 and interactive.is_visible():
            return interactive
        for role_name in ("combobox", "button"):
            role_match = self.page.get_by_role(
                role_name, name=re.compile(r"Select Bank Account", re.I)
            ).first
            if role_match.count() > 0 and role_match.is_visible():
                return role_match
        return label.locator("xpath=..").first

    def _popup_bank_match(self, popup: Locator, bank_name: str) -> Locator:
        """Return a locator matching bank_name within a dialog/listbox popup."""
        pattern = re.compile(re.escape(bank_name), re.I)
        return (
            popup.get_by_role("button", name=pattern)
            .or_(popup.get_by_role("option", name=pattern))
            .or_(popup.get_by_text(pattern))
        )

    def _open_popup_bank_option(self, bank_name: str) -> Locator:
        """Return a locator matching bank_name inside an open dialog/listbox popup, else visible buttons."""
        pattern = re.compile(re.escape(bank_name), re.I)
        popup = self.page.locator("[role='dialog']:visible, [role='listbox']:visible").last
        if popup.count() > 0:
            return self._popup_bank_match(popup, bank_name).first
        return self.page.locator("button:visible").filter(has_text=pattern).last

    def _upi_bank_option(self, bank_name: str) -> Locator:
        """Return a web-first locator matching bank_name in an open popup list or visible buttons."""
        pattern = re.compile(re.escape(bank_name), re.I)
        popup = self.page.locator("[role='dialog']:visible, [role='listbox']:visible").last
        popup_option = self._popup_bank_match(popup, bank_name)
        visible_button = self.page.locator("button:visible").filter(has_text=pattern)
        return popup_option.or_(visible_button).last

    def _resolve_upi_proceed_button(self) -> Locator:
        """Return the visible Proceed button labeled for UPI Autopay payment submission."""
        return self._resolve_proceed_button()

    def expand_upi_autopay(
        self,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 3000,
    ) -> bool:
        """Click 'UPI Autopay' button and wait up to 3s for inner expand, retrying if needed."""
        self._wait_for_upi_container(timeout=timeout)
        return self._expand_accordion_section(
            trigger=self.upi_autopay_button,
            is_expanded=self._is_upi_outer_expanded,
            expand_label="Expanding outer UPI Autopay section",
            skip_label="UPI Autopay already expanded; skipping",
            retry_context="expand_upi_autopay",
            verify_locator=self.new_upi_autopay_button.or_(self.upi_select_bank_label).first,
            timeout=timeout,
            retries=retries,
            verify_timeout=verify_timeout,
        )

    def expand_new_upi_autopay(
        self,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 3000,
    ) -> bool:
        """Click 'New UPI autopay' trigger and verify 'Select Bank Account' becomes visible."""
        expect(self.new_upi_autopay_button.or_(self.upi_select_bank_label).first).to_be_visible(
            timeout=timeout
        )
        return self._expand_accordion_section(
            trigger=self.new_upi_autopay_button,
            is_expanded=self._is_upi_inner_expanded,
            expand_label="Expanding inner New UPI autopay section",
            skip_label="Inner New UPI autopay already expanded; skipping",
            retry_context="expand_new_upi_autopay",
            verify_locator=self.upi_select_bank_label,
            timeout=timeout,
            retries=retries,
            verify_timeout=verify_timeout,
        )

    def _select_upi_bank_once(self, bank_name: str, timeout: int = 10000) -> None:
        """Open the 'Select Bank Account' popup list and click the target bank button."""
        self.log_step(f"Opening 'Select Bank Account' dropdown for UPI Autopay ({bank_name})")
        expect(self.upi_select_bank_label).to_be_visible(timeout=timeout)
        trigger = self._resolve_upi_select_bank_trigger()
        trigger.scroll_into_view_if_needed()
        trigger.click()

        self.log_step(f"Selecting UPI Autopay bank from popup list: {bank_name}")
        bank_option = self._upi_bank_option(bank_name)
        expect(bank_option).to_be_visible(timeout=timeout)
        bank_option.scroll_into_view_if_needed()
        bank_option.click()
        self.capture_step_screenshot("payment_upi_bank_selected")

    def _expand_and_select_upi_bank_once(
        self,
        bank_name: str,
        inner_timeout: int = 15000,
        bank_timeout: int = 10000,
    ) -> None:
        """Run one full attempt from UPI Autopay expansion through popup bank selection."""
        # Inner retries stay 0 here because _run_with_retries owns outer retries.
        self.expand_upi_autopay(retries=0)
        self.expand_new_upi_autopay(timeout=inner_timeout, retries=0)
        self._select_upi_bank_once(bank_name, timeout=bank_timeout)

    def configure_upi_autopay(
        self,
        bank_name: str = "HDFC BANK",
        retries: int = 2,
    ) -> None:
        """Expand UPI Autopay, open New UPI autopay, and choose bank from popup with retries."""
        self._run_with_retries(
            initial_step=lambda: self._expand_and_select_upi_bank_once(bank_name),
            retry_step=lambda: self._expand_and_select_upi_bank_once(bank_name),
            retries=retries,
            context_label=f"configure_upi_autopay({bank_name})",
            retry_message=lambda attempt: (
                f"UPI Autopay inner/bank selector not visible; retrying from "
                f"expand_upi_autopay() ({attempt}/{retries})"
            ),
        )

    def click_upi_proceed(self, timeout: int = 15000) -> None:
        """Wait for enabled 'Proceed to payment' button and click it for UPI Autopay."""
        self.log_step("Clicking Proceed to UPI Autopay QR page")
        proceed_btn = self._resolve_upi_proceed_button()
        expect(proceed_btn).to_be_visible(timeout=timeout)
        expect(proceed_btn).to_be_enabled(timeout=timeout)
        self.capture_step_screenshot("payment_upi_before_proceed")
        proceed_btn.click()

    def wait_for_upi_qr_and_success(
        self,
        qr_appear_timeout: int = 25000,
        scan_timeout: int = 600000,
    ) -> None:
        """Assert the UPI QR screen appears and wait up to 10 min for manual scan to /multi-sip/success."""
        self.log_step("Verifying UPI QR code page displayed")
        payment_re = re.compile(r"/multi-sip/payment/?(?:[?#].*)?$", re.IGNORECASE)
        qr_or_success = (
            self.upi_qr_indicator.or_(self.page.get_by_role("button", name="Track Status"))
            .or_(self.page.get_by_text(re.compile(r"Transaction\s*Reference\s*No\.?", re.I)))
            .first
        )
        try:
            expect(qr_or_success).to_be_visible(timeout=qr_appear_timeout)
        except AssertionError:
            expect(self.page).not_to_have_url(payment_re, timeout=5000)

        self.capture_step_screenshot("upi_qr_code_page")
        self.log_step(
            f"Waiting up to {scan_timeout // 1000}s for manual UPI QR scan redirect to /multi-sip/success"
        )
        self.expect_url_contains("/multi-sip/success", timeout=scan_timeout)

    def _biller_panel(self) -> Locator:
        """Return the expanded Biller accordion content region when determinable."""
        trigger = self.biller_button
        button_anc = trigger.locator(
            "xpath=ancestor-or-self::button[1] | ancestor-or-self::*[@role='button'][1]"
        ).first
        for candidate in (trigger, button_anc):
            try:
                if candidate.count() == 0:
                    continue
                controls_id = candidate.get_attribute("aria-controls")
                if controls_id:
                    region = self.page.locator(f"[id='{controls_id}']").first
                    if region.count() > 0:
                        return region
            except Exception:
                continue

        container = trigger.locator("xpath=ancestor::*[@data-state][1]").first
        if container.count() > 0:
            return container
        return self.page.locator("body")

    def _resolve_biller_bank_trigger(self, bank_name: str | None = None) -> Locator:
        """Return the bank selector trigger button inside the expanded Biller section."""
        panel = self._biller_panel()
        label = panel.get_by_text("Select Bank Account", exact=True).first
        if label.count() > 0 and label.is_visible():
            interactive = label.locator(
                "xpath=ancestor::button[1] | ancestor::*[@role='button' or @role='combobox'][1] | following-sibling::button[1]"
            ).first
            if interactive.count() > 0 and interactive.is_visible():
                return interactive

        logo_button = panel.locator("button:has(img):visible").first
        if logo_button.count() > 0:
            return logo_button

        if bank_name:
            named_btn = panel.get_by_role("button", name=re.compile(re.escape(bank_name), re.I)).first
            if named_btn.count() > 0 and named_btn.is_visible():
                return named_btn

        return panel.locator("button:visible").last

    def _is_biller_expanded(self) -> bool:
        """Return True when the Biller payment section is already expanded."""
        if self._is_trigger_expanded(self.biller_button):
            return True
        panel = self._biller_panel()
        try:
            return panel.locator("button:has(img):visible").count() > 0
        except Exception:
            return False

    def expand_biller(
        self,
        timeout: int = 15000,
        retries: int = 2,
        verify_timeout: int = 8000,
    ) -> bool:
        """Click 'Biller' payment option and wait for it to expand."""
        expect(self.biller_button).to_be_visible(timeout=timeout)
        if self._is_biller_expanded():
            self.log_step("Biller section already expanded; skipping")
            return False

        def _click_and_verify() -> None:
            if self._is_biller_expanded():
                return
            expect(self.biller_button).to_be_visible(timeout=timeout)
            self.biller_button.scroll_into_view_if_needed()
            self.biller_button.click()
            bank_trigger = self._resolve_biller_bank_trigger()
            expect(bank_trigger).to_be_visible(timeout=verify_timeout)

        def _initial_expand() -> None:
            self.log_step("Expanding Biller payment section")
            _click_and_verify()

        self._run_with_retries(
            initial_step=_initial_expand,
            retry_step=_click_and_verify,
            retries=retries,
            context_label="expand_biller",
            retry_message=lambda attempt: f"Biller section not expanded; retrying ({attempt}/{retries})",
        )
        return True

    def _open_biller_bank_popup(self, bank_name: str | None = None, timeout: int = 10000) -> None:
        """Click the Biller bank selector button to open the bank selection popup."""
        self.log_step(f"Opening Biller bank selector popup ({bank_name or 'any'})")
        trigger = self._resolve_biller_bank_trigger(bank_name=bank_name)
        expect(trigger).to_be_visible(timeout=timeout)
        trigger.scroll_into_view_if_needed()
        trigger.click()
        try:
            self.page.locator("[role='dialog']:visible, [role='listbox']:visible").last.wait_for(
                state="visible", timeout=3000
            )
        except Exception:
            pass

    def _select_biller_bank_once(self, bank_name: str, timeout: int = 10000) -> None:
        """Open Biller bank selector popup and click the requested bank option."""
        self._open_biller_bank_popup(bank_name=bank_name, timeout=timeout)
        self.log_step(f"Selecting Biller bank from popup: {bank_name}")
        bank_option = self._open_popup_bank_option(bank_name)
        expect(bank_option).to_be_visible(timeout=timeout)
        bank_option.scroll_into_view_if_needed()
        bank_option.click()
        self.capture_step_screenshot("payment_biller_bank_selected")

    def _expand_and_select_biller_bank_once(
        self,
        bank_name: str | None = None,
        timeout: int = 10000,
    ) -> None:
        """Run one attempt expanding Biller and optionally selecting bank from popup."""
        self.expand_biller(retries=0)
        if bank_name is not None and str(bank_name).strip():
            self._select_biller_bank_once(str(bank_name), timeout=timeout)

    def configure_biller(
        self,
        bank_name: str | None = "BANK OF MAHARASHTRA",
        retries: int = 2,
        timeout: int = 10000,
    ) -> None:
        """Expand Biller and optionally select bank from the popup with retry handling."""
        self._run_with_retries(
            initial_step=lambda: self._expand_and_select_biller_bank_once(bank_name, timeout=timeout),
            retry_step=lambda: self._expand_and_select_biller_bank_once(bank_name, timeout=timeout),
            retries=retries,
            context_label=f"configure_biller({bank_name or 'no_bank'})",
            retry_message=lambda attempt: (
                f"Biller bank selector not visible; retrying from expand_biller() ({attempt}/{retries})"
            ),
        )

    def expect_biller_bank_not_found(self, bank_name: str, timeout: int = 4000) -> None:
        """Open Biller bank popup and assert that an unregistered/invalid bank option is absent."""
        self.expand_biller()
        self._open_biller_bank_popup(timeout=10000)
        self.log_step(f"Verifying bank '{bank_name}' is not available in Biller popup")
        pattern = re.compile(re.escape(bank_name), re.I)
        popup = self.page.locator("[role='dialog']:visible, [role='listbox']:visible").last
        if popup.count() > 0:
            expect(self._popup_bank_match(popup, bank_name).first).not_to_be_visible(timeout=timeout)
        else:
            expect(self.page.locator("button:visible").filter(has_text=pattern)).to_have_count(
                0, timeout=timeout
            )
        self.capture_step_screenshot("payment_biller_bank_not_found")
        self.page.keyboard.press("Escape")
        self.expect_url_contains("/multi-sip/payment", timeout=5000)

    def click_biller_proceed(
        self,
        expected_url_fragment: str = "/multi-sip/success",
        timeout: int = 25000,
    ) -> None:
        """Wait for enabled Proceed button in Biller mode, click it, and verify outcome URL."""
        self.log_step("Clicking Proceed to complete Biller payment")
        proceed_btn = self._resolve_proceed_button()
        expect(proceed_btn).to_be_visible(timeout=15000)
        expect(proceed_btn).to_be_enabled(timeout=15000)
        self.capture_step_screenshot("payment_biller_before_proceed")
        proceed_btn.click()
        if expected_url_fragment:
            self.expect_url_contains(expected_url_fragment, timeout=timeout)
