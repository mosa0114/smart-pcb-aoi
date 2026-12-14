#!/usr/bin/env python3
"""Smart PCB AOI - one-command test harness (the tester).

Runs four suites in sequence and writes a consolidated report:

  1  unit + case-study regression      pytest  tests/test_units.py
                                               tests/test_case_study.py
  2  API integration (in-process)      pytest  tests/integration/test_api_e2e.py
  3  live-server end-to-end            pytest  tests/integration/test_live_server.py
  4  CLI integration (real commands)   scripts/run_case_study.py
                                       scripts/run_ablation.py --limit 60

Suite 3 boots the real uvicorn server on a free port and drives it over TCP.
Suite 4 executes the actual operator CLI tools and checks their outputs.

Usage:
    python scripts/run_all_tests.py            # full run (all four suites)
    python scripts/run_all_tests.py --quick    # suites 1-3 only

Outputs:
    data/test_reports/test_report.json         machine-readable results
    data/test_reports/test_report.txt          human-readable summary

Exit code 0 only when every suite passes.

Requires: pytest + pytest-json-report (see requirements.txt).
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_PERSIST_REPORT_DIR = os.path.join(ROOT, "data", "test_reports")

ABLATION_LIMIT = 60  # CLI-suite subset size (pairs); full 500-pair run via run_ablation.py


def _parse_pytest_json(path: str) -> dict:
    """Extract a stable summary from a pytest-json-report file."""
    if not os.path.exists(path):
        return {"passed": None, "failed": None, "skipped": None,
                "duration_s": None, "failures": []}
    with open(path) as fh:
        rep = json.load(fh)
    summary = rep.get("summary", {})
    failures = []
    for t in rep.get("tests", []):
        if t.get("outcome") != "passed":
            msg = ""
            call = t.get("call") or {}
            lr = call.get("longrepr") or t.get("setup", {}).get("longrepr") or ""
            if isinstance(lr, str):
                msg = lr.strip().splitlines()[-1] if lr.strip() else ""
            elif isinstance(lr, dict):
                msg = str(lr.get("message", ""))[:300]
            failures.append({"test": t.get("nodeid", "?"), "error": msg[:300]})
    return {
        "passed": summary.get("passed", 0),
        "failed": summary.get("failed", 0),
        "skipped": summary.get("skipped", 0),
        "duration_s": round(rep.get("duration", 0.0), 2),
        "failures": failures,
    }


def _run(cmd: list, timeout: int = 900) -> tuple:
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd, cwd=ROOT, timeout=timeout,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    out = proc.stdout.decode(errors="replace")
    return proc.returncode, round(time.perf_counter() - t0, 2), out


def _run_suite_pytest(name: str, test_files: list, report_dir: str) -> dict:
    json_file = os.path.join(report_dir, f"{name}.json")
    cmd = [sys.executable, "-m", "pytest", *test_files,
           "--json-report", f"--json-report-file={json_file}", "-q"]
    code, secs, out = _run(cmd)
    parsed = _parse_pytest_json(json_file)
    parsed.update({"suite": name, "returncode": code, "wall_s": secs,
                   "kind": "pytest", "files": test_files})
    if code != 0 or parsed["failed"]:
        tail = out.strip().splitlines()[-40:]
        parsed["pytest_output_tail"] = "\n".join(tail)
    return parsed


def _run_suite_cli(report_dir: str) -> dict:
    checks = []
    ok = True

    # 4a. case study CLI: exit 0 encodes tp==10, fp==0, fn==0 (see runner)
    case_out_dir = os.path.join(report_dir, "case_44000012")
    code, secs, out = _run(
        [sys.executable, "scripts/run_case_study.py", "--render-dir", case_out_dir],
        timeout=300,
    )
    record_path = os.path.join(case_out_dir, "case_study_result.json")
    metrics = None
    if os.path.exists(record_path):
        with open(record_path) as fh:
            record = json.load(fh)
        metrics = record.get("metrics")
    ok4a = code == 0 and metrics and metrics.get("tp") == 10 \
        and metrics.get("fp") == 0 and metrics.get("fn") == 0
    ok &= ok4a
    checks.append({
        "check": "run_case_study.py (exit 0, TP=10 FP=0 FN=0)",
        "passed": bool(ok4a), "seconds": secs,
        "metrics": metrics,
        "output_tail": None if ok4a else "\n".join(out.strip().splitlines()[-25:]),
    })

    # 4b. ablation CLI on a subset: four configs, FP collapse after morphology
    out_dir = os.path.join(report_dir, "ablation_cli_subset")
    code, secs, out = _run(
        [sys.executable, "scripts/run_ablation.py", "--limit", str(ABLATION_LIMIT),
         "--out-dir", out_dir],
        timeout=900,
    )
    results_path = os.path.join(out_dir, "ablation_results.json")
    summary = {}
    if os.path.exists(results_path):
        with open(results_path) as fh:
            summary = json.load(fh).get("results", {})
    cfgs = list(summary.keys())
    ok4b = (
        code == 0
        and len(cfgs) == 4
        and all(summary[c]["images"] == ABLATION_LIMIT for c in cfgs)
        and summary.get("C2_morph", {}).get("fp_per_image", 1e9)
            < summary.get("C1_raw_diff", {}).get("fp_per_image", -1) * 0.5
    )
    ok &= ok4b
    checks.append({
        "check": f"run_ablation.py --limit {ABLATION_LIMIT} (4 configs, FP collapse C2<C1)",
        "passed": bool(ok4b), "seconds": secs, "summary": summary,
        "output_tail": None if ok4b else "\n".join(out.strip().splitlines()[-25:]),
    })

    return {
        "suite": "4_cli_integration", "kind": "cli", "returncode": 0 if ok else 1,
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "skipped": 0,
        "duration_s": round(sum(c["seconds"] for c in checks), 2),
        "checks": checks,
    }


def _versions() -> dict:
    v = {"python": sys.version.split()[0]}
    try:
        import cv2
        v["opencv"] = cv2.__version__
    except Exception as exc:
        v["opencv"] = f"unavailable ({exc})"
    try:
        import fastapi
        v["fastapi"] = fastapi.__version__
    except Exception:
        v["fastapi"] = "unavailable"
    return v


def _render_text(report: dict) -> str:
    buf = io.StringIO()
    w = buf.write
    w("=" * 74 + "\n")
    w("SMART PCB AOI PLATFORM - TEST REPORT\n")
    w("=" * 74 + "\n")
    w(f"generated : {report['generated_at']}\n")
    w(f"versions  : python {report['versions']['python']}  opencv {report['versions']['opencv']}  fastapi {report['versions'].get('fastapi', '-')}\n")
    w(f"overall   : {'ALL SUITES PASSED' if report['ok'] else 'FAILURES PRESENT'}   "
      f"({report['total_passed']} passed, {report['total_failed']} failed, "
      f"{report['total_skipped']} skipped, {report['elapsed_s']} s)\n")
    w("-" * 74 + "\n")
    for s in report["suites"]:
        status = "PASS" if (s["failed"] == 0 and s.get("returncode", 0) == 0) else "FAIL"
        w(f"[{status}] {s['suite']:<22} "
          f"passed={s['passed']} failed={s['failed']} skipped={s['skipped']} "
          f"({s['duration_s']} s)\n")
        for f in s.get("failures", []):
            w(f"       FAIL  {f['test']}\n             {f['error']}\n")
        for c in s.get("checks", []):
            cs = "PASS" if c["passed"] else "FAIL"
            w(f"       [{cs}] {c['check']} ({c['seconds']} s)\n")
        if s.get("pytest_output_tail"):
            w("       pytest output tail:\n")
            for line in s["pytest_output_tail"].splitlines():
                w(f"         {line}\n")
    w("-" * 74 + "\n")
    w("Pass criteria highlights:\n")
    w("  - case study DeepPCB 44000012: 10/10 matched, FP=0, FN=0, mean IoU >= 0.70\n")
    w("  - ablation: false-positive collapse after morphology (C2 << C1)\n")
    w("  - live server: real uvicorn process driven over HTTP (dashboard + API)\n")
    w("  - decision support notice + mandatory human sign-off gate present\n")
    w("=" * 74 + "\n")
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true", help="skip the CLI integration suite")
    ap.add_argument(
        "--write-reports",
        action="store_true",
        help="write reports into data/test_reports instead of a temporary directory",
    )
    ap.add_argument("--report-dir", default=None, help="explicit output directory for test reports")
    args = ap.parse_args()

    if args.report_dir:
        report_dir = args.report_dir
    elif args.write_reports:
        report_dir = DEFAULT_PERSIST_REPORT_DIR
    else:
        report_dir = tempfile.mkdtemp(prefix="aoi_test_reports_")

    os.makedirs(report_dir, exist_ok=True)
    t0 = time.perf_counter()

    suites = [
        _run_suite_pytest(
            "1_units_regression",
            ["tests/test_units.py", "tests/test_case_study.py", "tests/test_hardening.py"],
            report_dir,
        ),
        _run_suite_pytest("2_api_integration", ["tests/integration/test_api_e2e.py"], report_dir),
        _run_suite_pytest("3_live_server_e2e", ["tests/integration/test_live_server.py"], report_dir),
    ]
    if not args.quick:
        suites.append(_run_suite_cli(report_dir))

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "versions": _versions(),
        "suites": suites,
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "total_passed": sum(s["passed"] or 0 for s in suites),
        "total_failed": sum(s["failed"] or 0 for s in suites),
        "total_skipped": sum(s["skipped"] or 0 for s in suites),
    }
    report["ok"] = report["total_failed"] == 0 and all(
        (s["returncode"] == 0) for s in suites
    )

    json_path = os.path.join(report_dir, "test_report.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    text = _render_text(report)
    txt_path = os.path.join(report_dir, "test_report.txt")
    with open(txt_path, "w", encoding="utf-8") as fh:
        fh.write(text)

    print(text)
    print(f"reports: {json_path}")
    print(f"         {txt_path}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
