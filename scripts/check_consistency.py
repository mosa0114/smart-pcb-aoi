"""Verify consistency across ablation JSONs, showcase snapshots, deliverables, and README."""

from __future__ import annotations

import argparse
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _load(rel: str) -> dict:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return json.load(fh)


def check() -> list[str]:
    errors: list[str] = []

    ab_data = _load("data/ablation/ablation_results.json")
    ab_deliv = _load("deliverables/ablation_results.json")
    ab_show = _load("aoi-dashboard/public/showcase-ablation.json")
    ab_out = _load("aoi-dashboard/out/showcase-ablation.json")

    for name, obj in (
        ("deliverables/ablation_results.json", ab_deliv),
        ("aoi-dashboard/public/showcase-ablation.json", ab_show),
        ("aoi-dashboard/out/showcase-ablation.json", ab_out),
    ):
        if obj.get("results") != ab_data.get("results"):
            errors.append(f"{name} results diverge from data/ablation/ablation_results.json")

    c4 = ab_data["results"]["C4_topology"]
    if c4["images"] != 500:
        errors.append(f"C4_topology images={c4['images']}, expected 500")
    if c4["detection_f1"] < 0.65:
        errors.append(f"C4 detection_f1={c4['detection_f1']} < 0.65")
    if c4["six_class_f1"] < 0.60:
        errors.append(f"C4 six_class_f1={c4['six_class_f1']} < 0.60")
    if c4["fp_per_image"] > 5.0:
        errors.append(f"C4 fp_per_image={c4['fp_per_image']} > 5.0")

    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    for val_str in (
        f"{c4['detection_f1']:.3f}",
        f"{c4['six_class_f1']:.3f}",
        f"{c4['fp_per_image']:.2f}",
    ):
        if val_str not in readme:
            errors.append(f"README.md missing C4 metric {val_str}")

    for show_rel in ("aoi-dashboard/public/showcase.json", "aoi-dashboard/out/showcase.json"):
        sh = _load(show_rel)
        m = sh.get("metrics") or {}
        if not (m.get("tp") == 10 and m.get("fp") == 0 and m.get("fn") == 0):
            errors.append(f"{show_rel} metrics not 10/0/0: {m}")

    for req_file in (
        "settings/stations/deeppcb_demo.json",
        "deliverables/Smart_PCB_AOI_Validation_Report.pdf",
        "deliverables/morphology_sweep.csv",
        "aoi-dashboard/package.json",
        "aoi-dashboard/lib/types.ts",
        "aoi-dashboard/public/stages/zoom_gallery.png",
        "aoi-dashboard/out/stages/zoom_gallery.png",
        ".github/workflows/ci.yml",
    ):
        if not os.path.exists(os.path.join(ROOT, req_file)):
            errors.append(f"missing required deliverable: {req_file}")

    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Check numeric and deliverable consistency across the repository")
    ap.parse_args()
    errs = check()
    if errs:
        print("CONSISTENCY CHECK FAILED:")
        for e in errs:
            print(f"  - {e}")
        return 1
    print("CONSISTENCY CHECK PASSED (all metrics, snapshots, and deliverables aligned).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
