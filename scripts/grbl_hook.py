"""Optional production-line hook: Candle / GRBL milling-job trigger.

Watches for the completion of a CNC milling job and triggers an AOI
inspection via HTTP multipart upload to ``POST /api/inspect``.

Two modes:
  * ``file`` - poll a directory for ``*.jobdone`` markers (each containing a
    JSON object ``{"reference": "...", "inspection": "..."}`` or using the
    default pair).
  * ``mock`` - synthetic trigger loop uploading a DeepPCB image pair.

The hook only STARTS an inspection and logs its advisory disposition; final
board acceptance still requires qualified-inspector sign-off.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse

import httpx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DEFAULT_REF = os.path.join(ROOT, "data", "case44000012", "44000012_temp.jpg")
DEFAULT_TEST = os.path.join(ROOT, "data", "case44000012", "44000012_test.jpg")


def _guess_mime(path: str) -> str:
    return "image/png" if path.lower().endswith(".png") else "image/jpeg"


def _validate_api_url(api: str) -> str:
    parsed = urllib.parse.urlparse(api)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"API URL must use http or https scheme: {api!r}")
    return api.rstrip("/")


def trigger_once(ref_path: str, test_path: str, api: str, timeout: float = 60.0) -> dict:
    """Upload reference + inspection images to POST /api/inspect."""
    base = _validate_api_url(api)
    with open(ref_path, "rb") as fh_ref, open(test_path, "rb") as fh_test:
        files = {
            "reference": (os.path.basename(ref_path), fh_ref.read(), _guess_mime(ref_path)),
            "inspection": (os.path.basename(test_path), fh_test.read(), _guess_mime(test_path)),
        }
    resp = httpx.post(
        f"{base}/api/inspect",
        files=files,
        data={"settings_patch": "{}"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def watch_files(
    watch_dir: str,
    ref_default: str,
    test_default: str,
    api: str,
    poll_s: float,
    max_runs: int = 0,
) -> int:
    """Poll watch_dir for *.jobdone marker files and trigger inspections."""
    _validate_api_url(api)
    print(f"[grbl-hook] watching {watch_dir} for *.jobdone markers -> {api}")
    os.makedirs(watch_dir, exist_ok=True)
    completed = 0
    while True:
        for name in sorted(os.listdir(watch_dir)):
            if not name.endswith(".jobdone"):
                continue
            marker = os.path.join(watch_dir, name)
            ref_p, test_p = ref_default, test_default
            try:
                with open(marker, encoding="utf-8") as fh:
                    raw = fh.read().strip()
                if raw.startswith("{"):
                    meta = json.loads(raw)
                    ref_p = meta.get("reference", ref_p)
                    test_p = meta.get("inspection", test_p)
            except Exception as exc:
                print(f"[grbl-hook] warning: could not parse marker {name}: {exc}", file=sys.stderr)
            print(f"[grbl-hook] marker {name} -> triggering inspection")
            try:
                out = trigger_once(ref_p, test_p, api)
                disp = (out.get("decision") or {}).get("disposition", "n/a")
                print(f"[grbl-hook] run {out.get('run_id')} completed: {disp} (human sign-off required)")
                completed += 1
            except Exception as exc:
                print(f"[grbl-hook] trigger failed: {exc}", file=sys.stderr)
            os.remove(marker)
            if max_runs > 0 and completed >= max_runs:
                return 0
        time.sleep(poll_s)


def mock_loop(ref_path: str, test_path: str, api: str, interval_s: float, max_runs: int = 0) -> int:
    print(f"[grbl-hook] MOCK mode -> {api} (interval={interval_s}s, max_runs={max_runs or 'inf'})")
    count = 0
    while True:
        out = trigger_once(ref_path, test_path, api)
        disp = (out.get("decision") or {}).get("disposition", "n/a")
        print(f"[grbl-hook] run {out.get('run_id')}: {disp} ({len(out.get('register', []))} defects)")
        count += 1
        if max_runs > 0 and count >= max_runs:
            return 0
        time.sleep(interval_s)


def main() -> int:
    ap = argparse.ArgumentParser(description="Candle/GRBL inspection trigger hook")
    ap.add_argument("--mode", choices=["file", "mock"], default="mock")
    ap.add_argument("--reference", default=DEFAULT_REF, help="path to golden reference image")
    ap.add_argument("--inspection", default=DEFAULT_TEST, help="path to inspection scan image")
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--watch-dir", default=os.path.join(ROOT, "data", "spool"))
    ap.add_argument("--interval", type=float, default=60.0)
    ap.add_argument("--poll", type=float, default=2.0)
    ap.add_argument("--max-runs", type=int, default=0, help="stop after N triggers (0 = infinite)")
    args = ap.parse_args()

    if args.mode == "mock":
        return mock_loop(args.reference, args.inspection, args.api, args.interval, args.max_runs)
    return watch_files(args.watch_dir, args.reference, args.inspection, args.api, args.poll, args.max_runs)


if __name__ == "__main__":
    raise SystemExit(main())
