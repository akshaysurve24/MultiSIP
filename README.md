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
│   ├── .env                             # Extracted Multi-SIP data (STRICTLY for scripts/ only) + env flags
│   ├── .env.example                     # Safe .env template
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
│   ├── json_reader.py                   # Parses data/*.json into tagged pytest.param cases
│   ├── data_generator.py                # Dynamic Faker/T+N generator (STRICTLY for scripts/ only)
│   ├── logger.py                        # Step logger (PASS/FAIL/ERROR/TIMEOUT) + /api logger + history/
│   ├── media_manager.py                 # Full-page screenshots & videos (TC_ID vs date/page-wise)
│   ├── trace_manager.py                 # Playwright Trace Viewer .zip archive manager for all outcomes
│   ├── allure_helper.py                 # Automatic Allure results + HTML report compiler
│   └── script_runner.py                 # Visual headed slow-mo runner & strict .env loader for scripts/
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
│   ├── tests/                           # Keyed by TC_ID (full-page screenshots & .webm recordings)
│   └── scripts/                         # Date-named folders with page-wise screenshots & .webm videos
└── traces/
    ├── tests/                           # Trace .zip files per TC_ID & attempt
    └── scripts/                         # Date-named trace .zip files for visual scripts
```

---

## Strict Separation of Data Sources

| Folder | Test Data Source | Dynamic Data Generator | Execution Mode |
| :--- | :--- | :--- | :--- |
| **`tests/`** (`DDjason_jounrey.py`) | **Static JSON only** (`data/multisip_cases.json`) | **Never** | Parallel (`pytest-xdist`), retries (`--reruns`), headless/headed |
| **`scripts/`** (`debug_multisip_journey.py`) | **Strictly `config/.env`** (`MULTISIP_*` extracted data) | **`utils/data_generator.py`** (run IDs, T+2 date, Faker) | Visual headed slow-motion (`headless=False`, `slow_mo`) |

> **Important:** Extracted Multi-SIP test data (`MULTISIP_PAN`, `MULTISIP_OTP`, `MULTISIP_FUNDS`, `MULTISIP_SIP_T_PLUS_DAYS`, `MULTISIP_STEP_UP_*`, `MULTISIP_FOLIO_NUMBER`, `MULTISIP_BANK_NAME`, `MULTISIP_MANDATE_AMOUNT`, `MULTISIP_BILLDESK_STATUS`) resides in `config/.env` and is loaded **only** by `utils/script_runner.py` for `scripts/`. `tests/` never reads `MULTISIP_*` values from `.env`.

---

## Built-In Framework Capabilities

1. **Zero-Flakiness Locators & Assertions:** Built solely on Playwright inbuilt locators (`get_by_role`, `get_by_label`, `locator`) and web-first `expect(...)` assertions with zero `time.sleep` calls.
2. **Automatic Log Archiving & `/api` Filtering:** Older `.log` files move to `logs/history/` on master startup. Execution steps (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`) write to `logs/execution_*.log`, and network listeners log **only `/api` endpoints** (with sensitive token/PAN/OTP masking) to `logs/api_<YYYY-MM-DD>.log`.
3. **Full-Page Media & Trace Archives:** Every test and script saves full-page screenshots (`animations="disabled"`), screen recordings (`.webm`), and Playwright Trace Viewer archives (`.zip`) across **all outcomes** (`PASS`, `FAIL`, `ERROR`, `TIMEOUT`).
4. **Automatic Allure Reporting:** `reports/allure-report/index.html` is automatically generated after every test session (`pytest_sessionfinish`) and every standalone script run (`ScriptRunner.__exit__`). When official Allure CLI + Java are installed, `allure generate` is invoked automatically; otherwise the built-in HTML compiler generates an interactive Allure dashboard directly from `reports/allure-results/`.
5. **UAT / PROD Switching:** Switch environments cleanly via `--env UAT` or `--env PROD` (or `ENV=PROD` in `config/.env`).
