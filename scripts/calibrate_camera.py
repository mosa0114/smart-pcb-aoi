"""Camera calibration (checkerboard) for lens undistortion (Phase 3 input).

Captures or loads several checkerboard frames, runs cv2.calibrateCamera and
stores camera matrix + distortion coefficients.  The AOI pipeline applies
undistortion automatically when ``preprocess.camera_matrix_path`` points at
the record.  Recalibrate whenever the lens, focus distance or zoom changes.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def calibrate(pattern_dir: str, board: tuple, square_mm: float) -> dict:
    cols, rows = board
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 1e-3)
    objp = np.zeros((rows * cols, 3), np.float32)
    objp[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * square_mm

    objpoints, imgpoints = [], []
    images = sorted(glob.glob(os.path.join(pattern_dir, "*.jpg")) +
                    glob.glob(os.path.join(pattern_dir, "*.png")))
    if len(images) < 3:
        raise ValueError("need at least 3 checkerboard frames")
    size = None
    used = 0
    for path in images:
        img = cv2.imread(path, 0)
        if img is None:
            continue
        size = (img.shape[1], img.shape[0])
        ok, corners = cv2.findChessboardCorners(img, (cols, rows), None)
        if not ok:
            continue
        corners = cv2.cornerSubPix(
            img, corners, (11, 11), (-1, -1), criteria)
        objpoints.append(objp)
        imgpoints.append(corners)
        used += 1
    if used < 3:
        raise ValueError(f"checkerboard detected in only {used} frames")
    rms, K, D, _rvecs, _tvecs = cv2.calibrateCamera(
        objpoints, imgpoints, size, None, None)
    return {
        "camera_matrix": K.tolist(),
        "dist_coeffs": D.tolist(),
        "rms_reprojection_error": round(float(rms), 4),
        "frames_used": used,
        "board": {"corners": [cols, rows], "square_mm": square_mm},
        "calibrated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--cols", type=int, default=9)
    ap.add_argument("--rows", type=int, default=6)
    ap.add_argument("--square-mm", type=float, default=3.0)
    ap.add_argument("--station", default="station1")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    rec = calibrate(args.frames_dir, (args.cols, args.rows), args.square_mm)
    out = args.out or os.path.join("settings", "calibration",
                                   f"{args.station}_camera.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=2)
    print(f"RMS reprojection error {rec['rms_reprojection_error']} px "
          f"over {rec['frames_used']} frames -> {out}")
