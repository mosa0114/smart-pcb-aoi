"""Ablation study on the DeepPCB test split: four pipeline configurations.

C1  raw difference                  (no morphology, no minimum area, no topology)
C2  + morphological filtering       (open 3 / close 5)
C3  + calibrated minimum area       (24 px^2)
C4  + topology-based classification (window counts, neck-opening, suppression)

All configurations share the same registration and segmentation; only the
candidate filtering and classification stages differ. Metrics are computed
under both:
  1. Project protocol: greedy matching at IoU >= 0.50 (detection F1 + six-class F1).
  2. Official DeepPCB protocol (tangsanli5201/DeepPCB): same-class IoU > 0.33,
     with optional export to a DeepPCB-compatible res.zip archive.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import zipfile
from typing import Dict, List, Optional

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aoi.align import align, apply_local_field, warp_to_ref
from aoi.classify import Candidate, build_detection, classify_candidates
from aoi.difference import directional_difference
from aoi.morphology import filter_difference
from aoi.preprocess import preprocess
from aoi.segment import segment_copper
from aoi.settings import StationSettings
from aoi.validation_match import greedy_match
from validation.deeppcb import iter_test_samples

CONFIGS = ["C1_raw_diff", "C2_morph", "C3_min_area", "C4_topology"]

# Official tangsanli5201/DeepPCB class names used in evaluation/script.py
DEEPPCB_TYPE_MAP = {
    1: "open",
    2: "short",
    3: "mousebite",
    4: "spur",
    5: "copper",
    6: "pin-hole",
}


def _candidates_from(missing: np.ndarray, extra: np.ndarray) -> List[Candidate]:
    cands: List[Candidate] = []
    for kind, mask in (("missing", missing), ("extra", extra)):
        n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if area < 1:
                continue
            cands.append(
                Candidate(
                    kind=kind,
                    bbox=(int(stats[i, 0]), int(stats[i, 1]), int(stats[i, 2]), int(stats[i, 3])),
                    area_px=area,
                    centroid=(float(centroids[i][0]), float(centroids[i][1])),
                )
            )
    return cands


def run_config(
    config: str,
    ref_mask: np.ndarray,
    test_mask: np.ndarray,
    diff,
    settings: StationSettings,
) -> List:
    """Produce detections for one ablation configuration."""
    use_morph = config != "C1_raw_diff"
    min_area = 1 if config in ("C1_raw_diff", "C2_morph") else settings.min_area_px
    topology = config == "C4_topology"

    if use_morph:
        filtered = filter_difference(diff, settings.overlay({"min_area_px": min_area, "max_area_px": 10 ** 9}))
        missing, extra = filtered.masks.missing, filtered.masks.extra
    else:
        missing, extra = diff.missing, diff.extra

    cands = _candidates_from(missing, extra)
    classified = classify_candidates(cands, ref_mask, test_mask, settings, topology=topology)
    return [build_detection(c, settings, image_shape=ref_mask.shape) for c in classified]


def _summarize(bucket: Dict[str, Dict]) -> Dict[str, Dict]:
    summary: Dict[str, Dict] = {}
    for c in CONFIGS:
        r = bucket[c]
        n = max(1, r["images"])
        prec = r["tp"] / (r["tp"] + r["fp"]) if (r["tp"] + r["fp"]) else 0.0
        rec = r["tp"] / (r["tp"] + r["fn"]) if (r["tp"] + r["fn"]) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        prec6 = r["tp6"] / (r["tp6"] + r["fp6"]) if (r["tp6"] + r["fp6"]) else 0.0
        rec6 = r["tp6"] / (r["tp6"] + r["fn6"]) if (r["tp6"] + r["fn6"]) else 0.0
        f16 = 2 * prec6 * rec6 / (prec6 + rec6) if (prec6 + rec6) else 0.0
        summary[c] = {
            "tp": r["tp"],
            "fp": r["fp"],
            "fn": r["fn"],
            "tp6": r["tp6"],
            "fp6": r["fp6"],
            "fn6": r["fn6"],
            "images": r["images"],
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "detection_f1": round(f1, 4),
            "six_class_precision": round(prec6, 4),
            "six_class_recall": round(rec6, 4),
            "six_class_f1": round(f16, 4),
            "fp_per_image": round(r["fp"] / n, 2),
            "avg_candidate_ms": round(r["ms"] / n, 2),
        }
    return summary


def evaluate_dataset(
    dataset_root: str,
    settings: StationSettings,
    limit: Optional[int] = None,
    export_deeppcb_res: Optional[str] = None,
):
    def _empty():
        return {
            c: {"tp": 0, "fp": 0, "fn": 0, "tp6": 0, "fp6": 0, "fn6": 0, "images": 0, "ms": 0.0}
            for c in CONFIGS
        }

    results_050 = _empty()
    results_033 = _empty()
    alignment_fallbacks = 0
    deeppcb_preds: Dict[str, List[str]] = {}

    t_start = time.perf_counter()
    for idx, sample in enumerate(iter_test_samples(dataset_root, limit)):
        ref_p = preprocess(sample.ref, settings)
        test_p = preprocess(sample.test, settings)
        alignment = align(ref_p, test_p, settings)
        if alignment.matrix is None:
            alignment_fallbacks += 1
            test_aligned = test_p.copy()
        else:
            candidate = warp_to_ref(test_p, (ref_p.shape[1], ref_p.shape[0]), alignment.matrix)
            if alignment.shift_field is not None:
                candidate = apply_local_field(candidate, *alignment.shift_field)
            if not alignment.accepted:
                # Only fall back to native identity if the unaccepted transform actually
                # worsens image agreement compared to native alignment.
                mae_cand = float(np.mean(cv2.absdiff(ref_p, candidate)))
                mae_id = float(np.mean(cv2.absdiff(ref_p, test_p)))
                if mae_cand <= mae_id:
                    test_aligned = candidate
                else:
                    alignment_fallbacks += 1
                    test_aligned = test_p.copy()
            else:
                test_aligned = candidate

        ref_mask = segment_copper(ref_p, settings)
        test_mask = segment_copper(test_aligned, settings)
        diff = directional_difference(ref_mask, test_mask)

        for config in CONFIGS:
            t0 = time.perf_counter()
            dets = run_config(config, ref_mask, test_mask, diff, settings)
            dt = (time.perf_counter() - t0) * 1000.0
            det_boxes = [d.bbox for d in dets]
            det_classes = [d.class_id for d in dets]

            # Project protocol: IoU >= 0.50
            loc_m, loc_ud, loc_ug = greedy_match(det_boxes, sample.gt_boxes, 0.50, False)
            cls_m, cls_ud, cls_ug = greedy_match(
                det_boxes, sample.gt_boxes, 0.50, True, det_classes, sample.gt_classes
            )
            r = results_050[config]
            r["tp"] += len(loc_m)
            r["fp"] += len(loc_ud)
            r["fn"] += len(loc_ug)
            r["tp6"] += len(cls_m)
            r["fp6"] += len(cls_ud)
            r["fn6"] += len(cls_ug)
            r["images"] += 1
            r["ms"] += dt

            # Official DeepPCB protocol: IoU > 0.33
            loc_m33, loc_ud33, loc_ug33 = greedy_match(det_boxes, sample.gt_boxes, 0.33, False)
            cls_m33, cls_ud33, cls_ug33 = greedy_match(
                det_boxes, sample.gt_boxes, 0.33, True, det_classes, sample.gt_classes
            )
            r33 = results_033[config]
            r33["tp"] += len(loc_m33)
            r33["fp"] += len(loc_ud33)
            r33["fn"] += len(loc_ug33)
            r33["tp6"] += len(cls_m33)
            r33["fp6"] += len(cls_ud33)
            r33["fn6"] += len(cls_ug33)
            r33["images"] += 1
            r33["ms"] += dt

            if export_deeppcb_res and config == "C4_topology":
                lines = []
                for d in dets:
                    x, y, w, h = d.bbox
                    lines.append(f"{x},{y},{x + w},{y + h},1.0,{DEEPPCB_TYPE_MAP[d.class_id]}")
                deeppcb_preds[f"{sample.sample_id}.txt"] = lines

        if (idx + 1) % 50 == 0:
            elapsed = time.perf_counter() - t_start
            print(f"  {idx + 1} images, {elapsed:.0f}s elapsed", flush=True)

    if export_deeppcb_res:
        os.makedirs(os.path.dirname(os.path.abspath(export_deeppcb_res)), exist_ok=True)
        with zipfile.ZipFile(export_deeppcb_res, "w", zipfile.ZIP_DEFLATED) as zf:
            for fname, lines in sorted(deeppcb_preds.items()):
                zf.writestr(fname, "\n".join(lines) + ("\n" if lines else ""))

    return _summarize(results_050), _summarize(results_033), alignment_fallbacks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", default=os.path.join(os.path.dirname(__file__), "..", "data", "DeepPCB-master"))
    ap.add_argument("--limit", type=int, default=None, help="limit number of test pairs")
    ap.add_argument("--out-dir", default=os.path.join(os.path.dirname(__file__), "..", "data", "ablation"))
    ap.add_argument("--min-area", type=int, default=None, help="override min_area_px")
    ap.add_argument("--export-deeppcb-res", default=None, help="write official DeepPCB res.zip (IoU>0.33 format)")
    args = ap.parse_args()

    settings = StationSettings.load()
    if args.min_area is not None:
        settings = settings.overlay({"min_area_px": args.min_area})
    print(f"Ablation study on {args.dataset_root} (limit={args.limit}, min_area={settings.min_area_px})")
    summary_050, summary_033, fallbacks = evaluate_dataset(
        args.dataset_root, settings, args.limit, args.export_deeppcb_res
    )

    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "ablation_results.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {
                "settings": settings.to_dict(),
                "alignment_fallbacks": fallbacks,
                "results": summary_050,
                "results_iou033": summary_033,
            },
            fh,
            indent=2,
        )

    with open(os.path.join(args.out_dir, "ablation_table.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "configuration", "precision", "recall", "detection_f1", "six_class_f1",
            "fp_per_image", "tp", "fp", "fn", "tp6", "fp6", "fn6", "images", "avg_candidate_ms",
            "iou033_detection_f1", "iou033_six_class_f1",
        ])
        for c in CONFIGS:
            s = summary_050[c]
            s33 = summary_033[c]
            w.writerow([
                c, s["precision"], s["recall"], s["detection_f1"], s["six_class_f1"],
                s["fp_per_image"], s["tp"], s["fp"], s["fn"], s["tp6"], s["fp6"], s["fn6"],
                s["images"], s["avg_candidate_ms"], s33["detection_f1"], s33["six_class_f1"],
            ])

    print(f"Alignment fallbacks to native identity: {fallbacks}")
    print("Protocol: IoU >= 0.50")
    print(f"{'config':<16} {'precision':>9} {'recall':>9} {'det-F1':>9} {'6cls-F1':>9} {'FP/img':>9}")
    for c in CONFIGS:
        s = summary_050[c]
        print(f"{c:<16} {s['precision']:>9.4f} {s['recall']:>9.4f} {s['detection_f1']:>9.4f} {s['six_class_f1']:>9.4f} {s['fp_per_image']:>9.2f}")
    print("Protocol: DeepPCB Official IoU > 0.33")
    for c in CONFIGS:
        s = summary_033[c]
        print(f"{c:<16} {s['precision']:>9.4f} {s['recall']:>9.4f} {s['detection_f1']:>9.4f} {s['six_class_f1']:>9.4f} {s['fp_per_image']:>9.2f}")
    print(f"saved to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
