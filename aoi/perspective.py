"""Scale-, rotation-, and perspective-invariant pre-alignment for live PCB uploads.

Implements the standard OpenCV / LearnOpenCV feature-homography workflow
(SIFT + KNN + Lowe's ratio test + USAC_MAGSAC homography) combined with:
- 4-corner board quadrilateral rectification,
- warped field-of-view validity masking (prevents out-of-FOV border ghosts),
- robust median/IQR illumination normalization (handles brightness/contrast drift),
- green solder-mask specular-pad clipping (prevents bright silver pads from
  hijacking Otsu on commercial green solder-mask PCBs such as HRIPCB/PKU),
- continuous-tone flat-region noise stabilization (prevents tile-based CLAHE
  from amplifying 2-5 grey-level JPEG/lighting noise into false defect clouds).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np


@dataclass
class PreAlignMeta:
    method: str
    ref_size: Tuple[int, int]         # (width, height)
    test_orig_size: Tuple[int, int]   # (width, height)
    inliers: int = 0
    perspective_corrected: bool = False
    detected_polarity: str = "dark"   # "dark" | "bright"


def _is_green_soldermask(bgr: np.ndarray) -> bool:
    """Detect commercial green solder-mask PCBs (dominant green channel over R and B)."""
    if bgr.ndim != 3:
        return False
    b, g, r = cv2.split(bgr)
    green_dom = float(((g.astype(np.int16) - np.maximum(r, b).astype(np.int16)) > 20).mean())
    return green_dom >= 0.45


def _is_binary_scan(gray: np.ndarray) -> bool:
    """Detect near-binary line scans (e.g. DeepPCB) where >85% of pixels sit near 0 or 255."""
    return float(((gray < 25) | (gray > 230)).mean()) >= 0.85


def detect_copper_polarity(bgr: np.ndarray) -> str:
    """Detect whether copper is bright (CNC/KiCad/solder-mask) or dark (DeepPCB/etched FR4)."""
    if bgr.ndim == 2:
        gray = bgr
        thr, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        dark_mask = gray < thr
        dark_frac = float(dark_mask.mean())
        dark_med = float(np.median(gray[dark_mask])) if dark_mask.any() else 0.0
        if dark_frac < 0.50 and dark_med < 90.0:
            return "dark"
        return "bright"

    if _is_green_soldermask(bgr):
        return "bright"

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    thr, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dark_mask = gray < thr
    bright_mask = ~dark_mask
    dark_frac = float(dark_mask.mean())
    dark_med_v = float(np.median(hsv[dark_mask, 2])) if dark_mask.any() else 0.0
    bright_med_v = float(np.median(hsv[bright_mask, 2])) if bright_mask.any() else 255.0

    # Isolation-milled bare copper, tinned CNC boards, and KiCad bright-copper renders have
    # bright metallic/yellow copper planes with medium-luminance trenches (dark_med_v >= 90).
    if bright_med_v >= 150.0 and dark_med_v >= 90.0:
        return "bright"
    # Dark-copper line scans (DeepPCB) and dark-trace etched FR4 boards have genuinely dark
    # traces (dark_med_v < 90) covering the minority of the frame.
    if dark_frac < 0.50 and dark_med_v < 90.0:
        return "dark"
    return "bright"


def _to_inspection_gray(ref_bgr: np.ndarray, test_bgr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Convert (ref, test) to high-SNR single-channel images using a shared intensity scale."""
    if _is_green_soldermask(ref_bgr) and test_bgr.ndim == 3:
        # On green solder-mask PCBs, bright silver solder pads (top ~12%) otherwise hijack global
        # Otsu above the green copper traces. Extracting the green channel and clipping highlights
        # at p88 places both copper-under-mask traces and silver pads cleanly above substrate.
        r_ch = ref_bgr[:, :, 1].astype(np.float32)
        t_ch = test_bgr[:, :, 1].astype(np.float32)
        cap = float(np.percentile(r_ch, 88))
        scale = 255.0 / max(cap, 1.0)
        ref_g = np.clip(r_ch * scale, 0.0, 255.0).astype(np.uint8)
        tst_g = np.clip(t_ch * scale, 0.0, 255.0).astype(np.uint8)
        return ref_g, tst_g

    ref_g = np.asarray(cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY), dtype=np.uint8) if ref_bgr.ndim == 3 else ref_bgr.copy()
    tst_g = np.asarray(cv2.cvtColor(test_bgr, cv2.COLOR_BGR2GRAY), dtype=np.uint8) if test_bgr.ndim == 3 else test_bgr.copy()
    return ref_g, tst_g


def _match_illumination(
    ref_gray: np.ndarray,
    warped_gray: np.ndarray,
    valid_mask: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Align global brightness/contrast of warped_gray to ref_gray using robust median & IQR."""
    if valid_mask is not None and valid_mask.any():
        r_vals = ref_gray[valid_mask].astype(np.float32)
        t_vals = warped_gray[valid_mask].astype(np.float32)
    else:
        r_vals = ref_gray.ravel().astype(np.float32)
        t_vals = warped_gray.ravel().astype(np.float32)

    if r_vals.size < 64:
        return warped_gray

    r_q25, r_med, r_q75 = np.percentile(r_vals, [25, 50, 75])
    t_q25, t_med, t_q75 = np.percentile(t_vals, [25, 50, 75])
    r_iqr = float(r_q75 - r_q25)
    t_iqr = float(t_q75 - t_q25)

    gain = 1.0
    if r_iqr >= 10.0 and t_iqr >= 10.0:
        gain = float(np.clip(r_iqr / t_iqr, 0.70, 1.45))
    offset = float(r_med - t_med * gain)

    if abs(gain - 1.0) < 0.03 and abs(offset) < 3.0:
        return warped_gray

    return np.clip(warped_gray.astype(np.float32) * gain + offset, 0.0, 255.0).astype(np.uint8)


def _stabilize_continuous_tone(
    ref_gray: np.ndarray,
    aligned_gray: np.ndarray,
    inside_mask: Optional[np.ndarray] = None,
) -> np.ndarray:
    """Suppress sub-noise JPEG/lighting jitter on aligned continuous-tone photographs.

    Tile-based CLAHE in Stage 2 amplifies 2-6 grey-level camera/JPEG noise inside
    low-contrast flat regions (green solder-mask ground planes, grey KiCad margins,
    bench backdrops) across the Otsu threshold. Locking genuinely quiet pixels to
    ref_gray keeps CLAHE histograms identical outside real physical defects, while
    leaving mismatched boards (mean absdiff >= 22) untouched so the 2.5 px RMSE
    rejection gate still fires cleanly.
    """
    if _is_binary_scan(ref_gray):
        return aligned_gray

    mae = _score_alignment(ref_gray, aligned_gray, inside_mask)
    if mae >= 22.0:
        return aligned_gray

    r_s = cv2.GaussianBlur(ref_gray, (3, 3), 0)
    t_s = cv2.GaussianBlur(aligned_gray, (3, 3), 0)
    d_s = np.asarray(cv2.absdiff(r_s, t_s), dtype=np.uint8)

    sample = d_s[inside_mask] if (inside_mask is not None and inside_mask.any()) else d_s.ravel()
    p95 = float(np.percentile(sample, 95)) if sample.size else 0.0
    floor = max(18.0, min(28.0, p95 * 1.8 + 4.0))

    active_u8 = (d_s >= floor).astype(np.uint8) * 255
    # Keep a 2 px halo around every real change so defect edges stay crisp and unclipped
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    active = np.asarray(cv2.dilate(active_u8, kernel), dtype=np.uint8)

    out = ref_gray.copy()
    keep = active > 0
    out[keep] = aligned_gray[keep]
    return out


def find_board_quad(bgr: np.ndarray) -> Optional[np.ndarray]:
    """Detect the 4 corners [TL, TR, BR, BL] of a rectangular PCB on a uniform/gradient background."""
    h, w = bgr.shape[:2]
    if bgr.ndim == 2:
        bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
    lr = np.concatenate([bgr[:, :4, :], bgr[:, -4:, :]], axis=1).astype(np.float32)
    row_bg = np.median(lr, axis=1)
    dist = np.linalg.norm(bgr.astype(np.float32) - row_bg[:, None, :], axis=2)
    fg = (dist > 35.0).astype(np.uint8) * 255
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    largest = max(cnts, key=cv2.contourArea)
    area_frac = cv2.contourArea(largest) / float(h * w)
    if area_frac < 0.15 or area_frac > 0.96:
        return None
    hull = cv2.convexHull(largest)
    peri = cv2.arcLength(hull, True)
    quad: Optional[np.ndarray] = None
    for eps in np.linspace(0.01, 0.08, 30):
        approx = cv2.approxPolyDP(hull, float(eps) * peri, True)
        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype(np.float32)
            break
    if quad is None:
        quad = cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.float32)
    s = quad.sum(axis=1)
    d = np.diff(quad, axis=1).ravel()
    return np.array(
        [quad[np.argmin(s)], quad[np.argmin(d)], quad[np.argmax(s)], quad[np.argmax(d)]],
        dtype=np.float32,
    )


def _sift_homography(
    ref_gray: np.ndarray,
    test_gray: np.ndarray,
    ref_mask: Optional[np.ndarray] = None,
    test_mask: Optional[np.ndarray] = None,
    reproj_thresh: float = 4.0,
) -> Tuple[Optional[np.ndarray], int]:
    """Compute a 3x3 test->ref homography via SIFT + Lowe ratio test + USAC_MAGSAC."""
    sift = cv2.SIFT_create(nfeatures=4500)  # type: ignore[attr-defined]
    k1, d1 = sift.detectAndCompute(ref_gray, ref_mask)
    k2, d2 = sift.detectAndCompute(test_gray, test_mask)
    if d1 is None or d2 is None or len(k1) < 12 or len(k2) < 12:
        return None, 0
    bf = cv2.BFMatcher(cv2.NORM_L2, crossCheck=False)
    raw = bf.knnMatch(d2, d1, k=2)
    good = [m for pair in raw if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]
    if len(good) < 12:
        return None, 0
    src = np.asarray([k2[m.queryIdx].pt for m in good], dtype=np.float32).reshape(-1, 1, 2)
    dst = np.asarray([k1[m.trainIdx].pt for m in good], dtype=np.float32).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, reproj_thresh)
    inliers = int(mask.sum()) if (H is not None and mask is not None) else 0
    if H is None or inliers < 12:
        return None, 0
    H_arr = np.asarray(H, dtype=np.float64)
    det = float(np.linalg.det(H_arr[:2, :2]))
    if not np.isfinite(det) or abs(det) < 1e-4 or abs(det) > 1e4:
        return None, 0
    return H_arr, inliers


def _warp_with_valid(
    test_gray: np.ndarray,
    H: np.ndarray,
    dsize: Tuple[int, int],
) -> Tuple[np.ndarray, np.ndarray]:
    """Warp test_gray by H and return (warped, valid_bool_mask) excluding replicated borders."""
    warped = cv2.warpPerspective(
        test_gray, H, dsize, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    ones = np.full(test_gray.shape, 255, dtype=np.uint8)
    valid_u8 = cv2.warpPerspective(
        ones, H, dsize, flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0
    )
    valid_u8 = cv2.erode(valid_u8, np.ones((7, 7), np.uint8))
    return warped, valid_u8 > 0


def _score_alignment(
    ref_gray: np.ndarray,
    warped_gray: np.ndarray,
    mask: Optional[np.ndarray] = None,
) -> float:
    if mask is not None and mask.any():
        return float(np.mean(np.asarray(cv2.absdiff(ref_gray[mask], warped_gray[mask]), dtype=np.float32)))
    return float(np.mean(np.asarray(cv2.absdiff(ref_gray, warped_gray), dtype=np.float32)))


def normalize_inspection_pair(
    ref_bgr: np.ndarray,
    test_bgr: np.ndarray,
    max_dim: int = 1800,
) -> Tuple[np.ndarray, np.ndarray, PreAlignMeta]:
    """Bring an arbitrary (ref, test) pair into the reference frame regardless of size/rotation/tilt.

    Returns ``(ref_gray, aligned_test_gray, PreAlignMeta)``.
    """
    orig_ref_size = (int(ref_bgr.shape[1]), int(ref_bgr.shape[0]))
    orig_test_size = (int(test_bgr.shape[1]), int(test_bgr.shape[0]))
    polarity = detect_copper_polarity(ref_bgr)

    # Downscale very large photos cleanly while preserving fine 100+ px^2 defects on 3000px boards
    rh, rw = ref_bgr.shape[:2]
    if max(rh, rw) > max_dim:
        sc = max_dim / float(max(rh, rw))
        new_ref = (int(round(rw * sc)), int(round(rh * sc)))
        ref_bgr = cv2.resize(ref_bgr, new_ref, interpolation=cv2.INTER_AREA)
        if orig_ref_size == orig_test_size:
            test_bgr = cv2.resize(test_bgr, new_ref, interpolation=cv2.INTER_AREA)
        rh, rw = ref_bgr.shape[:2]
    th, tw = test_bgr.shape[:2]
    if max(th, tw) > max_dim * 1.35:
        sc = (max_dim * 1.35) / float(max(th, tw))
        test_bgr = cv2.resize(test_bgr, (int(round(tw * sc)), int(round(th * sc))), interpolation=cv2.INTER_AREA)

    ref_gray, test_gray = _to_inspection_gray(ref_bgr, test_bgr)
    ref_size = (int(rw), int(rh))

    # Fast path: genuinely identical original dimensions and already closely aligned
    if orig_ref_size == orig_test_size and ref_gray.shape == test_gray.shape:
        mae_direct = _score_alignment(ref_gray, test_gray)
        if mae_direct < 8.0:
            test_out = _stabilize_continuous_tone(ref_gray, test_gray)
            return ref_gray, test_out, PreAlignMeta(
                method="direct",
                ref_size=ref_size,
                test_orig_size=orig_test_size,
                inliers=0,
                perspective_corrected=False,
                detected_polarity=polarity,
            )

    # Interior board mask if board sits on a uniform/gradient margin (e.g., KiCad 3D renders)
    q_ref = find_board_quad(ref_bgr)
    q_tst = find_board_quad(test_bgr)
    inside_mask: Optional[np.ndarray] = None
    board_mask_u8: Optional[np.ndarray] = None
    if q_ref is not None:
        bm = np.zeros((rh, rw), dtype=np.uint8)
        cv2.fillConvexPoly(bm, q_ref.astype(np.int32), 255)
        board_mask_u8 = cv2.erode(bm, np.ones((11, 11), np.uint8))
        inside_mask = board_mask_u8 > 0

    best_score = float("inf")
    best_warped: Optional[np.ndarray] = None
    best_valid: Optional[np.ndarray] = None
    best_method = "resize"
    best_inliers = 0
    best_persp = False

    # Candidate 1: direct SIFT + USAC_MAGSAC Homography (scale + rotation + perspective invariant)
    H_sift, inl = _sift_homography(ref_gray, test_gray)
    if H_sift is not None:
        w_sift, v_sift = _warp_with_valid(test_gray, H_sift, (rw, rh))
        eval_mask = (inside_mask & v_sift) if inside_mask is not None else v_sift
        if float(v_sift.mean()) >= 0.35:
            w_sift_norm = _match_illumination(ref_gray, w_sift, eval_mask)
            sc = _score_alignment(ref_gray, w_sift_norm, eval_mask)
            if sc < best_score:
                best_score = sc
                best_warped = w_sift_norm
                best_valid = v_sift
                best_method = "sift+homography"
                best_inliers = inl
                best_persp = True

    # Candidate 2: 4-corner board quad rectification across 4 orientations + post-SIFT refinement
    if q_ref is not None and q_tst is not None:
        quad_best: Optional[Tuple[float, np.ndarray, np.ndarray, str]] = None
        for shift in range(4):
            src_q = np.roll(q_tst, shift, axis=0)
            Hq = cv2.getPerspectiveTransform(src_q, q_ref)
            wq, vq = _warp_with_valid(test_gray, Hq, (rw, rh))
            eval_mask = (inside_mask & vq) if inside_mask is not None else vq
            wq_norm = _match_illumination(ref_gray, wq, eval_mask)
            sc = _score_alignment(ref_gray, wq_norm, eval_mask)
            if quad_best is None or sc < quad_best[0]:
                quad_best = (sc, wq_norm, vq, f"quad_rot{shift * 90}")
        if quad_best is not None:
            q_sc, q_img, q_val, q_name = quad_best
            H2, inl2 = _sift_homography(ref_gray, q_img, board_mask_u8, board_mask_u8, reproj_thresh=3.0)
            if H2 is not None and inl2 >= 16:
                q_ref2, v2 = _warp_with_valid(q_img, H2, (rw, rh))
                v_comb = q_val & v2
                eval_mask = (inside_mask & v_comb) if inside_mask is not None else v_comb
                q_ref2_norm = _match_illumination(ref_gray, q_ref2, eval_mask)
                sc2 = _score_alignment(ref_gray, q_ref2_norm, eval_mask)
                if sc2 < q_sc:
                    q_sc, q_img, q_val, q_name = sc2, q_ref2_norm, v_comb, q_name + "+sift"
            if q_sc < best_score:
                best_score = q_sc
                best_warped = q_img
                best_valid = q_val
                best_method = q_name
                best_inliers = inl2
                best_persp = True

    # Candidate 3: simple resize across 4 right-angle rotations (fallback when texture is sparse)
    for rot_name, rot_img in (
        ("resize_0", test_gray),
        ("resize_90", cv2.rotate(test_gray, cv2.ROTATE_90_CLOCKWISE)),
        ("resize_180", cv2.rotate(test_gray, cv2.ROTATE_180)),
        ("resize_270", cv2.rotate(test_gray, cv2.ROTATE_90_COUNTERCLOCKWISE)),
    ):
        rs = cv2.resize(rot_img, (rw, rh), interpolation=cv2.INTER_AREA)
        rs_norm = _match_illumination(ref_gray, rs, inside_mask)
        sc = _score_alignment(ref_gray, rs_norm, inside_mask)
        if sc < best_score:
            best_score = sc
            best_warped = rs_norm
            best_valid = None
            best_method = rot_name
            best_inliers = 0
            best_persp = False

    if best_warped is None:
        best_warped = cv2.resize(test_gray, (rw, rh), interpolation=cv2.INTER_AREA)

    # Mask out-of-FOV warped borders so BORDER_REPLICATE edges never create false corner defects
    if best_valid is not None:
        best_warped = best_warped.copy()
        best_warped[~best_valid] = ref_gray[~best_valid]

    # Flatten outer background margin outside the detected board quad onto the board's
    # substrate level so smooth backdrop gradients (e.g. KiCad 3D viewport grey) never
    # cross the Otsu threshold under sub-pixel alignment.
    if q_ref is not None and board_mask_u8 is not None and inside_mask is not None and inside_mask.any() and best_persp:
        outer = board_mask_u8 == 0
        in_vals = ref_gray[inside_mask]
        bg_val = int(np.percentile(in_vals, 10) if polarity == "bright" else np.percentile(in_vals, 90))
        ref_gray = ref_gray.copy()
        best_warped = best_warped.copy()
        ref_gray[outer] = bg_val
        best_warped[outer] = bg_val

    best_warped = _stabilize_continuous_tone(ref_gray, best_warped, inside_mask)

    return ref_gray, best_warped, PreAlignMeta(
        method=best_method,
        ref_size=ref_size,
        test_orig_size=orig_test_size,
        inliers=best_inliers,
        perspective_corrected=best_persp,
        detected_polarity=polarity,
    )


def prealign_meta_dict(meta: PreAlignMeta) -> Dict[str, Any]:
    return {
        "method": meta.method,
        "ref_size": list(meta.ref_size),
        "test_orig_size": list(meta.test_orig_size),
        "inliers": meta.inliers,
        "perspective_corrected": meta.perspective_corrected,
        "detected_polarity": meta.detected_polarity,
    }
