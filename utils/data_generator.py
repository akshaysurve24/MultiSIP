"""Dynamic test data generator strictly reserved for standalone scripts/ visual runs.

IMPORTANT:
    Never import or call this module from tests/. All pytest suites in tests/
    must remain strictly deterministic using static JSON data from data/*.json.
"""

from __future__ import annotations

import random
import string
from datetime import datetime, timedelta

from faker import Faker

_FAKER = Faker("en_IN")


def generate_run_id(prefix: str = "RUN") -> str:
    """Return a collision-free run identifier with timestamp and random suffix."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{prefix}_{ts}_{suffix}"


def calculate_t_plus_days(
    days: int = 2,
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


def generate_dynamic_pan() -> str:
    """Generate a synthetic valid-format PAN (5 letters + 4 digits + 1 letter)."""
    first_three = "".join(random.choices(string.ascii_uppercase, k=3))
    holder_type = "P"
    fifth = random.choice(string.ascii_uppercase)
    digits = "".join(random.choices(string.digits, k=4))
    check = random.choice(string.ascii_uppercase)
    return f"{first_three}{holder_type}{fifth}{digits}{check}"


def generate_dynamic_mobile() -> str:
    """Generate a realistic 10-digit Indian mobile number."""
    return f"{random.choice('6789')}{''.join(random.choices(string.digits, k=9))}"


def generate_dynamic_email(domain: str = "example.com") -> str:
    """Generate a unique synthetic email address for visual runs."""
    slug = _FAKER.user_name().replace(".", "_")
    rand_suffix = "".join(random.choices(string.digits, k=4))
    return f"visual_{slug}_{rand_suffix}@{domain}"


def generate_dynamic_name() -> str:
    """Generate a realistic investor name for visual script logging/forms."""
    return _FAKER.name()


def generate_dynamic_amount(min_val: int = 500, max_val: int = 50000, step: int = 500) -> str:
    """Generate a random investment amount aligned to the given step."""
    steps = max(1, (max_val - min_val) // step)
    return str(min_val + random.randint(0, steps) * step)


def generate_dynamic_reference_id(prefix: str = "MSIP") -> str:
    """Generate a unique transaction/reference label for visual scripts."""
    return f"{prefix}-{datetime.now().strftime('%H%M%S')}-{random.randint(100, 999)}"
