# Multi-SIP Playwright + Python + Pytest Automation Framework

Domain-agnostic, anti-flaky **Playwright (Python) + Pytest** automation framework configured for the **ABSL Mutual Fund Multi-SIP DIY Journey**.

---

## Architecture Overview

```text
MultiSIP/
├── pytest.ini                           # Pytest discovery, markers, xdist/rerun/timeout/Allure options
├── README.md                            # Architecture and operational guide
├── .gitignore                           # Ignores secrets, caches, logs, media, traces, reports
├── commands.txt                         # Ready-to-run CLI commands & recommendations
├── config/
│   ├── .env                             # Local runtime flags, PAN/OTP credentials & script test data (gitignored)
│   ├── .env.example                     # Safe GitHub .env template (copy to config/.env)
│   ├── urls.py                          # Centralized UAT & PROD URL resolver
│   ├── conftest.py                      # Worker-safe fixtures, retries, timeouts, logging, trace, Allure
│   └── requirements.txt                 # Pinned Playwright, Pytest, xdist, rerunfailures, timeout, Allure
├── data/
│   └── multisip_cases.json              # Static positive, negative, and boundary test cases for tests/
├── pages/
│   ├── base_page.py                     # Shared helpers (OTP digits, ARIA checkbox, URL checks, step logs)
│   ├── login_page.py                    # Reusable PAN + Terms + OTP Login POM
│   ├── dashboard_page.py                # Nominee modal dismissal + Transact -> Multi SIP
│   ├── multisip_landing_page.py         # Invest now -> Do it yourself
│   ├── multisip_diy_page.py             # Add Funds, All Funds, T+2 date, Step-Up, Folio, T&C, Start SIP, OTP
│   ├── multisip_payment_page.py         # New One-Time Mandate (ROTM), Bank, Amount, Proceed
│   ├── billdesk_simulation_page.py      # BillDesk Success / Failure simulation
│   └── multisip_success_page.py         # Success verification, Track Status, Back to Home
├── utils/
│   ├── env_loader.py                    # Centralized .env loader, runtime settings & JSON PAN/OTP resolver
│   ├── json_reader.py                   # Parses data/*.json into tagged pytest.param cases (resolves .env vars)
│   ├── data_generator.py                # Dynamic Faker/T+N generator (STRICTLY for scripts/ only)
│   ├── logger.py                        # Step logger (PASS/FAIL/ERROR/TIMEOUT) + /api logger + history/
│   ├── media_manager.py                 # Full-page screenshots (TC_ID vs date/page-wise)
│   ├── trace_manager.py                 # Playwright Trace Viewer .zip archive manager for all outcomes
│   ├── allure_helper.py                 # Automatic Allure results + HTML report compiler
│   └── script_runner.py                 # Visual headed slow-mo runner for scripts/ (uses utils/env_loader.py)
├── tests/
│   └── DDjason_jounrey.py               # JSON-driven parallel Pytest suite (static JSON data only)
├── scripts/
│   └── debug_multisip_journey.py        # Visual slow-motion E2E script (.env + data_generator.py)
├── logs/
│   └── history/                         # Archived older log files
├── reports/
│   ├── allure-results/                  # Raw Allure JSON results & attachments
│   └── allure-report/                   # Auto-generated HTML Allure report (index.html)
├── screenshots_videos/
│   ├── tests/                           # Keyed by TC_ID (full-page screenshots)
│   └── scripts/                         # Date-named folders with page-wise screenshots
└── traces/
    ├── tests/                           # Trace .zip files per TC_ID & attempt
    └── scripts/                         # Date-named trace .zip files for visual scripts
```

---

## Strict Separation of Data Sources

| Folder | Test Data Source | Dynamic Data Generator | Execution Mode |
| :--- | :--- | :--- | :--- |
| **`tests/`** (`test_*.py`) | **Static JSON (`data/*.json`) + PAN/OTP vars from `config/.env`** | **Never** | Parallel (`pytest-xdist`), retries (`--reruns`), headless/headed |
| **`scripts/`** (`debug_multisip_journey.py`) | **Strictly `config/.env`** via `utils/env_loader.py` | **`utils/data_generator.py`** (run IDs, T+2 date, Faker) | Visual headed slow-motion (`headless=False`, `slow_mo`) |

> **Important:** All `.env` loading and variable resolution lives in `utils/env_loader.py`. In `data/*.json`, store `.env` variable names (e.g., `MULTISIP_PAN_ONE`, `MULTISIP_PAN_TWO`, `MULTISIP_PAN_THREE`, `MULTISIP_OTP`, or `${VAR:lower}` templates) instead of raw PAN or OTP values. Keep `config/.env` untracked and commit only `config/.env.example`.

---

## Built-In Framework Capabilities

1. **Zero-Flakiness Locators & Assertions:** Built solely on Playwright inbuilt locators (`get_by_role`, `get_by_label`, `locator`) and web-first `expect(...)` assertions with zero `time.sleep` calls.
2. **Automatic Log Archiving & `/api` Filtering:** Older `.log` files move to `logs/history/` on master startup. Execution steps (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`) write to `logs/execution_*.log`, and network listeners log **only `/api` endpoints** (with sensitive token/PAN/OTP masking) to `logs/api_<YYYY-MM-DD>.log`.
3. **Full-Page Screenshots & Trace Archives:** Every test and script saves full-page screenshots (`animations="disabled"`) and Playwright Trace Viewer archives (`.zip`) across **all outcomes** (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`).
4. **Automatic Allure Reporting:** `reports/allure-report/index.html` is automatically generated after every test session (`pytest_sessionfinish`) and every standalone script run (`ScriptRunner.__exit__`). When official Allure CLI + Java are installed, `allure generate` is invoked automatically; otherwise the built-in HTML compiler generates an interactive Allure dashboard directly from `reports/allure-results/`.
5. **UAT / PROD Switching:** Switch environments cleanly via `--env UAT` or `--env PROD` (or `ENV=PROD` in `config/.env`).
