"""Phase 1-2 procedure: golden image capture from a USB camera.

Implements the physical acquisition workflow described by the specification:
  * a settling delay after any mechanical motion,
  * an inter-frame motion check that rejects unstable frames,
  * frame averaging to reduce sensor noise,
  * a manual-focus / fixed-lighting discipline (locked by the operator).

The captured image plus a metadata JSON (camera resolution, focus lock,
lighting, distance, px/mm scale if known) form the Golden Image of a design.
The metadata file doubles as the Phase 1 calibration record - any later change
to these settings invalidates the scale calibration.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def capture_frames(cam_index: int, n_frames: int, settle_s: float) -> list:
    cap = cv2.VideoCapture(cam_index)
    if not cap.isOpened():
        raise RuntimeError(f"cannot open camera {cam_index}")
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)       # manual focus discipline
    time.sleep(settle_s)                      # settling delay after motion
    frames = []
    while len(frames) < n_frames:
        ok, frame = cap.read()
        if ok:
            frames.append(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    cap.release()
    return frames


def motion_score(a: np.ndarray, b: np.ndarray) -> float:
    """Mean absolute difference between consecutive frames (motion check)."""
    return float(np.mean(cv2.absdiff(a.astype(np.int16), b.astype(np.int16))))


def capture_golden(cam_index: int, out_dir: str, design: str,
                   n_average: int = 8, settle_s: float = 2.0,
                   motion_threshold: float = 1.5,
                   scale_px_per_mm: float | None = None,
                   lighting: str = "white ring light + diffuser",
                   focus: str = "manual (locked)") -> str:
    frames = capture_frames(cam_index, n_average + 2, settle_s)
    unstable = [motion_score(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
    if max(unstable) > motion_threshold:
        raise RuntimeError(
            f"inter-frame motion check failed (max MAD {max(unstable):.2f} > "
            f"{motion_threshold}) - fix the jig/camera and recapture")

    stack = np.stack(frames[-n_average:]).astype(np.float32)
    golden = np.clip(stack.mean(axis=0), 0, 255).astype(np.uint8)

    os.makedirs(out_dir, exist_ok=True)
    img_path = os.path.join(out_dir, f"golden_{design}.png")
    cv2.imwrite(img_path, golden)
    meta = {
        "design": design,
        "image": os.path.abspath(img_path),
        "resolution": [golden.shape[1], golden.shape[0]],
        "frames_averaged": n_average,
        "max_inter_frame_mad": round(max(unstable), 3),
        "focus": focus,
        "lighting": lighting,
        "camera": f"USB index {cam_index}, perpendicular mount (90 deg)",
        "scale_px_per_mm": scale_px_per_mm,
        "captured_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "note": "Changing any of these settings invalidates the px/mm scale.",
    }
    meta_path = os.path.join(out_dir, f"golden_{design}.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(f"golden image -> {img_path}\nmetadata  -> {meta_path}")
    return img_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--design", required=True)
    ap.add_argument("--out-dir", default="data/golden")
    ap.add_argument("--frames", type=int, default=8)
    ap.add_argument("--scale", type=float, default=None)
    args = ap.parse_args()
    capture_golden(args.camera, args.out_dir, args.design,
                   n_average=args.frames, scale_px_per_mm=args.scale)
