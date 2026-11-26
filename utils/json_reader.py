"""Static JSON test case reader for deterministic Pytest parametrization in tests/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_json_cases(filename: str) -> list[dict[str, Any]]:
    """Load raw test case dictionaries from a JSON file under data/."""
    file_path = Path(filename)
    if not file_path.is_absolute():
        file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(f"Test data JSON file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if not isinstance(payload, list):
        raise ValueError(f"Expected a JSON array of test cases in {file_path}")

    return [case for case in payload if case.get("enabled", True)]


def build_pytest_params(filename: str) -> list[Any]:
    """Convert enabled JSON cases into tagged pytest.param objects with TC_IDs and markers."""
    cases = load_json_cases(filename)
    params: list[Any] = []

    for index, case in enumerate(cases, start=1):
        tc_id = str(case.get("tc_id") or f"TC_{index:03d}")
        category = str(case.get("category", "positive")).strip().lower()
        marks = []
        if category in {"positive", "negative", "boundary"}:
            marks.append(getattr(pytest.mark, category))

        for extra_mark in case.get("markers", []):
            marker_name = str(extra_mark).strip()
            if marker_name and marker_name != category:
                marks.append(getattr(pytest.mark, marker_name))

        params.append(pytest.param(case, id=tc_id, marks=marks))

    return params
