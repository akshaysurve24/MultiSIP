"""JSON-driven Multi-SIP DIY Page Pytest suite (with Login -> Landing prerequisite)."""

from __future__ import annotations

from typing import Any

import allure
import pytest

from pages.dashboard_page import DashboardPage
from pages.login_page import LoginPage
from pages.multisip_diy_page import MultiSipDiyPage
from pages.multisip_landing_page import MultiSipLandingPage
from utils.date_helper import resolve_sip_start_days
from utils.json_reader import build_pytest_params

TEST_PARAMS = build_pytest_params("multisip_diy_cases.json")


def _navigate_to_diy_page(
    test_artifacts: dict[str, Any],
    tc_id: str,
    inputs: dict[str, Any],
    target_env: str,
) -> MultiSipDiyPage:
    """Authenticate and navigate from Login -> Dashboard -> Multi-SIP Landing -> DIY page."""
    page = test_artifacts["page"]
    logger = test_artifacts["logger"]
    media = test_artifacts["media"]

    login = LoginPage(page, logger=logger, media=media, tc_id=tc_id)
    dashboard = DashboardPage(page, logger=logger, media=media, tc_id=tc_id)
    landing = MultiSipLandingPage(page, logger=logger, media=media, tc_id=tc_id)

    login.login_with_pan(
        pan=str(inputs["pan"]),
        otp=str(inputs["otp"]),
        env_name=target_env,
    )
    dashboard.navigate_to_multisip()
    landing.proceed_to_diy()

    return MultiSipDiyPage(page, logger=logger, media=media, tc_id=tc_id)


def _execute_diy_config_case(
    diy: MultiSipDiyPage,
    inputs: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    """Configure DIY options and assert DIY validation or OTP redirect outcomes."""
    confirm_add_funds_enabled: bool | None = None
    for key in ("confirm_add_funds_isenabled", "confirm_add_funds_button_isenabled"):
        if key in expected:
            confirm_add_funds_enabled = bool(expected[key])
            break

    dist = MultiSipDiyPage.extract_distributor_config(inputs, expected)
    confirmed_funds = diy.configure_diy(
        funds=list(inputs["funds"]),
        sip_start_days=resolve_sip_start_days(inputs),
        explicit_date=inputs.get("sip_start_date"),
        step_up_enabled=bool(inputs.get("step_up_enabled", False)),
        step_up_frequency=str(inputs.get("step_up_frequency", "6 months")),
        step_up_by=str(inputs.get("step_up_by", "500")),
        step_up_max_amount=str(inputs.get("step_up_max_amount", "30,900")),
        folio_number=str(inputs["folio_number"]),
        accept_terms=bool(inputs.get("accept_diy_terms", True)),
        expected_selected_count=(
            int(expected["selected_funds_count"]) if "selected_funds_count" in expected else None
        ),
        expected_confirm_add_funds_enabled=confirm_add_funds_enabled,
        click_custom_end_date=MultiSipDiyPage.should_click_custom_end_date(inputs, expected),
        add_distributor_enabled=dist["enabled"],
        arn_code=dist["arn_code"],
        execution_only=dist["execution_only"],
        euin=dist["euin"],
        select_euin_option=dist["select_euin_option"],
        submit_add_distributor=dist["submit"],
    )

    if not confirmed_funds:
        if expected.get("add_distributor_disabled"):
            diy.expect_add_distributor_disabled()
        if "url_contains" in expected:
            diy.expect_url_contains(str(expected["url_contains"]))
        return

    if inputs.get("toggle_terms_uncheck", False):
        diy.expect_start_sip_enabled()
        diy.set_diy_terms(False)

    if expected.get("start_sip_disabled") or expected.get("start_sip_enabled") is False:
        diy.expect_start_sip_disabled()

    if expected.get("step_up_blocked"):
        diy.expect_diy_blocked_on_step_up()

    if expected.get("start_sip_enabled"):
        diy.expect_start_sip_enabled()

    if inputs.get("submit_start_sip", False):
        diy.click_start_sip()
        if "confirmation_otp" in inputs:
            diy.enter_otp_digits(str(inputs["confirmation_otp"]))
            diy.expect_diy_otp_rejected()
        else:
            diy.enter_confirmation_otp(str(inputs["otp"]))

    if "url_contains" in expected:
        diy.expect_url_contains(str(expected["url_contains"]))


@pytest.mark.parametrize("test_case", TEST_PARAMS)
def test_multisip_diy_journey(
    test_case: dict[str, Any],
    test_artifacts: dict[str, Any],
    target_env: str,
) -> None:
    """Execute positive, negative, and boundary Multi-SIP DIY page test cases."""
    tc_id = str(test_case["tc_id"])
    scope = str(test_case["scope"])
    inputs = dict(test_case["inputs"])
    expected = dict(test_case["expected"])

    allure.dynamic.title(f"[{tc_id}] {test_case['test_name']}")

    diy = _navigate_to_diy_page(test_artifacts, tc_id, inputs, target_env)

    if scope == "diy_fund_zero":
        diy.click_add_funds()
        diy.click_all_funds_tab()
        diy.expect_add_funds_disabled()
        if "url_contains" in expected:
            diy.expect_url_contains(str(expected["url_contains"]))
        return

    if scope == "diy_config":
        _execute_diy_config_case(diy, inputs, expected)
        return

    raise ValueError(f"Unsupported DIY test scope '{scope}' in {tc_id}")
