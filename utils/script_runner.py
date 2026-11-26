"""Shared context manager and strict .env test-data loader exclusively for scripts/ visual runs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from config.urls import AppURLs
from utils.allure_helper import generate_allure_report, now_ms, write_script_allure_result
from utils.logger import ApiNetworkLogger, ExecutionLogger, archive_old_logs
from utils.media_manager import MediaManager
from utils.trace_manager import TraceManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = PROJECT_ROOT / "config" / ".env"


@dataclass(frozen=True)
class ScriptEnvData:
    """Extracted Multi-SIP test data loaded strictly from config/.env for scripts/."""

    env: str
    headless: bool
    slow_mo: int
    timeout_ms: int
    pan: str
    otp: str
    funds: list[str]
    sip_t_plus_days: int
    step_up_enabled: bool
    step_up_frequency: str
    step_up_by: str
    step_up_max_amount: str
    folio_number: str
    bank_name: str
    mandate_amount: str
    billdesk_status: str


def load_script_env_data(env_path: Path = ENV_FILE_PATH) -> ScriptEnvData:
    """Strictly load extracted Multi-SIP test data from config/.env for scripts/ only."""
    if not env_path.exists():
        raise FileNotFoundError(
            f"Missing {env_path}. Visual scripts in scripts/ strictly require config/.env."
        )

    values = dotenv_values(env_path)

    def _require(key: str) -> str:
        val = (values.get(key) or "").strip()
        if not val:
            raise ValueError(f"Required .env key '{key}' is missing or empty in {env_path}")
        return val

    raw_funds = _require("MULTISIP_FUNDS")
    funds = [item.strip() for item in raw_funds.split(",") if item.strip()]
    if not funds:
        raise ValueError("MULTISIP_FUNDS in config/.env must contain at least one fund name.")

    return ScriptEnvData(
        env=AppURLs.get_env(values.get("ENV")),
        headless=(values.get("SCRIPT_HEADLESS", "false").strip().lower() in {"true", "1", "yes"}),
        slow_mo=int(values.get("SCRIPT_SLOW_MO", "700")),
        timeout_ms=int(values.get("TIMEOUT", "30000")),
        pan=_require("MULTISIP_PAN"),
        otp=_require("MULTISIP_OTP"),
        funds=funds,
        sip_t_plus_days=int(_require("MULTISIP_SIP_T_PLUS_DAYS")),
        step_up_enabled=(values.get("MULTISIP_STEP_UP_ENABLED", "true").strip().lower() in {"true", "1", "yes"}),
        step_up_frequency=_require("MULTISIP_STEP_UP_FREQUENCY"),
        step_up_by=_require("MULTISIP_STEP_UP_BY"),
        step_up_max_amount=_require("MULTISIP_STEP_UP_MAX_AMOUNT"),
        folio_number=_require("MULTISIP_FOLIO_NUMBER"),
        bank_name=_require("MULTISIP_BANK_NAME"),
        mandate_amount=_require("MULTISIP_MANDATE_AMOUNT"),
        billdesk_status=_require("MULTISIP_BILLDESK_STATUS"),
    )


class ScriptRunner:
    """Context manager orchestrating slow-mo headed browser, logs, media, traces, and Allure."""

    def __init__(
        self,
        script_name: str,
        env_override: str | None = None,
        slow_mo_override: int | None = None,
        headless_override: bool | None = None,
    ) -> None:
        self.script_name = script_name
        self.env_data = load_script_env_data()
        self.active_env = AppURLs.get_env(env_override or self.env_data.env)
        self.headless = self.env_data.headless if headless_override is None else headless_override
        self.slow_mo = self.env_data.slow_mo if slow_mo_override is None else slow_mo_override

        self.logger: ExecutionLogger | None = None
        self.api_logger: ApiNetworkLogger | None = None
        self.media: MediaManager | None = None
        self.tracer: TraceManager | None = None

        self._pw: Playwright | None = None
        self.browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self._start_ms: int = 0
        self.outcome: str = "PASS"
        self.error_message: str = ""

    def __enter__(self) -> "ScriptRunner":
        archive_old_logs()
        self._start_ms = now_ms()
        self.logger = ExecutionLogger(run_label=self.script_name)
        self.api_logger = ApiNetworkLogger(context_label=self.script_name)
        self.media = MediaManager(mode="scripts", identifier=self.script_name)
        self.tracer = TraceManager(mode="scripts", identifier=self.script_name)

        self.logger.info(
            f"Starting visual script '{self.script_name}' | ENV={self.active_env} "
            f"| HEADLESS={self.headless} | SLOW_MO={self.slow_mo}ms"
        )

        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo,
            args=["--start-maximized"],
        )
        self.context = self.browser.new_context(
            no_viewport=True,
            reduced_motion="reduce",
            record_video_dir=str(self.media.video_staging_dir),
        )
        self.context.set_default_timeout(self.env_data.timeout_ms)
        self.tracer.start(self.context)

        self.page = self.context.new_page()
        self.api_logger.attach(self.page)
        return self

    def capture_page(self, page_label: str) -> Path | None:
        """Capture a page-wise full-page screenshot inside the date-named script folder."""
        if not self.media or not self.page:
            return None
        path = self.media.capture_screenshot(self.page, step_name=page_label)
        if path and self.logger:
            self.logger.info(f"Page screenshot saved: {path}")
        return path

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        stop_ms = now_ms()
        if exc_type is not None:
            msg = f"{exc_type.__name__}: {exc_val}"
            self.error_message = msg
            if "Timeout" in exc_type.__name__ or "Timeout" in str(exc_val):
                self.outcome = "TIMEOUT"
            elif exc_type is AssertionError:
                self.outcome = "FAIL"
            else:
                self.outcome = "ERROR"

            if self.page and not self.page.is_closed() and self.media:
                self.media.capture_screenshot(self.page, step_name=f"final_{self.outcome.lower()}")
            if self.logger:
                self.logger.outcome(self.outcome, msg)
        else:
            self.outcome = "PASS"
            if self.logger:
                self.logger.outcome("PASS", f"Visual script '{self.script_name}' completed.")

        trace_path: Path | None = None
        video_path: Path | None = None

        if self.context and self.tracer:
            trace_path = self.tracer.stop_and_save(self.context, outcome=self.outcome)
        if self.context:
            try:
                self.context.close()
            except Exception:
                pass
        if self.media:
            video_path = self.media.finalize_video(self.page, outcome=self.outcome)
        if self.browser:
            try:
                self.browser.close()
            except Exception:
                pass
        if self._pw:
            try:
                self._pw.stop()
            except Exception:
                pass

        if self.logger:
            if trace_path:
                self.logger.info(f"Trace archive saved: {trace_path}")
            if video_path:
                self.logger.info(f"Video recording saved: {video_path}")

        attachments: list[tuple[str, Path]] = []
        if self.media:
            for idx, shot in enumerate(self.media.screenshots, start=1):
                attachments.append((f"Screenshot {idx}: {shot.name}", shot))
        if video_path:
            attachments.append(("Screen Recording", video_path))
        if trace_path:
            attachments.append(("Playwright Trace (.zip)", trace_path))
        if self.logger:
            attachments.append(("Execution Log", self.logger.log_path))
        if self.api_logger and self.api_logger.log_path.exists():
            attachments.append(("API Network Log", self.api_logger.log_path))

        write_script_allure_result(
            script_name=self.script_name,
            outcome=self.outcome,
            start_ms=self._start_ms,
            stop_ms=stop_ms,
            steps=self.logger.records if self.logger else [],
            error_message=self.error_message,
            attachments=attachments,
            labels={"env": self.active_env, "mode": "visual-script"},
        )
        report_index, engine = generate_allure_report()
        if self.logger:
            self.logger.info(f"Allure report generated ({engine}): {report_index}")

        # Never suppress exceptions so CLI exit status stays accurate on failures
        return False
