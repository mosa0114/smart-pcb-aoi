#!/usr/bin/env python3
"""Build a clean, reproducible release archive for the Smart PCB AOI platform.

Uses paths relative to this repository root (no hard-coded host paths) and
excludes mutable runtime state (runs, SQLite DB, station_settings.json) and
build/dev caches.

Usage:
    python scripts/make_release_zip.py
    python scripts/make_release_zip.py --out dist/Smart_PCB_AOI_Platform.zip
"""

from __future__ import annotations

import argparse
import os
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_OUT = os.path.join(ROOT, "dist", "Smart_PCB_AOI_Platform_complete.zip")
PREFIX = "Smart_PCB_AOI_Platform"

FILES = [
    "README.md",
    "requirements.txt",
    "pytest.ini",
    ".gitignore",
]

TREES = [
    "aoi",
    "api",
    "validation",
    "scripts",
    "tests",
    "docs",
    "settings",
    "deliverables",
    ".github",
    "aoi-dashboard/app",
    "aoi-dashboard/lib",
    "aoi-dashboard/public",
    "aoi-dashboard/out",
    "data/case44000012",
    "data/ablation",
    "data/DeepPCB-master/PCBData",
]

DASHBOARD_CONFIG_FILES = [
    "aoi-dashboard/package.json",
    "aoi-dashboard/tsconfig.json",
    "aoi-dashboard/next.config.js",
]

SKIP_DIRS = {"__pycache__", ".pytest_cache", "node_modules", ".next", ".git", "dist"}
SKIP_SUFFIX = (".pyc", ".pyo")


def iter_tree(src_root: str, arc_root: str):
    if not os.path.isdir(src_root):
        return
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            if fn.endswith(SKIP_SUFFIX):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, src_root)
            yield full, f"{arc_root}/{rel.replace(os.sep, '/')}"


def build_zip(out_zip: str, include_dataset: bool = True) -> str:
    entries: list[tuple[str, str]] = []

    for rel in FILES + DASHBOARD_CONFIG_FILES:
        full = os.path.join(ROOT, rel)
        if os.path.isfile(full):
            entries.append((full, f"{PREFIX}/{rel}"))

    for rel in TREES:
        if not include_dataset and rel.startswith("data/DeepPCB-master"):
            continue
        entries.extend(iter_tree(os.path.join(ROOT, rel), f"{PREFIX}/{rel}"))

    if include_dataset:
        for fn in ("LICENSE", "README.md"):
            full = os.path.join(ROOT, "data", "DeepPCB-master", fn)
            if os.path.isfile(full):
                entries.append((full, f"{PREFIX}/data/DeepPCB-master/{fn}"))

    bad = [
        a for _, a in entries
        if "data/runs/" in a or a.endswith("aoi_runs.db") or a.endswith("station_settings.json")
    ]
    if bad:
        raise SystemExit(f"mutable state leaked into package: {bad[:5]}")

    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    if os.path.exists(out_zip):
        os.remove(out_zip)

    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for full, arc in sorted(entries, key=lambda e: e[1]):
            zf.write(full, arc)

    size_mb = os.path.getsize(out_zip) / 1e6
    print(f"packaged {len(entries)} files -> {out_zip} ({size_mb:.1f} MB)")
    return out_zip


def main() -> int:
    ap = argparse.ArgumentParser(description="Build release zip for Smart PCB AOI Platform")
    ap.add_argument("--out", default=DEFAULT_OUT, help="output zip path")
    ap.add_argument("--no-dataset", action="store_true", help="omit DeepPCB dataset for a slim source archive")
    args = ap.parse_args()
    build_zip(args.out, include_dataset=not args.no_dataset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
