"""Morphology parameter sweep on the DeepPCB training split (trainval).

Evaluates (opening_px, closing_px, min_area_px) triples strictly on the
training split so no hyperparameters are tuned on the 500-image test split.
Writes a CSV table of detection F1, six-class F1, and FP/image.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from typing import List, Tuple

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aoi.align import align, apply_local_field, warp_to_ref
from aoi.classify import build_detection, classify_candidates
from aoi.difference import directional_difference
from aoi.morphology import filter_difference
from aoi.pipeline import _extract_candidates
from aoi.preprocess import preprocess
from aoi.segment import segment_copper
from aoi.settings import StationSettings
from aoi.validation_match import greedy_match
from validation.deeppcb import iter_train_samples

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATASET = os.path.join(ROOT, "data", "DeepPCB-master")
DEFAULT_OUT = os.path.join(ROOT, "deliverables", "morphology_sweep.csv")


def sweep(
    dataset_root: str = DEFAULT_DATASET,
    limit: int = 40,
    openings: Tuple[int, ...] = (3,),
    closings: Tuple[int, ...] = (5,),
    min_areas: Tuple[int, ...] = (16, 24, 36, 50, 75, 100),
    out_csv: str = DEFAULT_OUT,
) -> List[dict]:
    base = StationSettings.load()
    precomp = []
    for sample in iter_train_samples(dataset_root, limit=limit):
        ref_p = preprocess(sample.ref, base)
        test_p = preprocess(sample.test, base)
        alignment = align(ref_p, test_p, base)
        if alignment.matrix is None:
            test_aligned = test_p.copy()
        else:
            cand = warp_to_ref(test_p, (ref_p.shape[1], ref_p.shape[0]), alignment.matrix)
            if alignment.shift_field is not None:
                cand = apply_local_field(cand, *alignment.shift_field)
            if not alignment.accepted and float(cv2.absdiff(ref_p, cand).mean()) > float(cv2.absdiff(ref_p, test_p).mean()):
                test_aligned = test_p.copy()
            else:
                test_aligned = cand
        ref_mask = segment_copper(ref_p, base)
        test_mask = segment_copper(test_aligned, base)
        diff = directional_difference(ref_mask, test_mask)
        precomp.append((sample, ref_mask, test_mask, diff))

    rows: List[dict] = []
    n = max(1, len(precomp))
    for op in openings:
        for cl in closings:
            for ma in min_areas:
                s = base.overlay({"opening_px": op, "closing_px": cl, "min_area_px": ma})
                tp = fp = fn = tp6 = fp6 = fn6 = 0
                for sample, rm, tm, diff in precomp:
                    flt = filter_difference(diff, s)
                    cands, _ = _extract_candidates(flt.masks.missing, flt.masks.extra)
                    cls = classify_candidates(cands, rm, tm, s, topology=True)
                    dets = [build_detection(c, s, image_shape=rm.shape) for c in cls]
                    dboxes = [d.bbox for d in dets]
                    dcls = [d.class_id for d in dets]
                    lm, lud, lug = greedy_match(dboxes, sample.gt_boxes, 0.50, False)
                    cm, cud, cug = greedy_match(dboxes, sample.gt_boxes, 0.50, True, dcls, sample.gt_classes)
                    tp += len(lm)
                    fp += len(lud)
                    fn += len(lug)
                    tp6 += len(cm)
                    fp6 += len(cud)
                    fn6 += len(cug)
                p = tp / (tp + fp) if (tp + fp) else 0.0
                r = tp / (tp + fn) if (tp + fn) else 0.0
                f1 = 2 * p * r / (p + r) if (p + r) else 0.0
                p6 = tp6 / (tp6 + fp6) if (tp6 + fp6) else 0.0
                r6 = tp6 / (tp6 + fn6) if (tp6 + fn6) else 0.0
                f16 = 2 * p6 * r6 / (p6 + r6) if (p6 + r6) else 0.0
                rows.append({
                    "opening_px": op,
                    "closing_px": cl,
                    "min_area_px": ma,
                    "images": len(precomp),
                    "precision": round(p, 4),
                    "recall": round(r, 4),
                    "detection_f1": round(f1, 4),
                    "six_class_f1": round(f16, 4),
                    "fp_per_image": round(fp / n, 2),
                })

    os.makedirs(os.path.dirname(os.path.abspath(out_csv)), exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Morphology calibration sweep on DeepPCB trainval")
    ap.add_argument("--dataset-root", default=DEFAULT_DATASET)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()
    rows = sweep(args.dataset_root, limit=args.limit, out_csv=args.out)
    print(f"{'open':>4} {'close':>5} {'minA':>5} {'det-F1':>8} {'6cls-F1':>8} {'FP/img':>8}")
    for row in rows:
        print(
            f"{row['opening_px']:>4} {row['closing_px']:>5} {row['min_area_px']:>5} "
            f"{row['detection_f1']:>8.4f} {row['six_class_f1']:>8.4f} {row['fp_per_image']:>8.2f}"
        )
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
