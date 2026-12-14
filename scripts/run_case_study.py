"""End-to-end case study: DeepPCB 44000012 through the full pipeline."""

from __future__ import annotations

import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aoi.pipeline import run_inspection
from aoi.register import build_register, order_register
from aoi.settings import StationSettings
from aoi.validation_match import greedy_match

CASE_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "case44000012")
ANN_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "DeepPCB-master", "PCBData",
    "group44000", "44000_not", "44000012.txt",
)

CLASS_NAMES = {1: "open", 2: "short", 3: "mousebite", 4: "spur", 5: "spurious_copper", 6: "pinhole"}


def load_pair(case_dir: str = CASE_DIR):
    ref = cv2.imread(os.path.join(case_dir, "44000012_temp.jpg"), cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(os.path.join(case_dir, "44000012_test.jpg"), cv2.IMREAD_GRAYSCALE)
    if ref is None or test is None:
        raise FileNotFoundError(f"case images not found in {case_dir}")
    return ref, test


def load_gt(ann_path: str = ANN_PATH):
    boxes, classes = [], []
    with open(ann_path) as fh:
        for line in fh:
            parts = line.split()
            if len(parts) != 5:
                continue
            x1, y1, x2, y2, t = map(int, parts)
            boxes.append((x1, y1, x2 - x1, y2 - y1))
            classes.append(t)
    return boxes, classes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render-dir", default=os.path.join(os.path.dirname(CASE_DIR), "runs", "case_44000012"))
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--margin", type=int, default=None, help="override marking margin px")
    args = ap.parse_args()

    settings = StationSettings()
    if args.margin is not None:
        settings.marking_margin_px = args.margin

    ref, test = load_pair()
    gt_boxes, gt_classes = load_gt()

    result = run_inspection(ref, test, settings, render_dir=args.render_dir)
    if not result.ok:
        print("INSPECTION FAILED:", result.error)
        return 1

    ordered = order_register(result.detections)
    det_boxes = [d.bbox for d in ordered]
    det_classes = [d.class_id for d in ordered]
    matches, un_d, un_g = greedy_match(
        det_boxes, gt_boxes, args.iou, True, det_classes, gt_classes
    )

    # per-register-id IoU (register id == position in the ordered register)
    iou_by_id = {di + 1: round(v, 4) for di, _, v in matches}

    register = build_register(result.detections, iou_by_id)

    tp, fp, fn = len(matches), len(un_d), len(un_g)
    mean_iou = float(np.mean([v for _, _, v in matches])) if matches else 0.0
    print("=" * 68)
    print("DeepPCB 44000012 case study")
    print("=" * 68)
    print(f"alignment: method={result.alignment.method} rmse={result.alignment.rmse_px:.2f}px "
          f"accepted={result.alignment.accepted}")
    for note in result.alignment.notes:
        print("  ", note)
    print(f"detections: {len(result.detections)}  TP={tp} FP={fp} FN={fn}  mean IoU={mean_iou:.4f}")
    print(f"decision: {result.decision.disposition} "
          f"(critical={result.decision.critical_count}, warning={result.decision.warning_count}, "
          f"minor={result.decision.minor_count})")
    print(f"total time: {result.total_ms:.1f} ms")
    for t in result.timings:
        print(f"  {t.name:16s} {t.ms:7.2f} ms")
    print("-" * 68)
    print(f"{'ID':>3} {'Defect':<16} {'Sev':<9} {'Cu':<6} {'Count':<7} "
          f"{'X,Y (mm)':<16} {'Area':>7} {'IoU':>5}")
    for row in register:
        iou_s = f"{row.iou:.2f}" if row.iou is not None else "-"
        print(f"{row.id:>3} {row.defect:<16} {row.severity:<9} {row.copper:<6} "
              f"{row.count:<7} ({row.x_mm:>6.2f},{row.y_mm:>6.2f})  {row.area_mm2:>6.3f} {iou_s:>5}")
    print("=" * 68)

    # persist run record
    os.makedirs(args.render_dir, exist_ok=True)
    record = {
        "sample": "44000012",
        "alignment": {
            "method": result.alignment.method,
            "rmse_px": result.alignment.rmse_px,
            "accepted": result.alignment.accepted,
        },
        "metrics": {
            "tp": tp, "fp": fp, "fn": fn, "mean_iou": mean_iou,
            "iou_threshold": args.iou,
        },
        "total_ms": result.total_ms,
        "stage_timings_ms": {t.name: t.ms for t in result.timings},
        "decision": {
            "disposition": result.decision.disposition,
            "critical": result.decision.critical_count,
            "warning": result.decision.warning_count,
            "minor": result.decision.minor_count,
            "ipc_class": result.decision.ipc_class,
            "signoff_required": result.decision.signoff_required,
            "notice": result.decision.notice,
        },
        "register": [
            {
                "id": r.id, "defect": r.defect, "severity": r.severity,
                "copper": r.copper, "count": r.count,
                "x_mm": r.x_mm, "y_mm": r.y_mm, "area_mm2": r.area_mm2,
                "iou": r.iou,
            }
            for r in register
        ],
        "settings": settings.to_dict(),
    }
    with open(os.path.join(args.render_dir, "case_study_result.json"), "w") as fh:
        json.dump(record, fh, indent=2)
    print(f"record saved to {args.render_dir}")
    return 0 if tp == 10 and fp == 0 and fn == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
