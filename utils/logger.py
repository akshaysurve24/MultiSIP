"""Step-by-step execution logger, /api-only network logger, and history archiver."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, Request, Response

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = PROJECT_ROOT / "logs"
HISTORY_DIR = LOGS_DIR / "history"

_SENSITIVE_KEY_RE = re.compile(
    r"(pan|otp|password|passcode|token|auth|secret|cookie|cvv|pin|account)",
    re.IGNORECASE,
)


def ensure_log_dirs() -> None:
    """Ensure logs/ and logs/history/ directories exist."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)


def archive_old_logs() -> int:
    """Move existing .log files from logs/ into logs/history/ prior to a new run.

    Intended to be called only on the master controller (for pytest-xdist)
    or once at startup by standalone scripts.
    """
    ensure_log_dirs()
    moved = 0
    for log_file in LOGS_DIR.glob("*.log"):
        if not log_file.is_file():
            continue
        target = HISTORY_DIR / log_file.name
        if target.exists():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = HISTORY_DIR / f"{log_file.stem}_{stamp}{log_file.suffix}"
        shutil.move(str(log_file), str(target))
        moved += 1
    return moved


def mask_sensitive_data(data: Any) -> Any:
    """Recursively mask sensitive fields in dictionaries, lists, or JSON strings."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for key, value in data.items():
            if _SENSITIVE_KEY_RE.search(str(key)):
                sanitized[key] = "***MASKED***"
            else:
                sanitized[key] = mask_sensitive_data(value)
        return sanitized
    if isinstance(data, list):
        return [mask_sensitive_data(item) for item in data]
    if isinstance(data, str):
        masked = re.sub(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "*****MASKEDPAN*", data, flags=re.I)
        masked = re.sub(r"(Bearer\s+)[A-Za-z0-9._-]+", r"\1***MASKED***", masked, flags=re.I)
        return masked
    return data


def _safe_payload_preview(raw_text: str | None, max_len: int = 500) -> str:
    """Safely parse and mask JSON or plain text payload previews."""
    if not raw_text:
        return ""
    try:
        parsed = json.loads(raw_text)
        text = json.dumps(mask_sensitive_data(parsed), ensure_ascii=False)
    except Exception:
        text = mask_sensitive_data(raw_text)
    if len(text) > max_len:
        return f"{text[:max_len]}...<truncated>"
    return text


class ExecutionLogger:
    """Logs step-by-step execution events and test outcomes (PASS, FAIL, ERROR, TIMEOUT)."""

    def __init__(
        self,
        run_label: str,
        worker_id: str = "master",
        log_file: Path | None = None,
    ) -> None:
        ensure_log_dirs()
        self.run_label = run_label
        self.worker_id = worker_id
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = (
            f"execution_{timestamp}_{worker_id}.log"
            if worker_id != "master"
            else f"execution_{timestamp}.log"
        )
        self.log_path = log_file or (LOGS_DIR / default_name)
        self.records: list[dict[str, str]] = []

    def log(self, level: str, message: str, tc_id: str | None = None) -> None:
        """Write a formatted log entry to file and store it for reporting."""
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        subject = tc_id or self.run_label
        normalized_level = level.upper()
        line = f"[{ts}] [{normalized_level:<7}] [{self.worker_id}] [{subject}] {message}"
        self.records.append(
            {
                "timestamp": ts,
                "level": normalized_level,
                "worker": self.worker_id,
                "subject": subject,
                "message": message,
            }
        )
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{line}\n")

    def step(self, message: str, tc_id: str | None = None) -> None:
        self.log("STEP", message, tc_id=tc_id)

    def info(self, message: str, tc_id: str | None = None) -> None:
        self.log("INFO", message, tc_id=tc_id)

    def warn(self, message: str, tc_id: str | None = None) -> None:
        self.log("WARN", message, tc_id=tc_id)

    def outcome(self, status: str, message: str, tc_id: str | None = None) -> None:
        """Log final outcome status: PASS, FAIL, ERROR, or TIMEOUT."""
        self.log(status.upper(), message, tc_id=tc_id)


class ApiNetworkLogger:
    """Listens to Playwright page events and logs strictly /api traffic into date-stamped files."""

    def __init__(self, context_label: str, worker_id: str = "master") -> None:
        ensure_log_dirs()
        self.context_label = context_label
        self.worker_id = worker_id
        date_str = datetime.now().strftime("%Y-%m-%d")
        self.log_path = LOGS_DIR / f"api_{date_str}.log"
        self.entries: list[str] = []

    def attach(self, page: Page) -> None:
        """Attach network listeners to the given Playwright page."""
        page.on("response", self._handle_response)
        page.on("requestfailed", self._handle_request_failed)

    def _write_line(self, line: str) -> None:
        self.entries.append(line)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"{line}\n")

    def _handle_response(self, response: Response) -> None:
        url = response.url
        if "/api" not in url.lower():
            return

        request = response.request
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        method = request.method
        status = response.status
        duration_ms = self._compute_duration_ms(request)
        req_preview = ""
        try:
            req_preview = _safe_payload_preview(request.post_data)
        except UnicodeDecodeError:
            try:
                raw_bytes = request.post_data_buffer
                if raw_bytes:
                    kind = "gzip" if raw_bytes.startswith(b"\x1f\x8b") else "binary"
                    req_preview = f"<{kind} {len(raw_bytes)} bytes>"
                else:
                    req_preview = "<binary>"
            except Exception:
                req_preview = "<binary>"
        except Exception:
            req_preview = "<unavailable>"
        resp_preview = ""
        try:
            content_type = response.headers.get("content-type", "")
            if "json" in content_type.lower() or "text" in content_type.lower():
                resp_preview = _safe_payload_preview(response.text())
        except Exception:
            resp_preview = "<unavailable>"

        safe_url = mask_sensitive_data(url)
        line = (
            f"[{ts}] [{self.worker_id}] [{self.context_label}] "
            f"{method} {safe_url} -> STATUS={status} ({duration_ms}) "
            f"| REQ={req_preview or '-'} | RESP={resp_preview or '-'}"
        )
        self._write_line(line)

    def _handle_request_failed(self, request: Request) -> None:
        url = request.url
        if "/api" not in url.lower():
            return

        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        failure = request.failure or "unknown_error"
        safe_url = mask_sensitive_data(url)
        line = (
            f"[{ts}] [{self.worker_id}] [{self.context_label}] "
            f"{request.method} {safe_url} -> REQUEST_FAILED ({failure})"
        )
        self._write_line(line)

    @staticmethod
    def _compute_duration_ms(request: Request) -> str:
        try:
            timing = request.timing
            start = timing.get("requestStart", -1)
            end = timing.get("responseEnd", -1)
            if start >= 0 and end >= start:
                return f"{end - start:.1f}ms"
        except Exception:
            pass
        return "n/a"
