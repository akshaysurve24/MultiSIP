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

from config.browser_config import (
    BrowserPool,
    get_browser_display_name,
    normalize_browser_mode,
    resolve_item_browser,
)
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
    group.addoption(
        "--run-browser",
        action="store",
        default=None,
        help="Browser mode: json (use per-case JSON browser), chrome, or edge (default: json)",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Archive older logs and reset Allure results directory on master node before execution."""
    selected_env = AppURLs.get_env(config.getoption("--env"))
    os.environ["ENV"] = selected_env

    raw_browser_mode = config.getoption("--run-browser") or _get_runtime_setting("BROWSER", "json")
    try:
        selected_browser_mode = normalize_browser_mode(raw_browser_mode)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    setattr(config, "_browser_mode", selected_browser_mode)
    os.environ["TEST_BROWSER_MODE"] = selected_browser_mode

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


def _resolve_artifact_id(request: pytest.FixtureRequest, tc_id: str, browser_display: str) -> str:
    """Append browser suffix to media/trace IDs when a test case runs on multiple browsers."""
    callspec = getattr(request.node, "callspec", None)
    if callspec and "test_case" in callspec.params:
        tc = callspec.params["test_case"]
        if isinstance(tc, dict) and tc.get("_multi_browser"):
            return f"{tc_id}_{browser_display}"
    return tc_id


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
def browser_mode(pytestconfig: pytest.Config) -> str:
    """Return resolved browser execution mode ('json', 'chrome', or 'edge')."""
    cached = getattr(pytestconfig, "_browser_mode", None)
    if cached:
        return str(cached)
    raw = pytestconfig.getoption("--run-browser") or _get_runtime_setting("BROWSER", "json")
    return normalize_browser_mode(raw)


@pytest.fixture(scope="session")
def browser_pool(
    playwright_instance: Playwright,
    pytestconfig: pytest.Config,
    is_headless: bool,
) -> Generator[BrowserPool, None, None]:
    """Manage reusable Chrome and Edge Browser instances per xdist worker."""
    slowmo_cli = pytestconfig.getoption("--run-slowmo")
    slow_mo = slowmo_cli if slowmo_cli is not None else int(_get_runtime_setting("SLOW_MO", "0"))
    chrome_channel = _get_runtime_setting("CHROME_CHANNEL", "") or None

    pool = BrowserPool(
        playwright=playwright_instance,
        headless=is_headless,
        slow_mo=slow_mo,
        chrome_channel=chrome_channel,
    )
    try:
        yield pool
    finally:
        pool.close_all()


@pytest.fixture(scope="function")
def browser_name(request: pytest.FixtureRequest, browser_mode: str) -> str:
    """Resolve deterministic browser ('chrome' or 'edge') for the current test item."""
    return resolve_item_browser(request.node, mode=browser_mode)


@pytest.fixture(scope="function")
def browser(browser_pool: BrowserPool, browser_name: str) -> Browser:
    """Provide a reused Chrome or Edge Browser instance for the current test."""
    return browser_pool.get_browser(browser_name)


@pytest.fixture(scope="function")
def test_artifacts(
    request: pytest.FixtureRequest,
    browser: Browser,
    browser_name: str,
    is_headless: bool,
    execution_logger: ExecutionLogger,
    worker_id: str,
) -> Generator[dict[str, Any], None, None]:
    """Provide isolated BrowserContext, Page, MediaManager, TraceManager, and ApiNetworkLogger per test."""
    tc_id = _resolve_tc_id(request)
    attempt = int(getattr(request.node, "execution_count", 1))
    timeout_ms = int(_get_runtime_setting("TIMEOUT", "30000"))
    browser_display = get_browser_display_name(browser_name)
    artifact_id = _resolve_artifact_id(request, tc_id, browser_display)

    allure.dynamic.parameter("browser", browser_display)
    allure.dynamic.label("browser", browser_display)

    media = MediaManager(mode="tests", identifier=artifact_id, attempt=attempt)
    tracer = TraceManager(mode="tests", identifier=artifact_id, attempt=attempt)
    api_logger = ApiNetworkLogger(
        context_label=f"{tc_id}_{browser_display}_attempt{attempt}",
        worker_id=worker_id,
    )

    execution_logger.info(
        f"Starting test case (attempt {attempt}) | Browser={browser_display}",
        tc_id=tc_id,
    )

    context_options: dict[str, Any] = {
        "reduced_motion": "reduce",
    }
    if not is_headless:
        context_options["no_viewport"] = True
    else:
        context_options["viewport"] = {"width": 1440, "height": 900}

    context: BrowserContext = browser.new_context(**context_options)
    context.set_default_timeout(timeout_ms)

    page: Page | None = None
    try:
        tracer.start(context)
        page = context.new_page()
        api_logger.attach(page)

        artifacts = {
            "tc_id": tc_id,
            "attempt": attempt,
            "browser_name": browser_display,
            "context": context,
            "page": page,
            "media": media,
            "tracer": tracer,
            "logger": execution_logger,
            "api_logger": api_logger,
        }
        yield artifacts
    finally:
        outcome = _resolve_outcome(request.node)
        final_shot: Path | None = None
        if page is not None:
            final_shot = media.capture_screenshot(page, step_name="final_state", outcome=outcome)
        execution_logger.outcome(
            outcome,
            f"Completed attempt {attempt} on {browser_display} with status {outcome}",
            tc_id=tc_id,
        )

        trace_path = tracer.stop_and_save(context, outcome=outcome)
        try:
            context.close()
        except Exception:
            pass

        if final_shot and final_shot.exists():
            allure.attach.file(
                str(final_shot),
                name=f"{tc_id}_{browser_display}_attempt{attempt}_{outcome}_screenshot",
                attachment_type=allure.attachment_type.PNG,
            )
        if trace_path and trace_path.exists():
            allure.attach.file(
                str(trace_path),
                name=f"{tc_id}_{browser_display}_attempt{attempt}_{outcome}_trace.zip",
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
