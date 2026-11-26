"""Centralized environment URL management for UAT and PROD across all web domains."""

from __future__ import annotations

import os
from urllib.parse import urljoin


class AppURLs:
    """Resolves environment base domains and application routes for UAT and PROD."""

    DOMAINS: dict[str, str] = {
        "UAT": "https://investoruat.abslmfbeta.com",
        "PROD": "https://mutualfund.adityabirlacapital.com",
    }

    PORTAL_PREFIX = "/mf-investor"

    ROUTES: dict[str, str] = {
        "login": f"{PORTAL_PREFIX}/login",
        "dashboard": f"{PORTAL_PREFIX}/dashboard",
        "multisip_landing": f"{PORTAL_PREFIX}/multi-sip",
        "multisip_diy": f"{PORTAL_PREFIX}/multi-sip/diy",
        "multisip_payment": f"{PORTAL_PREFIX}/multi-sip/payment?type=diy",
        "multisip_success": f"{PORTAL_PREFIX}/multi-sip/success",
        "explore_funds": (
            f"{PORTAL_PREFIX}/explore-funds"
            "?investMode=sip&plan=direct&category=all-funds&sort=returns_3y"
        ),
    }

    @classmethod
    def get_env(cls, env_name: str | None = None) -> str:
        """Return normalized active environment ('UAT' or 'PROD'), defaulting to UAT."""
        candidate = (env_name or os.getenv("ENV") or os.getenv("TEST_ENV") or "UAT").strip().upper()
        return candidate if candidate in cls.DOMAINS else "UAT"

    @classmethod
    def get_base_domain(cls, env_name: str | None = None) -> str:
        """Return the base domain URL for the resolved environment."""
        return cls.DOMAINS[cls.get_env(env_name)]

    @classmethod
    def get_url(cls, route_key: str, env_name: str | None = None) -> str:
        """Resolve a named route key to its full URL for UAT or PROD."""
        if route_key not in cls.ROUTES:
            available = ", ".join(sorted(cls.ROUTES))
            raise KeyError(f"Unknown route '{route_key}'. Available routes: {available}")
        return urljoin(f"{cls.get_base_domain(env_name)}/", cls.ROUTES[route_key].lstrip("/"))

    @classmethod
    def login_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("login", env_name)

    @classmethod
    def dashboard_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("dashboard", env_name)

    @classmethod
    def multisip_landing_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("multisip_landing", env_name)

    @classmethod
    def multisip_diy_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("multisip_diy", env_name)

    @classmethod
    def multisip_payment_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("multisip_payment", env_name)

    @classmethod
    def multisip_success_url(cls, env_name: str | None = None) -> str:
        return cls.get_url("multisip_success", env_name)
