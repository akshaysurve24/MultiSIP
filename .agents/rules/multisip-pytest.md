---
trigger: always_on
description: MultiSIP Playwright + Pytest framework conventions, execution commands, and debugging rules.
---

# MultiSIP Playwright + Pytest Rules

## 1. Existing Framework Protection
- Do **not** modify existing framework files (`config/`, `pages/`, `tests/`, `utils/`, `data/`, `scripts/`, `pytest.ini`) unless explicitly asked by the user.
- Never replace `config/conftest.py` with the default `pytest-playwright` plugin; `pytest.ini` intentionally sets `-p no:playwright -p config.conftest`.

## 2. Pytest Execution Conventions
- Always run tests with `python -m pytest` (not bare `pytest` assumptions from other plugins).
- Useful commands:
  - Collect tests only: `python -m pytest --collect-only`
  - Single case (headed, no reruns): `python -m pytest -k "<TC_ID>" --run-headless=false --reruns 0 --env UAT`
  - Suite runs:
    - `python -m pytest tests/test_endtoend_jounrey.py --env UAT`
    - `python -m pytest tests/test_login_journey.py --env UAT`
    - `python -m pytest tests/test_multisip_diy_journey.py --env UAT`
    - `python -m pytest tests/test_multisip_payment_journey.py --env UAT`
- Supported custom CLI flags from `config/conftest.py`:
  - `--env`: `UAT` or `PROD` (default `UAT`; routes defined in `config/urls.py`)
  - `--run-browser`: `json`, `chrome`, `edge`, or `firefox` (aliases: `chromium`, `msedge`, `ff`)
  - `--run-headless`: `true` or `false` (or `--headed`)
  - `--run-slowmo`: slow-motion delay in milliseconds
- Strict markers defined in `pytest.ini`:
  `positive`, `negative`, `boundary`, `multisip`, `multisip_diy`, `multisip_payment`, `login`, `smoke`, `e2e`, `chrome`, `edge`, `firefox`.

## 3. Centralized `.env` & Data Separation
- All `.env` loading (`dotenv_values`), runtime settings, and JSON credential resolution belong strictly in `utils/env_loader.py` (never import `dotenv` directly in `conftest.py`, `utils/script_runner.py`, or `tests/`).
- `tests/` must read JSON test cases from `data/*.json` via `utils/json_reader.py` (`build_pytest_params`), referencing PAN and OTP values by `.env` variable names (`MULTISIP_PAN_ONE`, `MULTISIP_PAN_TWO`, `MULTISIP_PAN_THREE`, `MULTISIP_OTP`, or `${VAR}` / `${VAR:lower}` templates) instead of exposing raw credentials in JSON.
- Never call `utils/data_generator.py` inside `tests/` (reserved strictly for `scripts/`).
- Keep `config/.env` untracked and keep `config/.env.example` updated with safe placeholder values for GitHub.

## 4. UAT OTP & Concurrency Guardrails
- Simultaneous OTP logins for the same PAN against live UAT (`https://investoruat.abslmfbeta.com`) can invalidate active tokens.
- Run OTP-authenticated E2E tests sequentially, limit concurrency (e.g., `-n 2`), or use distinct PANs per JSON test case.

## 5. Page Objects, Locators & Artifacts
- Inherit Page Objects from `pages/base_page.py` and reuse `open_url`, `expect_url_contains`, `set_aria_checkbox`, `enter_otp_digits`, `log_step`, and `capture_step_screenshot`.
- Use Playwright inbuilt locators (`get_by_role`, `get_by_label`, `locator`) and web-first `expect(...)` assertions; do not introduce `time.sleep`.
- Tests use `test_artifacts`, `page`, and `context` fixtures from `config/conftest.py` so screenshots (`screenshots_videos/tests/`), traces (`traces/tests/`), step and `/api` logs (`logs/`), and Allure HTML reports (`reports/allure-report/index.html`) are captured automatically.

## 6. Browser Inspection & Failure Debugging Workflow
- To debug a failing test, inspect the failure output, `logs/`, and `traces/tests/` first.
- Use Antigravity's built-in `browser` subagent (or Playwright MCP if configured in `mcp_config.json`) to inspect live UAT UI state and verify locators before proposing any POM or `data/*.json` fix.
- Verify any approved fix by re-running the targeted `python -m pytest -k "<TC_ID>" --reruns 0 --env UAT` command (or ask the user to run it if terminal execution is blocked by host policy).
