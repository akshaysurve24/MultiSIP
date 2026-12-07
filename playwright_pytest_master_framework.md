# Master Automation Framework Blueprint: Playwright + Python + Pytest (Domain-Agnostic)

> **Purpose of This Document**
> Hand this specification to any AI coding assistant to scaffold and build a production-grade, domain-agnostic **Playwright (Python) + Pytest** master test automation framework from scratch. Every architectural decision, file responsibility, concurrency rule, security control, and verification check is defined explicitly so the generated codebase is clean, modular, deterministic, non-flaky, and duplication-free.

---

## 1. Non-Negotiable Architectural Principles

Any AI implementing this framework **MUST** adhere to the following rules:

1. **Inbuilt Playwright First (Zero Flaky Patterns)**
   - **Never** use `time.sleep()`, `page.wait_for_timeout()`, or custom polling loops.
   - **Always** use Playwright's inbuilt auto-waiting locators (`get_by_role`, `get_by_label`, `get_by_placeholder`, `get_by_test_id`, `get_by_text`, and `locator` only as a last resort) and inbuilt web-first assertions (`expect(locator).to_be_visible()`, `to_have_text()`, `to_have_value()`, `to_be_enabled()`, `to_have_url()`, etc.).
   - **Do not** create thin wrapper methods around Playwright actions (e.g., no `custom_click()`, `custom_fill()`, `is_element_visible_custom()`). Call `self.<locator>.click()`, `self.<locator>.fill(...)`, and `expect(self.<locator>)` directly.
2. **Page Object Model (POM) Discipline**
   - **Every locator MUST be stored as an instance variable** inside its Page Object class (`__init__`).
   - **Zero** raw selectors, XPaths, CSS strings, or `page.get_by_*` calls inside `tests/` or `scripts/`.
   - **Zero** duplicated page workflows across tests/scripts: both `tests/` and `scripts/` reuse the exact same `pages/` classes.
3. **Strict Static vs. Dynamic Data Separation**
   - `tests/` (JSON-driven parallel suites) **MUST ONLY** use static JSON test data from `data/` combined with `.env` secret placeholders. `tests/` **MUST NEVER** import `utils/data_generator.py`.
   - `scripts/` (single visual end-to-end debugging journeys) **MAY** use `utils/data_generator.py` for dynamic synthetic data (plus `.env` secrets where required).
4. **No Duplicate Configuration or Boilerplate Files**
   - Use **ONLY** `pytest.ini` at the project root. **DO NOT** create `pyproject.toml`, `setup.cfg`, or `tox.ini`.
   - Keep **ONLY ONE** `conftest.py` inside `config/conftest.py` (loaded via `addopts = -p config.conftest` in `pytest.ini`). **DO NOT** create a second `conftest.py` at the project root.
   - **ONLY** `utils/env_loader.py` is permitted to load `.env` files or resolve secret placeholders.
5. **Security & Secret Hygiene**
   - Real PANs, OTPs, passwords, API tokens, and PII **MUST NEVER** appear in `data/*.json`, `tests/`, `scripts/`, `config/.env.example`, logs, Allure parameter tables, pytest test node IDs, or filenames.
   - All secrets live in `config/.env` (gitignored) and are referenced in JSON as `${ENV:VAR_NAME}` placeholders.
   - Resolved secrets are registered automatically with the logger/API-logger masker so they render as `***MASKED***` in all logs.
6. **Parallelism (`pytest-xdist`) & Windows/Linux Portability**
   - Test collection must be **100% deterministic** across all xdist workers.
   - Shared filesystem side effects (archiving old logs to `logs/history/`, preserving Allure history, compiling the final Allure HTML report, running post-run cleanup) must run **ONLY on the controller (`master`) process** (`not hasattr(config, "workerinput")`).
   - Workers must write to worker-scoped log files during execution and merge them in controller teardown to prevent Windows `WinError 32` file-lock collisions.

---

## 2. Target Project Folder Structure

Use clean lowercase directory names matching Python package conventions (aligned with `config/conftest.py` and `utils/env_loader.py`):

```text
master-playwright-framework/
├── config/
│   ├── __init__.py               # Makes config importable for `-p config.conftest`
│   ├── .env                      # [GITIGNORED] Real secrets, multiple PANs, OTPs, creds, runtime defaults
│   ├── .env.example              # [COMMITTED] Safe template of all .env variables for GitHub
│   ├── conftest.py               # Central fixtures, CLI options, browser isolation, hooks, Allure/cleaner triggers
│   ├── requirements.txt          # All required Python plugins & packages
│   └── urls.py                   # Centralized UAT & Prod URL registry (all routes/endpoints by env)
│
├── data/
│   └── <domain>/                 # Domain-grouped JSON test suites (e.g., auth/, kyc/, onboarding/, checkout/)
│       └── <journey>_cases.json  # Positive, negative, boundary cases + per-case browser target + ${ENV:...} refs
│
├── pages/
│   ├── __init__.py
│   ├── base_page.py              # Minimal shared navigation/URL/page-title helpers only (no Playwright wrappers)
│   └── <domain>/                 # Domain page objects (all locators stored as variables in __init__)
│       ├── login_page.py
│       └── ...
│
├── utils/
│   ├── __init__.py
│   ├── env_loader.py             # [Feature 3] Sole .env loader, typed getters, ${ENV:...} resolver, secret masker registry
│   ├── data_loader.py            # JSON test suite reader, schema validator, "both" browser expander
│   ├── data_generator.py         # Faker/synthetic data generator ONLY for scripts/
│   ├── logger.py                 # Step-by-step execution logger + xdist-safe worker merge + logs/history/ rotation
│   ├── api_logger.py             # Network listener logging ONLY `/api` calls (masked) to dated log + history rotation
│   ├── screenshot_manager.py     # Full-page screenshots saved by test_id (tests/) or page-wise date (scripts/)
│   ├── trace_manager.py          # Playwright trace (.zip) start/stop manager for tests/ and scripts/
│   ├── report_manager.py         # Allure environment/categories/history setup + automatic HTML report generation
│   └── cleaner.py                # [Feature 5 Optional] Post-execution artifact retention & temporary file cleaner
│
├── tests/
│   ├── __init__.py
│   └── DDjson_<domain>_journey.py # JSON-driven parallel test suites (static data + POM only)
│
├── scripts/
│   ├── __init__.py
│   └── visual_<domain>_e2e.py    # 1-time headed slow-motion E2E debugging scripts (dynamic data + page-wise screenshots)
│
├── logs/                         # [GITIGNORED runtime] Current run execution & dated `/api` logs ONLY
│   └── history/                  # Archived logs from previous runs (auto-moved before new run starts)
│
├── reports/                      # [GITIGNORED runtime]
│   ├── allure-results/           # Raw Allure JSON + attachments + preserved history/
│   └── allure-report/            # Auto-generated interactive HTML Allure dashboard
│
├── screenshots/                  # [GITIGNORED runtime]
│   ├── tests/                    # Full-page screenshots named with test_id + browser + timestamp
│   └── scripts/                  # Page-wise full-page screenshots named with script + step + page + date
│
├── traces/                       # [GITIGNORED runtime]
│   ├── tests/                    # Auto-exported Playwright trace `.zip` files named by test_id + browser + timestamp
│   └── scripts/                  # Auto-exported Playwright trace `.zip` files named by script + date
│
├── pytest.ini                    # [Feature 4] Sole Pytest configuration file (NO pyproject.toml)
├── .gitignore                    # Excludes .env, logs, reports, screenshots, traces, caches
├── commands.txt                  # Ready-to-run commands for parallel tests, headed slow-mo scripts, Allure, traces, installs
└── README.md                     # Architecture overview, onboarding guide for new domains, security rules
```

> **Note on Empty Runtime Folders in Git**: Optionally include `.gitkeep` inside `logs/history/`, `reports/`, `screenshots/`, and `traces/` (with `!.gitkeep` in `.gitignore`) so directory scaffolding exists on fresh clones without committing runtime artifacts.

---

## 3. Configuration Layer (`pytest.ini`, `config/`, `.gitignore`)

### 3.1 `pytest.ini` (Feature 4 — Sole Config File)

Do **not** create `pyproject.toml`. Configure `pytest.ini` so it discovers `DDjson_*.py` and `test_*.py`, loads `config/conftest.py` automatically, enforces strict markers, enables retry on failure/timeout, and writes Allure results automatically:

```ini
[pytest]
pythonpath = .
testpaths = tests
python_files = DDjson_*.py test_*.py
python_classes = Test*
python_functions = test_*

addopts =
    -p config.conftest
    -v
    --strict-markers
    --tb=short
    --reruns=2
    --reruns-delay=1
    --alluredir=reports/allure-results

# Safety-net hard ceiling (must exceed Playwright action/test timeout so Playwright TimeoutError fires first and retries cleanly)
timeout = 180

markers =
    smoke: Critical-path verification tests
    regression: Full regression suite
    positive: Valid happy-path scenarios
    negative: Validation and error-handling scenarios
    boundary: Min/max/edge-length boundary scenarios
    uat: UAT environment compatible tests
    prod: Production safe read/smoke tests
    chromium: Tests targeting Chromium
    edge: Tests targeting Microsoft Edge
    e2e_script: Single-run headed visual debugging scripts

console_output_style = progress
log_cli = false
```

> **Architect Note on `-n auto` vs. `pytest.ini`**:
> Do **not** hardcode `-n auto` inside `pytest.ini` `addopts`. Hardcoding `-n auto` breaks single-run headed visual debugging in `scripts/` and IDE breakpoints. Instead, put `-n auto` / `-n <workers> --dist=loadfile` in `commands.txt` for `tests/` parallel execution, and `-n 0 --reruns=0 --headed --slowmo=...` for `scripts/`.

> **Critical Retry + Timeout Design (`pytest-rerunfailures` + `pytest-timeout`)**:
> On Windows, `pytest-timeout` defaults to `thread` mode, which kills the entire Python process (`os._exit`) on expiration — bypassing teardown, trace export, Allure generation, and `pytest-rerunfailures`.
> To guarantee **every timeout case retries cleanly AND generates screenshots, traces, logs, and Allure reports**:
> 1. Set Playwright default action/navigation/expect timeouts via `.env` / CLI (e.g., `ACTION_TIMEOUT_MS=15000`, `NAV_TIMEOUT_MS=30000`, `EXPECT_TIMEOUT_MS=10000`) so stalled operations raise `playwright.sync_api.TimeoutError` **inside** the test function.
> 2. Optionally track an in-test deadline watchdog before major steps to raise `TimeoutError` if cumulative test runtime exceeds `TEST_TIMEOUT_SEC` (e.g., `60s`).
> 3. Because `TimeoutError` is a standard Python exception, `pytest-rerunfailures` (`--reruns=2 --reruns-delay=1`) **retries the test automatically**, teardown runs cleanly on every attempt, and Allure logs every retry under the **Retries** tab.
> 4. Keep `pytest-timeout` at `180s` (`3x` the Playwright budget) purely as a deadlock last-resort guard.

### 3.2 `config/requirements.txt`

Include all core runtime plugins without duplicating functionality:

```text
playwright
pytest
pytest-xdist
pytest-rerunfailures
pytest-timeout
allure-pytest
python-dotenv
Faker
```

*(Pin exact tested versions via `pip freeze` into a lockfile in CI if required, keeping `config/requirements.txt` clean and readable.)*

### 3.3 `config/.env.example` (Feature 3 — Safe for GitHub)

Commit `config/.env.example` and keep `config/.env` strictly gitignored. Include environment defaults, timeouts, cleanup flags, credentials, **multiple PANs**, and **multiple OTPs**:

```ini
# ==============================================================================
# Environment & Execution Controls
# ==============================================================================
TEST_ENV=uat
HEADLESS=true
SLOW_MO_MS=0
BROWSER_SCOPE=test                  # test | module | session
BLOCK_SERVICE_WORKERS=true
DISABLE_BROWSER_CACHE=true

# ==============================================================================
# Timeouts (Playwright raises TimeoutError -> triggers pytest-rerunfailures)
# ==============================================================================
ACTION_TIMEOUT_MS=15000
NAVIGATION_TIMEOUT_MS=30000
EXPECT_TIMEOUT_MS=10000
TEST_DEADLINE_SEC=90

# ==============================================================================
# Artifacts & Post-Run Cleaner (Feature 5)
# ==============================================================================
SAVE_TRACE_ON_PASS=true
SAVE_SCREENSHOT_ON_PASS=true
ALLURE_SINGLE_FILE=false            # true generates single standalone HTML; false uses standard multi-file dashboard
CLEANUP_AFTER_RUN=false             # Overridden by --clean-after CLI flag
CLEANUP_REMOVE_RAW_ALLURE=false     # Remove reports/allure-results after HTML builds
ARTIFACT_RETENTION_DAYS=7

# ==============================================================================
# Credentials & Test Identities (Replace in config/.env; NEVER commit real data)
# ==============================================================================
USER_STANDARD_EMAIL=qa.user@example.test
USER_STANDARD_PASSWORD=CHANGE_ME_PASSWORD
USER_ADMIN_EMAIL=qa.admin@example.test
USER_ADMIN_PASSWORD=CHANGE_ME_ADMIN_PASSWORD

# ==============================================================================
# Multiple PANs (Referenced in JSON via ${ENV:PAN_...})
# ==============================================================================
PAN_INDIVIDUAL_VALID=XXXXX0000X
PAN_CORPORATE_VALID=XXXXX0001X
PAN_MINOR_VALID=XXXXX0002X
PAN_INVALID_FORMAT=INVALIDPAN1
PAN_BLACKLISTED=XXXXX9999X

# ==============================================================================
# Multiple OTPs (Referenced in JSON via ${ENV:OTP_...})
# ==============================================================================
OTP_VALID_STATIC=000000
OTP_INVALID_STATIC=999999
OTP_EXPIRED_STATIC=111111
OTP_ADMIN_BYPASS=000001
```

### 3.4 `config/urls.py` (Centralized UAT & Prod URL Management)

All environment base URLs and domain route mappings live here. **Zero hardcoded URLs** in `pages/`, `tests/`, `scripts/`, or `data/`:

```python
# Blueprint design for config/urls.py
from dataclasses import dataclass
from utils.env_loader import get_active_environment

@dataclass(frozen=True)
class EnvUrls:
    base_url: str
    api_base_url: str
    routes: dict[str, str]

ENVIRONMENT_URLS: dict[str, EnvUrls] = {
    "uat": EnvUrls(
        base_url="https://uat.example-domain.internal",
        api_base_url="https://uat-api.example-domain.internal",
        routes={
            "home": "/",
            "login": "/auth/login",
            "kyc": "/onboarding/kyc",
            "dashboard": "/dashboard",
            "checkout": "/checkout",
        },
    ),
    "prod": EnvUrls(
        base_url="https://app.example-domain.com",
        api_base_url="https://api.example-domain.com",
        routes={
            "home": "/",
            "login": "/auth/login",
            "kyc": "/onboarding/kyc",
            "dashboard": "/dashboard",
            "checkout": "/checkout",
        },
    ),
}

def get_url(route_key: str, env: str | None = None) -> str:
    active_env = (env or get_active_environment()).lower()
    if active_env not in ENVIRONMENT_URLS:
        raise ValueError(f"Unsupported environment '{active_env}'. Expected one of: {list(ENVIRONMENT_URLS)}")
    cfg = ENVIRONMENT_URLS[active_env]
    if route_key not in cfg.routes:
        raise KeyError(f"Route '{route_key}' not registered for '{active_env}' in config/urls.py")
    return f"{cfg.base_url.rstrip('/')}{cfg.routes[route_key]}"
```

### 3.5 `.gitignore`

```gitignore
# Environment & Secrets (NEVER commit config/.env)
config/.env
*.env
!config/.env.example

# Python caches & virtual environments
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.venv/
venv/
env/

# Runtime Test Outputs & Artifacts
logs/*.log
logs/history/*
!logs/.gitkeep
!logs/history/.gitkeep

reports/allure-results/
reports/allure-report/
!reports/.gitkeep

screenshots/tests/
screenshots/scripts/
!screenshots/.gitkeep

traces/tests/
traces/scripts/
!traces/.gitkeep

# Generic artifacts & OS/IDE files
*.zip
*.png
*.log
.DS_Store
Thumbs.db
.vscode/
.idea/
```

---

## 4. Utilities Layer (`utils/`) Specification

### 4.1 `utils/env_loader.py` (Feature 3 — Centralized `.env` & Secret Masker)

**Responsibilities:**
- Sole file in the project that imports `dotenv` (`load_dotenv`) and reads `config/.env`.
- Loads `config/.env` once cleanly using `Path(__file__).resolve().parent.parent / "config" / ".env"`.
- Maintains a thread-safe/process-local `SECRET_REGISTRY: set[str]` storing every sensitive value resolved via `${ENV:...}` (or keys matching `PAN`, `OTP`, `PASSWORD`, `SECRET`, `TOKEN`, `KEY`).
- Provides helper functions:
  - `get_env(key: str, default: str | None = None, required: bool = False) -> str`
  - `get_bool(key: str, default: bool = False) -> bool`
  - `get_int(key: str, default: int = 0) -> int`
  - `set_cli_env_override(env_name: str | None)` & `get_active_environment() -> str` (CLI `--env` overrides `.env` `TEST_ENV`).
  - `resolve_env_placeholders(data: Any) -> Any`: Recursively walks `dict`, `list`, and `str`. Matches regex `r"\$\{ENV:([A-Z0-9_]+)\}"`. Replaces each token with the `.env` value (raising `EnvironmentError` naming ONLY the missing variable key, never a secret value), and automatically registers the resolved secret in `SECRET_REGISTRY`.
  - `mask_secrets(text: str) -> str`: Replaces any non-trivial registered secret (length >= 4) inside `text` with `***MASKED***`.

> **Security Rule**: Call `resolve_env_placeholders()` inside the fixture right before executing the test body — **NOT** during `pytest_generate_tests` collection — so real PANs/OTPs never leak into pytest node IDs or Allure raw parameter dumps.

---

### 4.2 `utils/data_loader.py` (JSON Loader + Browser Expansion)

**Responsibilities:**
- Reads JSON files from `data/` using UTF-8 encoding.
- Validates required top-level structure (`suite_name`, `domain`, `cases`) and per-case fields:
  - `test_id` (unique string, e.g., `TC_KYC_POS_001`)
  - `title` (string)
  - `category` (`positive` | `negative` | `boundary`)
  - `browser` (`chromium` | `edge` | `both`) — **strictly enforced**; fails loudly on unsupported values or legacy alternation keys.
  - `enabled` (bool, default `True`)
  - `env_scope` (`"all"` or list like `["uat"]` — prevents destructive tests from running on `prod`).
  - `input_data` (dict)
  - `expected` (dict)
- **Feature 2 Browser Expansion Logic**:
  - `expand_browser_targets(browser_value: str | list[str]) -> list[str]`:
    - `"chromium"` -> `["chromium"]`
    - `"edge"` -> `["edge"]`
    - `"both"` -> `["chromium", "edge"]`
    - List of valid items -> deduplicated preserving deterministic order.
  - **Zero Auto-Alternation**: Never alternates browsers across cases automatically. Each JSON case dictates its exact browser(s).
- Returns deterministic tuples `(case_dict, target_browser)` sorted/ordered identically as in the JSON file so `pytest-xdist` workers collect identical test lists.

---

### 4.3 `utils/data_generator.py` (`scripts/` ONLY)

**Responsibilities:**
- Uses `Faker` + Python `random`/`string` to generate realistic synthetic test values for single-run visual debugging in `scripts/`:
  - `random_email()`, `random_phone()`, `random_full_name()`, `random_company_name()`
  - `random_synthetic_pan()` (valid 10-char structural pattern `[A-Z]{3}[PCHFATBLJG][A-Z][0-9]{4}[A-Z]` strictly flagged synthetic for UAT mocks)
  - `random_address()`, `random_amount(min_val, max_val)`
- **Enforcement Rule**: Add a module docstring + static lint/test check verifying `data_generator` is **NEVER imported** anywhere inside `tests/`.

---

### 4.4 `utils/logger.py` (Step Logger + `logs/history/` Archival)

**Responsibilities:**
- **Archival before new run (`archive_previous_logs()`)**:
  - Called **ONLY once by xdist controller** in `pytest_configure` (or at script startup for standalone `scripts/`).
  - Moves all existing `.log` files directly under `logs/` into `logs/history/` (preserving subdirectories safely; avoids overwriting by appending a short conflict suffix if a filename already exists in `logs/history/`).
  - Guarantees `logs/` contains **only** the active run's logs.
- **xdist-Safe Logging Architecture**:
  - During parallel runs, each worker (`gw0`, `gw1`, ... or `"main"` when non-parallel) logs to a temporary worker-scoped file `logs/.worker_<run_ts>_<worker_id>.log` (or `logs/execution_<run_ts>_<worker_id>.log`).
  - In `pytest_sessionfinish` (controller only), `merge_worker_logs(run_ts)` concatenates worker logs chronologically into a single clean `logs/execution_<run_ts>.log` and deletes the temporary worker fragments.
- **Step & Outcome Formatting**:
  - Helper methods: `step(test_id, msg)`, `info(msg)`, `pass_log(test_id, msg)`, `fail_log(test_id, msg)`, `error_log(test_id, msg)`, `timeout_log(test_id, msg)`.
  - Automatically passes every log message through `env_loader.mask_secrets(...)`.
  - Saves per-test log buffer in memory so `conftest.py` can attach the exact test's log snippet to Allure on pass/fail/timeout.

---

### 4.5 `utils/api_logger.py` (`/api`-Only Network Logger)

**Responsibilities:**
- Hooks onto Playwright `page.on("request", ...)`, `page.on("response", ...)`, and `page.on("requestfailed", ...)`.
- **Strict Filter**: Captures **ONLY** requests whose URL path matches `/api` (e.g., `"/api/" in urlparse(req.url).path.lower()` or path ends with `"/api"`). Ignores all static assets, images, fonts, CSS, JS, and third-party telemetry.
- Tracks request start timestamps to compute latency (`duration_ms`).
- **Sanitization**:
  - Redacts sensitive headers (`authorization`, `cookie`, `set-cookie`, `x-api-key`, `x-auth-token`) -> `***REDACTED***`.
  - Runs `env_loader.mask_secrets(...)` on request URL query strings, request payload, and response body (truncated cleanly at e.g. `4096` chars to prevent giant binary dumps).
- Writes dated log entries to `logs/api_<YYYY-MM-DD>_<run_ts>.log` (using the same xdist worker-fragment -> controller merge pattern into `logs/api_<YYYY-MM-DD>.log`, with prior day/run files archived to `logs/history/`).
- Works identically for both `tests/` and `scripts/`, and exposes `get_test_api_records()` for optional Allure attachment.

---

### 4.6 `utils/screenshot_manager.py` (Full-Page Screenshots)

**Responsibilities:**
- Uses Playwright's native `page.screenshot(path=..., full_page=True)`.
- **For `tests/`**:
  - Screenshots saved to `screenshots/tests/<test_id>_<browser>_<status>_<YYYYMMDD_HHMMSS>.png` (always `full_page=True`; append `_retry<N>` when `rerun > 0` so retries never overwrite attempt 1).
- **For `scripts/`**:
  - `capture_script_page_screenshot(page, script_name, step_index, page_name)` saves page-wise full-page screenshots with date/timestamp:
    `screenshots/scripts/<script_name>_<YYYYMMDD>/<step_index:02d>_<page_name>_<YYYYMMDD_HHMMSS>.png`.
- Attaches screenshots directly to Allure via `allure.attach.file(..., attachment_type=allure.attachment_type.PNG)`.

---

### 4.7 `utils/trace_manager.py` (Playwright Trace Viewer Manager)

**Responsibilities:**
- Starts tracing immediately after creating `BrowserContext`:
  ```python
  context.tracing.start(screenshots=True, snapshots=True, sources=True)
  ```
- Stops tracing **before** `context.close()` inside teardown `finally` block (executes on pass, fail, error, AND timeout):
  - For `tests/`: `traces/tests/<test_id>_<browser>_<status>_<YYYYMMDD_HHMMSS>.zip`
  - For `scripts/`: `traces/scripts/<script_name>_<YYYYMMDD_HHMMSS>.zip`
- Attaches the `.zip` file (or trace path summary if huge) to Allure (`allure.attach.file(..., extension="zip")`) and logs the exact `playwright show-trace <path>` command.

---

### 4.8 `utils/report_manager.py` (Automatic Interactive Allure Reports)

**Responsibilities:**
- Ensures Allure reports generate **automatically without manual intervention** after execution completes, regardless of whether tests **passed, failed, errored, or timed out** — for both `tests/` and `scripts/`.
- **Pre-run (`prepare_allure_results()` — controller only in `pytest_configure`)**:
  - If `reports/allure-report/history/` exists, copies it into a temporary backup, cleans stale `reports/allure-results/*` from the prior run, and restores `history/` into `reports/allure-results/history/` so trend charts & retry histories persist.
- **Post-run (`generate_allure_report()` — controller only in `pytest_sessionfinish`)**:
  1. Writes `reports/allure-results/environment.properties` (Env, Browser Scope, Headless mode, OS, Python version, Base URL).
  2. Writes `reports/allure-results/categories.json` classifying:
     - **Timeout Failures** (`.*TimeoutError.*|.*timed out.*`)
     - **Assertion / Product Defects** (`.*AssertionError.*`)
     - **Broken / Environment Defects** (`.*Error.*` non-assertion)
  3. Writes `reports/allure-results/executor.json` with run metadata.
  4. Locates `allure` executable via `shutil.which("allure")` (supports Windows `.cmd`/`.bat` and POSIX binaries).
  5. Runs `allure generate reports/allure-results -o reports/allure-report --clean` (adding `--single-file` if `ALLURE_SINGLE_FILE=true` so `index.html` can be double-clicked directly via `file://` without browser CORS errors; otherwise document `allure open reports/allure-report`).
  6. Gracefully logs a clear warning (never crashing teardown) if Allure CLI is not installed on the host machine.

---

### 4.9 `utils/cleaner.py` (Feature 5 Optional — Post-Execution Test Cleaner)

**Responsibilities:**
- Controlled via `--clean-after` CLI flag or `CLEANUP_AFTER_RUN=true` in `.env`.
- Executes **ONLY on xdist controller** inside `pytest_sessionfinish`, **AFTER** worker logs merge and Allure HTML generation finishes.
- Actions:
  - Deletes files older than `ARTIFACT_RETENTION_DAYS` inside `logs/history/`, `screenshots/`, and `traces/`.
  - Optionally purges `reports/allure-results/` raw JSONs **only if** `reports/allure-report/index.html` was successfully generated AND `CLEANUP_REMOVE_RAW_ALLURE=true`.
  - **Safety Invariants**: Never modifies or deletes `config/`, `data/`, `pages/`, `tests/`, `scripts/`, `utils/`, or `reports/allure-report/`.

---

## 5. Lifecycle, Fixtures & Hooks (`config/conftest.py`)

Design `config/conftest.py` cleanly around all 5 features:

### 5.1 CLI Options (`pytest_addoption`)
- `--env`: Target environment (`uat` | `prod`), overrides `TEST_ENV` in `.env`.
- `--browser-scope`: Browser process lifecycle (`test` | `module` | `session`, default from `.env` `BROWSER_SCOPE`, falling back to `test`). **(Feature 1)**
- `--headed`: Run with visible browser window (overrides `HEADLESS`).
- `--slowmo`: Slow-motion delay in ms (default `0`, overrides `SLOW_MO_MS`).
- `--disable-cache` / `--enable-cache`: Toggle Chromium cache-disabling args (`--disable-application-cache`, `--disk-cache-size=0`).
- `--clean-after`: Enable `utils/cleaner.py` post-run cleanup. **(Feature 5)**
- `--browser-override`: Optional emergency local filter (`chromium` | `edge`); defaults to `None` so JSON dictates browser selection. **(Feature 2)**

### 5.2 Dynamic Browser Lifecycle & Cache Isolation (Feature 1)

Implement dynamic Pytest scope so the exact same fixture supports `test`, `module`, and `session`:

```python
def _resolve_browser_scope(fixture_name, config):
    scope = config.getoption("--browser-scope")
    return scope if scope in {"test", "module", "session"} else "test"

@pytest.fixture(scope=_resolve_browser_scope)
def browser_pool(pytestconfig):
    """
    Holds Playwright instance and active Browser processes keyed by browser target ('chromium' | 'edge').
    - scope='test': launches fresh browser per test case and executes browser.close() immediately after.
    - scope='module': launches fresh browser per suite file and executes browser.close() at module end.
    - scope='session': launches once per worker session and closes at session end.
    Resets HTTP/2 connection pools, TLS state, service workers, and in-memory browser caches on close.
    """
    ...
```

**Chromium / Edge Launch Args**:
- Always resolve target browser via `browser_pool.get_browser(target_browser)`:
  - `"chromium"` -> `pw.chromium.launch(headless=..., slow_mo=..., args=launch_args)`
  - `"edge"` -> `pw.chromium.launch(channel="msedge", headless=..., slow_mo=..., args=launch_args)`
- Cache-disabling launch args (when `DISABLE_BROWSER_CACHE=true` or `--disable-cache`):
  - `--disable-application-cache`
  - `--disk-cache-size=0`
  - `--media-cache-size=0`
  - `--disable-gpu-shader-disk-cache`
  - Plus container stability args when headless (`--disable-dev-shm-usage`).

### 5.3 Isolated `page_session` Fixture (`scope="function"` ALWAYS)

For **every** test case (regardless of `--browser-scope`), create a brand-new isolated `BrowserContext` and `Page`:

1. **Setup**:
   - Create `BrowserContext`:
     ```python
     context = browser.new_context(
         viewport={"width": 1920, "height": 1080},
         service_workers="block" if block_sw else "allow",
         ignore_https_errors=True,  # useful for internal UAT certs; configurable
     )
     ```
   - Apply Playwright timeouts (`context.set_default_timeout(...)`, `context.set_default_navigation_timeout(...)`, `expect.set_options(timeout=...)`).
   - Open `page = context.new_page()`.
   - Start `trace_manager.start_tracing(context)`.
   - Attach `api_logger.attach_listeners(page, test_id, worker_log)`.
2. **Yield** `page` (and `test_context` metadata).
3. **Teardown (`finally` block — guaranteed on Pass, Fail, Error, and Timeout)**:
   - Determine outcome (`passed` | `failed` | `timeout` | `error`) from `request.node` reports (`rep_setup`, `rep_call`), checking if failure repr contains `TimeoutError`.
   - **Step A**: Capture full-page screenshot (`screenshot_manager.capture_test_screenshot(...)`) BEFORE clearing storage/closing page. Attach to Allure.
   - **Step B**: Stop and save Playwright trace `.zip` (`trace_manager.stop_and_save(...)`) BEFORE `context.close()`. Attach to Allure.
   - **Step C**: Explicitly clear storage & permissions before close:
     ```python
     context.clear_cookies()
     context.clear_permissions()
     try:
         if not page.is_closed():
             page.evaluate("() => { window.localStorage.clear(); window.sessionStorage.clear(); }")
     except Exception:
         pass  # Safe guard for about:blank, cross-origin restrict, or crashed renderer
     ```
   - **Step D**: Close `page.close()` and `context.close()`.
   - **Step E**: Attach test execution log + `/api` log excerpt to Allure.
   - **Step F**: If `--browser-scope=test`, `browser_pool` teardown closes the browser process (`browser.close()`) immediately.

### 5.4 JSON Test Parameterization (`pytest_generate_tests` — Feature 2)

- Tests in `tests/DDjson_<domain>_journey.py` define a class/module attribute `DATA_FILE = "data/<domain>/<journey>_cases.json"` (or use a marker `@pytest.mark.data_file(...)`).
- `pytest_generate_tests(metafunc)` loads cases via `data_loader.load_cases(...)`, expands `"browser"` (`"chromium"`, `"edge"`, `"both"`), applies dynamic category/env skip marks (`pytest.param(..., marks=[...])`), and parametrizes `(raw_test_case, target_browser)` with deterministic IDs:
  `id = f"{case['test_id']}-{target_browser}"`
- A separate function-scoped fixture `test_case(raw_test_case)` resolves `${ENV:...}` placeholders via `env_loader.resolve_env_placeholders(...)` and applies `--env` `env_scope` guards right before test execution.

### 5.5 Session Hooks (`pytest_configure`, `pytest_configure_node`, `pytest_runtest_makereport`, `pytest_sessionfinish`)

- `pytest_configure(config)`:
  - Controller only (`not hasattr(config, "workerinput")`):
    1. Apply `--env` override to `env_loader`.
    2. Set `config._run_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")`.
    3. Call `logger.archive_previous_logs()` (moves old logs to `logs/history/`).
    4. Call `report_manager.prepare_allure_results()` (preserves Allure history).
  - Workers (`hasattr(config, "workerinput")`):
    - Read `run_timestamp` from `config.workerinput["run_timestamp"]` and `env_name` from `config.workerinput["env_name"]`.
- `pytest_configure_node(node)` (xdist hook):
  - Pass `run_timestamp` and `env_name` from controller to each worker via `node.workerinput`.
- `pytest_runtest_makereport(item, call)`:
  - Store `setattr(item, f"rep_{call.when}", rep)` so `page_session` teardown inspects pass/fail/timeout reliably.
  - Dynamically apply Allure metadata (`allure.dynamic.title`, `allure.dynamic.label`, `allure.dynamic.tag`) cleanly without exposing resolved secrets.
- `pytest_sessionfinish(session, exitstatus)`:
  - Controller only (`not hasattr(session.config, "workerinput")`):
    1. Merge worker execution logs and worker `/api` logs into unified files in `logs/`.
    2. Generate Allure HTML report via `report_manager.generate_allure_report()` (always runs, even when `exitstatus != 0`).
    3. If `--clean-after` or `CLEANUP_AFTER_RUN=true`, run `cleaner.run_post_execution_cleanup()`.

---

## 6. Domain-Agnostic Data, POM, Tests & Scripts Blueprint

### 6.1 JSON Test Data Schema (`data/<domain>/<journey>_cases.json`)

Every module's JSON covers **positive**, **negative**, and **boundary** cases for all fields/pages, using `${ENV:...}` for PANs/OTPs/secrets and explicit `"browser"` targeting:

```json
{
  "suite_name": "KYC Verification Journey",
  "domain": "kyc",
  "cases": [
    {
      "test_id": "TC_KYC_POS_001",
      "title": "Valid individual PAN and valid OTP completes KYC",
      "category": "positive",
      "browser": "both",
      "enabled": true,
      "env_scope": ["uat"],
      "tags": ["smoke", "regression"],
      "input_data": {
        "email": "${ENV:USER_STANDARD_EMAIL}",
        "password": "${ENV:USER_STANDARD_PASSWORD}",
        "pan_number": "${ENV:PAN_INDIVIDUAL_VALID}",
        "otp": "${ENV:OTP_VALID_STATIC}",
        "full_name": "Aarav Sharma"
      },
      "expected": {
        "status_badge": "Verified",
        "url_contains": "/dashboard",
        "error_message": null
      }
    },
    {
      "test_id": "TC_KYC_NEG_002",
      "title": "Invalid PAN format displays inline validation error on Edge",
      "category": "negative",
      "browser": "edge",
      "enabled": true,
      "env_scope": ["uat", "prod"],
      "tags": ["regression"],
      "input_data": {
        "email": "${ENV:USER_STANDARD_EMAIL}",
        "password": "${ENV:USER_STANDARD_PASSWORD}",
        "pan_number": "${ENV:PAN_INVALID_FORMAT}",
        "otp": "${ENV:OTP_VALID_STATIC}",
        "full_name": "Aarav Sharma"
      },
      "expected": {
        "status_badge": null,
        "url_contains": "/onboarding/kyc",
        "error_message": "Enter a valid 10-character PAN"
      }
    },
    {
      "test_id": "TC_KYC_BND_003",
      "title": "9-char PAN boundary rejected on Chromium",
      "category": "boundary",
      "browser": "chromium",
      "enabled": true,
      "env_scope": ["uat"],
      "tags": ["regression"],
      "input_data": {
        "email": "${ENV:USER_STANDARD_EMAIL}",
        "password": "${ENV:USER_STANDARD_PASSWORD}",
        "pan_number": "ABCDE1234",
        "otp": "${ENV:OTP_INVALID_STATIC}",
        "full_name": "A"
      },
      "expected": {
        "status_badge": null,
        "url_contains": "/onboarding/kyc",
        "error_message": "PAN must be exactly 10 characters"
      }
    }
  ]
}
```

### 6.2 Page Object Model (`pages/`)

- **`pages/base_page.py`**: Minimal shared helpers (`__init__(self, page: Page)`, `navigate(route_key)`, `assert_url_contains(fragment)` using `expect(self.page).to_have_url(...)`). **No** duplicate click/fill/wait wrappers.
- **Concrete Page Objects (`pages/<domain>/<page_name>_page.py`)**:
  - Store **all locators as instance variables in `__init__`** using Playwright inbuilt locators.
  - Use Playwright `expect(...)` directly inside verification methods.

```python
# Blueprint pattern for pages/<domain>/kyc_page.py
import re
from playwright.sync_api import Page, expect
from pages.base_page import BasePage

class KycPage(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        # All locators stored as variables on the Page Object
        self.full_name_input = page.get_by_label("Full Name")
        self.pan_input = page.get_by_placeholder("Enter 10-digit PAN")
        self.otp_input = page.get_by_label("One-Time Password")
        self.submit_button = page.get_by_role("button", name="Verify & Continue")
        self.error_banner = page.get_by_role("alert")
        self.status_badge = page.get_by_test_id("kyc-status-badge")

    def submit_kyc(self, full_name: str, pan_number: str, otp: str) -> None:
        self.full_name_input.fill(full_name)
        self.pan_input.fill(pan_number)
        self.otp_input.fill(otp)
        self.submit_button.click()

    def assert_kyc_verified(self, expected_badge: str, url_fragment: str) -> None:
        expect(self.status_badge).to_have_text(expected_badge)
        expect(self.page).to_have_url(re.compile(re.escape(url_fragment)))

    def assert_validation_error(self, expected_error: str) -> None:
        expect(self.error_banner).to_be_visible()
        expect(self.error_banner).to_contain_text(expected_error)
```

### 6.3 JSON-Driven Test Suites (`tests/DDjson_<domain>_journey.py`)

- Thin, readable, zero raw selectors, zero `data_generator` imports, step logging + Allure steps:

```python
# Blueprint pattern for tests/DDjson_kyc_journey.py
import allure
import pytest
from pages.kyc.kyc_page import KycPage
from pages.auth.login_page import LoginPage

DATA_FILE = "data/kyc/kyc_cases.json"

@allure.feature("KYC Verification")
def test_kyc_journey(page_session, test_case, target_browser, step_logger):
    case_id = test_case["test_id"]
    inputs = test_case["input_data"]
    expected = test_case["expected"]

    step_logger.step(case_id, f"Starting {test_case['category']} test on {target_browser}")

    login_page = LoginPage(page_session)
    kyc_page = KycPage(page_session)

    with allure.step("Login to application"):
        login_page.navigate("login")
        login_page.login(inputs["email"], inputs["password"])

    with allure.step("Submit KYC details"):
        kyc_page.navigate("kyc")
        kyc_page.submit_kyc(inputs["full_name"], inputs["pan_number"], inputs["otp"])

    with allure.step("Verify outcome"):
        if expected["error_message"]:
            kyc_page.assert_validation_error(expected["error_message"])
        else:
            kyc_page.assert_kyc_verified(expected["status_badge"], expected["url_contains"])
```

### 6.4 Visual Single-Execution Debug Scripts (`scripts/visual_<domain>_e2e.py`)

- Built to run **1 time** in **headed slow-motion** mode (`-n 0 --reruns=0 --headed --slowmo=700`), using `utils/data_generator.py` + `.env` secrets, capturing **page-wise dated screenshots**, trace `.zip`, step log, `/api` log, and automatic Allure report!
- Supporting **both** `pytest scripts/visual_<domain>_e2e.py ...` AND direct `python scripts/visual_<domain>_e2e.py` via a tiny `if __name__ == "__main__":` launcher eliminates duplicate script runner code:

```python
# Blueprint pattern for scripts/visual_kyc_e2e.py
import sys
import allure
import pytest
from pages.auth.login_page import LoginPage
from pages.kyc.kyc_page import KycPage
from utils.data_generator import random_full_name, random_synthetic_pan
from utils.env_loader import get_env
from utils.screenshot_manager import capture_script_page_screenshot

SCRIPT_NAME = "visual_kyc_e2e"

@pytest.mark.e2e_script
@allure.feature("Visual Debug E2E")
def test_visual_kyc_e2e(script_page_session, step_logger):
    page = script_page_session
    login_page = LoginPage(page)
    kyc_page = KycPage(page)

    with allure.step("1. Login Page"):
        login_page.navigate("login")
        login_page.login(get_env("USER_STANDARD_EMAIL", required=True), get_env("USER_STANDARD_PASSWORD", required=True))
        capture_script_page_screenshot(page, SCRIPT_NAME, 1, "login_page")

    with allure.step("2. KYC Submission Page"):
        kyc_page.navigate("kyc")
        kyc_page.submit_kyc(
            full_name=random_full_name(),
            pan_number=random_synthetic_pan(),
            otp=get_env("OTP_VALID_STATIC", required=True),
        )
        capture_script_page_screenshot(page, SCRIPT_NAME, 2, "kyc_submitted_page")

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-n", "0", "--reruns=0", "--headed", "--slowmo=700", "-s"]))
```

*(Ensure `config/conftest.py` provides `script_page_session` reusing the same isolated context, tracing, `/api` logger, and `pytest_sessionfinish` Allure generator, saving outputs into `screenshots/scripts/` and `traces/scripts/` with date filenames.)*

---

## 7. Operations (`commands.txt` & `README.md`)

### 7.1 `commands.txt` Contents to Generate

Include clearly categorized commands for:
1. **Setup & Dependencies**:
   - Create/activate virtual environment (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS/Linux)
   - `pip install -r config/requirements.txt`
   - `playwright install chromium msedge` (or `playwright install`)
   - Verify Allure CLI (`allure --version`)
2. **Parallel Tests Execution (`tests/` folder)**:
   - Run all JSON journeys in parallel (`pytest -n auto`)
   - Run with module-scoped browser isolation (`pytest -n auto --dist=loadfile --browser-scope=module`)
   - Run with strict per-test fresh browser isolation (`pytest -n auto --browser-scope=test`)
   - Run specific journey (`pytest tests/DDjson_kyc_journey.py -n 4`)
   - Filter by category/marker (`pytest -n auto -m positive`, `-m "negative or boundary"`, `-m smoke`)
   - Target UAT or Prod (`pytest -n auto --env=uat`, `pytest -n auto -m prod --env=prod`)
   - Run with post-execution cleaner (`pytest -n auto --clean-after`)
3. **Individual Headed Slow-Motion Debug Execution (`scripts/` folder)**:
   - Direct Python execution (`python scripts/visual_kyc_e2e.py`)
   - Pytest explicit headed slow-motion execution (`pytest scripts/visual_kyc_e2e.py -n 0 --reruns=0 --headed --slowmo=800 -s`)
   - Run script against Edge explicitly (`pytest scripts/visual_kyc_e2e.py -n 0 --reruns=0 --headed --slowmo=800 --browser-override=edge`)
4. **Reports, Traces & Architect Diagnostics**:
   - Open interactive Allure dashboard (`allure open reports/allure-report`)
   - Open Trace Viewer zip (`playwright show-trace traces/tests/<trace_file>.zip`)
   - Verify deterministic test collection without running (`pytest --collect-only -q`)
   - Dry-check retry/timeout behavior on single test (`pytest -k TC_KYC_POS_001 --reruns=2 -v`)

### 7.2 `README.md` Sections to Generate

- Architecture diagram (Data -> `conftest` / `env_loader` -> POM -> Playwright -> Observability (`logs/`, `screenshots/`, `traces/`, `reports/`)).
- Step-by-step onboarding guide: *"How to Add a New Domain Journey in 3 Files"* (`data/<domain>/...json`, `pages/<domain>/...py`, `tests/DDjson_<domain>_journey.py`).
- Secret management & GitHub safety checklist (`config/.env` vs `config/.env.example`).
- Feature matrix summarizing Features 1–5 (`--browser-scope`, JSON `browser` selector, `env_loader.py` masking, `pytest.ini`-only config, optional `cleaner.py`).

---

## 8. Builder AI Implementation Order & Verification Checklist

The implementing AI should build and verify the framework in this exact sequence:

1. **Scaffold structure & config**: Create folders, `.gitignore`, `pytest.ini`, `config/requirements.txt`, `config/.env.example`, `config/.env` (local template copy for smoke validation), and `config/urls.py`.
2. **Build `utils/` foundation**: `env_loader.py` -> `logger.py` -> `api_logger.py` -> `data_loader.py` -> `data_generator.py` -> `screenshot_manager.py` -> `trace_manager.py` -> `report_manager.py` -> `cleaner.py`.
3. **Wire `config/conftest.py`**: Add CLI flags, dynamic `--browser-scope` pool, isolated `page_session` + `script_page_session`, `pytest_generate_tests` browser expansion, xdist log/Allure hooks, and `pytest_sessionfinish` orchestration.
4. **Create sample domain reference**: `pages/base_page.py`, one reference Page Object, one comprehensive JSON suite (`positive` + `negative` + `boundary` with `chromium`/`edge`/`both` and `${ENV:...}` placeholders), one `tests/DDjson_<domain>_journey.py`, and one `scripts/visual_<domain>_e2e.py`.
5. **Create `commands.txt` and `README.md`**.
6. **Mandatory Post-Build Verification Suite**:
   - Run `pytest --collect-only` and confirm `DDjson_*.py` cases expand `"both"` into `[chromium]` and `[edge]` identically with zero secrets in node IDs.
   - Verify `pyproject.toml` and root `conftest.py` do **not** exist (no duplicate files).
   - Run a simulated pass + assertion-fail + Playwright `TimeoutError` verification under `pytest -n 2 --browser-scope=test`:
     - Confirm `TimeoutError` retries via `--reruns=2`.
     - Confirm previous logs move into `logs/history/` and merged active logs + `/api` dated log sit in `logs/`.
     - Confirm full-page `.png` and trace `.zip` exist in `screenshots/` and `traces/` named with `test_id`.
     - Confirm `reports/allure-report/index.html` generated automatically despite failures/timeouts.
     - Grep `logs/`, `reports/`, and `traces/` to confirm real `.env` PAN/OTP strings are masked (`***MASKED***`) and never leaked.
   - Run the visual script in headed slow-motion mode and confirm page-wise dated screenshots, trace `.zip`, and Allure report generate cleanly.
