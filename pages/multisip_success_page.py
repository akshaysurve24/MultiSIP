"""Multi-SIP Order Success Page Object."""

from __future__ import annotations

import re

from playwright.sync_api import Locator, expect

from pages.base_page import BasePage
from utils.transaction_store import save_generated_transaction

_TXN_REF_RE = re.compile(
    r"Transaction\s*Reference\s*No\.?\s*:?\s*(?=[A-Za-z0-9_-]*\d)([A-Za-z0-9_-]+)",
    re.IGNORECASE,
)


class MultiSipSuccessPage(BasePage):
    """Handles success verification, transaction extraction, 'Track Status', and 'Back to Home' actions."""

    @property
    def transaction_ref_label(self) -> Locator:
        return self.page.get_by_text(re.compile(r"Transaction\s*Reference\s*No\.?", re.I)).first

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
        self.capture_step_screenshot("multisip_success_page", mark_for_allure=True)

    def extract_transaction_reference(self, timeout: int = 15000) -> str:
        """Extract the unique Transaction Reference No. (e.g., SIP000004766) from the Success page."""
        self.log_step("Extracting Transaction Reference No. from Success page")
        body = self.page.locator("body")
        expect(body).to_contain_text(_TXN_REF_RE, timeout=timeout)

        candidates: list[Locator] = [
            self.transaction_ref_label,
            self.transaction_ref_label.locator("xpath=.."),
            body,
        ]
        for candidate in candidates:
            try:
                if candidate.count() == 0:
                    continue
                text = candidate.first.inner_text(timeout=3000)
            except Exception:
                continue
            match = _TXN_REF_RE.search(text)
            if match:
                txn_no = match.group(1).strip()
                self.log_step(f"Extracted Transaction Reference No.: {txn_no}")
                self.capture_step_screenshot("transaction_generated", mark_for_allure=True)
                return txn_no

        raise AssertionError("Unable to extract Transaction Reference No. from Success page.")

    def extract_and_save_transaction(
        self,
        folio_number: str,
        source: str,
        env_name: str | None = None,
        timeout: int = 15000,
    ) -> str:
        """Extract the unique Transaction Reference No. and save it against folio_number."""
        txn_no = self.extract_transaction_reference(timeout=timeout)
        saved_path = save_generated_transaction(
            folio_number=folio_number,
            transaction_number=txn_no,
            source=source,
            tc_or_run_id=self.tc_id,
            env_name=env_name,
        )
        self.log_step(f"Saved Transaction No. {txn_no} against Folio {folio_number} in {saved_path.name}")
        return txn_no

    def click_track_status(self) -> None:
        """Click 'Track Status' button on the success page."""
        self.log_step("Clicking 'Track Status'")
        expect(self.track_status_button).to_be_enabled(timeout=15000)
        self.track_status_button.click()
        self.capture_step_screenshot("multisip_track_status")

    def close_track_status(self) -> None:
        """Click 'close Track Status popup' button on the success page."""
        self.log_step("closing 'Track Status popup'")
        expect(self.track_popup_close).to_be_visible(timeout=15000)
        expect(self.track_popup_close).to_be_enabled(timeout=15000)
        self.track_popup_close.click()
        self.capture_step_screenshot("track_status_popup_close")

    def click_back_to_home(self) -> None:
        """Click 'Back to Home' button to complete the journey."""
        self.log_step("Clicking 'Back to Home'")
        expect(self.back_to_home_button).to_be_enabled(timeout=15000)
        self.back_to_home_button.click()
        self.capture_step_screenshot("multisip_back_to_home")
