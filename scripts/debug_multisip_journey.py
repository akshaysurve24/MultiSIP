"""Standalone visual headed slow-motion Multi-SIP end-to-end debugging script.

Usage:
    python -m scripts.debug_multisip_journey
    python scripts/debug_multisip_journey.py --env UAT --slow-mo 800

Data Policy:
    Strictly consumes extracted Multi-SIP test data from config/.env via ScriptRunner
    and dynamic run/date/Faker helpers from utils/data_generator.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pages.billdesk_simulation_page import BilldeskSimulationPage
from pages.dashboard_page import DashboardPage
from pages.login_page import LoginPage
from pages.multisip_diy_page import MultiSipDiyPage
from pages.multisip_landing_page import MultiSipLandingPage
from pages.multisip_payment_page import MultiSipPaymentPage
from pages.multisip_success_page import MultiSipSuccessPage
from utils.data_generator import calculate_t_plus_days, generate_dynamic_reference_id, generate_run_id
from utils.script_runner import ScriptRunner


def run_multisip_visual_journey(
    env: str | None = None,
    slow_mo: int | None = None,
    headless: bool | None = None,
) -> None:
    """Execute the full Multi-SIP DIY journey in headed slow-motion mode."""
    run_id = generate_run_id("MULTISIP_VISUAL")
    ref_tag = generate_dynamic_reference_id("DIY")

    with ScriptRunner(
        script_name="debug_multisip_journey",
        env_override=env,
        slow_mo_override=slow_mo,
        headless_override=headless,
    ) as runner:
        page = runner.page
        assert page is not None and runner.logger is not None and runner.media is not None
        data = runner.env_data
        logger = runner.logger
        media = runner.media

        logger.info(f"Visual run ID={run_id} | Dynamic trace reference={ref_tag}")

        login = LoginPage(page, logger=logger, media=media, tc_id=run_id)
        dashboard = DashboardPage(page, logger=logger, media=media, tc_id=run_id)
        landing = MultiSipLandingPage(page, logger=logger, media=media, tc_id=run_id)
        diy = MultiSipDiyPage(page, logger=logger, media=media, tc_id=run_id)
        payment = MultiSipPaymentPage(page, logger=logger, media=media, tc_id=run_id)
        billdesk = BilldeskSimulationPage(page, logger=logger, media=media, tc_id=run_id)
        success = MultiSipSuccessPage(page, logger=logger, media=media, tc_id=run_id)

        # 1. Login Page (reusable investor login with .env PAN & OTP)
        login.open(env_name=runner.active_env)
        runner.capture_page("01_login_page")
        login.enter_pan(data.pan)
        login.set_terms(True)
        login.click_continue()
        login.enter_otp(data.otp)
        # login.expect_url_contains("/dashboard", timeout=20000)

        # 2. Dashboard Page -> Dismiss Nominee popup -> Transact -> Multi SIP
        dashboard.dismiss_nominee_popup_if_present()
        runner.capture_page("02_dashboard_page")
        dashboard.click_transact()
        dashboard.click_multi_sip()

        # 3. Multi-SIP Landing Page -> Invest now -> Do it yourself
        runner.capture_page("03_multisip_landing_page")
        landing.click_invest_now()
        landing.click_do_it_yourself()

        # 4. Multi-SIP DIY Configuration & Explore Funds
        runner.capture_page("04_multisip_diy_initial")
        diy.click_add_funds()
        diy.click_all_funds_tab()
        runner.capture_page("05_explore_all_funds")
        diy.select_funds(data.funds)
        diy.confirm_add_funds()

        # Calculate T+2 SIP start date dynamically via data_generator.py
        # t_plus_date = calculate_t_plus_days(days=data.sip_t_plus_days)
        # diy.set_sip_start_date(days=data.sip_t_plus_days, explicit_date=t_plus_date)

        if data.step_up_enabled:
            diy.configure_step_up(
                frequency=data.step_up_frequency,
                step_up_by=data.step_up_by,
                max_amount=data.step_up_max_amount,
            )

        diy.select_folio(data.folio_number)
        diy.set_diy_terms(True)
        runner.capture_page("06_multisip_diy_configured")
        diy.click_start_sip()
        diy.enter_confirmation_otp(data.otp)

        # 5. Payment Preview Page (ROTM -> Bank -> Mandate Amount -> Proceed)
        runner.capture_page("07_multisip_payment_preview")
        payment.expand_new_one_time_mandate()
        payment.expand_new_one_time_mandate_inner()
        payment.select_bank(data.bank_name)
        payment.enter_mandate_amount(data.mandate_amount)
        runner.capture_page("08_multisip_payment_filled")
        payment.click_proceed()

        # 6. BillDesk Simulation Page
        billdesk.select_status(data.billdesk_status)
        runner.capture_page("09_billdesk_simulation")
        expected_redirect = "/multi-sip/success" if data.billdesk_status.lower() == "success" else ""
        billdesk.submit(expected_url_fragment=expected_redirect)

        # 7. Multi-SIP Success Page -> Track Status -> Back to Home
        if data.billdesk_status.lower() == "success":
            success.verify_success_page()
            runner.capture_page("10_multisip_success")
            success.extract_and_save_transaction(
                folio_number=data.folio_number,
                source="scripts",
                env_name=runner.active_env,
            )
            success.click_track_status()
            runner.capture_page("11_multisip_track_status")
            success.close_track_status()
            runner.capture_page("11.5_close_popup_track_status")
            success.click_back_to_home()
            runner.capture_page("12_after_back_to_home")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Multi-SIP visual slow-motion E2E script.")
    parser.add_argument("--env", default=None, help="Target environment: UAT or PROD")
    parser.add_argument("--slow-mo", type=int, default=None, help="Slow motion delay in ms")
    parser.add_argument(
        "--headless",
        action="store_true",
        default=None,
        help="Optional headless override (defaults to headed from config/.env)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run_multisip_visual_journey(
        env=args.env,
        slow_mo=args.slow_mo,
        headless=args.headless,
    )
