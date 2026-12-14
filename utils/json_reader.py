"""Static JSON test case reader for deterministic Pytest parametrization in tests/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from config.conftest import get_browser_display_name, parse_case_browsers
from utils.env_loader import resolve_env_in_data

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_json_cases(filename: str) -> list[dict[str, Any]]:
    """Load enabled test case dictionaries from data/*.json and resolve .env variables."""
    file_path = Path(filename)
    if not file_path.is_absolute():
        file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Test data JSON file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if not isinstance(payload, list):
        raise ValueError(f"Expected a JSON array of test cases in {file_path}")

    resolved_cases: list[dict[str, Any]] = []
    for index, case in enumerate(payload, start=1):
        if not case.get("enabled", True):
            continue
        tc_id = str(case.get("tc_id") or f"TC_{index:03d}")
        resolved_cases.append(resolve_env_in_data(case, tc_id=tc_id))

    return resolved_cases


def build_pytest_params(filename: str) -> list[Any]:
    """Convert enabled JSON cases into browser-expanded tagged pytest.param objects."""
    cases = load_json_cases(filename)
    params: list[Any] = []

    for index, case in enumerate(cases, start=1):
        tc_id = str(case.get("tc_id") or f"TC_{index:03d}")
        category = str(case.get("category", "positive")).strip().lower()
        base_marks = []
        seen_marks: set[str] = set()
        if category in {"positive", "negative", "boundary"}:
            base_marks.append(getattr(pytest.mark, category))
            seen_marks.add(category)

        for extra_mark in case.get("markers", []):
            marker_name = str(extra_mark).strip()
            if marker_name and marker_name not in seen_marks:
                seen_marks.add(marker_name)
                base_marks.append(getattr(pytest.mark, marker_name))

        timeout_seconds = case.get("timeout_seconds")
        if timeout_seconds is not None and int(timeout_seconds) > 0:
            base_marks.append(pytest.mark.timeout(int(timeout_seconds)))

        target_browsers = parse_case_browsers(case.get("browser"), tc_id=tc_id)
        is_multi_browser = len(target_browsers) > 1

        for target_browser in target_browsers:
            display = get_browser_display_name(target_browser)
            case_payload = {
                **case,
                "_target_browser": target_browser,
                "_multi_browser": is_multi_browser,
            }
            param_id = f"{tc_id}_{display}" if is_multi_browser else tc_id
            marks = list(base_marks)
            if target_browser not in seen_marks:
                marks.append(getattr(pytest.mark, target_browser))
            params.append(pytest.param(case_payload, id=param_id, marks=marks))

    return params
