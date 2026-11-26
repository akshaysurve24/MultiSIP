"""Pytest configuration, xdist-safe fixtures, retry/timeout hooks, and auto-reporting."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Generator

import allure
import pytest
from dotenv import dotenv_values
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.urls import AppURLs
from utils.allure_helper import ALLURE_RESULTS_DIR, generate_allure_report
from utils.logger import ApiNetworkLogger, ExecutionLogger, archive_old_logs
from utils.media_manager import MediaManager
from utils.trace_manager import TraceManager

ENV_PATH = PROJECT_ROOT / "config" / ".env"

# Runtime-only settings from config/.env (never loads MULTISIP_* script test data into tests/)
_RUNTIME_ENV = dotenv_values(ENV_PATH) if ENV_PATH.exists() else {}


def _get_runtime_setting(key: str, default: str) -> str:
    return (os.getenv(key) or _RUNTIME_ENV.get(key) or default).strip()


def _is_master_node(config: pytest.Config) -> bool:
    return not hasattr(config, "workerinput")


def _get_worker_id(config: pytest.Config) -> str:
    workerinput = getattr(config, "workerinput", None)
    if isinstance(workerinput, dict):
        return str(workerinput.get("workerid", "gw0"))
    return "master"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register framework-specific CLI options without colliding with plugin flags."""
    group = parser.getgroup("multisip-framework", "Multi-SIP Automation Framework options")
    group.addoption(
        "--env",
        action="store",
        default=_get_runtime_setting("ENV", "UAT"),
        help="Target environment: UAT or PROD (default: UAT)",
    )
    group.addoption(
        "--run-headless",
        action="store",
        default=None,
        help="Override headless mode for tests: true or false",
    )
    group.addoption(
        "--run-slowmo",
        action="store",
        type=int,
        default=None,
        help="Override slow_mo delay in milliseconds for tests",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Archive older logs and reset Allure results directory on master node before execution."""
    selected_env = AppURLs.get_env(config.getoption("--env"))
    os.environ["ENV"] = selected_env

    if _is_master_node(config) and not getattr(config.option, "collectonly", False):
        archive_old_logs()
        ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        for stale in ALLURE_RESULTS_DIR.iterdir():
            if stale.name == ".gitkeep":
                continue
            if stale.is_file():
                stale.unlink(missing_ok=True)


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Generator[None, None, None]:
    """Store setup/call/teardown reports and detect TIMEOUT outcomes cleanly."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)

    if rep.failed and call.excinfo is not None:
        exc_text = f"{call.excinfo.typename}: {call.excinfo.value}"
        if "Timeout" in call.excinfo.typename or "Timeout" in exc_text:
            setattr(item, "timed_out", True)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Automatically generate the Allure HTML report after all tests finish on master."""
    if _is_master_node(session.config) and not getattr(session.config.option, "collectonly", False):
        report_index, engine = generate_allure_report()
        print(f"\n[ALLURE REPORT] Automatically generated ({engine}): {report_index}")


def _resolve_tc_id(request: pytest.FixtureRequest) -> str:
    """Extract TC_ID from parametrized JSON test_case or fallback to node name."""
    callspec = getattr(request.node, "callspec", None)
    if callspec and "test_case" in callspec.params:
        tc = callspec.params["test_case"]
        if isinstance(tc, dict) and tc.get("tc_id"):
            return str(tc["tc_id"])
    return re.sub(r"[^A-Za-z0-9._-]+", "_", request.node.name).strip("_")


def _resolve_outcome(item: pytest.Item) -> str:
    """Determine normalized test outcome: PASS, FAIL, ERROR, or TIMEOUT."""
    if getattr(item, "timed_out", False):
        return "TIMEOUT"
    rep_setup = getattr(item, "rep_setup", None)
    rep_call = getattr(item, "rep_call", None)
    if rep_setup and rep_setup.failed:
        return "ERROR"
    if rep_call:
        if rep_call.passed:
            return "PASS"
        if rep_call.failed:
            longrepr = str(getattr(rep_call, "longreprtext", ""))
            if "Timeout" in longrepr:
                return "TIMEOUT"
            return "FAIL"
    return "ERROR"


@pytest.fixture(scope="session")
def target_env(pytestconfig: pytest.Config) -> str:
    """Return resolved target environment ('UAT' or 'PROD')."""
    return AppURLs.get_env(pytestconfig.getoption("--env"))


@pytest.fixture(scope="session")
def worker_id(pytestconfig: pytest.Config) -> str:
    """Return current pytest-xdist worker ID ('master', 'gw0', 'gw1', ...)."""
    return _get_worker_id(pytestconfig)


@pytest.fixture(scope="session")
def execution_logger(worker_id: str) -> ExecutionLogger:
    """Worker-isolated execution logger writing step-by-step PASS/FAIL/ERROR/TIMEOUT records."""
    return ExecutionLogger(run_label="pytest_suite", worker_id=worker_id)


@pytest.fixture(scope="session")
def playwright_instance() -> Generator[Playwright, None, None]:
    """Start a session-scoped Playwright controller per worker."""
    with sync_playwright() as pw:
        yield pw


@pytest.fixture(scope="session")
def is_headless(pytestconfig: pytest.Config) -> bool:
    """Resolve effective headless mode for the pytest session."""
    headless_cli = pytestconfig.getoption("--run-headless")
    headed_plugin = pytestconfig.getoption("--headed", default=False)
    if headless_cli is not None:
        return headless_cli.strip().lower() in {"true", "1", "yes"}
    if headed_plugin:
        return False
    return _get_runtime_setting("HEADLESS", "true").lower() in {"true", "1", "yes"}


@pytest.fixture(scope="session")
def browser(
    playwright_instance: Playwright,
    pytestconfig: pytest.Config,
    is_headless: bool,
) -> Generator[Browser, None, None]:
    """Launch a Chromium browser per xdist worker respecting headless and slow_mo settings."""
    slowmo_cli = pytestconfig.getoption("--run-slowmo")
    slow_mo = slowmo_cli if slowmo_cli is not None else int(_get_runtime_setting("SLOW_MO", "0"))

    launch_args = ["--start-maximized"] if not is_headless else []
    launched = playwright_instance.chromium.launch(
        headless=is_headless,
        slow_mo=slow_mo,
        args=launch_args,
    )
    yield launched
    launched.close()


@pytest.fixture(scope="function")
def test_artifacts(
    request: pytest.FixtureRequest,
    browser: Browser,
    is_headless: bool,
    execution_logger: ExecutionLogger,
    worker_id: str,
) -> Generator[dict[str, Any], None, None]:
    """Provide isolated BrowserContext, Page, MediaManager, TraceManager, and ApiNetworkLogger per test."""
    tc_id = _resolve_tc_id(request)
    attempt = int(getattr(request.node, "execution_count", 1))
    timeout_ms = int(_get_runtime_setting("TIMEOUT", "30000"))

    media = MediaManager(mode="tests", identifier=tc_id, attempt=attempt)
    tracer = TraceManager(mode="tests", identifier=tc_id, attempt=attempt)
    api_logger = ApiNetworkLogger(context_label=f"{tc_id}_attempt{attempt}", worker_id=worker_id)

    execution_logger.info(f"Starting test case (attempt {attempt})", tc_id=tc_id)

    context_options: dict[str, Any] = {
        "reduced_motion": "reduce",
        "record_video_dir": str(media.video_staging_dir),
    }
    if not is_headless:
        context_options["no_viewport"] = True
    else:
        context_options["viewport"] = {"width": 1440, "height": 900}

    context: BrowserContext = browser.new_context(**context_options)
    context.set_default_timeout(timeout_ms)
    tracer.start(context)

    page: Page = context.new_page()
    api_logger.attach(page)

    artifacts = {
        "tc_id": tc_id,
        "attempt": attempt,
        "context": context,
        "page": page,
        "media": media,
        "tracer": tracer,
        "logger": execution_logger,
        "api_logger": api_logger,
    }

    try:
        yield artifacts
    finally:
        outcome = _resolve_outcome(request.node)
        final_shot = media.capture_screenshot(page, step_name="final_state", outcome=outcome)
        execution_logger.outcome(outcome, f"Completed attempt {attempt} with status {outcome}", tc_id=tc_id)

        trace_path = tracer.stop_and_save(context, outcome=outcome)
        try:
            context.close()
        except Exception:
            pass
        video_path = media.finalize_video(page, outcome=outcome)

        if final_shot and final_shot.exists():
            allure.attach.file(
                str(final_shot),
                name=f"{tc_id}_attempt{attempt}_{outcome}_screenshot",
                attachment_type=allure.attachment_type.PNG,
            )
        if video_path and video_path.exists():
            allure.attach.file(
                str(video_path),
                name=f"{tc_id}_attempt{attempt}_{outcome}_video",
                attachment_type=allure.attachment_type.WEBM,
            )
        if trace_path and trace_path.exists():
            allure.attach.file(
                str(trace_path),
                name=f"{tc_id}_attempt{attempt}_{outcome}_trace.zip",
                extension="zip",
            )
        if execution_logger.log_path.exists():
            allure.attach.file(
                str(execution_logger.log_path),
                name=f"execution_log_{worker_id}",
                attachment_type=allure.attachment_type.TEXT,
            )
        if api_logger.log_path.exists():
            allure.attach.file(
                str(api_logger.log_path),
                name="api_network_log",
                attachment_type=allure.attachment_type.TEXT,
            )


@pytest.fixture(scope="function")
def page(test_artifacts: dict[str, Any]) -> Page:
    """Return the isolated Playwright Page for the current test."""
    return test_artifacts["page"]


@pytest.fixture(scope="function")
def context(test_artifacts: dict[str, Any]) -> BrowserContext:
    """Return the isolated Playwright BrowserContext for the current test."""
    return test_artifacts["context"]
