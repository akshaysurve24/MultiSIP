"""Centralized SIP start-day default and T+N business-date helpers."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

DEFAULT_SIP_START_DAYS: int = 6


def resolve_sip_start_days(
    inputs: Mapping[str, Any] | None = None,
    default: int = DEFAULT_SIP_START_DAYS,
) -> int:
    """Return explicit `sip_start_days` from test inputs, or `default` (T+6)."""
    if inputs is not None:
        raw = inputs.get("sip_start_days")
        if raw is not None and str(raw).strip() != "":
            return int(raw)
    return default


def calculate_t_plus_days(
    days: int = DEFAULT_SIP_START_DAYS,
    skip_weekends: bool = True,
    date_format: str = "%d/%m/%Y",
) -> str:
    """Calculate T+N date formatted as DD/MM/YYYY (skipping weekends by default)."""
    target_date = datetime.now()
    if not skip_weekends:
        target_date += timedelta(days=days)
    else:
        added = 0
        while added < days:
            target_date += timedelta(days=1)
            if target_date.weekday() < 5:
                added += 1
    return target_date.strftime(date_format)


def compute_t_plus_business_date(
    days: int = DEFAULT_SIP_START_DAYS,
    date_format: str = "%d/%m/%Y",
) -> str:
    """Compute deterministic T+N business date formatted as DD/MM/YYYY."""
    return calculate_t_plus_days(
        days=days,
        skip_weekends=True,
        date_format=date_format,
    )
