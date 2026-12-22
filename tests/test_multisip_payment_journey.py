"""JSON-driven Multi-SIP Payment Page Pytest suite (with Login -> DIY prerequisite)."""

from __future__ import annotations

from typing import Any

import allure
import pytest

from pages.billdesk_simulation_page import BilldeskSimulationPage
from pages.dashboard_page import DashboardPage
from pages.login_page import LoginPage
from pages.multisip_diy_page import MultiSipDiyPage
from pages.multisip_landing_page import MultiSipLandingPage
from pages.multisip_payment_page import MultiSipPaymentPage
from utils.date_helper import resolve_sip_start_days
from utils.json_reader import build_pytest_params

TEST_PARAMS = build_pytest_params("multisip_payment_cases.json")


def _navigate_to_payment_page(
    test_artifacts: dict[str, Any],
    tc_id: str,
    inputs: dict[str, Any],
    target_env: str,
) -> tuple[MultiSipPaymentPage, BilldeskSimulationPage]:
    """Authenticate and complete DIY setup to arrive on /multi-sip/payment."""
    page = test_artifacts["page"]
    logger = test_artifacts["logger"]
    media = test_artifacts["media"]

    login = LoginPage(page, logger=logger, media=media, tc_id=tc_id)
    dashboard = DashboardPage(page, logger=logger, media=media, tc_id=tc_id)
    landing = MultiSipLandingPage(page, logger=logger, media=media, tc_id=tc_id)
    diy = MultiSipDiyPage(page, logger=logger, media=media, tc_id=tc_id)

    login.login_with_pan(
        pan=str(inputs["pan"]),
        otp=str(inputs["otp"]),
        env_name=target_env,
    )
    dashboard.navigate_to_multisip()
    landing.proceed_to_diy()
    diy.complete_diy_to_payment(
        otp=str(inputs["otp"]),
        funds=list(inputs["funds"]),
        sip_start_days=resolve_sip_start_days(inputs),
        explicit_date=inputs.get("sip_start_date"),
        step_up_enabled=bool(inputs.get("step_up_enabled", False)),
        step_up_frequency=str(inputs.get("step_up_frequency", "6 months")),
        step_up_by=str(inputs.get("step_up_by", "500")),
        step_up_max_amount=str(inputs.get("step_up_max_amount", "30,900")),
        folio_number=str(inputs["folio_number"]),
    )

    return (
        MultiSipPaymentPage(page, logger=logger, media=media, tc_id=tc_id),
        BilldeskSimulationPage(page, logger=logger, media=media, tc_id=tc_id),
    )


@pytest.mark.parametrize("test_case", TEST_PARAMS)
def test_multisip_payment_journey(
    test_case: dict[str, Any],
    test_artifacts: dict[str, Any],
    target_env: str,
) -> None:
    """Execute positive, negative, and boundary Multi-SIP Payment page test cases."""
    tc_id = str(test_case["tc_id"])
    inputs = dict(test_case["inputs"])
    expected = dict(test_case["expected"])

    allure.dynamic.title(f"[{tc_id}] {test_case['test_name']}")

    payment, billdesk = _navigate_to_payment_page(test_artifacts, tc_id, inputs, target_env)

    payment_mode = str(inputs.get("payment_mode", "rotm")).strip().lower()

    if inputs.get("expand_rotm_first", False):
        payment.expand_new_one_time_mandate()

    if payment_mode == "biller":
        if expected.get("bank_not_found"):
            payment.expect_biller_bank_not_found(str(inputs.get("bank_name", "")))
        elif inputs.get("expand_biller", True):
            bank_name = inputs.get("bank_name")
            resolved_bank = str(bank_name).strip() if isinstance(bank_name, str) and bank_name.strip() else None
            payment.configure_biller(bank_name=resolved_bank)
            if inputs.get("reselect_bank") and resolved_bank:
                payment.configure_biller(bank_name=resolved_bank)
    elif inputs.get("expand_rotm", True):
        bank_name = inputs.get("bank_name")
        resolved_bank = str(bank_name) if bank_name is not None else None
        initial_amount = inputs.get("initial_invalid_amount")
        target_amount = inputs.get("mandate_amount")

        if initial_amount is not None:
            payment.configure_rotm_mandate(
                bank_name=resolved_bank,
                mandate_amount=str(initial_amount),
            )
            payment.expect_proceed_disabled_or_validation()
            if target_amount is not None:
                payment.enter_mandate_amount(str(target_amount))
        else:
            payment.configure_rotm_mandate(
                bank_name=resolved_bank,
                mandate_amount=str(target_amount) if target_amount is not None else None,
            )

    if "max_amount_length" in expected:
        payment.expect_mandate_amount_truncated_to_max(int(expected["max_amount_length"]))

    if expected.get("proceed_disabled"):
        payment.expect_proceed_disabled()

    if expected.get("proceed_blocked") and not expected.get("bank_not_found"):
        payment.expect_proceed_disabled_or_validation()

    if expected.get("proceed_enabled"):
        payment.expect_proceed_enabled()

    if inputs.get("click_proceed", False):
        if payment_mode == "biller":
            payment.click_biller_proceed(expected_url_fragment=str(expected.get("url_contains", "")))
        else:
            payment.click_proceed()

    if expected.get("billdesk_gateway_opened"):
        billdesk.expect_loaded()

    if "url_contains" in expected:
        payment.expect_url_contains(str(expected["url_contains"]), timeout=8000)
