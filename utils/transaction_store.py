"""Thread- and process-safe persistence for extracted Multi-SIP transaction references."""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"
TRANSACTION_FILE = DATA_DIR / "generated_transaction.txt"
_LOCK_FILE = LOGS_DIR / ".transaction_write.lock"
_THREAD_LOCK = threading.Lock()
_FILE_HEADER = "# Folio No | Transaction No | Source | Run/TC ID | Env | Timestamp"


@contextmanager
def _cross_process_lock(timeout_s: float = 10.0) -> Iterator[None]:
    """Acquire thread and file locks so parallel xdist workers never interleave lines."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with _THREAD_LOCK:
        handle = _LOCK_FILE.open("a+b")
        locked = False
        try:
            handle.seek(0)
            if _LOCK_FILE.stat().st_size == 0:
                handle.write(b"0")
                handle.flush()

            if os.name == "nt":
                import msvcrt

                deadline = time.monotonic() + timeout_s
                while True:
                    try:
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        locked = True
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Timed out waiting for transaction file lock.")
                        time.sleep(0.05)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                locked = True

            yield
        finally:
            if locked:
                try:
                    if os.name == "nt":
                        import msvcrt

                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            handle.close()


def save_generated_transaction(
    folio_number: str,
    transaction_number: str,
    source: str,
    tc_or_run_id: str | None = None,
    env_name: str | None = None,
    file_path: Path = TRANSACTION_FILE,
) -> Path:
    """Append an extracted transaction number mapped against its folio number."""
    clean_folio = str(folio_number).strip()
    clean_txn = str(transaction_number).strip()
    if not clean_folio:
        raise ValueError("folio_number cannot be empty when saving transaction reference.")
    if not clean_txn:
        raise ValueError("transaction_number cannot be empty when saving transaction reference.")

    clean_source = str(source).strip() or "unknown"
    clean_id = str(tc_or_run_id or "-").strip()
    clean_env = str(env_name or "-").strip().upper()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = (
        f"Folio No: {clean_folio} | Transaction No: {clean_txn} "
        f"| Source: {clean_source} | ID: {clean_id} | Env: {clean_env} | Timestamp: {timestamp}"
    )

    file_path.parent.mkdir(parents=True, exist_ok=True)
    with _cross_process_lock():
        needs_header = not file_path.exists() or file_path.stat().st_size == 0
        with file_path.open("a", encoding="utf-8") as handle:
            if needs_header:
                handle.write(f"{_FILE_HEADER}\n")
            handle.write(f"{entry}\n")
            handle.flush()
            os.fsync(handle.fileno())

    return file_path
