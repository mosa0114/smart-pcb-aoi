"""Stage image rendering for reports and dashboards.

Each stage image is a 640x640 PNG with display labels; the label band is
drawn above the image and excluded from any measurement. Rendering is
display-only: none of the pipeline decisions read these pixels back.
"""

from __future__ import annotations

import os
from typing import Dict, List, Tuple

import cv2
import numpy as np

from .align import AlignmentResult
from .classify import Candidate, Detection
from .register import order_register
from .settings import StationSettings

FONT = cv2.FONT_HERSHEY_SIMPLEX


def _label_band(img: np.ndarray, text: str) -> np.ndarray:
    band = np.full((34, img.shape[1], 3), 24, dtype=np.uint8)
    cv2.putText(band, text, (10, 23), FONT, 0.55, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack([band, img])


def _gray3(g: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)


def render_stage_images(
    images: Dict[str, np.ndarray],
    masks: Dict[str, np.ndarray],
    alignment: AlignmentResult,
    candidates: List[Candidate],
    detections: List[Detection],
    dist_tf: np.ndarray,
    settings: StationSettings,
    out_dir: str,
    gt_boxes: List[Tuple[int, int, int, int]] | None = None,
    gt_classes: List[int] | None = None,
) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    paths: Dict[str, str] = {}

    def save(key: str, img: np.ndarray) -> str:
        p = os.path.join(out_dir, f"{key}.png")
        cv2.imwrite(p, img)
        paths[key] = p
        return p

    ref_g, test_g = images["stage_0"], images["stage_1"]
    test_aligned = images["stage_3"]

    # stage 0/1
    save("stage_0", _label_band(_gray3(ref_g), "Stage 0 - Golden reference (copper dark)"))
    save("stage_1", _label_band(_gray3(test_g), "Stage 1 - Inspection input"))

    # stage 2: preprocessed with copper bright
    stage2 = images["stage_2"]
    save("stage_2", _label_band(_gray3(stage2), "Stage 2 - CLAHE + bilateral (copper bright)"))

    # stage 3: registration overlay - reference edges (green) over warped test
    ov = _gray3(test_aligned)
    edges = cv2.Canny(ref_g, 60, 160)
    ov[edges > 0] = (80, 220, 80)
    txt = f"Stage 3 - ECC {alignment.method}, RMSE {alignment.rmse_px:.2f} px"
    save("stage_3", _label_band(ov, txt))

    # stage 4: binary masks side by side (copper white)
    ref_m, test_m = masks["ref"], masks["test"]
    side = np.hstack([cv2.cvtColor(ref_m, cv2.COLOR_GRAY2BGR), np.full((ref_m.shape[0], 6, 3), 40, np.uint8), cv2.cvtColor(test_m, cv2.COLOR_GRAY2BGR)])
    side = cv2.resize(side, (ref_m.shape[1], ref_m.shape[0]), interpolation=cv2.INTER_AREA)
    save("stage_4", _label_band(side, "Stage 4 - Copper masks: reference | inspection"))

    # stage 5: directional difference (red = missing, cyan = extra)
    base = cv2.bitwise_not(np.maximum(ref_m, test_m))
    diff_img = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)
    diff_img[masks["missing"] > 0] = (60, 60, 230)
    diff_img[masks["extra"] > 0] = (230, 220, 60)
    save("stage_5", _label_band(diff_img, "Stage 5 - Missing (red) / extra (cyan) copper"))

    # stage 6: filtered masks
    filt = np.zeros_like(diff_img)
    filt[masks["missing"] > 0] = (60, 60, 230)
    filt[masks["extra"] > 0] = (230, 220, 60)
    save("stage_6", _label_band(filt, "Stage 6 - After morphology + min-area filter"))

    # stage 7: distance transform heat + window counts
    dn = np.clip(dist_tf / max(dist_tf.max(), 1e-6) * 255, 0, 255).astype(np.uint8)
    heat = cv2.applyColorMap(dn, cv2.COLORMAP_JET)
    for c in candidates:
        x, y, w, h = c.window
        cv2.rectangle(heat, (x, y), (x + w, y + h), (255, 255, 255), 1)
        cv2.putText(heat, f"{c.ref_count}>{c.test_count}", (x, max(10, y - 4)), FONT, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
    save("stage_7", _label_band(heat, "Stage 7 - Distance transform + window component counts"))

    # stage 8: coordinate mapping (origin lower-left)
    coord = cv2.cvtColor(ref_g, cv2.COLOR_GRAY2BGR)
    H, W = coord.shape[:2]
    ox, oy = int(settings.origin_u_px), int(settings.origin_v_px)
    cv2.arrowedLine(coord, (ox, oy), (ox + 70, oy), (200, 200, 60), 2)
    cv2.arrowedLine(coord, (ox, oy), (ox, oy - 70), (200, 200, 60), 2)
    cv2.putText(coord, "X+", (ox + 74, oy + 5), FONT, 0.45, (200, 200, 60), 1, cv2.LINE_AA)
    cv2.putText(coord, "Y+", (ox + 4, oy - 76), FONT, 0.45, (200, 200, 60), 1, cv2.LINE_AA)
    cv2.putText(coord, "origin (0,0) mm", (ox + 6, oy - 8), FONT, 0.42, (200, 200, 60), 1, cv2.LINE_AA)
    for d in detections:
        cx, cy = int(d.centroid[0]), int(d.centroid[1])
        cv2.drawMarker(coord, (cx, cy), (80, 200, 255), cv2.MARKER_CROSS, 14, 2)
    save("stage_8", _label_band(coord, "Stage 8 - Defect centres in board coordinates (mm)"))

    # stage 9: detections vs annotations (drawn on aligned inspection image)
    det_img = cv2.cvtColor(test_aligned, cv2.COLOR_GRAY2BGR)
    for d in detections:
        x, y, w, h = d.bbox
        color = (60, 60, 230) if d.copper == "loss" else (230, 220, 60)
        cv2.rectangle(det_img, (x, y), (x + w, y + h), color, 2)
    if gt_boxes:
        for gb in gt_boxes:
            gx, gy, gw, gh = gb
            cv2.rectangle(det_img, (gx, gy), (gx + gw, gy + gh), (90, 200, 90), 1)
    for i, d in enumerate(order_register(detections), start=1):
        x, y, w, h = d.bbox
        cv2.putText(det_img, str(i), (x, max(12, y - 3)), FONT, 0.5, (255, 255, 255), 2, cv2.LINE_AA)
    save("stage_9", _label_band(det_img, "Stage 9 - Detections (numbered) vs annotations (green)"))

    # Figure 9: microscopic zoom gallery across detected defect classes
    zoom_img = render_zoom_gallery(ref_g, test_aligned, masks, detections)
    if zoom_img is not None:
        save("zoom_gallery", zoom_img)

    return paths


def render_zoom_gallery(
    ref_gray: np.ndarray,
    test_aligned: np.ndarray,
    masks: Dict[str, np.ndarray],
    detections: List[Detection],
    pad_px: int = 24,
    tile_px: int = 128,
) -> np.ndarray | None:
    """Render Figure 9 style microscopic zoom gallery (up to one exemplar per defect class).

    Each card displays three magnified crops side by side:
    Golden Ref | Test Board | Diff + Class (red=missing, cyan=extra).
    """
    if not detections:
        return None
    from .classify import DISPLAY_NAMES
    from .decision import SEVERITY

    ordered = order_register(detections)
    picked: List[Detection] = []
    seen_labels: set[str] = set()
    for det in ordered:
        if det.label not in seen_labels:
            seen_labels.add(det.label)
            picked.append(det)
        if len(picked) >= 6:
            break

    h, w = ref_gray.shape[:2]
    miss = masks.get("missing")
    extra = masks.get("extra")

    sev_colors = {
        "Critical": (70, 70, 235),   # BGR red
        "Warning": (40, 175, 240),   # BGR amber
        "Minor": (230, 185, 60),     # BGR cyan/blue
    }

    cards: List[np.ndarray] = []
    gap = 8
    card_w = tile_px * 3 + gap * 4
    header_h = 46
    footer_h = 22
    card_h = header_h + tile_px + footer_h + 8

    for idx, det in enumerate(picked, start=1):
        bx, by, bw, bh = det.blob_bbox
        cx, cy = bx + bw // 2, by + bh // 2
        half = max(bw, bh) // 2 + pad_px
        x0 = max(0, cx - half)
        y0 = max(0, cy - half)
        x1 = min(w, cx + half)
        y1 = min(h, cy + half)
        if x1 <= x0 or y1 <= y0:
            continue

        c_ref = cv2.cvtColor(ref_gray[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR)
        c_test = cv2.cvtColor(test_aligned[y0:y1, x0:x1], cv2.COLOR_GRAY2BGR)
        c_diff = c_test.copy()
        if miss is not None:
            c_diff[miss[y0:y1, x0:x1] > 0] = (60, 60, 235)
        if extra is not None:
            c_diff[extra[y0:y1, x0:x1] > 0] = (235, 220, 60)

        t_ref = cv2.resize(c_ref, (tile_px, tile_px), interpolation=cv2.INTER_NEAREST)
        t_test = cv2.resize(c_test, (tile_px, tile_px), interpolation=cv2.INTER_NEAREST)
        t_diff = cv2.resize(c_diff, (tile_px, tile_px), interpolation=cv2.INTER_NEAREST)
        sev = SEVERITY.get(det.label, "Minor")
        accent = sev_colors.get(sev, (200, 200, 200))
        cv2.rectangle(t_diff, (2, 2), (tile_px - 3, tile_px - 3), accent, 2)

        card = np.full((card_h, card_w, 3), (24, 20, 18), dtype=np.uint8)
        cv2.rectangle(card, (0, 0), (card_w - 1, card_h - 1), (65, 58, 52), 1)
        title = f"#{idx} {DISPLAY_NAMES.get(det.label, det.label).upper()} [{sev.upper()}]"
        sub = f"N:{det.count_change} | ({det.x_mm:.2f}, {det.y_mm:.2f}) mm | {det.area_mm2:.3f} mm2"
        cv2.putText(card, title, (10, 18), FONT, 0.44, accent, 1, cv2.LINE_AA)
        cv2.putText(card, sub, (10, 36), FONT, 0.36, (215, 215, 215), 1, cv2.LINE_AA)

        ty = header_h
        xs = [gap, gap * 2 + tile_px, gap * 3 + tile_px * 2]
        for tile, tx, lbl in zip((t_ref, t_test, t_diff), xs, ("Golden Ref", "Test Board", "Diff + Class"), strict=True):
            card[ty:ty + tile_px, tx:tx + tile_px] = tile
            cv2.putText(card, lbl, (tx + 2, ty + tile_px + 15), FONT, 0.36, (185, 190, 200), 1, cv2.LINE_AA)
        cards.append(card)

    if not cards:
        return None

    cols = 2 if len(cards) > 1 else 1
    rows_n = (len(cards) + cols - 1) // cols
    pad = 12
    banner_h = 44
    canvas_w = cols * card_w + (cols + 1) * pad
    canvas_h = banner_h + rows_n * card_h + (rows_n + 1) * pad
    canvas = np.full((canvas_h, canvas_w, 3), (14, 12, 12), dtype=np.uint8)

    cv2.putText(
        canvas,
        f"MICROSCOPIC ZOOM GALLERY - {len(cards)} DEFECT CLASS(ES) DETECTED",
        (pad, 20), FONT, 0.50, (240, 240, 240), 1, cv2.LINE_AA,
    )
    cv2.putText(
        canvas,
        "Left: Golden Reference | Center: Aligned Inspection | Right: Highlighted Difference (Red=Missing, Cyan=Extra)",
        (pad, 36), FONT, 0.36, (170, 178, 190), 1, cv2.LINE_AA,
    )

    for i, card in enumerate(cards):
        r = i // cols
        c = i % cols
        y = banner_h + pad + r * (card_h + pad)
        x = pad + c * (card_w + pad)
        canvas[y:y + card_h, x:x + card_w] = card

    return canvas
