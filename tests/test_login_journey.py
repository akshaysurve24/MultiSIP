"""JSON-driven Login-only Pytest suite covering the journey up to 'Continue with PAN'."""

from __future__ import annotations

from typing import Any

import allure
import pytest

from pages.login_page import LoginPage
from utils.json_reader import build_pytest_params

TEST_PARAMS = build_pytest_params("login_cases.json")


def _assert_pan_input_constraints(login: LoginPage, expected: dict[str, Any]) -> None:
    """Validate PAN field length and normalized value constraints when specified."""
    if "max_pan_length" in expected:
        login.expect_pan_truncated_to_max(int(expected["max_pan_length"]))
    if "exact_pan_length" in expected:
        login.expect_pan_length(int(expected["exact_pan_length"]))
    if "exact_pan_value" in expected:
        login.expect_pan_value(str(expected["exact_pan_value"]))


def _populate_login_inputs(
    login: LoginPage,
    inputs: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    """Enter PAN and set Login Terms & Conditions in the configured order."""
    pan = str(inputs.get("pan", ""))
    normalize_pan = bool(inputs.get("normalize_pan", True))
    accept_terms = bool(inputs.get("accept_login_terms", True))
    entry_order = str(inputs.get("entry_order", "pan_first")).strip().lower()

    if entry_order not in {"pan_first", "terms_first"}:
        raise ValueError(f"Unsupported entry_order '{entry_order}'. Expected 'pan_first' or 'terms_first'.")

    if entry_order == "terms_first":
        login.set_terms(accept_terms)
        login.expect_continue_disabled()
        login.enter_pan(pan, normalize=normalize_pan)
        _assert_pan_input_constraints(login, expected)
    else:
        login.enter_pan(pan, normalize=normalize_pan)
        _assert_pan_input_constraints(login, expected)
        login.set_terms(accept_terms)

    if inputs.get("toggle_terms_recheck", False):
        login.expect_continue_enabled()
        login.set_terms(False)
        login.expect_continue_disabled()
        login.set_terms(True)


@pytest.mark.parametrize("test_case", TEST_PARAMS)
def test_login_until_continue(
    test_case: dict[str, Any],
    test_artifacts: dict[str, Any],
    target_env: str,
) -> None:
    """Execute positive, negative, and boundary login-only cases up to Continue with PAN."""
    tc_id = str(test_case["tc_id"])
    inputs = dict(test_case["inputs"])
    expected = dict(test_case["expected"])

    allure.dynamic.title(f"[{tc_id}] {test_case['test_name']}")

    login = LoginPage(
        test_artifacts["page"],
        logger=test_artifacts["logger"],
        media=test_artifacts["media"],
        tc_id=tc_id,
    )

    login.open(env_name=target_env)
    _populate_login_inputs(login, inputs, expected)

    if expected.get("continue_disabled"):
        login.expect_continue_disabled()

    if expected.get("continue_enabled"):
        login.expect_continue_enabled()

    if inputs.get("click_continue"):
        login.click_continue()

    if expected.get("otp_prompt_visible"):
        login.expect_otp_prompt_visible()

    if "url_contains" in expected:
        login.expect_url_contains(str(expected["url_contains"]), timeout=8000)
