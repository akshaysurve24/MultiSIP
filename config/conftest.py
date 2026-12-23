"""Pytest configuration, JSON-driven multi-browser pool, xdist-safe fixtures, and reporting."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Generator

import allure
import pytest
from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.urls import AppURLs
from utils.allure_helper import ALLURE_RESULTS_DIR, generate_allure_report
from utils.cookie_handler import get_chromium_launch_args, register_cookie_popup_handler
from utils.env_loader import get_runtime_setting as _get_runtime_setting
from utils.logger import ApiNetworkLogger, ExecutionLogger, archive_old_logs
from utils.media_manager import MediaManager, archive_old_test_screenshots
from utils.trace_manager import TraceManager, archive_old_test_traces

SUPPORTED_BROWSERS: tuple[str, ...] = ("chrome", "edge", "firefox")
BOTH_BROWSERS: tuple[str, ...] = ("chrome", "edge")
BROWSER_DISPLAY_NAMES: dict[str, str] = {
    "chrome": "Chrome",
    "edge": "Edge",
    "firefox": "Firefox",
}
_BROWSER_ALIASES: dict[str, str] = {
    "chrome": "chrome",
    "chromium": "chrome",
    "edge": "edge",
    "msedge": "edge",
    "firefox": "firefox",
    "ff": "firefox",
    "f": "firefox",
    "c": "chromium",
    "e": "msedge"
}


def _is_master_node(config: pytest.Config) -> bool:
    return not hasattr(config, "workerinput")


def _get_worker_id(config: pytest.Config) -> str:
    workerinput = getattr(config, "workerinput", None)
    if isinstance(workerinput, dict):
        return str(workerinput.get("workerid", "gw0"))
    return "master"


def normalize_browser_mode(raw_mode: str | None) -> str:
    """Validate and normalize CLI/env browser mode ('json', 'chrome', 'edge', or 'firefox')."""
    cleaned = (raw_mode or "json").strip().lower()
    if cleaned == "json":
        return "json"
    if cleaned in _BROWSER_ALIASES:
        return _BROWSER_ALIASES[cleaned]
    valid = "json, chrome, chromium, edge, msedge, firefox, ff"
    raise ValueError(f"Unsupported browser option '{raw_mode}'. Valid options: {valid}.")


def get_browser_display_name(browser_name: str) -> str:
    """Return human-readable browser name ('Chrome', 'Edge', or 'Firefox') for logs and Allure."""
    cleaned = str(browser_name).strip().lower()
    canonical = _BROWSER_ALIASES.get(cleaned, cleaned)
    return BROWSER_DISPLAY_NAMES.get(canonical, str(browser_name).title())


def _expand_browser_token(token: Any, tc_id: str | None = None) -> list[str]:
    """Normalize a single browser token into canonical list ('chrome'/'edge'/'firefox')."""
    if not isinstance(token, str):
        raise ValueError(
            f"Unsupported browser entry {token!r} for test case '{tc_id or 'unknown'}'. "
            "Expected 'chromium', 'chrome', 'edge', 'msedge', 'firefox', 'both', or 'all'."
        )
    cleaned = token.strip().lower()
    if cleaned == "both":
        return list(BOTH_BROWSERS)
    if cleaned == "all":
        return list(SUPPORTED_BROWSERS)
    if cleaned in _BROWSER_ALIASES:
        return [_BROWSER_ALIASES[cleaned]]
    raise ValueError(
        f"Unsupported browser '{token}' for test case '{tc_id or 'unknown'}'. "
        "Valid values: 'chromium', 'chrome', 'edge', 'msedge', 'firefox', 'both', 'all', "
        "or ['chromium', 'edge', 'firefox']."
    )


def parse_case_browsers(
    raw_browser: Any,
    default: str = "chrome",
    tc_id: str | None = None,
) -> list[str]:
    """Parse a JSON test case's 'browser' field into deduplicated canonical browser names."""
    if raw_browser is None:
        return [default]

    tokens: list[Any]
    if isinstance(raw_browser, str):
        cleaned = raw_browser.strip()
        if not cleaned:
            return [default]
        tokens = [p.strip() for p in cleaned.split(",") if p.strip()] if "," in cleaned else [cleaned]
    elif isinstance(raw_browser, (list, tuple)):
        if not raw_browser:
            raise ValueError(f"Browser list cannot be empty for test case '{tc_id or 'unknown'}'.")
        tokens = list(raw_browser)
    else:
        raise ValueError(
            f"Unsupported browser value {raw_browser!r} for test case '{tc_id or 'unknown'}'. "
            "Expected 'chromium', 'edge', 'firefox', 'both', 'all', or a list of browsers."
        )

    resolved: list[str] = []
    for token in tokens:
        for name in _expand_browser_token(token, tc_id=tc_id):
            if name not in resolved:
                resolved.append(name)

    return resolved or [default]


def _get_test_case_param(item: pytest.Item) -> dict[str, Any] | None:
    """Return parametrized JSON test_case payload attached to item, if present."""
    callspec = getattr(item, "callspec", None)
    params = getattr(callspec, "params", None) if callspec is not None else None
    if isinstance(params, dict):
        tc = params.get("test_case")
        if isinstance(tc, dict):
            return tc
    return None


def _resolve_browser_mode(config: pytest.Config) -> str:
    """Resolve and cache browser mode from CLI (--run-browser) or environment (BROWSER)."""
    cached = getattr(config, "_browser_mode", None)
    if cached:
        return str(cached)
    raw = config.getoption("--run-browser") or _get_runtime_setting("BROWSER", "json")
    resolved = normalize_browser_mode(raw)
    setattr(config, "_browser_mode", resolved)
    return resolved


def _resolve_item_browser(item: pytest.Item, mode: str = "json") -> str:
    """Resolve concrete browser ('chrome', 'edge', or 'firefox') for the given test item."""
    normalized_mode = normalize_browser_mode(mode)
    if normalized_mode in SUPPORTED_BROWSERS:
        return normalized_mode

    test_case = _get_test_case_param(item)
    if test_case is not None:
        if "_target_browser" in test_case:
            target = str(test_case["_target_browser"]).strip().lower()
            if target in _BROWSER_ALIASES:
                return _BROWSER_ALIASES[target]
        if "browser" in test_case:
            tc_id = str(test_case.get("tc_id") or item.name)
            return parse_case_browsers(test_case["browser"], tc_id=tc_id)[0]

    return "chrome"


class BrowserPool:
    """Session-scoped lazy Playwright browser pool reusing Chrome, Edge, and Firefox per worker."""

    def __init__(
        self,
        playwright: Playwright,
        headless: bool,
        slow_mo: int = 0,
        chrome_channel: str | None = None,
    ) -> None:
        self._playwright = playwright
        self._headless = headless
        self._slow_mo = slow_mo
        self._chrome_channel = chrome_channel
        self._browsers: dict[str, Browser] = {}

    def _build_launch_kwargs(self, browser_name: str) -> dict[str, Any]:
        """Build Playwright launch arguments for Chrome, Microsoft Edge, or Firefox."""
        kwargs: dict[str, Any] = {
            "headless": self._headless,
            "slow_mo": self._slow_mo,
        }
        if browser_name == "firefox":
            return kwargs

        kwargs["args"] = get_chromium_launch_args(headless=self._headless)
        if browser_name == "edge":
            kwargs["channel"] = "msedge"
        elif browser_name == "chrome" and self._chrome_channel:
            kwargs["channel"] = self._chrome_channel
        return kwargs

    def get_browser(self, browser_name: str) -> Browser:
        """Return a connected Browser for 'chrome', 'edge', or 'firefox', launching lazily once."""
        normalized = normalize_browser_mode(browser_name)
        if normalized not in SUPPORTED_BROWSERS:
            raise ValueError(
                f"Expected concrete browser 'chrome', 'edge', or 'firefox', got '{browser_name}'."
            )

        existing = self._browsers.get(normalized)
        if existing is not None and existing.is_connected():
            return existing

        launch_kwargs = self._build_launch_kwargs(normalized)
        browser_type = (
            self._playwright.firefox if normalized == "firefox" else self._playwright.chromium
        )
        try:
            launched = browser_type.launch(**launch_kwargs)
        except Exception as exc:
            display = get_browser_display_name(normalized)
            hints = {
                "edge": (
                    "Ensure Microsoft Edge is installed or run 'playwright install msedge', "
                    "or pass '--run-browser=chrome' for Chrome-only execution."
                ),
                "firefox": (
                    "Run 'playwright install firefox' to install the Firefox browser binary, "
                    "or pass '--run-browser=chrome' for Chrome-only execution."
                ),
                "chrome": "Run 'playwright install chromium' to install the Chromium browser binary.",
            }
            raise RuntimeError(
                f"Failed to launch {display} browser (headless={self._headless}). {hints[normalized]}"
            ) from exc

        self._browsers[normalized] = launched
        return launched

    def close_all(self) -> None:
        """Close all launched browser instances safely on session teardown."""
        for instance in list(self._browsers.values()):
            try:
                if instance.is_connected():
                    instance.close()
            except Exception:
                pass
        self._browsers.clear()


def pytest_addoption(parser: pytest.Parser, pluginmanager: Any) -> None:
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
        help="Browser mode: json (use per-case JSON browser), chrome, edge, or firefox (default: json)",
    )
    if not pluginmanager.has_plugin("playwright"):
        group.addoption(
            "--headed",
            action="store_true",
            default=False,
            help="Run browser tests in headed (visible UI) mode",
        )


def pytest_configure(config: pytest.Config) -> None:
    """Archive older logs and reset Allure results directory on master node before execution."""
    selected_env = AppURLs.get_env(config.getoption("--env"))
    os.environ["ENV"] = selected_env

    try:
        os.environ["TEST_BROWSER_MODE"] = _resolve_browser_mode(config)
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc

    if _is_master_node(config) and not getattr(config.option, "collectonly", False):
        archive_old_logs()
        archive_old_test_screenshots()
        archive_old_test_traces()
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
    tc = _get_test_case_param(request.node)
    if tc is not None and tc.get("tc_id"):
        return str(tc["tc_id"])
    return re.sub(r"[^A-Za-z0-9._-]+", "_", request.node.name).strip("_")


def _resolve_artifact_id(request: pytest.FixtureRequest, tc_id: str, browser_display: str) -> str:
    """Append browser suffix to media/trace IDs when a test case runs on multiple browsers."""
    tc = _get_test_case_param(request.node)
    if tc is not None and tc.get("_multi_browser"):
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
    """Return resolved browser execution mode ('json', 'chrome', 'edge', or 'firefox')."""
    return _resolve_browser_mode(pytestconfig)


@pytest.fixture(scope="session")
def browser_pool(
    playwright_instance: Playwright,
    pytestconfig: pytest.Config,
    is_headless: bool,
) -> Generator[BrowserPool, None, None]:
    """Manage reusable Chrome, Edge, and Firefox Browser instances per xdist worker."""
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
    """Resolve deterministic browser ('chrome', 'edge', or 'firefox') for the current test."""
    return _resolve_item_browser(request.node, mode=browser_mode)


@pytest.fixture(scope="function")
def browser(browser_pool: BrowserPool, browser_name: str) -> Browser:
    """Provide a reused Chrome, Edge, or Firefox Browser instance for the current test."""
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
    attempt_label = f"{tc_id}_{browser_display}_attempt{attempt}"

    allure.dynamic.parameter("browser", browser_display)
    allure.dynamic.label("browser", browser_display)

    media = MediaManager(mode="tests", identifier=artifact_id, attempt=attempt)
    tracer = TraceManager(mode="tests", identifier=artifact_id, attempt=attempt)
    api_logger = ApiNetworkLogger(context_label=attempt_label, worker_id=worker_id)

    execution_logger.info(
        f"Starting test case (attempt {attempt}) | Browser={browser_display}",
        tc_id=tc_id,
    )

    context_options: dict[str, Any] = {
        "reduced_motion": "reduce",
    }
    if not is_headless and browser_name != "firefox":
        context_options["no_viewport"] = True
    else:
        context_options["viewport"] = {"width": 1440, "height": 900}

    context: BrowserContext = browser.new_context(**context_options)
    context.clear_cookies()
    context.set_default_timeout(timeout_ms)

    page: Page | None = None
    try:
        tracer.start(context)
        page = context.new_page()
        register_cookie_popup_handler(page, logger=execution_logger, tc_id=tc_id)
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
        if outcome == "PASS" and media.allure_screenshot and media.allure_screenshot.exists():
            # Attach the transaction-generated page screenshot instead of post-Back-to-Home dashboard.
            final_shot = media.allure_screenshot
            shot_name = f"{attempt_label}_{outcome}_transaction_screenshot"
        else:
            final_shot = (
                media.capture_screenshot(page, step_name="final_state", outcome=outcome)
                if page is not None
                else None
            )
            shot_name = f"{attempt_label}_{outcome}_screenshot"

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

        final_shot_name = final_shot.name if final_shot is not None else None
        final_dir = media.finalize(outcome)
        if final_shot_name is not None:
            final_shot = final_dir / final_shot_name
        execution_logger.info(
            f"Screenshots folder finalized: {final_dir}",
            tc_id=tc_id,
        )

        if final_shot and final_shot.exists():
            allure.attach.file(
                str(final_shot),
                name=shot_name,
                attachment_type=allure.attachment_type.PNG,
            )
        if trace_path and trace_path.exists():
            allure.attach.file(
                str(trace_path),
                name=f"{attempt_label}_{outcome}_trace.zip",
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
