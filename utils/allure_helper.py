"""Automatic Allure result writer and HTML report generator for tests/ and scripts/."""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = PROJECT_ROOT / "reports"
ALLURE_RESULTS_DIR = REPORTS_DIR / "allure-results"
ALLURE_REPORT_DIR = REPORTS_DIR / "allure-report"


def ensure_report_dirs() -> None:
    """Ensure reports/allure-results and reports/allure-report directories exist."""
    ALLURE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ALLURE_REPORT_DIR.mkdir(parents=True, exist_ok=True)


def _map_outcome_to_allure_status(outcome: str) -> str:
    """Map framework outcomes (PASS, FAIL, ERROR, TIMEOUT) to Allure statuses."""
    normalized = outcome.strip().upper()
    if normalized == "PASS":
        return "passed"
    if normalized == "FAIL":
        return "failed"
    if normalized in {"ERROR", "TIMEOUT"}:
        return "broken"
    if normalized == "SKIP":
        return "skipped"
    return "broken"


def write_script_allure_result(
    script_name: str,
    outcome: str,
    start_ms: int,
    stop_ms: int,
    steps: list[dict[str, str]],
    error_message: str = "",
    attachments: list[tuple[str, Path]] | None = None,
    labels: dict[str, str] | None = None,
) -> Path:
    """Write an Allure 2 *-result.json record and copy attachments for standalone scripts/."""
    ensure_report_dirs()
    result_uuid = str(uuid.uuid4())
    allure_attachments: list[dict[str, str]] = []

    for att_name, att_path in attachments or []:
        if not att_path or not att_path.exists():
            continue
        ext = att_path.suffix.lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".webm": "video/webm",
            ".zip": "application/zip",
            ".log": "text/plain",
            ".txt": "text/plain",
            ".json": "application/json",
        }
        mime_type = mime_map.get(ext, "application/octet-stream")
        stored_name = f"{uuid.uuid4()}-attachment{ext}"
        shutil.copy2(str(att_path), str(ALLURE_RESULTS_DIR / stored_name))
        allure_attachments.append(
            {
                "name": att_name,
                "source": stored_name,
                "type": mime_type,
            }
        )

    allure_steps = [
        {
            "name": f"[{entry.get('level', 'STEP')}] {entry.get('message', '')}",
            "status": "failed" if entry.get("level") in {"FAIL", "ERROR", "TIMEOUT"} else "passed",
            "stage": "finished",
            "start": start_ms,
            "stop": stop_ms,
        }
        for entry in steps
    ]

    result_labels = [
        {"name": "suite", "value": "scripts"},
        {"name": "framework", "value": "playwright-python"},
        {"name": "outcome", "value": outcome.upper()},
    ]
    for key, val in (labels or {}).items():
        result_labels.append({"name": key, "value": val})

    payload: dict[str, Any] = {
        "uuid": result_uuid,
        "historyId": f"script::{script_name}",
        "name": script_name,
        "fullName": f"scripts.{script_name}",
        "status": _map_outcome_to_allure_status(outcome),
        "statusDetails": {"message": error_message} if error_message else {},
        "stage": "finished",
        "start": start_ms,
        "stop": stop_ms,
        "steps": allure_steps,
        "attachments": allure_attachments,
        "labels": result_labels,
    }

    out_path = ALLURE_RESULTS_DIR / f"{result_uuid}-result.json"
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return out_path


def generate_allure_report() -> tuple[Path, str]:
    """Generate the HTML Allure report automatically in reports/allure-report/.

    Uses the official Allure CLI when available with Java, and falls back
    seamlessly to a self-contained HTML report built from allure-results/*.json.
    """
    ensure_report_dirs()
    allure_bin = shutil.which("allure")
    java_bin = shutil.which("java")

    if allure_bin and java_bin:
        try:
            completed = subprocess.run(
                [
                    allure_bin,
                    "generate",
                    str(ALLURE_RESULTS_DIR),
                    "-o",
                    str(ALLURE_REPORT_DIR),
                    "--clean",
                ],
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            index_file = ALLURE_REPORT_DIR / "index.html"
            if completed.returncode == 0 and index_file.exists():
                return index_file, "allure-cli"
        except Exception:
            pass

    return _build_fallback_html_report(), "builtin-html-fallback"


def _build_fallback_html_report() -> Path:
    """Compile a self-contained Allure summary HTML report from allure-results/*.json."""
    results: list[dict[str, Any]] = []
    for file_path in sorted(ALLURE_RESULTS_DIR.glob("*-result.json")):
        try:
            with file_path.open("r", encoding="utf-8") as handle:
                results.append(json.load(handle))
        except Exception:
            continue

    # Map child test UUIDs to attachments recorded inside fixture *-container.json afters/befores
    container_attachments: dict[str, list[dict[str, Any]]] = {}
    for container_path in sorted(ALLURE_RESULTS_DIR.glob("*-container.json")):
        try:
            with container_path.open("r", encoding="utf-8") as handle:
                container = json.load(handle)
        except Exception:
            continue
        collected: list[dict[str, Any]] = []
        for phase in ("befores", "afters"):
            for hook in container.get(phase, []):
                collected.extend(hook.get("attachments", []))
        if collected:
            for child_uuid in container.get("children", []):
                container_attachments.setdefault(str(child_uuid), []).extend(collected)

    results.sort(key=lambda item: item.get("start", 0), reverse=True)
    counts = {"passed": 0, "failed": 0, "broken": 0, "skipped": 0}
    for item in results:
        st = item.get("status", "broken")
        counts[st] = counts.get(st, 0) + 1

    rows_html: list[str] = []
    for item in results:
        status = item.get("status", "broken")
        name = html.escape(str(item.get("name", "unnamed")))
        full_name = html.escape(str(item.get("fullName", "")))
        start = int(item.get("start") or 0)
        stop = int(item.get("stop") or start)
        duration_s = max(0.0, (stop - start) / 1000.0)
        details = html.escape(str(item.get("statusDetails", {}).get("message", "")))

        seen_labels: set[tuple[str, str]] = set()
        badges: list[str] = []
        for lbl in item.get("labels", []):
            l_name = str(lbl.get("name", ""))
            l_val = str(lbl.get("value", ""))
            if l_name in {"suite", "outcome", "severity", "tag", "host", "browser"} and (l_name, l_val) not in seen_labels:
                seen_labels.add((l_name, l_val))
                badges.append(f"<span class='tag'>{html.escape(l_name)}: {html.escape(l_val)}</span>")
        label_badges = " ".join(badges)

        all_atts = list(item.get("attachments", [])) + container_attachments.get(str(item.get("uuid", "")), [])
        att_links = []
        for att in all_atts:
            src = html.escape(str(att.get("source", "")))
            att_name = html.escape(str(att.get("name", src)))
            rel_href = f"../allure-results/{src}"
            att_links.append(f"<a href='{rel_href}' target='_blank'>{att_name}</a>")

        steps_html = "".join(
            f"<li><span class='badge {html.escape(s.get('status', 'passed'))}'>{html.escape(s.get('status', ''))}</span> "
            f"{html.escape(str(s.get('name', '')))}</li>"
            for s in item.get("steps", [])
        )

        rows_html.append(
            f"""
            <tr data-status="{html.escape(status)}">
              <td><span class="badge {html.escape(status)}">{html.escape(status.upper())}</span></td>
              <td>
                <div class="title">{name}</div>
                <div class="sub">{full_name}</div>
                <div class="tags">{label_badges}</div>
                {f'<pre class="err">{details}</pre>' if details else ''}
                {f'<ul class="steps">{steps_html}</ul>' if steps_html else ''}
              </td>
              <td>{duration_s:.2f}s</td>
              <td class="atts">{'<br/>'.join(att_links) if att_links else '-'}</td>
            </tr>
            """
        )

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>ABC Mutual Fund Report - MultiSIP</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }}
    .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }}
    .cards {{ display: grid; grid-template-columns: repeat(5, minmax(120px, 1fr)); gap: 12px; margin-bottom: 20px; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; cursor: pointer; }}
    .card h3 {{ margin: 0; font-size: 13px; color: #64748b; text-transform: uppercase; }}
    .card p {{ margin: 6px 0 0; font-size: 26px; font-weight: 700; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
    th {{ background: #f1f5f9; font-size: 12px; text-transform: uppercase; color: #475569; }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
    .passed {{ background: #dcfce7; color: #166534; }}
    .failed {{ background: #fee2e2; color: #991b1b; }}
    .broken {{ background: #fef3c7; color: #92400e; }}
    .skipped {{ background: #e2e8f0; color: #334155; }}
    .title {{ font-weight: 600; font-size: 14px; }}
    .sub {{ font-size: 12px; color: #64748b; margin-top: 2px; }}
    .tags {{ margin-top: 6px; }}
    .tag {{ display: inline-block; background: #f1f5f9; color: #334155; border-radius: 4px; padding: 2px 6px; font-size: 11px; margin-right: 4px; }}
    .err {{ background: #fff1f2; color: #881337; padding: 8px; border-radius: 6px; font-size: 12px; white-space: pre-wrap; margin-top: 8px; }}
    .steps {{ margin: 8px 0 0; padding-left: 16px; font-size: 12px; color: #334155; }}
    .atts a {{ color: #2563eb; text-decoration: none; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <h1>MultiSIP Automation Allure Report</h1>
      <div>Generated automatically at {generated_at}</div>
    </div>
  </div>
  <div class="cards">
    <div class="card" onclick="filterRows('all')"><h3>Total</h3><p>{len(results)}</p></div>
    <div class="card" onclick="filterRows('passed')"><h3>Passed</h3><p>{counts['passed']}</p></div>
    <div class="card" onclick="filterRows('failed')"><h3>Failed</h3><p>{counts['failed']}</p></div>
    <div class="card" onclick="filterRows('broken')"><h3>Error / Timeout</h3><p>{counts['broken']}</p></div>
    <div class="card" onclick="filterRows('skipped')"><h3>Skipped</h3><p>{counts['skipped']}</p></div>
  </div>
  <table>
    <thead><tr><th>Status</th><th>Case / Steps</th><th>Duration</th><th>Attachments</th></tr></thead>
    <tbody id="rows">{''.join(rows_html) if rows_html else '<tr><td colspan="4">No Allure results found.</td></tr>'}</tbody>
  </table>
  <script>
    function filterRows(status) {{
      document.querySelectorAll('#rows tr').forEach(tr => {{
        tr.style.display = (status === 'all' || tr.dataset.status === status) ? '' : 'none';
      }});
    }}
  </script>
</body>
</html>
"""
    index_path = ALLURE_REPORT_DIR / "index.html"
    index_path.write_text(html_doc, encoding="utf-8")
    return index_path


def now_ms() -> int:
    """Return current Unix epoch milliseconds."""
    return int(time.time() * 1000)
