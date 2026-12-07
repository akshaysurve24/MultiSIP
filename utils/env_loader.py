"""Centralized .env loader, runtime settings helper, and JSON credential placeholder resolver."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from dotenv import dotenv_values

from config.urls import AppURLs

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = PROJECT_ROOT / "config" / ".env"

_ENV_CACHE: dict[Path, tuple[int, dict[str, str]]] = {}
_INTERPOLATION_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::(lower|upper))?\}")
_BARE_ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_CREDENTIAL_FIELDS = frozenset({"pan", "otp", "exact_pan_value"})


@dataclass(frozen=True)
class ScriptEnvData:
    """Extracted Multi-SIP test data loaded from config/.env for scripts/."""

    env: str
    headless: bool
    slow_mo: int
    timeout_ms: int
    pan: str
    otp: str
    funds: list[str]
    sip_t_plus_days: int
    step_up_enabled: bool
    step_up_frequency: str
    step_up_by: str
    step_up_max_amount: str
    folio_number: str
    bank_name: str
    mandate_amount: str
    billdesk_status: str


def load_env_values(env_path: Path = ENV_FILE_PATH) -> dict[str, str]:
    """Load key/value pairs from config/.env, caching by resolved path and mtime."""
    resolved = Path(env_path).resolve()
    if not resolved.exists():
        return {}

    mtime_ns = resolved.stat().st_mtime_ns
    cached = _ENV_CACHE.get(resolved)
    if cached is not None and cached[0] == mtime_ns:
        return cached[1]

    raw_values = dotenv_values(resolved)
    cleaned = {
        str(key).strip(): (str(value).strip() if value is not None else "")
        for key, value in raw_values.items()
        if key is not None and str(key).strip()
    }
    _ENV_CACHE[resolved] = (mtime_ns, cleaned)
    return cleaned


def get_env_value(
    key: str,
    default: str | None = None,
    *,
    env_path: Path = ENV_FILE_PATH,
) -> str | None:
    """Return non-empty value from OS environment first, then .env file, else default."""
    os_val = os.getenv(key)
    if os_val is not None and os_val.strip():
        return os_val.strip()

    file_val = load_env_values(env_path).get(key)
    if file_val:
        return file_val

    return default


def get_runtime_setting(
    key: str,
    default: str,
    *,
    env_path: Path = ENV_FILE_PATH,
) -> str:
    """Return runtime setting from OS environment or .env, falling back to default."""
    value = get_env_value(key, default=default, env_path=env_path)
    return (value if value is not None else default).strip()


def require_env_value(
    key: str,
    *,
    env_path: Path = ENV_FILE_PATH,
    context: str | None = None,
) -> str:
    """Return a required non-empty value from OS environment or .env, raising ValueError if unset."""
    value = get_env_value(key, env_path=env_path)
    if not value:
        location = f" referenced by {context}" if context else ""
        raise ValueError(
            f"Required environment variable '{key}'{location} is missing or empty. "
            f"Copy config/.env.example to {env_path} or export '{key}' in your environment."
        )
    return value


def require_any_env_value(
    keys: Sequence[str],
    *,
    env_path: Path = ENV_FILE_PATH,
    context: str | None = None,
) -> str:
    """Return the first non-empty value found among candidate environment keys."""
    for key in keys:
        value = get_env_value(key, env_path=env_path)
        if value:
            return value

    joined = ", ".join(keys)
    location = f" referenced by {context}" if context else ""
    raise ValueError(
        f"Required environment variable (one of: {joined}){location} is missing or empty. "
        f"Set it in {env_path} or export it in your environment."
    )


def _format_context(tc_id: str | None, field_name: str | None) -> str:
    if tc_id and field_name:
        return f"{tc_id}.{field_name}"
    return tc_id or field_name or "JSON data"


def resolve_env_value(
    raw_value: Any,
    *,
    field_name: str | None = None,
    tc_id: str | None = None,
    env_path: Path = ENV_FILE_PATH,
) -> Any:
    """Resolve bare env keys (e.g., MULTISIP_PAN_ONE) or ${VAR[:lower|upper]} templates."""
    if not isinstance(raw_value, str):
        return raw_value

    context = _format_context(tc_id, field_name)
    if "${" in raw_value and _INTERPOLATION_RE.search(raw_value):
        def _replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            transform = match.group(2)
            resolved = require_env_value(var_name, env_path=env_path, context=context)
            if transform == "lower":
                return resolved.lower()
            if transform == "upper":
                return resolved.upper()
            return resolved

        return _INTERPOLATION_RE.sub(_replace, raw_value)

    if _BARE_ENV_NAME_RE.match(raw_value):
        env_values = load_env_values(env_path)
        if raw_value in env_values:
            return require_env_value(raw_value, env_path=env_path, context=context)

        is_credential_field = field_name in _CREDENTIAL_FIELDS
        if is_credential_field or raw_value.startswith("MULTISIP_"):
            os_val = os.getenv(raw_value)
            if os_val is not None and os_val.strip():
                return os_val.strip()
            if "_" in raw_value or raw_value.startswith("MULTISIP_"):
                raise ValueError(
                    f"Environment variable '{raw_value}' referenced by {context} is not set. "
                    f"Copy config/.env.example to {env_path} and define '{raw_value}'."
                )

    return raw_value


def resolve_env_in_data(
    payload: Any,
    *,
    field_name: str | None = None,
    tc_id: str | None = None,
    env_path: Path = ENV_FILE_PATH,
) -> Any:
    """Recursively resolve .env variable references inside JSON test case structures."""
    if isinstance(payload, dict):
        return {
            key: resolve_env_in_data(
                value,
                field_name=str(key),
                tc_id=tc_id,
                env_path=env_path,
            )
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [
            resolve_env_in_data(
                item,
                field_name=field_name,
                tc_id=tc_id,
                env_path=env_path,
            )
            for item in payload
        ]
    if isinstance(payload, str):
        return resolve_env_value(
            payload,
            field_name=field_name,
            tc_id=tc_id,
            env_path=env_path,
        )
    return payload


def load_script_env_data(env_path: Path = ENV_FILE_PATH) -> ScriptEnvData:
    """Strictly load extracted Multi-SIP test data from config/.env for scripts/ runs."""
    resolved_path = Path(env_path)
    if not resolved_path.exists():
        raise FileNotFoundError(
            f"Missing {resolved_path}. Visual scripts in scripts/ strictly require config/.env."
        )

    raw_funds = require_env_value("MULTISIP_FUNDS", env_path=resolved_path, context="scripts")
    funds = [item.strip() for item in raw_funds.split(",") if item.strip()]
    if not funds:
        raise ValueError("MULTISIP_FUNDS in config/.env must contain at least one fund name.")

    return ScriptEnvData(
        env=AppURLs.get_env(get_runtime_setting("ENV", "UAT", env_path=resolved_path)),
        headless=get_runtime_setting("SCRIPT_HEADLESS", "false", env_path=resolved_path).lower()
        in {"true", "1", "yes"},
        slow_mo=int(get_runtime_setting("SCRIPT_SLOW_MO", "700", env_path=resolved_path)),
        timeout_ms=int(get_runtime_setting("TIMEOUT", "30000", env_path=resolved_path)),
        pan=require_any_env_value(
            ("MULTISIP_PAN", "MULTISIP_PAN_ONE"),
            env_path=resolved_path,
            context="scripts",
        ),
        otp=require_env_value("MULTISIP_OTP", env_path=resolved_path, context="scripts"),
        funds=funds,
        sip_t_plus_days=int(
            require_env_value("MULTISIP_SIP_T_PLUS_DAYS", env_path=resolved_path, context="scripts")
        ),
        step_up_enabled=get_runtime_setting(
            "MULTISIP_STEP_UP_ENABLED", "true", env_path=resolved_path
        ).lower()
        in {"true", "1", "yes"},
        step_up_frequency=require_env_value(
            "MULTISIP_STEP_UP_FREQUENCY", env_path=resolved_path, context="scripts"
        ),
        step_up_by=require_env_value(
            "MULTISIP_STEP_UP_BY", env_path=resolved_path, context="scripts"
        ),
        step_up_max_amount=require_env_value(
            "MULTISIP_STEP_UP_MAX_AMOUNT", env_path=resolved_path, context="scripts"
        ),
        folio_number=require_env_value(
            "MULTISIP_FOLIO_NUMBER", env_path=resolved_path, context="scripts"
        ),
        bank_name=require_env_value(
            "MULTISIP_BANK_NAME", env_path=resolved_path, context="scripts"
        ),
        mandate_amount=require_env_value(
            "MULTISIP_MANDATE_AMOUNT", env_path=resolved_path, context="scripts"
        ),
        billdesk_status=require_env_value(
            "MULTISIP_BILLDESK_STATUS", env_path=resolved_path, context="scripts"
        ),
    )
