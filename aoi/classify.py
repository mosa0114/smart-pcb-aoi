"""Stage 7 - connectivity-aware defect classification.

Six defect classes, decided by local copper topology inside an inspection
window (candidate bounding box expanded by a fixed margin):

gain (extra copper)                       loss (missing copper)
  short    : window component count drops  open   : count rises (trace split)
  spurious : blob isolated from copper     pinhole: blob interior to copper
  spur     : blob touches copper edge             mouse bite: edge notch, no break

A window is counted on both copper masks; the *delta* of component counts is
used so unrelated traces that cross the window do not disturb the rule.
The neck-opening test recovers open defects whose scan leaves a 1 px residual
line across the gap: opening the test mask with a 5 px ellipse disconnects the
trace if the remaining neck is <= 3 px. Conflict suppression keeps a window
from claiming more than one topology change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

from .settings import StationSettings

CLASS_NAMES = {
    1: "open",
    2: "short",
    3: "mousebite",
    4: "spur",
    5: "spurious_copper",
    6: "pinhole",
}

DISPLAY_NAMES = {
    "open": "Open circuit",
    "short": "Short circuit",
    "mousebite": "Mouse bite",
    "spur": "Spur",
    "spurious_copper": "Spurious copper",
    "pinhole": "Pinhole",
}


@dataclass
class Candidate:
    kind: str                  # "missing" | "extra"
    bbox: Tuple[int, int, int, int]   # x, y, w, h (blob bbox)
    area_px: int
    centroid: Tuple[float, float]
    window: Tuple[int, int, int, int] = (0, 0, 0, 0)
    ref_count: int = 0
    test_count: int = 0
    label: Optional[str] = None
    evidence: List[str] = field(default_factory=list)


@dataclass
class Detection:
    label: str                 # canonical class name
    class_id: int
    bbox: Tuple[int, int, int, int]  # x, y, w, h marked defect zone
    blob_bbox: Tuple[int, int, int, int]
    area_px: int
    area_mm2: float
    centroid: Tuple[float, float]
    x_mm: float
    y_mm: float
    copper: str                # "loss" | "gain"
    count_change: str          # "1 -> 2" style summary
    ref_count: int
    test_count: int
    evidence: List[str]


def _count_components(mask_window: np.ndarray) -> int:
    n, _ = cv2.connectedComponents((mask_window > 0).astype(np.uint8), connectivity=8)
    return max(0, n - 1)


def _clip_window(bbox, margin, shape) -> Tuple[int, int, int, int]:
    h, w = shape
    x, y, bw, bh = bbox
    x0 = max(0, x - margin)
    y0 = max(0, y - margin)
    x1 = min(w, x + bw + margin)
    y1 = min(h, y + bh + margin)
    return (x0, y0, x1 - x0, y1 - y0)


def _neck_opens(
    test_mask: np.ndarray,
    window: Tuple[int, int, int, int],
    settings: StationSettings,
) -> bool:
    """Neck-opening test: does opening disconnect the trace inside the window?

    A real open leaves a gap; scans can leave a 1 px residual line that keeps
    the component count unchanged. Opening with a (2*r+1) ellipse removes any
    neck thinner than the calibrated limit, exposing the break.
    """
    x, y, w, h = window
    win = test_mask[y:y + h, x:x + w]
    if (win > 0).sum() == 0:
        return False
    k = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * settings.neck_opening_px + 1, 2 * settings.neck_opening_px + 1)
    )
    opened = cv2.morphologyEx(win, cv2.MORPH_OPEN, k)
    return _count_components(opened) > _count_components(win)


def _is_interior_hole(
    ref_mask: np.ndarray,
    bbox: Tuple[int, int, int, int],
    settings: StationSettings,
) -> Tuple[bool, float]:
    """Ring test: is the missing blob fully surrounded by reference copper?"""
    x, y, w, h = bbox
    pad = settings.ring_dilate_px
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1 = min(ref_mask.shape[1], x + w + pad)
    y1 = min(ref_mask.shape[0], y + h + pad)
    region_ref = ref_mask[y0:y1, x0:x1] > 0
    region_blob = np.zeros_like(region_ref)
    region_blob[y - y0: y - y0 + h, x - x0: x - x0 + w] = True
    ring = cv2.dilate(region_blob.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=pad) > 0
    ring &= ~region_blob
    ring_px = int(ring.sum())
    if ring_px == 0:
        return False, 0.0
    copper_ring = float((ring & region_ref).sum()) / ring_px
    return copper_ring >= 0.85, copper_ring


def _touches_ref_copper(
    ref_mask: np.ndarray,
    bbox: Tuple[int, int, int, int],
    settings: StationSettings,
) -> Tuple[bool, int]:
    """Adjacency test: does an extra-copper blob reach existing copper?"""
    x, y, w, h = bbox
    pad = settings.spur_touch_px
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1 = min(ref_mask.shape[1], x + w + pad)
    y1 = min(ref_mask.shape[0], y + h + pad)
    region_ref = (ref_mask[y0:y1, x0:x1] > 0).astype(np.uint8)
    region_blob = np.zeros_like(region_ref)
    region_blob[y - y0: y - y0 + h, x - x0: x - x0 + w] = 1
    # dilate the blob footprint by pad, see if it reaches reference copper
    dil = cv2.dilate(region_blob, np.ones((2 * pad + 1, 2 * pad + 1), np.uint8)) > 0
    near = dil & (region_ref > 0)
    if near.sum() == 0:
        return False, 0
    n, _ = cv2.connectedComponents(near.astype(np.uint8), connectivity=8)
    return True, max(0, n - 1)


def _window_counts(
    ref_mask: np.ndarray,
    test_mask: np.ndarray,
    window: Tuple[int, int, int, int],
) -> Tuple[int, int]:
    x, y, w, h = window
    return (
        _count_components(ref_mask[y:y + h, x:x + w]),
        _count_components(test_mask[y:y + h, x:x + w]),
    )


def _geometric_gain_label(
    ref_mask: np.ndarray,
    bbox,
    settings: StationSettings,
) -> Tuple[str, List[str]]:
    touches, adj = _touches_ref_copper(ref_mask, bbox, settings)
    if touches:
        return "spur", [f"reaches existing copper ({adj} region(s)) - protrusion"]
    return "spurious_copper", ["isolated copper island in insulating region"]


def _geometric_loss_label(
    ref_mask: np.ndarray,
    bbox,
    test_mask: np.ndarray,
    window,
    settings: StationSettings,
) -> Tuple[str, List[str]]:
    interior, frac = _is_interior_hole(ref_mask, bbox, settings)
    if interior:
        return "pinhole", [f"surrounded by copper ({frac:.0%} of ring)"]
    if _neck_opens(test_mask, window, settings):
        return "open", [f"neck opening ({settings.neck_opening_px * 2 + 1} px ellipse) disconnects trace"]
    return "mousebite", ["edge notch on conductor, trace remains connected"]


def classify_candidates(
    candidates: List[Candidate],
    ref_mask: np.ndarray,
    test_mask: np.ndarray,
    settings: StationSettings,
    topology: bool = True,
) -> List[Candidate]:
    """Assign a class to every candidate, with conflict suppression.

    Candidates are processed largest-first; once a candidate claims a
    topology change (open/short) inside its window, later candidates in the
    same window are classified geometrically so one physical change is not
    reported as two topological defects.
    """
    ordered = sorted(candidates, key=lambda c: c.area_px, reverse=True)
    claimed_windows: List[Tuple[int, int, int, int]] = []

    def _overlaps_claimed(window) -> bool:
        wx, wy, ww, wh = window
        for cx, cy, cw, ch in claimed_windows:
            if wx < cx + cw and cx < wx + ww and wy < cy + ch and cy < wy + wh:
                return True
        return False

    for cand in ordered:
        cand.window = _clip_window(cand.bbox, settings.count_window_margin_px, ref_mask.shape)
        ref_n, test_n = _window_counts(ref_mask, test_mask, cand.window)
        cand.ref_count, cand.test_count = ref_n, test_n
        delta = test_n - ref_n

        blob = np.zeros(ref_mask.shape, dtype=np.uint8)
        x, y, w, h = cand.bbox
        blob[y:y + h, x:x + w] = 255

        if cand.kind == "extra":
            if topology and delta <= -1 and not _overlaps_claimed(cand.window):
                cand.label = "short"
                cand.evidence.append(
                    f"window components {ref_n} -> {test_n}: conductors joined"
                )
                claimed_windows.append(cand.window)
            else:
                cand.label, ev = _geometric_gain_label(ref_mask, cand.bbox, settings)
                cand.evidence.extend(ev)
                if delta <= -1:
                    cand.evidence.append(
                        f"window count change {ref_n} -> {test_n} already claimed by larger defect"
                    )
        else:  # missing copper
            if topology and delta >= 1 and not _overlaps_claimed(cand.window):
                cand.label = "open"
                cand.evidence.append(
                    f"window components {ref_n} -> {test_n}: trace interrupted"
                )
                claimed_windows.append(cand.window)
            else:
                cand.label, ev = _geometric_loss_label(
                    ref_mask, cand.bbox, test_mask, cand.window, settings
                )
                cand.evidence.extend(ev)
                if delta >= 1:
                    cand.evidence.append(
                        f"window count change {ref_n} -> {test_n} already claimed by larger defect"
                    )
    return ordered


def build_detection(
    cand: Candidate,
    settings: StationSettings,
    image_shape: Optional[Tuple[int, int]] = None,
) -> Detection:
    """Convert a classified candidate into a register-ready detection.

    The marked zone expands the anomaly bounding box by a fixed safety margin
    so operators see the affected region, matching the annotation convention.
    """
    bx, by, bw, bh = cand.bbox
    m = settings.marking_margin_px
    H, W = image_shape if image_shape is not None else (settings.image_height, settings.image_width)
    x0 = max(0, bx - m)
    y0 = max(0, by - m)
    x1 = min(W, bx + bw + m)
    y1 = min(H, by + bh + m)
    S = settings.scale_px_per_mm
    origin_v = float(H) if (image_shape is not None and settings.origin_v_px == float(settings.image_height)) else settings.origin_v_px
    cx = (cand.centroid[0] - settings.origin_u_px) / S
    cy = (origin_v - cand.centroid[1]) / S
    label = cand.label or "spur"
    class_id = next(k for k, v in CLASS_NAMES.items() if v == label)
    return Detection(
        label=label,
        class_id=class_id,
        bbox=(int(x0), int(y0), int(x1 - x0), int(y1 - y0)),
        blob_bbox=cand.bbox,
        area_px=cand.area_px,
        area_mm2=cand.area_px / (S * S),
        centroid=cand.centroid,
        x_mm=cx,
        y_mm=cy,
        copper="loss" if cand.kind == "missing" else "gain",
        count_change=f"{cand.ref_count} -> {cand.test_count}",
        ref_count=cand.ref_count,
        test_count=cand.test_count,
        evidence=list(cand.evidence),
    )
