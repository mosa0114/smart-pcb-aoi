"""Phase 9 calibration: px/mm scale from a target of known dimensions.

CRITICAL (spec, Phase 9): never assume the scale from the camera's nominal
resolution.  This tool measures the scale from either
  * a calibration target with a known physical width/height (e.g. a printed
    ruler bar or a machined coupon of known size), or
  * 3-4 fiducial marks with known board coordinates (Phase 2 golden tip).

Writes a calibration record JSON that the station settings and the audit trail
reference; recalibrate whenever the hardware changes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def scale_from_target(image_path: str, length_mm: float,
                      x1: int, y1: int, x2: int, y2: int) -> dict:
    """Scale from a manually-marked target span (px) of known length (mm)."""
    img = cv2.imread(image_path, 0)
    if img is None:
        raise FileNotFoundError(image_path)
    px = float(np.hypot(x2 - x1, y2 - y1))
    if length_mm <= 0 or px <= 0:
        raise ValueError("target length and pixel span must be positive")
    return {"scale_px_per_mm": round(px / length_mm, 4),
            "target_length_mm": length_mm,
            "pixel_span": px,
            "method": "known-length target"}


def scale_from_fiducials(image_path: str, fiducials_px, fiducials_mm) -> dict:
    """Least-squares scale from >=2 fiducial pairs (px vs known mm)."""
    P = np.asarray(fiducials_px, float)
    Q = np.asarray(fiducials_mm, float)
    if len(P) != len(Q) or len(P) < 2:
        raise ValueError("need the same number (>=2) of px and mm fiducials")
    # pairwise distances ratio -> robust scale estimate
    ratios = []
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            dpx = np.linalg.norm(P[i] - P[j])
            dmm = np.linalg.norm(Q[i] - Q[j])
            if dmm > 0:
                ratios.append(dpx / dmm)
    if not ratios:
        raise ValueError("fiducials are coincident - cannot measure scale")
    return {"scale_px_per_mm": round(float(np.median(ratios)), 4),
            "n_fiducials": len(P),
            "pair_ratios": [round(r, 4) for r in ratios],
            "method": "fiducial pair distances"}


def save_record(record: dict, out_path: str, station_id: str,
                image_path: str) -> str:
    record.update({
        "station_id": station_id,
        "image": os.path.abspath(image_path),
        "calibrated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "warning": ("Any later change to camera, focus, lighting, distance or "
                    "zoom invalidates this scale - recalibrate (spec Phase 9)."),
    })
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--method", choices=["target", "fiducials"], required=True)
    ap.add_argument("--length-mm", type=float, help="known target length")
    ap.add_argument("--span", nargs=4, type=int, metavar=("X1", "Y1", "X2", "Y2"))
    ap.add_argument("--fiducials-px", nargs="*", type=float)
    ap.add_argument("--fiducials-mm", nargs="*", type=float)
    ap.add_argument("--station", default="station1")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.method == "target":
        if not (args.length_mm and args.span):
            ap.error("--length-mm and --span are required for target method")
        rec = scale_from_target(args.image, args.length_mm, *args.span)
    else:
        px = list(zip(args.fiducials_px[0::2], args.fiducials_px[1::2], strict=True))
        mm_ = list(zip(args.fiducials_mm[0::2], args.fiducials_mm[1::2], strict=True))
        rec = scale_from_fiducials(args.image, px, mm_)

    out = args.out or os.path.join("settings", "calibration",
                                   f"{args.station}_scale.json")
    path = save_record(rec, out, args.station, args.image)
    print(f"scale = {rec['scale_px_per_mm']} px/mm  ->  {path}")
