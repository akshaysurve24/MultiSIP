"""JSON-driven parallel-safe Multi-SIP test suite (static JSON data only)."""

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
from pages.multisip_success_page import MultiSipSuccessPage
from utils.date_helper import resolve_sip_start_days
from utils.json_reader import build_pytest_params

TEST_PARAMS = build_pytest_params("multisip_cases.json")


def _configure_diy_flow(
    diy: MultiSipDiyPage,
    inputs: dict[str, Any],
    expected: dict[str, Any] | None = None,
) -> None:
    """Execute reusable DIY fund selection, T+N date, optional Custom end date, Step-Up, and folio selection."""
    diy.click_add_funds()
    diy.click_all_funds_tab()
    diy.select_funds(list(inputs["funds"]))
    diy.confirm_add_funds()

    diy.set_sip_start_date(
        days=resolve_sip_start_days(inputs),
        explicit_date=inputs.get("sip_start_date"),
    )
    if MultiSipDiyPage.should_click_custom_end_date(inputs, expected):
        diy.click_custom_end_date()

    if inputs.get("step_up_enabled", False):
        diy.configure_step_up(
            frequency=str(inputs.get("step_up_frequency", "6 months")),
            step_up_by=str(inputs.get("step_up_by", "500")),
            max_amount=str(inputs.get("step_up_max_amount", "30,900")),
        )

    diy.select_folio(str(inputs["folio_number"]))
    dist = MultiSipDiyPage.extract_distributor_config(inputs, expected)
    if dist["enabled"]:
        diy.add_distributor(
            arn_code=dist["arn_code"],
            execution_only=dist["execution_only"],
            euin=dist["euin"],
            select_euin_option=dist["select_euin_option"],
            submit=dist["submit"],
        )


@pytest.mark.parametrize("test_case", TEST_PARAMS)
def test_multisip_json_journey(
    test_case: dict[str, Any],
    test_artifacts: dict[str, Any],
    target_env: str,
) -> None:
    """Execute positive, negative, and boundary Multi-SIP cases driven strictly by JSON data."""
    tc_id = str(test_case["tc_id"])
    scope = str(test_case["scope"])
    inputs = dict(test_case["inputs"])
    expected = dict(test_case["expected"])

    page = test_artifacts["page"]
    logger = test_artifacts["logger"]
    media = test_artifacts["media"]

    allure.dynamic.title(f"[{tc_id}] {test_case['test_name']}")

    login = LoginPage(page, logger=logger, media=media, tc_id=tc_id)
    dashboard = DashboardPage(page, logger=logger, media=media, tc_id=tc_id)
    landing = MultiSipLandingPage(page, logger=logger, media=media, tc_id=tc_id)
    diy = MultiSipDiyPage(page, logger=logger, media=media, tc_id=tc_id)
    payment = MultiSipPaymentPage(page, logger=logger, media=media, tc_id=tc_id)
    billdesk = BilldeskSimulationPage(page, logger=logger, media=media, tc_id=tc_id)
    success = MultiSipSuccessPage(page, logger=logger, media=media, tc_id=tc_id)

    if scope == "login_validation":
        login.open(env_name=target_env)
        login.enter_pan(str(inputs.get("pan", "")))
        if "max_pan_length" in expected:
            login.expect_pan_truncated_to_max(int(expected["max_pan_length"]))
        login.set_terms(bool(inputs.get("accept_login_terms", True)))
        if expected.get("continue_disabled"):
            login.expect_continue_disabled()
        if inputs.get("submit_continue"):
            login.click_continue()
            login.enter_otp(str(inputs.get("otp", "")))
            login.expect_login_rejected()
        elif "url_contains" in expected:
            login.expect_url_contains(str(expected["url_contains"]), timeout=8000)
        return

    # Shared authenticated setup up to Dashboard / Multi-SIP Landing
    login.login_with_pan(
        pan=str(inputs["pan"]),
        otp=str(inputs["otp"]),
        env_name=target_env,
    )
    dashboard.navigate_to_multisip()

    if scope == "dashboard_to_landing":
        landing.expect_url_contains(str(expected["url_contains"]))
        return

    landing.proceed_to_diy()

    if scope == "diy_fund_zero":
        diy.click_add_funds()
        diy.click_all_funds_tab()
        diy.expect_add_funds_disabled()
        return

    _configure_diy_flow(diy, inputs, expected=expected)

    if scope == "diy_terms_unchecked":
        diy.set_diy_terms(bool(inputs.get("accept_diy_terms", False)))
        diy.expect_start_sip_disabled()
        return

    if scope == "diy_step_up_validation":
        diy.set_diy_terms(bool(inputs.get("accept_diy_terms", True)))
        diy.expect_diy_blocked_on_step_up()
        return

    diy.set_diy_terms(bool(inputs.get("accept_diy_terms", True)))
    diy.click_start_sip()

    if scope == "diy_invalid_otp":
        diy.enter_otp_digits(str(inputs["confirmation_otp"]))
        diy.expect_diy_otp_rejected()
        return

    diy.enter_confirmation_otp(str(inputs["otp"]))

    if scope == "diy_to_payment":
        diy.expect_url_contains(str(expected["url_contains"]))
        return

    payment_mode = str(inputs.get("payment_mode", "rotm")).strip().lower()
    is_rupi = payment_mode in {"rupi", "rupu", "upi_autopay"}
    is_biller = payment_mode == "biller"

    if is_rupi:
        payment.configure_upi_autopay(
            bank_name=str(inputs.get("bank_name", "HDFC BANK")),
        )
        payment.click_upi_proceed()
        payment.wait_for_upi_qr_and_success(
            scan_timeout=int(inputs.get("qr_scan_timeout_ms", 600000)),
        )
        status = "success"
    elif is_biller:
        payment.configure_biller(
            bank_name=str(inputs.get("bank_name", "BANK OF MAHARASHTRA")),
        )
        payment.click_biller_proceed(
            expected_url_fragment=str(expected.get("url_contains", "/multi-sip/success")),
        )
        status = "success"
    else:
        payment.configure_rotm_mandate(
            bank_name=str(inputs["bank_name"]),
            mandate_amount=str(inputs["mandate_amount"]),
        )

        if scope == "payment_invalid_amount":
            payment.expect_proceed_disabled_or_validation()
            return

        payment.click_proceed()
        status = str(inputs["billdesk_status"])

    if status.lower() == "success":
        if not is_rupi and not is_biller:
            billdesk.complete_simulation(status=status, expected_url_fragment="/multi-sip/success")
        success.verify_success_page()
        success.extract_and_save_transaction(
            folio_number=str(inputs["folio_number"]),
            source="tests",
            env_name=target_env,
        )
        if expected.get("click_track_status"):
            success.click_track_status()
        if expected.get("close_popup_track_status"):
            success.close_track_status()
        if expected.get("click_back_to_home"):
            success.click_back_to_home()
    else:
        billdesk.complete_simulation(status=status, expected_url_fragment="")
        forbidden = str(expected.get("url_not_contains", "/multi-sip/success"))
        assert forbidden not in page.url, f"Unexpected success redirect on Failure simulation: {page.url}"
