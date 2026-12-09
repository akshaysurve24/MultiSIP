"""Multi-SIP Do-It-Yourself (DIY) Configuration & Fund Selection Page Object."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from playwright.sync_api import Locator, Page, expect

from pages.base_page import BasePage


def compute_t_plus_business_date(days: int = 2, date_format: str = "%d/%m/%Y") -> str:
    """Compute deterministic T+N business date formatted as DD/MM/YYYY."""
    target = datetime.now()
    added = 0
    while added < days:
        target += timedelta(days=1)
        if target.weekday() < 5:
            added += 1
    return target.strftime(date_format)


class MultiSipDiyPage(BasePage):
    """Handles Add Funds, All Funds selection, T+2 date, Step-Up, Folio switch, T&C, Start SIP, and OTP."""

    @property
    def add_funds_box(self) -> Locator:
        return self.page.locator("div.border-dashed").filter(has_text="Add Funds").first

    @property
    def all_funds_tab(self) -> Locator:
        return self.page.get_by_role("radio", name="All Funds").first

    @property
    def confirm_add_funds_button(self) -> Locator:
        return self.page.get_by_role("button", name=re.compile(r"^Add Funds\(\d+\)$")).first

    @property
    def sip_start_date_input(self) -> Locator:
        return self.page.locator("input[type='text'][inputmode='numeric']").first

    @property
    def custom_end_date_button(self) -> Locator:
        return self.page.get_by_role("button", name="Custom", exact=True).first

    @property
    def step_up_checkbox(self) -> Locator:
        return self.page.get_by_role("checkbox").first

    @property
    def step_up_by_input(self) -> Locator:
        return self.page.locator("input[type='tel'][placeholder='500']").first

    @property
    def step_up_max_amount_input(self) -> Locator:
        return self.page.locator("div:has(> label:text-is('Maximum amount')) input").first

    @property
    def toggle_folio_button(self) -> Locator:
        return self.page.get_by_role("button", name="Toggle folio list").first

    @property
    def add_distributor_trigger_button(self) -> Locator:
        return self.page.get_by_role("button", name="Add Distributor").first

    @property
    def distributor_dialog(self) -> Locator:
        return self.page.get_by_role("dialog").last

    @property
    def execution_only_checkbox(self) -> Locator:
        return self.distributor_dialog.locator("#execution-only")

    @property
    def submit_add_distributor_button(self) -> Locator:
        return self.distributor_dialog.get_by_role("button", name="Add Distributor").last

    @property
    def diy_terms_checkbox(self) -> Locator:
        return self.page.get_by_role("checkbox").last

    @property
    def start_sip_button(self) -> Locator:
        return self.page.get_by_role("button", name=re.compile(r"^Start (Multi-)?SIP$", re.I)).last

    def click_add_funds(self) -> None:
        """Click the Add Funds dashed card to open the Explore Funds selector."""
        self.log_step("Clicking 'Add Funds' container")
        target = self.add_funds_box
        if not target.is_visible():
            target = self.page.get_by_text("Add Funds", exact=True).first
        expect(target).to_be_visible(timeout=15000)
        self.capture_step_screenshot("diy_before_add_funds")
        target.click()

    def click_all_funds_tab(self) -> None:
        """Switch to the 'All Funds' radio tab on the fund exploration view."""
        self.log_step("Selecting 'All Funds' tab")
        expect(self.all_funds_tab).to_be_visible(timeout=15000)
        self.all_funds_tab.click()

    def select_funds(self, fund_names: list[str]) -> None:
        """Locate each fund card by its exact <h2> title and click its '+' Add to selection button."""
        for fund_name in fund_names:
            self.log_step(f"Adding fund: {fund_name}")
            heading = self.page.get_by_role("heading", name=fund_name, exact=True).first
            expect(heading).to_be_visible(timeout=15000)
            heading.scroll_into_view_if_needed()

            card_add_btn = self.page.locator(
                f"xpath=(//h2[normalize-space(.)='{fund_name}']"
                f"/ancestor::*[.//button[@aria-label='Add to selection']][1]"
                f"//button[@aria-label='Add to selection'])[1]"
            )
            expect(card_add_btn).to_be_enabled(timeout=10000)
            card_add_btn.click()

        self.capture_step_screenshot("diy_funds_selected")

    def expect_confirm_add_funds_enabled(
        #FOR JSON TEST only-> it checks  the enabled or disabled state of the add funds buttonhas  minimum funds 1 to 5 digit on button.
        self,
        is_enabled: bool = True,
        timeout: int = 15000,
    ) -> None:
        """Assert 'Add Funds(N)' confirm button is enabled (True) or disabled (False)."""
        state_label = "enabled" if is_enabled else "disabled"
        self.log_step(f"Verifying 'Add Funds(N)' button is {state_label}")
        expect(self.confirm_add_funds_button).to_be_visible(timeout=timeout)
        if is_enabled:
            expect(self.confirm_add_funds_button).to_be_enabled(timeout=timeout)
        else:
            expect(self.confirm_add_funds_button).to_be_disabled()

    def confirm_add_funds(self, expected_enabled: bool | None = None) -> bool:
        """Verify optional 'Add Funds(N)' state; click to return to DIY when enabled."""
        if expected_enabled is not None:
            self.expect_confirm_add_funds_enabled(is_enabled=expected_enabled)
            if not expected_enabled:
                self.capture_step_screenshot("diy_confirm_add_funds_disabled")
                return False

        self.log_step("Confirming selected funds")
        expect(self.confirm_add_funds_button).to_be_enabled(timeout=15000)
        self.confirm_add_funds_button.click()
        expect(self.sip_start_date_input).to_be_visible(timeout=15000)
        self.capture_step_screenshot("diy_after_confirm_funds")
        return True

    def set_sip_start_date(self, days: int = 2, explicit_date: str | None = None) -> str:
        """Set SIP start date using T+N business day logic (default T+2) or explicit override."""
        date_value = explicit_date or compute_t_plus_business_date(days=days)
        self.log_step(f"Setting SIP start date (T+{days}): {date_value}")
        expect(self.sip_start_date_input).to_be_visible(timeout=10000)
        self.sip_start_date_input.click()
        self.sip_start_date_input.fill(date_value)
        return date_value

    def click_custom_end_date(self, timeout: int = 10000) -> None:
        """Click the 'Custom' end-date button on the Multi-SIP DIY page."""
        self.log_step("Clicking 'Custom' end-date button")
        expect(self.custom_end_date_button).to_be_visible(timeout=timeout)
        self.custom_end_date_button.scroll_into_view_if_needed()
        expect(self.custom_end_date_button).to_be_enabled(timeout=timeout)
        self.custom_end_date_button.click()
        self.capture_step_screenshot("diy_custom_end_date_clicked")

    @staticmethod
    def should_click_custom_end_date(
        inputs: dict[str, Any],
        expected: dict[str, Any] | None = None,
    ) -> bool:
        """Return whether the DIY 'Custom' end-date button should be clicked for a case."""
        for source in (inputs, expected or {}):
            for key in ("iscustom_end_data_btnclicked", "iscustom_end_date_btnclicked"):
                if key in source:
                    return bool(source[key])
        return False

    

    def configure_step_up(
        self,
        frequency: str = "6 months",
        step_up_by: str = "500",
        max_amount: str = "30,900",
    ) -> None:
        """Enable Step-Up checkbox, wait for unhidden controls, and populate step-up fields."""
        self.log_step("Enabling Step-Up and waiting for step-up options")
        self.set_aria_checkbox(self.step_up_checkbox, checked=True)

        freq_button = self.page.get_by_role("button", name=frequency, exact=True).first
        expect(freq_button).to_be_visible(timeout=10000)
        freq_button.click()

        step_input = self.step_up_by_input
        if not step_input.is_visible():
            step_input = self.page.locator("input[type='tel'][inputmode='numeric']").first
        expect(step_input).to_be_visible(timeout=10000)
        step_input.fill(str(step_up_by))

        max_input = self.step_up_max_amount_input
        if not max_input.is_visible():
            max_input = self.page.locator("input[type='tel'][inputmode='numeric']").last
        expect(max_input).to_be_visible(timeout=10000)
        max_input.fill(str(max_amount))

        self.capture_step_screenshot("diy_step_up_configured")

    def select_folio(self, folio_number: str) -> None:
        """Expand the folio accordion and select the specified folio number."""
        self.log_step(f"Selecting folio: {folio_number}")
        expect(self.toggle_folio_button).to_be_visible(timeout=50000)
        self.toggle_folio_button.scroll_into_view_if_needed()

        if self.toggle_folio_button.get_attribute("aria-expanded") != "true":
            self.toggle_folio_button.click()
            expect(self.toggle_folio_button).to_have_attribute("aria-expanded", "true", timeout=8000)

        target_folio = self.page.get_by_text(str(folio_number), exact=False).last
        expect(target_folio).to_be_visible(timeout=50000)
        target_folio.click()
        self.capture_step_screenshot("diy_folio_selected")

    def _resolve_distributor_combobox(self, field_pattern: str, fallback_index: int) -> Locator:
        """Resolve an ARN/EUIN combobox inside the Add Distributor dialog without dynamic IDs."""
        dialog = self.distributor_dialog
        by_role = dialog.get_by_role("combobox", name=re.compile(field_pattern, re.I)).first
        if by_role.count() > 0:
            return by_role
        by_placeholder = dialog.get_by_placeholder(re.compile(field_pattern, re.I)).first
        if by_placeholder.count() > 0:
            return by_placeholder
        return dialog.locator("[role='combobox']").nth(fallback_index)

    def _find_combobox_option(
        self,
        controls_id: str | None,
        preferred_text: str | None = None,
    ) -> Locator:
        """Return matching combobox option scoped by aria-controls listbox when available."""
        scope: Locator | Page = self.page.locator(f"[id='{controls_id}']") if controls_id else self.page
        options = scope.get_by_role("option")
        if preferred_text:
            return options.filter(has_text=re.compile(re.escape(preferred_text), re.I)).first
        return options.first

    def open_add_distributor_dialog(self, timeout: int = 10000) -> None:
        """Click the 'Add Distributor' button and wait for the distributor dialog to appear."""
        self.log_step("Clicking 'Add Distributor' button")
        trigger = self.add_distributor_trigger_button
        expect(trigger).to_be_visible(timeout=timeout)
        trigger.scroll_into_view_if_needed()
        expect(trigger).to_be_enabled(timeout=timeout)
        trigger.click()
        expect(self.distributor_dialog).to_be_visible(timeout=timeout)
        self.capture_step_screenshot("diy_add_distributor_dialog_opened")

    def select_arn_code(
        self,
        arn_code: str = "115404",
        timeout: int = 10000,
        expect_option: bool = True,
    ) -> bool:
        """Enter ARN code in the ARN combobox and select the populated option if present."""
        self.log_step(f"Entering ARN code in Add Distributor dialog: {arn_code!r}")
        expect(self.distributor_dialog.locator("[role='combobox']").first).to_be_visible(timeout=timeout)
        arn_input = self._resolve_distributor_combobox(r"ARN", fallback_index=0)
        expect(arn_input).to_be_visible(timeout=timeout)
        expect(arn_input).to_be_enabled(timeout=timeout)
        arn_input.click()
        arn_input.fill(str(arn_code))

        if not str(arn_code).strip():
            return False

        controls_id = arn_input.get_attribute("aria-controls")
        wait_ms = timeout if expect_option else min(timeout, 4000)
        option = self._find_combobox_option(controls_id, preferred_text=str(arn_code).strip())
        try:
            option.wait_for(state="visible", timeout=wait_ms)
        except Exception:
            if expect_option:
                raise
            return False

        option.click()
        return True

    def set_execution_only(self, checked: bool = False) -> None:
        """Set the Execution Only transaction checkbox (#execution-only) state."""
        self.log_step(f"Setting Execution Only checkbox to {checked}")
        self.set_aria_checkbox(self.execution_only_checkbox, checked=checked)

    def select_euin(self, euin: str | None = None, timeout: int = 40000) -> None:
        """Wait for EUIN combobox to be enabled, open its list, and select an option."""
        self.log_step("Selecting EUIN from combobox list")
        euin_input = self._resolve_distributor_combobox(r"EUIN", fallback_index=1)
        expect(euin_input).to_be_visible(timeout=timeout)
        expect(euin_input).to_be_enabled(timeout=timeout)
        euin_input.click()
        if euin_input.get_attribute("aria-expanded") != "true":
            euin_input.press("ArrowDown")

        controls_id = euin_input.get_attribute("aria-controls")
        option = self._find_combobox_option(controls_id, preferred_text=euin)
        expect(option).to_be_visible(timeout=timeout)
        option.click()

    def submit_add_distributor(self, timeout: int = 10000) -> None:
        """Wait for modal 'Add Distributor' button to be enabled, click it, and wait for close."""
        self.log_step("Submitting Add Distributor dialog")
        submit_btn = self.submit_add_distributor_button
        expect(submit_btn).to_be_visible(timeout=timeout)
        expect(submit_btn).to_be_enabled(timeout=timeout)
        self.capture_step_screenshot("diy_add_distributor_ready")
        submit_btn.click()
        expect(self.distributor_dialog).to_be_hidden(timeout=timeout)
        self.capture_step_screenshot("diy_add_distributor_submitted")

    def expect_add_distributor_disabled(self, timeout: int = 10000) -> None:
        """Assert the modal 'Add Distributor' submit button stays disabled."""
        self.log_step("Verifying Add Distributor modal submit button is disabled")
        expect(self.distributor_dialog).to_be_visible(timeout=timeout)
        expect(self.submit_add_distributor_button).to_be_visible(timeout=timeout)
        expect(self.submit_add_distributor_button).to_be_disabled()
        self.capture_step_screenshot("diy_add_distributor_disabled")

    def add_distributor(
        self,
        arn_code: str = "115404",
        execution_only: bool = False,
        euin: str | None = None,
        select_euin_option: bool = True,
        submit: bool = True,
    ) -> bool:
        """Execute Add Distributor modal flow before DIY Terms & Conditions."""
        self.open_add_distributor_dialog()
        arn_selected = self.select_arn_code(arn_code=arn_code, expect_option=submit)
        if not arn_selected:
            return False

        self.set_execution_only(checked=execution_only)
        if not execution_only and select_euin_option:
            self.select_euin(euin=euin)

        if not submit:
            return False

        self.submit_add_distributor()
        return True

    @staticmethod
    def extract_distributor_config(
        inputs: dict[str, Any],
        expected: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Extract Add Distributor options from JSON test case payloads."""
        exp = expected or {}
        return {
            "enabled": bool(inputs.get("add_distributor", False)),
            "arn_code": str(inputs.get("arn_code", "115404")),
            "execution_only": bool(inputs.get("execution_only", False)),
            "euin": str(inputs["euin"]) if inputs.get("euin") is not None else None,
            "select_euin_option": bool(inputs.get("select_euin_option", True)),
            "submit": not bool(exp.get("add_distributor_disabled", False)),
        }

    def set_diy_terms(self, accept: bool = True) -> None:
        """Check or leave unchecked the DIY Terms & Conditions checkbox."""
        self.log_step(f"Setting DIY Terms & Conditions checkbox to {accept}")
        self.set_aria_checkbox(self.diy_terms_checkbox, checked=accept)

    def click_start_sip(self, timeout: int = 15000) -> None:
        """Wait for 'Start SIP' to become enabled and click it."""
        self.log_step("Waiting for 'Start SIP' button to become enabled")
        self.start_sip_button.scroll_into_view_if_needed()
        expect(self.start_sip_button).to_be_enabled(timeout=timeout)
        self.capture_step_screenshot("diy_before_start_sip")
        self.start_sip_button.click()

    def enter_confirmation_otp(self, otp: str, timeout: int = 45000) -> None:
        """Enter the 4-digit OTP confirmation modal and wait for payment preview page."""
        self.log_step("Entering Multi-SIP confirmation OTP")
        self.enter_otp_digits(otp, timeout=timeout)
        self.expect_url_contains("/multi-sip/payment", timeout=25000)
        self.capture_step_screenshot("diy_otp_redirected_payment")

    def configure_diy(
        self,
        funds: list[str],
        sip_start_days: int = 2,
        explicit_date: str | None = None,
        step_up_enabled: bool = False,
        step_up_frequency: str = "6 months",
        step_up_by: str = "500",
        step_up_max_amount: str = "30,900",
        folio_number: str = "1049282443",
        accept_terms: bool = True,
        expected_selected_count: int | None = None,
        expected_confirm_add_funds_enabled: bool | None = None,
        click_custom_end_date: bool = False,
        add_distributor_enabled: bool = False,
        arn_code: str = "115404",
        execution_only: bool = False,
        euin: str | None = None,
        select_euin_option: bool = True,
        submit_add_distributor: bool = True,
    ) -> bool:
        """Execute reusable DIY fund selection, date, optional Custom end date, Step-Up, folio, distributor, and T&C."""
        self.click_add_funds()
        self.click_all_funds_tab()
        self.select_funds(funds)
        if expected_selected_count is not None:
            self.expect_selected_funds_count(
                expected_selected_count,
                expected_enabled=expected_confirm_add_funds_enabled,
            )
        if not self.confirm_add_funds(expected_enabled=expected_confirm_add_funds_enabled):
            return False

        self.set_sip_start_date(days=sip_start_days, explicit_date=explicit_date)
        if click_custom_end_date:
            self.click_custom_end_date()

        if step_up_enabled:
            self.configure_step_up(
                frequency=step_up_frequency,
                step_up_by=step_up_by,
                max_amount=step_up_max_amount,
            )

        self.select_folio(folio_number)
        if add_distributor_enabled:
            added = self.add_distributor(
                arn_code=arn_code,
                execution_only=execution_only,
                euin=euin,
                select_euin_option=select_euin_option,
                submit=submit_add_distributor,
            )
            if not added:
                return False

        self.set_diy_terms(accept_terms)
        return True

    def complete_diy_to_payment(
        self,
        otp: str,
        funds: list[str],
        sip_start_days: int = 2,
        explicit_date: str | None = None,
        step_up_enabled: bool = False,
        step_up_frequency: str = "6 months",
        step_up_by: str = "500",
        step_up_max_amount: str = "30,900",
        folio_number: str = "1049282443",
        click_custom_end_date: bool = False,
        add_distributor_enabled: bool = False,
        arn_code: str = "115404",
        execution_only: bool = False,
        euin: str | None = None,
    ) -> None:
        """Complete DIY configuration and submit OTP to land on /multi-sip/payment."""
        self.configure_diy(
            funds=funds,
            sip_start_days=sip_start_days,
            explicit_date=explicit_date,
            step_up_enabled=step_up_enabled,
            step_up_frequency=step_up_frequency,
            step_up_by=step_up_by,
            step_up_max_amount=step_up_max_amount,
            folio_number=folio_number,
            accept_terms=True,
            click_custom_end_date=click_custom_end_date,
            add_distributor_enabled=add_distributor_enabled,
            arn_code=arn_code,
            execution_only=execution_only,
            euin=euin,
        )
        self.click_start_sip()
        self.enter_confirmation_otp(otp)

    def expect_start_sip_enabled(self, timeout: int = 15000) -> None:
        """FOR JSON TEST DATA only- ->only Assert 'Start SIP' button is enabled."""
        self.log_step("Verifying 'Start SIP' button is enabled")
        expect(self.start_sip_button).to_be_enabled(timeout=timeout)

    def expect_start_sip_disabled(self) -> None:
        """Assert FOR JSON TEST DATA only--> Start SIP' remains disabled when required consent/inputs are missing."""
        expect(self.start_sip_button).to_be_disabled()

    def expect_selected_funds_count(
        self,
        expected_count: int,
        expected_enabled: bool | None = None,
    ) -> None:
        """Assert FOR JSON TEST DATA only- only->'Add Funds(N)' button shows expected count and enabled/disabled state."""
        self.log_step(f"Verifying selected funds count: Add Funds({expected_count})")
        btn = self.page.get_by_role("button", name=f"Add Funds({expected_count})").first
        expect(btn).to_be_visible(timeout=10000)
        should_be_enabled = (expected_count > 0) if expected_enabled is None else expected_enabled
        if should_be_enabled:
            expect(btn).to_be_enabled()
        else:
            expect(btn).to_be_disabled()

    def expect_add_funds_disabled(self) -> None:
        """Assert FOR JSON TEST DATA only-> confirmation button stays disabled when zero funds are selected."""
        btn = self.page.get_by_role("button", name=re.compile(r"^Add Funds\(0\)$")).first
        expect(btn).to_be_disabled()

    def expect_diy_otp_rejected(self) -> None:
        """Assert FOR JSON TEST DATA only--> invalid DIY confirmation OTP stays on /multi-sip/diy without payment redirect."""
        self.page.wait_for_load_state("networkidle")
        expect(self.page).to_have_url(re.compile(r"/multi-sip/diy"))
        expect(self.page).not_to_have_url(re.compile(r"/multi-sip/payment"))

    def expect_diy_blocked_on_step_up(self) -> None:
        """Assert -FOR JSON TEST DATA only- invalid Step-Up values disable Start SIP or prevent payment redirect."""
        if self.start_sip_button.is_disabled():
            expect(self.start_sip_button).to_be_disabled()
        else:
            self.start_sip_button.click()
            expect(self.page).to_have_url(re.compile(r"/multi-sip/diy"))
            expect(self.page).not_to_have_url(re.compile(r"/multi-sip/payment"))
