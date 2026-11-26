# Master Specification: Domain-Agnostic Playwright + Python + Pytest Automation Framework

## 1. Role & Architectural Objective
Act as a **Principal Automation Test Architect**. Build a clean, modular, low-duplication, anti-flaky **Playwright (Python) + Pytest** master automation framework that works across **all web domains** (e.g., BFSI/wealth & mutual funds, e-commerce, SaaS, healthcare, etc.).

### Core Engineering Principles
- **Zero Flakiness & Inbuilt Locators/Assertions:** Always use Playwright's inbuilt locators (`page.get_by_role`, `get_by_label`, `get_by_placeholder`, `get_by_text`, `get_by_test_id`, `locator`) and web-first assertions (`expect(locator).to_be_visible()`, `to_be_enabled()`, `to_have_text()`, etc.). Never use hard sleeps (`time.sleep`) when Playwright auto-waiting and `expect()` assertions can handle readiness cleanly.
- **Neat, Clean, Minimal Code:** Keep code readable, fast, and maintainable with minimal duplication. Put shared cross-page helpers in `BasePage` and reusable cross-cutting managers in `utils/`. Do not create unnecessary custom wrapper methods around native Playwright APIs unless genuinely required.
- **Synchronous Clarity:** Use clean synchronous Playwright (`sync_playwright`) for linear, easy-to-debug execution unless asynchronous execution is explicitly needed.
- **Strict Test vs. Debug Script Separation:**
  - `tests/`: JSON-driven, parallel-safe (`pytest-xdist`), retry-enabled (`pytest-rerunfailures`) test suites named `DDjason_jounrey.py` (plus additional `DDjason_<module>.py` files as needed). Uses **static data from JSON** so test cases are deterministic, repeatable, and easy to author.
  - `scripts/`: Standalone, end-to-end visual debugging scripts run one at a time in slow-motion headed mode (`headless=False`, `slow_mo`), using **dynamic data generation** (`Faker` / unique run generators) so repeated visual runs never collide on unique inputs.

---

## 2. Project Folder Structure (User Suggested Format + Architect Recommended Format)

### User Suggested Format
- `config/` — `.env` (secret test data), central URL management for `UAT` and `PROD`, `conftest.py` (fixtures and settings), `requirements.txt` (all plugins).
- `data/` — JSON test data files with positive, negative, and boundary test cases covering all pages and fields.
- `pages/` — POM page classes using existing Playwright locators, functions, and assertions (minimal custom wrappers).
- `utils/` — Dynamic data generator (**strictly for `scripts/`**; **static data only** in `tests/` via JSON), plus logger, API logger, media manager, and trace viewer manager.
- `log/` (or `logs/`) — Step-by-step execution logger (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`) and `/api`-only network logger with date; older files moved into `Log/history/` (or `logs/history/`) and current/new files kept in the main log folder, for both `tests/` and individual `scripts/`.
- `report/` (or `reports/`) — Automatic Allure report generation without manual intervention after complete test execution for all outcomes (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`), for both `tests/` and individual `scripts/`.
- `screenshot and screen recorder/` (or `screenshots_videos/`) — Playwright full-page screenshots and screen recordings saved by **Test Case ID (`TC_ID`)** for `tests/`, and **page-wise screenshots with date-named files/folders** for end-to-end individual runs in `scripts/`, managed via `utils/`.
- `tests/` — Contains `DDjason_jounrey.py` and JSON-driven parallel execution test files.
- `scripts/` — Individual visual end-to-end test scripts for debugging.
- `traces/` — Trace Viewer manager in `utils/` for both `tests/` and `scripts/`, automatically producing `.zip` files after execution.
- Root files — `README.md`, `.gitignore`, and `commands.txt`.

### Architect Recommended Format (Clean Path & Parallel-Safe Layout)
> **Architect Note:** Using snake_case folder names without spaces (`logs/`, `reports/`, `screenshots_videos/`, `traces/`) avoids shell quoting issues in CLI/CI commands while preserving every single capability and archive subfolder (`logs/history/`, `screenshots_videos/tests/`, `screenshots_videos/scripts/`, `traces/tests/`, `traces/scripts/`).

```text
project_root/
├── pyproject.toml                       # Pytest markers, paths, addopts, default options
├── README.md                            # Architecture, setup, execution, and usage guide
├── .gitignore                           # Ignores secrets, caches, logs, reports, media, traces
├── commands.txt                         # CLI commands for scripts, parallel tests, installs, and tips
├── config/
│   ├── .env                             # Secret credentials, tokens, env selector (gitignored)
│   ├── .env.example                     # Safe template of required environment variables
│   ├── urls.py                          # Centralized UAT & PROD URLs and route resolver
│   ├── conftest.py                      # Fixtures, xdist worker isolation, rerun/timeout hooks, auto-reporting
│   └── requirements.txt                 # Pinned dependencies & Pytest/Playwright plugins
├── data/
│   ├── <domain_or_module>_cases.json    # Positive, negative, and boundary cases across pages/fields
│   └── ...
├── pages/
│   ├── base_page.py                     # Minimal shared helpers using native locators & expect()
│   ├── <page_name>_page.py              # Domain page objects with inbuilt locators & expect()
│   └── ...
├── utils/
│   ├── json_reader.py                   # Parses JSON test cases & tags Pytest parameters cleanly
│   ├── data_generator.py                # Dynamic data generator (ONLY for scripts/ visual runs)
│   ├── logger.py                        # Step execution logger + /api network logger + history rotation
│   ├── media_manager.py                 # Full-page screenshots & video recording (TC_ID vs date/page-wise)
│   ├── trace_manager.py                 # Playwright Trace Viewer manager (auto .zip on all outcomes)
│   └── allure_helper.py                 # Programmatic Allure report compiler post-execution
├── tests/
│   ├── DDjason_jounrey.py               # JSON-driven parallel test journey suite
│   └── ...
├── scripts/
│   ├── debug_<flow_name>.py             # Individual end-to-end visual scripts (slow-mo headed, dynamic data)
│   └── ...
├── logs/
│   ├── history/                         # Older log files archived automatically prior to new runs
│   ├── execution_<timestamp>.log        # Step-by-step test execution log (PASS/FAIL/ERROR/TIMEOUT)
│   └── api_<YYYY-MM-DD>.log             # Filtered /api network log with date
├── reports/
│   ├── allure-results/                  # Raw Allure results generated during execution
│   └── allure-report/                   # Auto-generated HTML Allure report after execution completes
├── screenshots_videos/
│   ├── tests/                           # Full-page screenshots & recordings keyed by Test Case ID (TC_ID)
│   └── scripts/                         # Date-named folders/files with page-wise screenshots & videos
└── traces/
    ├── tests/                           # Trace .zip files from tests/ runs
    └── scripts/                         # Trace .zip files from scripts/ runs
```

---

## 3. Detailed Module & Behavior Specifications

### `config/`
- **`.env` & `.env.example`**: Stores sensitive test data (credentials, API keys, secrets, `ENV=UAT` or `ENV=PROD`, `HEADLESS`, `SLOW_MO`, `TIMEOUT`). Never commit `.env` with real secrets.
- **`urls.py`**: Centralizes base URLs and endpoint/route paths for `UAT` and `PROD` (defaulting safely to `UAT` when unset) so environment switching requires zero test code changes.
- **`conftest.py`**:
  - Loads `.env` and resolves target environment (`UAT` / `PROD`), browser options, timeouts, and slow-motion (`slow_mo`) settings.
  - Handles `pytest-xdist` worker IDs (`worker_id`: `master`, `gw0`, `gw1`, ...) so parallel workers isolate artifacts, logs, and stateful accounts/sessions cleanly without race conditions.
  - Integrates `pytest-timeout` and `pytest-rerunfailures` so timeout errors and transient failures retry across all test cases (`--reruns` configured globally), capturing attempt metadata per retry rather than overwriting or losing context.
  - Coordinates `logger.py`, `media_manager.py`, `trace_manager.py`, and automatic Allure report generation across all outcomes (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`).
- **`requirements.txt`**: Includes `playwright`, `pytest`, `pytest-xdist`, `pytest-rerunfailures`, `pytest-timeout`, `allure-pytest`, `python-dotenv`, `faker` (plus notes in `commands.txt` & `README.md` for `playwright install` and Allure CLI).

### `data/`
- JSON files containing **positive**, **negative**, and **boundary** test cases covering all pages and input fields across the target domain.
- Each test case entry should include clear fields:
  ```json
  [
    {
      "tc_id": "TC_POS_001",
      "category": "positive",
      "test_name": "Valid user journey with standard inputs",
      "use_env_credentials": true,
      "inputs": {
        "username": "",
        "password": "",
        "amount": "5000"
      },
      "expected": {
        "url_contains": "/dashboard",
        "message": "Success"
      },
      "enabled": true
    },
    {
      "tc_id": "TC_NEG_002",
      "category": "negative",
      "test_name": "Invalid input format validation",
      "use_env_credentials": false,
      "inputs": {
        "username": "invalid_user",
        "password": "WrongPassword!",
        "amount": "-100"
      },
      "expected": {
        "url_contains": "/login",
        "message": "Invalid credentials"
      },
      "enabled": true
    },
    {
      "tc_id": "TC_BND_003",
      "category": "boundary",
      "test_name": "Maximum character/value boundary check",
      "use_env_credentials": false,
      "inputs": {
        "username": "boundary_256_chars_input",
        "password": "boundary_256_chars_password",
        "amount": "999999999"
      },
      "expected": {
        "url_contains": "/login",
        "message": "Maximum limit exceeded"
      },
      "enabled": true
    }
  ]
  ```
- **Static Data Rule:** `tests/` must load static test data from JSON files—never call `data_generator.py` inside `tests/`.

### `pages/`
- Page Object Model (POM) classes extending `BasePage`.
- Use Playwright inbuilt locators (`get_by_role`, `get_by_label`, `get_by_placeholder`, `get_by_text`, `get_by_test_id`, `locator`) and Playwright `expect(...)` assertions.
- Keep methods concise, readable, and easy to maintain—avoid custom wrappers around native Playwright methods unless genuinely needed.

### `utils/data_generator.py`
- Generates realistic dynamic test values (names, emails, phone numbers, reference IDs, boundary values, dates) **exclusively for `scripts/`** end-to-end visual debugging runs so repeated runs stay unique and conflict-free.

### `utils/logger.py`
- **Execution Logger:** Records step-by-step actions, assertions, `PASS`, `FAIL`, `ERROR`, `TIMEOUT`, and retry attempts with timestamps, test/script identifier, and worker ID.
- **API Logger:** Listens to Playwright network events (`page.on("response")`) and logs **only requests/responses whose URL contains `/api`** into a date-stamped API log file (`api_<YYYY-MM-DD>.log`), capturing HTTP method, URL, status code, response time, and safe/masked payloads (masking tokens, passwords, OTPs, PANs, and PII).
- **History Archiving (`history/`):** Moves older log files into `logs/history/` on the master node before a new run begins (preserving active run files and handling parallel workers safely) so the active log directory stays clean. Must work for both `tests/` and individual `scripts/`.

### `utils/media_manager.py`
- **Full-Page Screenshots:** Captures full-page screenshots (`full_page=True`).
  - In `tests/`: Saves screenshots named/organized by **Test Case ID (`TC_ID`)** (including attempt/status tags when helpful) under `screenshots_videos/tests/`.
  - In `scripts/`: Saves **page-wise screenshots** step-by-step across each end-to-end visual run inside a **date-named folder/file** (`YYYY-MM-DD`) under `screenshots_videos/scripts/`.
- **Screen Recording:** Configures Playwright context video recording (`record_video_dir`) and ensures the browser context closes cleanly so video files are finalized and stored by `TC_ID` (for `tests/`) or date-named run folder (for `scripts/`).

### `utils/trace_manager.py`
- Controls Playwright tracing (`tracing.start` / `tracing.stop` with snapshots, screenshots, and sources) for both `tests/` and `scripts/`.
- **Automatically saves a `.zip` trace file** after execution finishes for **every outcome (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`)** under `traces/tests/` or `traces/scripts/`.

### `reports/` (Automatic Allure Reporting)
- Writes `allure-pytest` results to `reports/allure-results/` and **automatically generates the Allure HTML report** (`reports/allure-report/`) at the end of execution without manual intervention—covering **all outcomes (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`)** and attaching relevant screenshots, logs, and trace paths.
- Works for both `tests/` runs (via `pytest_sessionfinish`) and individual `scripts/` executions (via a shared `ScriptRunner` context manager).

### `tests/DDjason_jounrey.py` & `scripts/`
- **`tests/DDjason_jounrey.py`**: Parametrizes test cases from JSON in `data/`, runs in parallel via `pytest-xdist`, applies timeout retries via `pytest-rerunfailures`, and validates positive, negative, and boundary cases across pages and fields.
- **`scripts/`**: Standalone end-to-end visual scripts run one at a time in slow-motion headed mode (`headless=False`, configurable `slow_mo`), using `utils/data_generator.py`, step logging, `/api` logging, page-wise date-named screenshots, video recording, trace `.zip` creation, and automatic Allure reporting.

### `README.md`, `.gitignore`, and `commands.txt`
- **`README.md`**: Documents framework architecture, folder responsibilities, JSON test case authoring, POM rules, and run workflows.
- **`.gitignore`**: Ignores `config/.env`, `__pycache__/`, `.pytest_cache/`, `logs/*.log` (retaining `logs/history/.gitkeep`), `reports/`, `screenshots_videos/`, `traces/`, and virtual environments.
- **`commands.txt`**: Provides ready-to-run commands for:
  1. Installing dependencies (`pip install -r config/requirements.txt`, `playwright install`, Allure CLI).
  2. Running individual scripts from `scripts/` in **slow-motion headed mode** (`headless=False`, `slow_mo`).
  3. Running `tests/DDjason_jounrey.py` in **parallel (`pytest -n auto`) with timeout retries (`--reruns`)** and `UAT` / `PROD` environment selection.
  4. Opening Allure reports and viewing `.zip` traces with `playwright show-trace`.
  5. Architectural recommendations for stability, test data isolation, and CI/CD integration.

---

## 4. Output Instructions
Generate **all files completely with working, production-ready Python code**—no `TODO` placeholders, no truncated functions, and no pseudo-code. Ensure cross-platform path compatibility using `pathlib.Path` throughout every module, and include a brief summary of how the modules work together.