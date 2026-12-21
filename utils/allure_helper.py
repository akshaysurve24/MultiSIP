"""Automatic Allure HTML report and Material Design 3 standalone HTML dashboard generator."""

from __future__ import annotations

import html
import json
import os
import platform
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from config.urls import AppURLs
from utils.env_loader import PROJECT_ROOT, get_runtime_setting
from utils.transaction_store import TRANSACTION_FILE

REPORTS_DIR = PROJECT_ROOT / "reports"
ALLURE_RESULTS_DIR = REPORTS_DIR / "allure-results"
ALLURE_REPORT_DIR = REPORTS_DIR / "allure-report"
HTML_INDEX_REPORT = REPORTS_DIR / "index.html"

_MAX_LOG_PREVIEW_CHARS = 32768
_MAX_LOG_READ_CHARS = 2_000_000
_MAX_API_RECORDS = 100

_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".zip": "application/zip",
    ".json": "application/json",
    ".log": "text/plain",
    ".txt": "text/plain",
    ".html": "text/html",
    ".webm": "video/webm",
}

_API_RESP_RE = re.compile(
    r"^\[(?P<ts>[^\]]+)\]\s+\[(?P<worker>[^\]]+)\]\s+\[(?P<ctx>[^\]]+)\]\s+"
    r"(?P<method>[A-Z]+)\s+(?P<url>\S+)\s+->\s+STATUS=(?P<status>\d+)\s+\((?P<dur>[^)]+)\)\s*"
    r"\|\s*REQ=(?P<req>.*?)\s*\|\s*RESP=(?P<resp>.*)$"
)
_API_FAIL_RE = re.compile(
    r"^\[(?P<ts>[^\]]+)\]\s+\[(?P<worker>[^\]]+)\]\s+\[(?P<ctx>[^\]]+)\]\s+"
    r"(?P<method>[A-Z]+)\s+(?P<url>\S+)\s+->\s+REQUEST_FAILED\s+\((?P<reason>.*)\)$"
)


def now_ms() -> int:
    """Return current epoch timestamp in milliseconds for Allure result timings."""
    return int(time.time() * 1000)


def write_script_allure_result(
    script_name: str,
    outcome: str,
    start_ms: int,
    stop_ms: int,
    steps: list[dict[str, str]] | None = None,
    error_message: str = "",
    attachments: list[tuple[str, Path]] | None = None,
    labels: dict[str, str] | None = None,
) -> Path:
    """Write an Allure *-result.json and copied attachments for a standalone script run."""
    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    outcome_upper = str(outcome or "PASS").strip().upper()
    status_map = {
        "PASS": "passed",
        "PASSED": "passed",
        "FAIL": "failed",
        "FAILED": "failed",
        "ERROR": "broken",
        "TIMEOUT": "broken",
        "SKIPPED": "skipped",
    }
    allure_status = status_map.get(outcome_upper, "broken")

    allure_attachments: list[dict[str, str]] = []
    for att_name, att_path in attachments or []:
        path_obj = Path(att_path)
        if not path_obj.is_file():
            continue
        suffix = path_obj.suffix.lower()
        dest_name = f"{uuid.uuid4()}-attachment{suffix}"
        shutil.copy2(path_obj, ALLURE_RESULTS_DIR / dest_name)
        allure_attachments.append(
            {
                "name": str(att_name),
                "source": dest_name,
                "type": _MIME_TYPES.get(suffix, "application/octet-stream"),
            }
        )

    allure_steps: list[dict[str, Any]] = []
    for rec in steps or []:
        level = str(rec.get("level", "INFO")).upper()
        msg = str(rec.get("message", ""))
        step_status = "passed"
        if level in {"FAIL", "ERROR"}:
            step_status = "failed"
        elif level == "TIMEOUT":
            step_status = "broken"
        allure_steps.append(
            {
                "name": f"[{level}] {msg}" if msg else level,
                "status": step_status,
                "start": start_ms,
                "stop": stop_ms,
            }
        )

    result_labels = [
        {"name": "suite", "value": "Visual Scripts"},
        {"name": "feature", "value": script_name},
        {"name": "browser", "value": "Chrome"},
        {"name": "category", "value": "script"},
    ]
    for key, value in (labels or {}).items():
        result_labels.append({"name": str(key), "value": str(value)})

    result_uuid = str(uuid.uuid4())
    payload: dict[str, Any] = {
        "uuid": result_uuid,
        "historyId": result_uuid,
        "testCaseId": script_name,
        "name": f"[SCRIPT] {script_name}",
        "fullName": f"scripts.{script_name}",
        "status": allure_status,
        "start": start_ms,
        "stop": stop_ms,
        "steps": allure_steps,
        "attachments": allure_attachments,
        "labels": result_labels,
    }
    if error_message:
        payload["statusDetails"] = {"message": error_message}

    result_path = ALLURE_RESULTS_DIR / f"{result_uuid}-result.json"
    result_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return result_path


# ==============================================================================
# Allure Results & CLI Report Helpers
# ==============================================================================


def prepare_allure_results() -> None:
    """Clean stale allure-results while preserving prior allure-report/history (controller only)."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    history_src = ALLURE_REPORT_DIR / "history"
    history_backup = REPORTS_DIR / ".history_backup"

    if history_backup.exists():
        shutil.rmtree(history_backup, ignore_errors=True)
    if history_src.exists():
        shutil.copytree(history_src, history_backup)

    if ALLURE_RESULTS_DIR.exists():
        shutil.rmtree(ALLURE_RESULTS_DIR, ignore_errors=True)
    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    if history_backup.exists():
        shutil.copytree(history_backup, ALLURE_RESULTS_DIR / "history")
        shutil.rmtree(history_backup, ignore_errors=True)


def _write_environment_properties(
    env_name: str,
    browser_scope: str,
    headless: bool,
    base_url: str,
) -> None:
    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Environment={env_name.upper()}",
        f"Base.URL={base_url}",
        f"Browser.Scope={browser_scope}",
        f"Headless={headless}",
        f"OS={platform.system()} {platform.release()}",
        f"Python={platform.python_version()}",
        f"Generated.At={datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    (ALLURE_RESULTS_DIR / "environment.properties").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_categories_json() -> None:
    categories = [
        {
            "name": "Timeout Failures",
            "matchedStatuses": ["broken", "failed"],
            "messageRegex": ".*(TimeoutError|timed out|Timeout \\d+ms exceeded).*",
        },
        {
            "name": "Assertion / Product Defects",
            "matchedStatuses": ["failed"],
            "messageRegex": ".*AssertionError.*",
        },
        {
            "name": "Broken / Environment Defects",
            "matchedStatuses": ["broken"],
            "messageRegex": ".*Error.*",
        },
    ]
    (ALLURE_RESULTS_DIR / "categories.json").write_text(
        json.dumps(categories, indent=2),
        encoding="utf-8",
    )


def _write_executor_json(env_name: str) -> None:
    executor = {
        "name": "Local / CI Pytest Runner",
        "type": "pytest",
        "buildName": f"Multi-SIP Automation ({env_name.upper()}) - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    }
    (ALLURE_RESULTS_DIR / "executor.json").write_text(
        json.dumps(executor, indent=2),
        encoding="utf-8",
    )


def _find_allure_executable() -> str | None:
    for candidate in ("allure", "allure.cmd", "allure.bat"):
        found = shutil.which(candidate)
        if found:
            return found

    if os.name == "nt":
        allure_home = os.environ.get("ALLURE_HOME", "").strip()
        appdata = os.environ.get("APPDATA", "")
        localappdata = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", "C:/Program Files")

        common_paths: list[Path | None] = [
            Path(allure_home) / "bin" / "allure.bat" if allure_home else None,
            Path(appdata) / "npm" / "allure.cmd" if appdata else None,
            Path.home() / "scoop" / "shims" / "allure.cmd",
            Path.home() / "scoop" / "shims" / "allure.bat",
            Path("C:/ProgramData/chocolatey/bin/allure.bat"),
            Path("C:/allure/bin/allure.bat"),
            Path(localappdata) / "Programs" / "allure" / "bin" / "allure.bat" if localappdata else None,
        ]
        for root_dir in (Path("C:/"), Path("D:/"), Path.home(), Path(program_files)):
            if root_dir.exists():
                try:
                    for matched in root_dir.glob("allure*/bin/allure.bat"):
                        common_paths.append(matched)
                except OSError:
                    pass

        for path in common_paths:
            if path and path.is_file():
                return str(path)
    return None


# ==============================================================================
# Standalone Material Design 3 HTML Dashboard Helpers
# ==============================================================================


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _format_duration_ms(start_ms: int | None, stop_ms: int | None) -> str:
    if start_ms is None or stop_ms is None or stop_ms < start_ms:
        return "0.00s"
    return f"{(stop_ms - start_ms) / 1000.0:.2f}s"


def _format_timestamp_ms(epoch_ms: int | None) -> str:
    if not isinstance(epoch_ms, int) or epoch_ms <= 0:
        return "-"
    try:
        return datetime.fromtimestamp(epoch_ms / 1000.0).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError):
        return "-"


def _classify_failure(err_msg: str, err_trace: str) -> str:
    combined = f"{err_msg}\n{err_trace}".lower()
    if "timeouterror" in combined or "timed out" in combined or "timeout " in combined:
        return "Timeout Failure"
    if "assertionerror" in combined:
        return "Assertion Defect"
    if "net::err_" in combined:
        return "Network / Environment Error"
    return "Execution Error"


def _read_attachment_text(
    allure_results_dir: Path,
    source: str,
    max_chars: int = _MAX_LOG_PREVIEW_CHARS,
) -> str:
    if not source:
        return ""
    target = allure_results_dir / source
    if not target.is_file():
        return ""
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
        if max_chars > 0 and len(content) > max_chars:
            return content[:max_chars] + "\n... [Truncated for display; open raw file for full log]"
        return content
    except OSError:
        return ""


def _read_transactions(limit: int = 100) -> list[dict[str, str]]:
    if not TRANSACTION_FILE.is_file():
        return []
    rows: list[dict[str, str]] = []
    try:
        lines = TRANSACTION_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for raw in reversed(lines):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "|" not in stripped:
            continue
        parts = [p.strip() for p in stripped.split("|")]
        kv: dict[str, str] = {}
        for part in parts:
            if ":" in part:
                key, val = part.split(":", 1)
                kv[key.strip().lower()] = val.strip()
        if "folio no" in kv or "transaction no" in kv:
            rows.append(
                {
                    "tc_id": kv.get("id", "-"),
                    "folio": kv.get("folio no", "-"),
                    "txn_id": kv.get("transaction no", "-"),
                    "source": kv.get("source", "-"),
                    "env": kv.get("env", "-"),
                    "timestamp": kv.get("timestamp", "-"),
                }
            )
        elif len(parts) >= 6:
            rows.append(
                {
                    "tc_id": parts[0],
                    "folio": parts[1],
                    "txn_id": parts[2],
                    "source": parts[3],
                    "env": parts[4],
                    "timestamp": parts[5],
                }
            )
        else:
            continue
        if len(rows) >= limit:
            break
    return rows


def _to_report_rel_href(path_str: str) -> str:
    """Convert an absolute or project-relative path into a URL relative to reports/index.html."""
    raw = path_str.strip().strip('"').strip("'")
    if not raw:
        return ""
    try:
        p = Path(raw)
        if not p.is_absolute():
            p = (PROJECT_ROOT / p).resolve()
        else:
            p = p.resolve()
        rel = p.relative_to(PROJECT_ROOT.resolve()).as_posix()
        return f"../{rel}"
    except Exception:
        return ""


def _find_latest_run_logs() -> list[dict[str, str]]:
    logs_dir = PROJECT_ROOT / "logs"
    if not logs_dir.is_dir():
        return []
    found: list[dict[str, str]] = []
    exec_logs = sorted(logs_dir.glob("execution_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if exec_logs:
        found.append({"name": exec_logs[0].name, "href": f"../logs/{exec_logs[0].name}"})
    api_logs = sorted(logs_dir.glob("api_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if api_logs:
        found.append({"name": api_logs[0].name, "href": f"../logs/{api_logs[0].name}"})
    return found


def _extract_tc_id_from_name(name: str) -> str:
    bracket_match = re.search(r"\[([A-Za-z0-9_.-]+?)(?:-(?:chromium|chrome|edge|firefox))?\]", name)
    if bracket_match:
        return bracket_match.group(1)
    return name.split(" ", 1)[0].strip()


def _parse_api_text_records(raw_text: str, tc_id: str = "", browser: str = "") -> list[dict[str, Any]]:
    """Parse MultiSIP line-oriented /api logs into structured records for the API table."""
    parsed_all: list[dict[str, Any]] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        resp_match = _API_RESP_RE.match(stripped)
        if resp_match:
            req_val = resp_match.group("req").strip()
            resp_val = resp_match.group("resp").strip()
            parsed_all.append(
                {
                    "_ctx": resp_match.group("ctx").strip(),
                    "timestamp": resp_match.group("ts").strip(),
                    "method": resp_match.group("method").strip(),
                    "url": resp_match.group("url").strip(),
                    "status": int(resp_match.group("status")),
                    "duration_ms": resp_match.group("dur").strip(),
                    "request_body": "" if req_val == "-" else req_val,
                    "response_body": "" if resp_val == "-" else resp_val,
                }
            )
            continue
        fail_match = _API_FAIL_RE.match(stripped)
        if fail_match:
            parsed_all.append(
                {
                    "_ctx": fail_match.group("ctx").strip(),
                    "timestamp": fail_match.group("ts").strip(),
                    "method": fail_match.group("method").strip(),
                    "url": fail_match.group("url").strip(),
                    "status": "FAILED",
                    "duration_ms": "n/a",
                    "request_body": "",
                    "response_body": fail_match.group("reason").strip(),
                }
            )

    if not parsed_all or not tc_id or tc_id.upper() == "SCRIPT":
        return parsed_all[:_MAX_API_RECORDS]

    tc_lower = tc_id.lower()
    browser_lower = browser.lower() if browser and browser.lower() != "unknown" else ""
    if browser_lower:
        browser_scoped = [
            rec for rec in parsed_all if rec["_ctx"].lower().startswith(f"{tc_lower}_{browser_lower}_")
        ]
        if browser_scoped:
            return browser_scoped[:_MAX_API_RECORDS]

    tc_scoped = [
        rec
        for rec in parsed_all
        if rec["_ctx"].lower() == tc_lower or rec["_ctx"].lower().startswith(f"{tc_lower}_")
    ]
    return tc_scoped[:_MAX_API_RECORDS]


def _filter_execution_log_for_case(raw_text: str, tc_id: str = "") -> str:
    """Filter worker-wide execution logs to lines belonging to tc_id when present."""
    if not raw_text:
        return ""
    if tc_id and tc_id.upper() != "SCRIPT":
        token = f"[{tc_id.lower()}]"
        matched = [line for line in raw_text.splitlines() if token in line.lower()]
        if matched:
            filtered = "\n".join(matched)
        else:
            filtered = raw_text
    else:
        filtered = raw_text

    if len(filtered) > _MAX_LOG_PREVIEW_CHARS:
        return filtered[:_MAX_LOG_PREVIEW_CHARS] + "\n... [Truncated for display; open raw file for full log]"
    return filtered


def _load_container_attachments(allure_results_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Read fixture setup/teardown (*-container.json) attachments keyed by child test UUID."""
    by_child: dict[str, list[dict[str, Any]]] = {}

    def _collect_from_stage(stage: dict[str, Any], out: list[dict[str, Any]]) -> None:
        out.extend(stage.get("attachments", []) or [])
        for st in stage.get("steps", []) or []:
            _collect_from_stage(st, out)

    for container_file in sorted(allure_results_dir.glob("*-container.json")):
        try:
            data = json.loads(container_file.read_text(encoding="utf-8", errors="replace"))
            if not isinstance(data, dict):
                continue
        except Exception:
            continue
        children = [str(c) for c in data.get("children", []) if c]
        if not children:
            continue
        stage_atts: list[dict[str, Any]] = []
        for stage in [*(data.get("befores", []) or []), *(data.get("afters", []) or [])]:
            if isinstance(stage, dict):
                _collect_from_stage(stage, stage_atts)
        if not stage_atts:
            continue
        for child_uuid in children:
            by_child.setdefault(child_uuid, []).extend(stage_atts)
    return by_child


def _collect_all_attachments(
    res: dict[str, Any],
    allure_results_dir: Path,
    extra_attachments: list[dict[str, Any]] | None = None,
    tc_id: str = "",
    browser: str = "",
) -> dict[str, Any]:
    """Extract screenshots, folder path, traces, execution logs, and /api records across steps and test root."""
    images: list[dict[str, str]] = []
    traces: list[dict[str, str]] = []
    log_files: list[dict[str, str]] = []
    step_logs: list[str] = []
    api_records: list[dict[str, Any]] = []
    other_files: list[dict[str, str]] = []
    seen_sources: set[str] = set()

    def _visit_attachments(atts: list[dict[str, Any]]) -> None:
        for att in atts or []:
            name = str(att.get("name", "Attachment"))
            source = str(att.get("source", "")).strip()
            att_type = str(att.get("type", "")).lower()
            name_lower = name.lower()
            if not source or source in seen_sources:
                continue
            seen_sources.add(source)
            rel_href = f"allure-results/{source}"
            if att_type.startswith("image/") or source.lower().endswith(".png"):
                images.append({"name": name, "href": rel_href, "source": source})
            elif source.lower().endswith(".zip") or "trace" in name_lower:
                traces.append({"name": name, "href": rel_href, "source": source})
            elif any(tok in name_lower for tok in ("step log", "execution_log", "execution log")):
                log_files.append({"name": name, "href": rel_href, "source": source})
                raw_text = _read_attachment_text(allure_results_dir, source, max_chars=_MAX_LOG_READ_CHARS)
                if raw_text:
                    step_logs.append(_filter_execution_log_for_case(raw_text, tc_id=tc_id))
            elif any(tok in name_lower for tok in ("/api", "api_network_log", "api network log")):
                log_files.append({"name": name, "href": rel_href, "source": source})
                raw_api = _read_attachment_text(allure_results_dir, source, max_chars=_MAX_LOG_READ_CHARS)
                if not raw_api:
                    continue
                if source.lower().endswith(".json") or raw_api.lstrip().startswith("["):
                    try:
                        parsed = json.loads(raw_api)
                        if isinstance(parsed, list):
                            api_records.extend(parsed[:_MAX_API_RECORDS])
                            continue
                    except Exception:
                        pass
                api_records.extend(_parse_api_text_records(raw_api, tc_id=tc_id, browser=browser))
            else:
                other_files.append({"name": name, "href": rel_href, "source": source})

    def _walk_steps(steps: list[dict[str, Any]]) -> None:
        for st in steps or []:
            _visit_attachments(st.get("attachments", []))
            _walk_steps(st.get("steps", []))

    _walk_steps(res.get("steps", []))
    _visit_attachments(res.get("attachments", []))
    if extra_attachments:
        _visit_attachments(extra_attachments)

    trace_cmds: list[str] = []
    trace_disk_files: list[dict[str, str]] = []
    screenshot_folders: list[dict[str, str]] = []
    browser_prefix = f"{tc_id}_{browser}_".lower() if tc_id and browser and browser.lower() != "unknown" else ""

    for log_text in step_logs:
        for match in re.findall(r"playwright show-trace ([^\r\n]+)", log_text):
            cmd_str = f"playwright show-trace {match.strip()}"
            if cmd_str not in trace_cmds:
                trace_cmds.append(cmd_str)
            rel_zip = _to_report_rel_href(match.strip())
            if rel_zip:
                trace_disk_files.append({"name": Path(match.strip()).name, "href": rel_zip, "abs_path": match.strip()})
        folder_matches = re.findall(
            r"(?:Screenshots folder finalized|Screenshots saved in):\s*([^\r\n]+)",
            log_text,
        )
        preferred_folders = (
            [fm for fm in folder_matches if Path(fm.strip()).name.lower().startswith(browser_prefix)]
            if browser_prefix
            else []
        )
        for folder_match in (preferred_folders or folder_matches):
            abs_folder = folder_match.strip()
            rel_folder = _to_report_rel_href(abs_folder)
            if rel_folder and not rel_folder.endswith("/"):
                rel_folder += "/"
            if abs_folder and not any(f["abs_path"] == abs_folder for f in screenshot_folders):
                screenshot_folders.append(
                    {
                        "name": Path(abs_folder).name,
                        "href": rel_folder,
                        "abs_path": abs_folder,
                    }
                )

    return {
        "images": images,
        "traces": traces,
        "trace_disk_files": trace_disk_files,
        "screenshot_folders": screenshot_folders,
        "log_files": log_files,
        "step_logs": "\n".join(step_logs).strip(),
        "api_records": api_records,
        "trace_cmds": trace_cmds,
        "other_files": other_files,
    }


def _render_steps_timeline(steps: list[dict[str, Any]], depth: int = 0) -> str:
    if not steps:
        return "<div class='empty-state'>No nested Allure steps recorded for this case.</div>" if depth == 0 else ""
    items: list[str] = ["<div class='timeline'>" if depth == 0 else "<div class='timeline nested'>"]
    for st in steps:
        st_name = _esc(st.get("name", "Step"))
        st_status = str(st.get("status", "unknown")).lower()
        norm_st = st_status if st_status in {"passed", "failed", "broken", "skipped"} else "unknown"
        dur = _format_duration_ms(st.get("start"), st.get("stop"))
        nested_html = _render_steps_timeline(st.get("steps", []), depth + 1)
        items.append(
            f"<div class='tl-item tl-{norm_st}'>"
            f"  <div class='tl-dot'></div>"
            f"  <div class='tl-content'>"
            f"    <div class='tl-head'>"
            f"      <span class='tl-title'>{st_name}</span>"
            f"      <span class='tl-meta'><span class='chip chip-{norm_st}'>{norm_st.upper()}</span> <span class='mono'>{dur}</span></span>"
            f"    </div>"
            f"    {nested_html}"
            f"  </div>"
            f"</div>"
        )
    items.append("</div>")
    return "".join(items)


def _render_api_table(api_records: list[dict[str, Any]], case_uid: str) -> str:
    if not api_records:
        return "<div class='empty-state'>No <code>/api</code> network requests captured for this test case.</div>"
    rows: list[str] = []
    for i, rec in enumerate(api_records, start=1):
        method = _esc(rec.get("method", "GET"))
        url = _esc(rec.get("url", ""))
        status = rec.get("status", "-")
        status_str = _esc(status)
        dur_raw = str(rec.get("duration_ms", "-")).strip()
        if dur_raw and dur_raw != "-" and dur_raw.lower() != "n/a" and not dur_raw.lower().endswith("ms"):
            dur_display = f"{dur_raw} ms"
        else:
            dur_display = dur_raw or "-"
        dur = _esc(dur_display)
        status_cls = "passed"
        if isinstance(status, int):
            if status >= 500:
                status_cls = "failed"
            elif status >= 400:
                status_cls = "broken"
        elif str(status).upper() == "FAILED":
            status_cls = "failed"

        payload_obj: dict[str, Any] = {}
        if rec.get("request_headers"):
            payload_obj["request_headers"] = rec.get("request_headers", {})
        payload_obj["request_body"] = rec.get("request_body", "")
        payload_obj["response_body"] = rec.get("response_body", "")
        payload_pretty = _esc(json.dumps(payload_obj, indent=2, ensure_ascii=False))
        rows.append(
            f"<tr>"
            f"<td class='mono'>{i}</td>"
            f"<td><span class='method-pill'>{method}</span></td>"
            f"<td class='url-cell mono'>{url}</td>"
            f"<td><span class='chip chip-{status_cls}'>{status_str}</span></td>"
            f"<td class='mono'>{dur}</td>"
            f"<td><details class='mini-details'><summary>Payload</summary><pre class='code-block'>{payload_pretty}</pre></details></td>"
            f"</tr>"
        )
    return (
        "<div class='table-wrap'><table class='sub-table'>"
        "<thead><tr><th>#</th><th>Method</th><th>Endpoint</th><th>Status</th><th>Latency</th><th>Inspect</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _render_step_logs_html(log_text: str) -> str:
    if not log_text:
        return "<div class='empty-state'>No step execution logs attached for this test case.</div>"
    lines_html: list[str] = []
    for line in log_text.splitlines():
        cls = "log-line"
        upper = line.upper()
        if "| PASS " in upper or "[PASS" in upper:
            cls += " log-pass"
        elif "| FAIL " in upper or "| ERROR " in upper or "[FAIL" in upper or "[ERROR" in upper:
            cls += " log-fail"
        elif "| TIMEOUT " in upper or "[TIMEOUT" in upper or "[WARN" in upper:
            cls += " log-timeout"
        elif "| STEP " in upper or "[STEP" in upper:
            cls += " log-step"
        lines_html.append(f"<div class='{cls}'>{_esc(line)}</div>")
    return f"<div class='log-viewer mono'>{''.join(lines_html)}</div>"


def _render_screenshots_gallery(images: list[dict[str, str]], case_uid: str) -> str:
    if not images:
        return "<div class='empty-state'>No screenshots captured for this test case.</div>"
    cards: list[str] = ["<div class='gallery-grid'>"]
    for idx, img in enumerate(images):
        caption = _esc(img["name"])
        href = _esc(img["href"])
        cards.append(
            f"<div class='shot-card' onclick=\"openLightbox('{_esc(case_uid)}', {idx})\">"
            f"  <div class='shot-thumb-wrap'><img src='{href}' alt='{caption}' loading='lazy' /></div>"
            f"  <div class='shot-caption'>{caption}</div>"
            f"</div>"
        )
    cards.append("</div>")
    return "".join(cards)


def _render_donut_svg(counts: dict[str, int], total: int) -> str:
    if total <= 0:
        return (
            "<svg viewBox='0 0 120 120' class='donut-svg'>"
            "<circle cx='60' cy='60' r='46' fill='none' stroke='var(--md-outline-variant)' stroke-width='14'/>"
            "<text x='60' y='65' text-anchor='middle' class='donut-pct'>0%</text>"
            "</svg>"
        )
    radius = 46
    circumference = 2 * 3.141592653589793 * radius
    segments = [
        ("passed", "var(--md-success)"),
        ("failed", "var(--md-error)"),
        ("broken", "var(--md-warning)"),
        ("skipped", "var(--md-muted)"),
    ]
    offset = 0.0
    circles: list[str] = []
    for key, color in segments:
        cnt = counts.get(key, 0)
        if cnt <= 0:
            continue
        seg_len = (cnt / total) * circumference
        circles.append(
            f"<circle cx='60' cy='60' r='{radius}' fill='none' stroke='{color}' stroke-width='14' "
            f"stroke-dasharray='{seg_len:.2f} {circumference:.2f}' stroke-dashoffset='{-offset:.2f}' "
            f"transform='rotate(-90 60 60)' />"
        )
        offset += seg_len

    pass_pct = round((counts.get("passed", 0) / total) * 100)
    return (
        "<svg viewBox='0 0 120 120' class='donut-svg'>"
        "<circle cx='60' cy='60' r='46' fill='none' stroke='var(--md-surface-variant)' stroke-width='14'/>"
        f"{''.join(circles)}"
        f"<text x='60' y='58' text-anchor='middle' class='donut-pct'>{pass_pct}%</text>"
        "<text x='60' y='74' text-anchor='middle' class='donut-sub'>PASS RATE</text>"
        "</svg>"
    )


def _render_breakdown_bars(title: str, buckets: dict[str, dict[str, int]]) -> str:
    if not buckets:
        return f"<div class='breakdown-card'><h4>{_esc(title)}</h4><div class='empty-state'>No data</div></div>"
    rows: list[str] = [f"<div class='breakdown-card'><h4>{_esc(title)}</h4>"]
    for label, st_counts in sorted(buckets.items()):
        total = sum(st_counts.values())
        passed = st_counts.get("passed", 0)
        failed = st_counts.get("failed", 0) + st_counts.get("broken", 0)
        p_pct = (passed / total * 100) if total else 0
        f_pct = (failed / total * 100) if total else 0
        rows.append(
            "<div class='bar-row'>"
            f"  <div class='bar-meta'><span>{_esc(label.upper())}</span><span class='mono'>{passed}/{total} passed</span></div>"
            "  <div class='bar-track'>"
            f"    <div class='bar-fill-pass' style='width:{p_pct:.1f}%'></div>"
            f"    <div class='bar-fill-fail' style='width:{f_pct:.1f}%'></div>"
            "  </div>"
            "</div>"
        )
    rows.append("</div>")
    return "".join(rows)


def build_html_index_report(
    allure_results_dir: Path,
    output_html: Path,
    env_name: str,
    browser_scope: str,
    headless: bool,
    base_url: str,
) -> Path:
    """Build a Material Design 3 standalone interactive dashboard at reports/index.html."""
    output_html.parent.mkdir(parents=True, exist_ok=True)
    allure_results_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for result_file in sorted(allure_results_dir.glob("*-result.json")):
        try:
            data = json.loads(result_file.read_text(encoding="utf-8", errors="replace"))
            if isinstance(data, dict):
                results.append(data)
        except Exception:
            continue

    results.sort(key=lambda r: (r.get("start") or 0, str(r.get("name", ""))))

    counts = {"passed": 0, "failed": 0, "broken": 0, "skipped": 0}
    browser_buckets: dict[str, dict[str, int]] = {}
    category_buckets: dict[str, dict[str, int]] = {}
    total_ms = 0
    durations: list[int] = []
    attempt_counts: dict[str, int] = {}
    run_log_files = _find_latest_run_logs()
    container_atts_by_uuid = _load_container_attachments(allure_results_dir)

    for res in results:
        key = str(res.get("testCaseId") or res.get("historyId") or res.get("name") or "")
        attempt_counts[key] = attempt_counts.get(key, 0) + 1

    attempt_seen: dict[str, int] = {}
    case_cards_html: list[str] = []
    gallery_registry: dict[str, list[dict[str, str]]] = {}
    csv_rows: list[list[str]] = [["#", "Test Case", "Status", "Browser", "Category", "Duration", "Started"]]

    for idx, res in enumerate(results, start=1):
        raw_status = str(res.get("status", "broken")).lower()
        norm_status = raw_status if raw_status in counts else "broken"
        counts[norm_status] += 1

        start_ms = res.get("start")
        stop_ms = res.get("stop")
        dur_ms = (stop_ms - start_ms) if (isinstance(start_ms, int) and isinstance(stop_ms, int) and stop_ms >= start_ms) else 0
        total_ms += dur_ms
        if dur_ms > 0:
            durations.append(dur_ms)
        dur_str = _format_duration_ms(start_ms, stop_ms)
        started_str = _format_timestamp_ms(start_ms)

        labels = {
            str(lb.get("name", "")): str(lb.get("value", ""))
            for lb in res.get("labels", [])
            if isinstance(lb, dict)
        }
        browser = labels.get("browser", "unknown").lower()
        tags = list(
            dict.fromkeys(
                str(lb.get("value", ""))
                for lb in res.get("labels", [])
                if isinstance(lb, dict) and lb.get("name") == "tag" and lb.get("value")
            )
        )
        category = labels.get("category", "").lower()
        if not category:
            tag_set = {t.lower() for t in tags}
            for candidate_cat in ("positive", "negative", "boundary"):
                if candidate_cat in tag_set:
                    category = candidate_cat
                    break
            else:
                category = "general"

        browser_buckets.setdefault(browser, {})
        browser_buckets[browser][norm_status] = browser_buckets[browser].get(norm_status, 0) + 1

        category_buckets.setdefault(category, {})
        category_buckets[category][norm_status] = category_buckets[category].get(norm_status, 0) + 1

        case_key = str(res.get("testCaseId") or res.get("historyId") or res.get("name") or "")
        attempt_seen[case_key] = attempt_seen.get(case_key, 0) + 1
        attempt_no = attempt_seen[case_key]
        total_attempts = attempt_counts.get(case_key, 1)
        retry_badge = f"<span class='chip chip-retry'>Attempt {attempt_no}/{total_attempts}</span>" if total_attempts > 1 else ""

        name = str(res.get("name") or res.get("fullName") or f"Test {idx}")
        full_name = str(res.get("fullName", ""))
        case_uid = f"case_{idx}"
        tc_prefix = _extract_tc_id_from_name(name)

        status_details = res.get("statusDetails") or {}
        err_msg = str(status_details.get("message", "") or "")
        err_trace = str(status_details.get("trace", "") or "")

        bundle = _collect_all_attachments(
            res,
            allure_results_dir,
            extra_attachments=container_atts_by_uuid.get(str(res.get("uuid", ""))),
            tc_id=tc_prefix,
            browser=browser,
        )
        gallery_registry[case_uid] = bundle["images"]

        error_callout = ""
        if err_msg or err_trace:
            failure_kind = _classify_failure(err_msg, err_trace)
            error_callout = (
                "<div class='error-callout'>"
                f"  <div class='error-callout-head'>"
                f"    <span class='chip chip-{norm_status}'>{_esc(failure_kind)}</span>"
                f"    <button type='button' class='btn-ghost' onclick=\"copyText(this, '{case_uid}_trace')\">Copy Traceback</button>"
                f"  </div>"
                + (f"<div class='error-msg'>{_esc(err_msg)}</div>" if err_msg else "")
                + (f"<pre id='{case_uid}_trace' class='code-block'>{_esc(err_trace)}</pre>" if err_trace else "")
                + "</div>"
            )

        steps_html = _render_steps_timeline(res.get("steps", []))
        gallery_html = _render_screenshots_gallery(bundle["images"], case_uid)
        logs_html = _render_step_logs_html(bundle["step_logs"])
        api_html = _render_api_table(bundle["api_records"], case_uid)

        trace_items: list[str] = []
        for t_idx, cmd in enumerate(bundle["trace_cmds"]):
            cmd_id = f"{case_uid}_cmd_{t_idx}"
            trace_items.append(
                f"<div class='trace-cmd-row'><code id='{cmd_id}'>{_esc(cmd)}</code>"
                f"<button type='button' class='btn-tonal' onclick=\"copyText(this, '{cmd_id}')\">Copy Command</button></div>"
            )
        for tr_disk in bundle["trace_disk_files"]:
            trace_items.append(
                f"<div class='trace-file-row'><a class='btn-tonal' href='{_esc(tr_disk['href'])}' download>Download Trace Zip ({_esc(tr_disk['name'])})</a></div>"
            )
        for tr in bundle["traces"]:
            trace_items.append(
                f"<div class='trace-file-row'><a class='btn-tonal' href='{_esc(tr['href'])}' download>{_esc(tr['name'])} ({_esc(tr['source'])})</a></div>"
            )
        params = res.get("parameters", [])
        params_html = ""
        if params:
            param_rows = "".join(
                f"<tr><td class='mono'>{_esc(p.get('name'))}</td><td class='mono'>{_esc(p.get('value'))}</td></tr>"
                for p in params
                if isinstance(p, dict)
            )
            params_html = f"<div class='params-box'><h5>Test Parameters</h5><table class='sub-table'><tbody>{param_rows}</tbody></table></div>"

        traces_panel = (
            ("".join(trace_items) if trace_items else "<div class='empty-state'>No Playwright trace file attached.</div>")
            + params_html
        )

        # Quick-access Artifacts Strip (always visible immediately when a test card is expanded)
        final_matches = [
            (i, img)
            for i, img in enumerate(bundle["images"])
            if any(
                tok in img["name"].lower()
                for tok in ("transaction_screenshot", "final screenshot", "final_state", "_screenshot")
            )
        ]
        if final_matches:
            final_shot_idx, final_img = final_matches[-1]
        elif bundle["images"]:
            final_shot_idx, final_img = len(bundle["images"]) - 1, bundle["images"][-1]
        else:
            final_shot_idx, final_img = 0, None

        if final_img:
            shot_box_html = (
                f"<div class='artifact-preview' onclick=\"openLightbox('{case_uid}', {final_shot_idx})\">"
                f"  <img src='{_esc(final_img['href'])}' alt='{_esc(final_img['name'])}' loading='lazy' />"
                f"</div>"
                f"<div class='artifact-actions'>"
                f"  <a class='btn-ghost' href='{_esc(final_img['href'])}' target='_blank'>Open PNG</a>"
                f"  <button type='button' class='btn-ghost' onclick=\"openTab('{case_uid}', 'shots')\">All ({len(bundle['images'])})</button>"
                f"</div>"
            )
        else:
            shot_box_html = "<div class='empty-state'>No screenshot captured</div>"

        if not bundle["screenshot_folders"] and tc_prefix and tc_prefix.upper() != "SCRIPT":
            tests_ss_dir = PROJECT_ROOT / "screenshots" / "tests"
            if tests_ss_dir.is_dir():
                all_dirs = [
                    d
                    for d in tests_ss_dir.iterdir()
                    if d.is_dir() and d.name != "archive" and not d.name.startswith(".staging_")
                ]
                matched_dirs = (
                    sorted(
                        (
                            d
                            for d in all_dirs
                            if browser != "unknown"
                            and d.name.lower().startswith(f"{tc_prefix.lower()}_{browser}_")
                        ),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                    or sorted(
                        (d for d in all_dirs if d.name.lower().startswith(f"{tc_prefix.lower()}_")),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                )
                if matched_dirs:
                    bundle["screenshot_folders"].append(
                        {
                            "name": matched_dirs[0].name,
                            "href": f"../screenshots/tests/{matched_dirs[0].name}/",
                            "abs_path": str(matched_dirs[0]),
                        }
                    )

        if not bundle["trace_disk_files"] and tc_prefix and tc_prefix.upper() != "SCRIPT":
            tests_tr_dir = PROJECT_ROOT / "traces" / "tests"
            if tests_tr_dir.is_dir():
                all_zips = [z for z in tests_tr_dir.glob("*.zip") if z.is_file()]
                matched_zips = (
                    sorted(
                        (
                            z
                            for z in all_zips
                            if browser != "unknown"
                            and z.name.lower().startswith(f"{tc_prefix.lower()}_{browser}_")
                        ),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                    or sorted(
                        (z for z in all_zips if z.name.lower().startswith(f"{tc_prefix.lower()}_")),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                )
                if matched_zips:
                    bundle["trace_disk_files"].append(
                        {
                            "name": matched_zips[0].name,
                            "href": f"../traces/tests/{matched_zips[0].name}",
                            "abs_path": str(matched_zips[0]),
                        }
                    )
                    show_cmd = f"python -m playwright show-trace traces/tests/{matched_zips[0].name}"
                    if show_cmd not in bundle["trace_cmds"]:
                        bundle["trace_cmds"].append(show_cmd)

        if bundle["screenshot_folders"]:
            sf = bundle["screenshot_folders"][0]
            sf_id = f"{case_uid}_sfolder"
            folder_links = (
                f"<div class='artifact-path mono' id='{sf_id}'>{_esc(sf['name'])}</div>"
                f"<div class='artifact-actions'>"
                + (f"<a class='btn-ghost' href='{_esc(sf['href'])}' target='_blank'>Open Folder</a>" if sf["href"] else "")
                + f"<button type='button' class='btn-ghost' onclick=\"copyText(this, '{sf_id}_full')\">Copy Path</button>"
                + f"<span id='{sf_id}_full' hidden>{_esc(sf['abs_path'])}</span>"
                + "</div>"
            )
        else:
            folder_links = "<div class='empty-state'>No per-test screenshot folder recorded</div>"

        trace_links_parts: list[str] = []
        for tr_disk in bundle["trace_disk_files"]:
            trace_links_parts.append(
                f"<a class='btn-ghost' href='{_esc(tr_disk['href'])}' download>{_esc(tr_disk['name'])}</a>"
            )
        if not trace_links_parts:
            for tr in bundle["traces"]:
                trace_links_parts.append(
                    f"<a class='btn-ghost' href='{_esc(tr['href'])}' download>{_esc(tr['name'])}</a>"
                )
        if bundle["trace_cmds"]:
            cmd_ref_id = f"{case_uid}_quick_cmd"
            trace_links_parts.append(
                f"<button type='button' class='btn-ghost' onclick=\"copyText(this, '{cmd_ref_id}')\">Copy show-trace</button>"
                f"<span id='{cmd_ref_id}' hidden>{_esc(bundle['trace_cmds'][0])}</span>"
            )
        trace_box_html = (
            f"<div class='artifact-actions'>{''.join(trace_links_parts)}</div>"
            if trace_links_parts
            else "<div class='empty-state'>No trace .zip recorded</div>"
        )

        log_links_parts: list[str] = [
            f"<a class='btn-ghost' href='{_esc(lf['href'])}' target='_blank'>{_esc(lf['name'])}</a>"
            for lf in bundle["log_files"]
        ] + [
            f"<a class='btn-ghost' href='{_esc(rl['href'])}' target='_blank'>{_esc(rl['name'])}</a>"
            for rl in run_log_files
        ]
        log_box_html = (
            f"<div class='artifact-actions'>{''.join(log_links_parts)}</div>"
            if log_links_parts
            else "<div class='empty-state'>No log files attached</div>"
        )

        artifacts_strip_html = (
            "<div class='artifacts-grid'>"
            f"  <div class='artifact-box'><div class='artifact-lbl'>Result Screenshot ({norm_status.upper()})</div>{shot_box_html}</div>"
            f"  <div class='artifact-box'><div class='artifact-lbl'>Screenshot Folder</div>{folder_links}</div>"
            f"  <div class='artifact-box'><div class='artifact-lbl'>Trace Viewer (.zip)</div>{trace_box_html}</div>"
            f"  <div class='artifact-box'><div class='artifact-lbl'>Log Files</div>{log_box_html}</div>"
            "</div>"
        )

        tag_pills = "".join(f"<span class='chip chip-tag'>{_esc(t)}</span>" for t in tags[:6])
        shot_count = len(bundle["images"])
        api_count = len(bundle["api_records"])
        step_count = len(res.get("steps", []))

        csv_rows.append([str(idx), name, norm_status.upper(), browser, category, dur_str, started_str])

        case_cards_html.append(
            f"<article class='case-card status-{norm_status}' data-status='{norm_status}' "
            f"data-browser='{_esc(browser)}' data-category='{_esc(category)}' "
            f"data-duration='{dur_ms}' data-index='{idx}'>"
            f"  <div class='case-header' onclick=\"toggleCard('{case_uid}')\">"
            f"    <div class='case-left'>"
            f"      <span class='badge badge-{norm_status}'>{norm_status.upper()}</span>"
            f"      <div class='case-titles'>"
            f"        <div class='case-name'>{_esc(name)}</div>"
            f"        <div class='case-sub mono'>{_esc(full_name)} · Started {started_str}</div>"
            f"      </div>"
            f"    </div>"
            f"    <div class='case-right'>"
            f"      {retry_badge}"
            f"      <span class='chip chip-neutral'>{_esc(browser)}</span>"
            f"      <span class='chip chip-neutral'>{_esc(category)}</span>"
            f"      {tag_pills}"
            f"      <span class='metric-pill' title='Steps'>{step_count} steps</span>"
            f"      <span class='metric-pill' title='Screenshots'>{shot_count} shots</span>"
            f"      <span class='metric-pill' title='/api calls'>{api_count} api</span>"
            f"      <span class='dur-pill mono'>{dur_str}</span>"
            f"      <span class='chevron' aria-hidden='true'>▾</span>"
            f"    </div>"
            f"  </div>"
            f"  <div class='case-body' id='{case_uid}_body' hidden>"
            f"    {error_callout}"
            f"    {artifacts_strip_html}"
            f"    <div class='tabs' role='tablist'>"
            f"      <button type='button' class='tab-btn active' onclick=\"switchTab('{case_uid}', 'steps', this)\">Steps Timeline ({step_count})</button>"
            f"      <button type='button' class='tab-btn' onclick=\"switchTab('{case_uid}', 'shots', this)\">Screenshots ({shot_count})</button>"
            f"      <button type='button' class='tab-btn' onclick=\"switchTab('{case_uid}', 'logs', this)\">Execution Logs</button>"
            f"      <button type='button' class='tab-btn' onclick=\"switchTab('{case_uid}', 'api', this)\">/api Network ({api_count})</button>"
            f"      <button type='button' class='tab-btn' onclick=\"switchTab('{case_uid}', 'trace', this)\">Trace &amp; Params</button>"
            f"    </div>"
            f"    <div class='tab-panel active' id='{case_uid}_tab_steps'>{steps_html}</div>"
            f"    <div class='tab-panel' id='{case_uid}_tab_shots'>{gallery_html}</div>"
            f"    <div class='tab-panel' id='{case_uid}_tab_logs'>{logs_html}</div>"
            f"    <div class='tab-panel' id='{case_uid}_tab_api'>{api_html}</div>"
            f"    <div class='tab-panel' id='{case_uid}_tab_trace'>{traces_panel}</div>"
            f"  </div>"
            f"</article>"
        )

    txns = _read_transactions()
    txn_rows_html = "".join(
        f"<tr>"
        f"<td class='mono'>{_esc(t['tc_id'])}</td>"
        f"<td class='mono'>{_esc(t['folio'])}</td>"
        f"<td class='mono'><strong>{_esc(t['txn_id'])}</strong></td>"
        f"<td><span class='chip chip-neutral'>{_esc(t['source'])}</span></td>"
        f"<td><span class='chip chip-neutral'>{_esc(t['env'])}</span></td>"
        f"<td class='mono'>{_esc(t['timestamp'])}</td>"
        f"</tr>"
        for t in txns
    )

    total_count = len(results)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_sec_str = f"{total_ms / 1000.0:.2f}s"
    avg_sec_str = f"{(total_ms / total_count / 1000.0):.2f}s" if total_count else "0.00s"
    max_sec_str = f"{(max(durations) / 1000.0):.2f}s" if durations else "0.00s"
    pass_rate = round((counts["passed"] / total_count) * 100, 1) if total_count else 0.0

    donut_svg = _render_donut_svg(counts, total_count)
    browser_bars_html = _render_breakdown_bars("Browser Coverage", browser_buckets)
    category_bars_html = _render_breakdown_bars("Category Breakdown", category_buckets)

    browser_options = "".join(
        f"<option value='{_esc(b)}'>{_esc(b.upper())}</option>"
        for b in sorted(browser_buckets.keys())
    )
    category_options = "".join(
        f"<option value='{_esc(c)}'>{_esc(c.upper())}</option>"
        for c in sorted(category_buckets.keys())
    )

    safe_gallery_json = json.dumps(gallery_registry).replace("</", "<\\/")
    safe_csv_json = json.dumps(csv_rows).replace("</", "<\\/")

    html_doc = f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Multi-SIP Automation Dashboard — {_esc(env_name.upper())}</title>
<style>
  :root {{
    --md-bg: #f4f6fb;
    --md-surface: #ffffff;
    --md-surface-variant: #eef2f8;
    --md-on-surface: #181c24;
    --md-muted: #5e6675;
    --md-outline: #d9e0ec;
    --md-outline-variant: #e8edf5;
    --md-primary: #2563eb;
    --md-primary-container: #dbeafe;
    --md-on-primary-container: #1e40af;
    --md-success: #16a34a;
    --md-success-bg: #dcfce7;
    --md-success-fg: #14532d;
    --md-error: #dc2626;
    --md-error-bg: #fee2e2;
    --md-error-fg: #7f1d1d;
    --md-warning: #d97706;
    --md-warning-bg: #fef3c7;
    --md-warning-fg: #78350f;
    --md-elev-1: 0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04);
    --md-elev-2: 0 6px 20px rgba(15, 23, 42, 0.08);
    --md-radius: 16px;
  }}
  [data-theme="dark"] {{
    --md-bg: #0f131a;
    --md-surface: #171c26;
    --md-surface-variant: #1f2633;
    --md-on-surface: #e6ebf4;
    --md-muted: #98a2b3;
    --md-outline: #2c3547;
    --md-outline-variant: #232b3a;
    --md-primary: #60a5fa;
    --md-primary-container: #1e3a5f;
    --md-on-primary-container: #dbeafe;
    --md-success: #22c55e;
    --md-success-bg: #133524;
    --md-success-fg: #86efac;
    --md-error: #f87171;
    --md-error-bg: #3b181d;
    --md-error-fg: #fca5a5;
    --md-warning: #fbbf24;
    --md-warning-bg: #3b2b12;
    --md-warning-fg: #fde68a;
    --md-elev-1: 0 1px 3px rgba(0, 0, 0, 0.35);
    --md-elev-2: 0 8px 24px rgba(0, 0, 0, 0.45);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--md-bg);
    color: var(--md-on-surface);
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, "Helvetica Neue", Arial, sans-serif;
    line-height: 1.45;
  }}
  .mono {{ font-family: "Cascadia Code", Consolas, ui-monospace, SFMono-Regular, Menlo, monospace; }}
  .app-shell {{ max-width: 1380px; margin: 0 auto; padding: 24px 20px 56px; }}
  .topbar {{
    background: var(--md-surface);
    border: 1px solid var(--md-outline-variant);
    border-radius: 20px;
    padding: 20px 24px;
    box-shadow: var(--md-elev-1);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
    position: relative;
    overflow: hidden;
  }}
  .topbar::before {{
    content: "";
    position: absolute;
    top: 0; left: 0; right: 0; height: 4px;
    background: linear-gradient(90deg, #2563eb, #0ea5e9, #16a34a);
  }}
  .brand {{ display: flex; align-items: center; gap: 14px; }}
  .brand-icon {{
    width: 44px; height: 44px; border-radius: 14px;
    background: var(--md-primary-container); color: var(--md-on-primary-container);
    display: grid; place-items: center; font-weight: 800; font-size: 16px;
  }}
  .brand h1 {{ margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }}
  .brand-meta {{ color: var(--md-muted); font-size: 12.5px; margin-top: 3px; }}
  .top-actions {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  button, .btn-tonal, .btn-ghost {{
    font-family: inherit; font-size: 12.5px; font-weight: 600; cursor: pointer;
    border-radius: 999px; transition: all 0.16s ease; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
  }}
  .btn-tonal {{
    background: var(--md-surface-variant); color: var(--md-on-surface);
    border: 1px solid var(--md-outline); padding: 7px 14px;
  }}
  .btn-tonal:hover {{ background: var(--md-primary-container); color: var(--md-on-primary-container); border-color: transparent; }}
  .btn-ghost {{
    background: transparent; color: var(--md-primary); border: 1px solid var(--md-outline); padding: 5px 12px;
  }}
  .btn-ghost:hover {{ background: var(--md-primary-container); }}
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 14px; margin-top: 18px;
  }}
  .kpi-card {{
    background: var(--md-surface);
    border: 1px solid var(--md-outline-variant);
    border-radius: var(--md-radius);
    padding: 16px 18px;
    box-shadow: var(--md-elev-1);
    cursor: pointer;
    transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
  }}
  .kpi-card:hover {{ transform: translateY(-2px); box-shadow: var(--md-elev-2); }}
  .kpi-card.active {{ border: 2px solid var(--md-primary); }}
  .kpi-top {{ display: flex; justify-content: space-between; align-items: center; color: var(--md-muted); font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi-val {{ font-size: 30px; font-weight: 800; margin: 6px 0 2px; letter-spacing: -0.02em; }}
  .kpi-sub {{ font-size: 12px; color: var(--md-muted); }}
  .analytics-grid {{
    display: grid; grid-template-columns: 280px 1fr 1fr 1.15fr;
    gap: 14px; margin-top: 14px;
  }}
  .donut-card, .breakdown-card, .env-card {{
    background: var(--md-surface);
    border: 1px solid var(--md-outline-variant);
    border-radius: var(--md-radius);
    padding: 16px 18px;
    box-shadow: var(--md-elev-1);
  }}
  .donut-card {{ display: flex; align-items: center; gap: 16px; }}
  .donut-svg {{ width: 108px; height: 108px; flex-shrink: 0; }}
  .donut-pct {{ font-size: 21px; font-weight: 800; fill: var(--md-on-surface); }}
  .donut-sub {{ font-size: 8.5px; font-weight: 700; fill: var(--md-muted); letter-spacing: 0.06em; }}
  .donut-stats {{ font-size: 12.5px; color: var(--md-muted); display: flex; flex-direction: column; gap: 4px; }}
  .donut-stats strong {{ color: var(--md-on-surface); }}
  .breakdown-card h4, .env-card h4 {{ margin: 0 0 12px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--md-muted); }}
  .bar-row {{ margin-bottom: 10px; }}
  .bar-row:last-child {{ margin-bottom: 0; }}
  .bar-meta {{ display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px; font-weight: 600; }}
  .bar-track {{ height: 8px; border-radius: 999px; background: var(--md-surface-variant); overflow: hidden; display: flex; }}
  .bar-fill-pass {{ background: var(--md-success); height: 100%; }}
  .bar-fill-fail {{ background: var(--md-error); height: 100%; }}
  .env-kv {{ display: grid; grid-template-columns: auto 1fr; gap: 6px 14px; font-size: 12.5px; }}
  .env-k {{ color: var(--md-muted); font-weight: 600; }}
  .env-v {{ word-break: break-all; }}
  .toolbar {{
    background: var(--md-surface);
    border: 1px solid var(--md-outline-variant);
    border-radius: var(--md-radius);
    padding: 12px 16px;
    margin-top: 18px;
    box-shadow: var(--md-elev-1);
    display: flex; gap: 10px; flex-wrap: wrap; align-items: center; justify-content: space-between;
  }}
  .toolbar-left {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; flex: 1; }}
  .search-input, .select-input {{
    background: var(--md-surface-variant);
    color: var(--md-on-surface);
    border: 1px solid var(--md-outline);
    border-radius: 999px;
    padding: 8px 14px;
    font-size: 13px;
    outline: none;
  }}
  .search-input {{ min-width: 260px; flex: 1; max-width: 400px; }}
  .search-input:focus, .select-input:focus {{ border-color: var(--md-primary); }}
  .cases-list {{ display: flex; flex-direction: column; gap: 10px; margin-top: 14px; }}
  .case-card {{
    background: var(--md-surface);
    border: 1px solid var(--md-outline-variant);
    border-left: 5px solid var(--md-muted);
    border-radius: var(--md-radius);
    box-shadow: var(--md-elev-1);
    overflow: hidden;
  }}
  .case-card.status-passed {{ border-left-color: var(--md-success); }}
  .case-card.status-failed {{ border-left-color: var(--md-error); }}
  .case-card.status-broken {{ border-left-color: var(--md-warning); }}
  .case-header {{
    padding: 14px 18px;
    display: flex; justify-content: space-between; align-items: center; gap: 14px;
    cursor: pointer; user-select: none; flex-wrap: wrap;
  }}
  .case-header:hover {{ background: var(--md-surface-variant); }}
  .case-left {{ display: flex; align-items: center; gap: 12px; min-width: 280px; flex: 1; }}
  .case-name {{ font-weight: 700; font-size: 14px; }}
  .case-sub {{ font-size: 11.5px; color: var(--md-muted); margin-top: 2px; }}
  .case-right {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  .badge, .chip, .metric-pill, .dur-pill {{
    display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 700;
  }}
  .badge-passed, .chip-passed {{ background: var(--md-success-bg); color: var(--md-success-fg); }}
  .badge-failed, .chip-failed {{ background: var(--md-error-bg); color: var(--md-error-fg); }}
  .badge-broken, .chip-broken {{ background: var(--md-warning-bg); color: var(--md-warning-fg); }}
  .badge-skipped, .chip-skipped, .chip-unknown {{ background: var(--md-surface-variant); color: var(--md-muted); }}
  .chip-neutral {{ background: var(--md-surface-variant); color: var(--md-on-surface); }}
  .chip-tag {{ background: var(--md-primary-container); color: var(--md-on-primary-container); }}
  .chip-retry {{ background: var(--md-warning-bg); color: var(--md-warning-fg); }}
  .metric-pill {{ background: transparent; border: 1px solid var(--md-outline); color: var(--md-muted); font-weight: 600; }}
  .dur-pill {{ background: var(--md-surface-variant); color: var(--md-on-surface); }}
  .chevron {{ font-size: 14px; color: var(--md-muted); margin-left: 4px; transition: transform 0.15s ease; }}
  .case-card.open .chevron {{ transform: rotate(180deg); }}
  .case-body {{ padding: 0 18px 18px; border-top: 1px solid var(--md-outline-variant); }}
  .error-callout {{
    margin-top: 14px; padding: 12px 14px; border-radius: 12px;
    background: var(--md-error-bg); border: 1px solid rgba(220, 38, 38, 0.25);
  }}
  .error-callout-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
  .error-msg {{ font-weight: 700; color: var(--md-error-fg); font-size: 13px; margin-bottom: 8px; }}
  .code-block {{
    margin: 0; padding: 10px 12px; border-radius: 10px;
    background: var(--md-surface); color: var(--md-on-surface);
    border: 1px solid var(--md-outline); font-size: 11.5px;
    max-height: 280px; overflow: auto; white-space: pre-wrap; word-break: break-word;
  }}
  .tabs {{ display: flex; gap: 6px; margin-top: 14px; border-bottom: 1px solid var(--md-outline-variant); padding-bottom: 10px; flex-wrap: wrap; }}
  .tab-btn {{
    background: transparent; border: 1px solid transparent; color: var(--md-muted);
    padding: 6px 14px; border-radius: 999px;
  }}
  .tab-btn:hover {{ background: var(--md-surface-variant); color: var(--md-on-surface); }}
  .tab-btn.active {{ background: var(--md-primary-container); color: var(--md-on-primary-container); }}
  .tab-panel {{ display: none; padding-top: 14px; }}
  .tab-panel.active {{ display: block; }}
  .timeline {{ display: flex; flex-direction: column; gap: 8px; border-left: 2px solid var(--md-outline); padding-left: 14px; margin-left: 6px; }}
  .timeline.nested {{ margin-top: 8px; }}
  .tl-item {{ position: relative; }}
  .tl-dot {{
    position: absolute; left: -20px; top: 6px; width: 10px; height: 10px; border-radius: 50%;
    background: var(--md-muted); border: 2px solid var(--md-surface);
  }}
  .tl-passed > .tl-dot {{ background: var(--md-success); }}
  .tl-failed > .tl-dot {{ background: var(--md-error); }}
  .tl-broken > .tl-dot {{ background: var(--md-warning); }}
  .tl-head {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; font-size: 13px; flex-wrap: wrap; }}
  .tl-title {{ font-weight: 600; }}
  .gallery-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }}
  .shot-card {{
    background: var(--md-surface-variant); border: 1px solid var(--md-outline);
    border-radius: 12px; overflow: hidden; cursor: pointer; transition: transform 0.15s ease, box-shadow 0.15s ease;
  }}
  .shot-card:hover {{ transform: translateY(-2px); box-shadow: var(--md-elev-2); }}
  .shot-thumb-wrap {{ height: 145px; overflow: hidden; background: #0b0e14; display: grid; place-items: center; }}
  .shot-thumb-wrap img {{ width: 100%; height: 100%; object-fit: cover; }}
  .shot-caption {{ padding: 8px 10px; font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .log-viewer {{
    background: #0d1117; color: #e6edf3; border-radius: 12px; padding: 12px 14px;
    font-size: 11.5px; max-height: 360px; overflow: auto; border: 1px solid var(--md-outline);
  }}
  .log-line {{ padding: 2px 0; white-space: pre-wrap; word-break: break-word; }}
  .log-pass {{ color: #4ade80; }}
  .log-fail {{ color: #f87171; }}
  .log-timeout {{ color: #fbbf24; }}
  .log-step {{ color: #7dd3fc; }}
  .table-wrap {{ overflow-x: auto; }}
  .sub-table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  .sub-table th, .sub-table td {{ padding: 8px 10px; border-bottom: 1px solid var(--md-outline-variant); text-align: left; vertical-align: top; }}
  .sub-table th {{ color: var(--md-muted); font-weight: 700; text-transform: uppercase; font-size: 11px; }}
  .url-cell {{ max-width: 460px; word-break: break-all; }}
  .method-pill {{ background: var(--md-primary-container); color: var(--md-on-primary-container); padding: 2px 8px; border-radius: 6px; font-weight: 700; font-size: 11px; }}
  .trace-cmd-row, .trace-file-row {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }}
  .trace-cmd-row code {{ background: var(--md-surface-variant); padding: 6px 10px; border-radius: 8px; border: 1px solid var(--md-outline); font-size: 12px; }}
  .params-box {{ margin-top: 14px; }}
  .params-box h5 {{ margin: 0 0 8px; font-size: 12px; text-transform: uppercase; color: var(--md-muted); }}
  .artifacts-grid {{
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px; margin-top: 14px;
  }}
  .artifact-box {{
    background: var(--md-surface-variant); border: 1px solid var(--md-outline-variant);
    border-radius: 12px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px;
  }}
  .artifact-lbl {{ font-size: 11px; font-weight: 700; text-transform: uppercase; color: var(--md-muted); letter-spacing: 0.04em; }}
  .artifact-path {{ font-size: 11.5px; word-break: break-all; font-weight: 600; }}
  .artifact-actions {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
  .artifact-preview {{ height: 76px; border-radius: 8px; overflow: hidden; border: 1px solid var(--md-outline); background: #0b0e14; cursor: pointer; }}
  .artifact-preview img {{ width: 100%; height: 100%; object-fit: cover; }}
  @media (max-width: 1080px) {{
    .artifacts-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 640px) {{
    .artifacts-grid {{ grid-template-columns: 1fr; }}
  }}
  .ledger-card {{
    margin-top: 22px; background: var(--md-surface); border: 1px solid var(--md-outline-variant);
    border-radius: var(--md-radius); padding: 18px 20px; box-shadow: var(--md-elev-1);
  }}
  .ledger-card h3 {{ margin: 0 0 12px; font-size: 15px; }}
  .empty-state {{ color: var(--md-muted); font-size: 12.5px; padding: 10px 2px; }}
  .lightbox {{
    position: fixed; inset: 0; background: rgba(10, 14, 22, 0.88);
    display: none; align-items: center; justify-content: center; z-index: 9999; padding: 24px;
  }}
  .lightbox.open {{ display: flex; }}
  .lightbox-inner {{
    background: var(--md-surface); border-radius: 18px; max-width: 92vw; max-height: 92vh;
    display: flex; flex-direction: column; overflow: hidden; box-shadow: var(--md-elev-2);
  }}
  .lightbox-bar {{
    padding: 10px 16px; display: flex; justify-content: space-between; align-items: center; gap: 12px;
    border-bottom: 1px solid var(--md-outline-variant);
  }}
  .lightbox-img-wrap {{ overflow: auto; background: #0b0e14; display: grid; place-items: center; padding: 10px; }}
  .lightbox-img-wrap img {{ max-width: 88vw; max-height: 78vh; object-fit: contain; }}
  @media (max-width: 1080px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .analytics-grid {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="app-shell">
  <header class="topbar">
    <div class="brand">
      <div class="brand-icon">SIP</div>
      <div>
        <h1>Multi-SIP Test Execution Dashboard</h1>
        <div class="brand-meta">
          Env <strong>{_esc(env_name.upper())}</strong> ·
          Scope <strong>{_esc(browser_scope)}</strong> ·
          Headless <strong>{headless}</strong> ·
          Generated <span class="mono">{_esc(generated_at)}</span>
        </div>
      </div>
    </div>
    <div class="top-actions">
      <button type="button" class="btn-tonal" onclick="expandAll(true)">Expand All</button>
      <button type="button" class="btn-tonal" onclick="expandAll(false)">Collapse All</button>
      <button type="button" class="btn-tonal" onclick="exportCsv()">Export CSV</button>
      <button type="button" class="btn-tonal" id="themeBtn" onclick="toggleTheme()">Dark Mode</button>
    </div>
  </header>

  <section class="kpi-grid">
    <div class="kpi-card active" data-filter="all" onclick="setStatusFilter('all', this)">
      <div class="kpi-top"><span>Total Runs</span><span>●</span></div>
      <div class="kpi-val">{total_count}</div>
      <div class="kpi-sub">Pass Rate: {pass_rate}%</div>
    </div>
    <div class="kpi-card" data-filter="passed" onclick="setStatusFilter('passed', this)">
      <div class="kpi-top"><span>Passed</span><span style="color:var(--md-success)">✔</span></div>
      <div class="kpi-val" style="color:var(--md-success)">{counts['passed']}</div>
      <div class="kpi-sub">Verified scenarios</div>
    </div>
    <div class="kpi-card" data-filter="failed" onclick="setStatusFilter('failed', this)">
      <div class="kpi-top"><span>Failed</span><span style="color:var(--md-error)">✖</span></div>
      <div class="kpi-val" style="color:var(--md-error)">{counts['failed']}</div>
      <div class="kpi-sub">Assertion / test errors</div>
    </div>
    <div class="kpi-card" data-filter="broken" onclick="setStatusFilter('broken', this)">
      <div class="kpi-top"><span>Broken / Timeout</span><span style="color:var(--md-warning)">▲</span></div>
      <div class="kpi-val" style="color:var(--md-warning)">{counts['broken']}</div>
      <div class="kpi-sub">Timeouts / infra defects</div>
    </div>
    <div class="kpi-card" data-filter="skipped" onclick="setStatusFilter('skipped', this)">
      <div class="kpi-top"><span>Skipped</span><span>—</span></div>
      <div class="kpi-val">{counts['skipped']}</div>
      <div class="kpi-sub">Env / disabled guards</div>
    </div>
  </section>

  <section class="analytics-grid">
    <div class="donut-card">
      {donut_svg}
      <div class="donut-stats">
        <div>Total Time: <strong>{total_sec_str}</strong></div>
        <div>Avg Duration: <strong>{avg_sec_str}</strong></div>
        <div>Slowest Run: <strong>{max_sec_str}</strong></div>
        <div>Transactions: <strong>{len(txns)}</strong></div>
      </div>
    </div>
    {browser_bars_html}
    {category_bars_html}
    <div class="env-card">
      <h4>Run Environment</h4>
      <div class="env-kv">
        <span class="env-k">Base URL</span><span class="env-v mono">{_esc(base_url)}</span>
        <span class="env-k">Env / Mode</span><span class="env-v">{_esc(env_name.upper())} (Headless={headless})</span>
        <span class="env-k">Browser Scope</span><span class="env-v">{_esc(browser_scope)}</span>
        <span class="env-k">Screenshots</span><span class="env-v mono">screenshots/tests/</span>
      </div>
    </div>
  </section>

  <section class="toolbar">
    <div class="toolbar-left">
      <input id="searchBox" class="search-input" type="search" placeholder="Search test ID, title, error, or log..." oninput="applyFilters()" />
      <select id="browserFilter" class="select-input" onchange="applyFilters()">
        <option value="all">All Browsers</option>
        {browser_options}
      </select>
      <select id="categoryFilter" class="select-input" onchange="applyFilters()">
        <option value="all">All Categories</option>
        {category_options}
      </select>
    </div>
    <select id="sortSelect" class="select-input" onchange="sortCases()">
      <option value="order">Sort: Execution Order</option>
      <option value="slowest">Sort: Slowest First</option>
      <option value="fastest">Sort: Fastest First</option>
      <option value="failed">Sort: Failed First</option>
    </select>
  </section>

  <section class="cases-list" id="casesList">
    {''.join(case_cards_html) if case_cards_html else "<div class='ledger-card empty-state'>No test execution results recorded yet.</div>"}
  </section>

  <section class="ledger-card">
    <h3>Multi-SIP Generated Transaction Ledger (<span class="mono">data/generated_transaction.txt</span>)</h3>
    {("<div class='table-wrap'><table class='sub-table'><thead><tr><th>Test Case ID</th><th>Folio No</th><th>Transaction ID</th><th>Source</th><th>Env</th><th>Timestamp</th></tr></thead><tbody>" + txn_rows_html + "</tbody></table></div>") if txns else "<div class='empty-state'>No Multi-SIP transaction records saved yet.</div>"}
  </section>
</div>

<div class="lightbox" id="lightbox" onclick="if (event.target === this) closeLightbox()">
  <div class="lightbox-inner">
    <div class="lightbox-bar">
      <strong id="lbCaption">Screenshot</strong>
      <div style="display:flex;gap:8px;">
        <button type="button" class="btn-tonal" onclick="stepLightbox(-1)">◀ Prev</button>
        <button type="button" class="btn-tonal" onclick="stepLightbox(1)">Next ▶</button>
        <a id="lbRawLink" class="btn-tonal" href="#" target="_blank">Open Image</a>
        <button type="button" class="btn-tonal" onclick="closeLightbox()">✕ Close</button>
      </div>
    </div>
    <div class="lightbox-img-wrap">
      <img id="lbImage" src="" alt="Screenshot preview" />
    </div>
  </div>
</div>

<script>
  const GALLERIES = {safe_gallery_json};
  const CSV_DATA = {safe_csv_json};
  let activeStatus = 'all';
  let lbCase = null;
  let lbIdx = 0;

  (function initTheme() {{
    try {{
      const saved = localStorage.getItem('multisip_dash_theme');
      if (saved === 'dark') {{
        document.documentElement.setAttribute('data-theme', 'dark');
        document.getElementById('themeBtn').textContent = 'Light Mode';
      }}
    }} catch (err) {{}}
  }})();

  function toggleTheme() {{
    const cur = document.documentElement.getAttribute('data-theme') || 'light';
    const next = cur === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try {{ localStorage.setItem('multisip_dash_theme', next); }} catch (err) {{}}
    document.getElementById('themeBtn').textContent = next === 'dark' ? 'Light Mode' : 'Dark Mode';
  }}

  function setStatusFilter(status, cardEl) {{
    activeStatus = status;
    document.querySelectorAll('.kpi-card').forEach(c => c.classList.remove('active'));
    if (cardEl) cardEl.classList.add('active');
    applyFilters();
  }}

  function applyFilters() {{
    const q = (document.getElementById('searchBox').value || '').toLowerCase();
    const bf = document.getElementById('browserFilter').value;
    const cf = document.getElementById('categoryFilter').value;
    for (const card of document.querySelectorAll('.case-card')) {{
      const st = card.getAttribute('data-status');
      const br = card.getAttribute('data-browser');
      const cat = card.getAttribute('data-category');
      const okStatus = activeStatus === 'all' || st === activeStatus;
      const okBrowser = bf === 'all' || br === bf;
      const okCat = cf === 'all' || cat === cf;
      const okText = !q || card.innerText.toLowerCase().includes(q);
      card.style.display = (okStatus && okBrowser && okCat && okText) ? '' : 'none';
    }}
  }}

  function sortCases() {{
    const mode = document.getElementById('sortSelect').value;
    const container = document.getElementById('casesList');
    const cards = Array.from(container.querySelectorAll('.case-card'));
    const weight = {{ failed: 0, broken: 1, skipped: 2, passed: 3 }};
    cards.sort((a, b) => {{
      if (mode === 'slowest') return Number(b.dataset.duration) - Number(a.dataset.duration);
      if (mode === 'fastest') return Number(a.dataset.duration) - Number(b.dataset.duration);
      if (mode === 'failed') return (weight[a.dataset.status] ?? 9) - (weight[b.dataset.status] ?? 9);
      return Number(a.dataset.index) - Number(b.dataset.index);
    }});
    cards.forEach(c => container.appendChild(c));
  }}

  function toggleCard(uid) {{
    const body = document.getElementById(uid + '_body');
    const card = body.closest('.case-card');
    const isHidden = body.hasAttribute('hidden');
    if (isHidden) {{
      body.removeAttribute('hidden');
      card.classList.add('open');
    }} else {{
      body.setAttribute('hidden', '');
      card.classList.remove('open');
    }}
  }}

  function expandAll(open) {{
    for (const card of document.querySelectorAll('.case-card')) {{
      const body = card.querySelector('.case-body');
      if (!body) continue;
      if (open) {{
        body.removeAttribute('hidden');
        card.classList.add('open');
      }} else {{
        body.setAttribute('hidden', '');
        card.classList.remove('open');
      }}
    }}
  }}

  function switchTab(uid, tabKey, btn) {{
    const body = document.getElementById(uid + '_body');
    body.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    body.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(uid + '_tab_' + tabKey).classList.add('active');
  }}

  function openTab(uid, tabKey) {{
    const body = document.getElementById(uid + '_body');
    const targetPanel = document.getElementById(uid + '_tab_' + tabKey);
    const tabs = Array.from(body.querySelectorAll('.tab-btn'));
    const idxMap = {{ steps: 0, shots: 1, logs: 2, api: 3, trace: 4 }};
    const btn = tabs[idxMap[tabKey]];
    if (btn && targetPanel) switchTab(uid, tabKey, btn);
  }}

  function openLightbox(uid, idx) {{
    const list = GALLERIES[uid] || [];
    if (!list.length) return;
    lbCase = uid;
    lbIdx = idx;
    renderLightbox();
    document.getElementById('lightbox').classList.add('open');
  }}

  function renderLightbox() {{
    const list = GALLERIES[lbCase] || [];
    if (!list.length) return;
    const item = list[lbIdx];
    document.getElementById('lbCaption').textContent = `${{item.name}} (${{lbIdx + 1}} / ${{list.length}})`;
    document.getElementById('lbImage').src = item.href;
    document.getElementById('lbRawLink').href = item.href;
  }}

  function stepLightbox(delta) {{
    const list = GALLERIES[lbCase] || [];
    if (!list.length) return;
    lbIdx = (lbIdx + delta + list.length) % list.length;
    renderLightbox();
  }}

  function closeLightbox() {{
    document.getElementById('lightbox').classList.remove('open');
  }}

  document.addEventListener('keydown', e => {{
    if (!document.getElementById('lightbox').classList.contains('open')) return;
    if (e.key === 'Escape') closeLightbox();
    if (e.key === 'ArrowRight') stepLightbox(1);
    if (e.key === 'ArrowLeft') stepLightbox(-1);
  }});

  function copyText(btn, targetId) {{
    const el = document.getElementById(targetId);
    if (!el) return;
    const text = (el.textContent || el.innerText || '').trim();
    if (!text) return;
    const markCopied = () => {{
      const prev = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(() => btn.textContent = prev, 1400);
    }};
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(markCopied).catch(() => fallbackCopy(text, markCopied));
    }} else {{
      fallbackCopy(text, markCopied);
    }}
  }}

  function fallbackCopy(text, onSuccess) {{
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {{
      document.execCommand('copy');
      onSuccess();
    }} finally {{
      document.body.removeChild(ta);
    }}
  }}

  function exportCsv() {{
    const csv = CSV_DATA.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\\n');
    const blob = new Blob([csv], {{ type: 'text/csv;charset=utf-8;' }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'multisip_execution_summary.csv';
    a.click();
    URL.revokeObjectURL(url);
  }}
</script>
</body>
</html>
"""
    output_html.write_text(html_doc, encoding="utf-8")
    return output_html


# ==============================================================================
# Public Report Generation Entrypoints
# ==============================================================================


def generate_html_index_report(
    env_name: str | None = None,
    browser_scope: str | None = None,
    headless: bool | None = None,
    base_url: str | None = None,
) -> Path:
    """Build Material Design 3 standalone reports/index.html from allure-results."""
    resolved_env = AppURLs.get_env(env_name or get_runtime_setting("ENV", "UAT"))
    resolved_base_url = base_url or AppURLs.get_base_domain(resolved_env)
    resolved_browser_scope = (
        browser_scope
        or os.getenv("TEST_BROWSER_MODE")
        or get_runtime_setting("BROWSER", "json")
    )
    resolved_headless = (
        headless
        if headless is not None
        else get_runtime_setting("HEADLESS", "true").lower() in {"true", "1", "yes"}
    )
    return build_html_index_report(
        allure_results_dir=ALLURE_RESULTS_DIR,
        output_html=HTML_INDEX_REPORT,
        env_name=resolved_env,
        browser_scope=resolved_browser_scope,
        headless=resolved_headless,
        base_url=resolved_base_url,
    )


def generate_allure_report(
    env_name: str | None = None,
    browser_scope: str | None = None,
    headless: bool | None = None,
    base_url: str | None = None,
    single_file: bool = False,
) -> tuple[Path, str]:
    """Build reports/index.html and Allure HTML report regardless of pass/fail/timeout."""
    resolved_env = AppURLs.get_env(env_name or get_runtime_setting("ENV", "UAT"))
    resolved_base_url = base_url or AppURLs.get_base_domain(resolved_env)
    resolved_browser_scope = (
        browser_scope
        or os.getenv("TEST_BROWSER_MODE")
        or get_runtime_setting("BROWSER", "json")
    )
    resolved_headless = (
        headless
        if headless is not None
        else get_runtime_setting("HEADLESS", "true").lower() in {"true", "1", "yes"}
    )

    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    _write_environment_properties(
        resolved_env, resolved_browser_scope, resolved_headless, resolved_base_url
    )
    _write_categories_json()
    _write_executor_json(resolved_env)
    html_index = generate_html_index_report(
        resolved_env, resolved_browser_scope, resolved_headless, resolved_base_url
    )

    allure_bin = _find_allure_executable()
    if not allure_bin:
        return html_index, "material-html-dashboard"

    cmd = [
        allure_bin,
        "generate",
        str(ALLURE_RESULTS_DIR),
        "-o",
        str(ALLURE_REPORT_DIR),
        "--clean",
    ]
    if single_file:
        cmd.append("--single-file")

    exec_cmd = cmd
    if os.name == "nt" and allure_bin.lower().endswith((".bat", ".cmd")):
        exec_cmd = [os.environ.get("COMSPEC", "cmd.exe"), "/c", *cmd]

    try:
        proc = subprocess.run(
            exec_cmd,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception:
        return html_index, "material-html-dashboard"

    index_html = ALLURE_REPORT_DIR / "index.html"
    if proc.returncode != 0 or not index_html.exists():
        return html_index, "material-html-dashboard"

    return index_html, "allure-cli"
