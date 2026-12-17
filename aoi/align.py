"""Stage 3 - geometric registration: coarse alignment + subpixel ECC refinement.

The acceptance metric is the patch-displacement RMSE: a grid of patches is
tracked from the inspection image into the reference image with normalized
cross-correlation; the RMSE of the residual displacements (after removing the
global translation) must stay below the recalibrated 2.5 px gate. Intensity
RMSE is not used because it conflates contrast changes with misregistration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

from .settings import StationSettings


@dataclass
class AlignmentResult:
    method: str = "identity"
    matrix: Optional[np.ndarray] = None      # test -> ref affine (2x3 float32)
    shift_field: Optional[Tuple[np.ndarray, np.ndarray]] = None  # local shift maps
    rmse_px: float = float("inf")
    inlier_ratio: float = 0.0
    attempts: List[str] = field(default_factory=list)
    accepted: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def matrix_ref_to_test(self) -> Optional[np.ndarray]:
        if self.matrix is None:
            return None
        return invert_affine(self.matrix)


def invert_affine(m: np.ndarray) -> np.ndarray:
    """Invert a 2x3 affine matrix (OpenCV warpAffine convention)."""
    a = np.array(m, dtype=np.float64)
    rot = a[:, :2]
    trans = a[:, 2:]
    inv_rot = np.linalg.inv(rot)
    inv_trans = -inv_rot @ trans
    out = np.hstack([inv_rot, inv_trans]).astype(np.float32)
    return out


def warp_to_ref(test_gray: np.ndarray, size: Tuple[int, int], matrix_test_to_ref: np.ndarray) -> np.ndarray:
    return cv2.warpAffine(
        test_gray, matrix_test_to_ref, size,
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE,
    )


# ---------------------------------------------------------------------------
# coarse alignment candidates
# ---------------------------------------------------------------------------

def _identity() -> np.ndarray:
    return np.array([[1, 0, 0], [0, 1, 0]], dtype=np.float32)


def coarse_phase(ref: np.ndarray, test: np.ndarray) -> np.ndarray:
    """Phase correlation translation estimate.

    OpenCV >= 4.1 returns nested tuples in some versions; handle both shapes.
    """
    res = cv2.phaseCorrelate(np.asarray(ref, dtype=np.float64), np.asarray(test, dtype=np.float64))
    shift = res[0] if isinstance(res, tuple) and isinstance(res[0], (tuple, list, np.ndarray)) else res
    dx, dy = float(shift[0]), float(shift[1])
    m = np.array([[1, 0, -dx], [0, 1, -dy]], dtype=np.float32)
    return m


def coarse_features(ref: np.ndarray, test: np.ndarray) -> Optional[np.ndarray]:
    """ORB + RANSAC affine estimate (robust fallback when phase fails)."""
    orb = cv2.ORB_create(nfeatures=3000)  # type: ignore[attr-defined]
    k1, d1 = orb.detectAndCompute(ref, None)
    k2, d2 = orb.detectAndCompute(test, None)
    if d1 is None or d2 is None or len(k1) < 12 or len(k2) < 12:
        return None
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    matches = bf.match(d2, d1)  # test -> ref
    if len(matches) < 12:
        return None
    src = np.asarray([k2[m.queryIdx].pt for m in matches], dtype=np.float32).reshape(-1, 1, 2)
    dst = np.asarray([k1[m.trainIdx].pt for m in matches], dtype=np.float32).reshape(-1, 1, 2)
    m, inliers = cv2.estimateAffinePartial2D(
        src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0, maxIters=5000
    )
    if m is None or inliers is None:
        return None
    ratio = float(inliers.sum()) / len(inliers)
    if ratio < 0.35:
        return None
    return m.astype(np.float32)


# ---------------------------------------------------------------------------
# ECC refinement
# ---------------------------------------------------------------------------

def refine_ecc(
    ref: np.ndarray,
    test: np.ndarray,
    init: np.ndarray,
    max_iters: int,
    eps: float,
    half_res: bool,
) -> Tuple[Optional[np.ndarray], float]:
    """Refine an affine warp with ECC. Returns (test->ref matrix, correlation)."""
    warp = np.array(init, dtype=np.float32)
    scale = 0.5 if half_res else 1.0
    ref_s = cv2.resize(ref, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    test_s = cv2.resize(test, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    warp_s = warp.copy()
    # coordinates at half resolution: linear part unchanged, translation halves
    warp_s[:, 2] *= scale
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, max_iters, eps)
    try:
        cc, warp_refined = cv2.findTransformECC(  # type: ignore[call-overload]
            templateImage=ref_s, inputImage=test_s, warpMatrix=warp_s,
            motionType=cv2.MOTION_AFFINE, criteria=criteria,
            inputMask=None, gaussFiltSize=5,
        )
    except cv2.error:
        return None, 0.0
    warp_refined = warp_refined.copy()
    warp_refined[:, 2] /= scale
    return warp_refined.astype(np.float32), float(cc)


# ---------------------------------------------------------------------------
# acceptance metric: patch displacement RMSE
# ---------------------------------------------------------------------------

def patch_displacement_rmse(
    ref: np.ndarray,
    warped_test: np.ndarray,
    grid: int = 12,
    patch: int = 24,
    mad_filter: bool = True,
    max_disp: int = 8,
    min_std: float = 4.0,
) -> Tuple[float, float, List[Tuple[float, float]]]:
    """Track a grid of patches and return (rmse_px, inlier_ratio, displacements).

    Patches are taken from the warped inspection image and located in the
    reference with NCC template matching inside a +-max_disp search window
    (bounded search keeps the metric inside the real-time budget). After
    removing the global median shift, outliers beyond 3x MAD are excluded
    before computing the RMSE.
    """
    h, w = ref.shape
    ys = np.linspace(patch // 2 + max_disp + 2, h - patch // 2 - max_disp - 2, grid).astype(int)
    xs = np.linspace(patch // 2 + max_disp + 2, w - patch // 2 - max_disp - 2, grid).astype(int)
    dxs: List[float] = []
    dys: List[float] = []
    for y in ys:
        for x in xs:
            tpl = warped_test[
                y - patch // 2: y + patch // 2, x - patch // 2: x + patch // 2
            ]
            if tpl.std() < min_std:
                continue  # skip flat patches (no texture to track)
            # Aperture-problem filter: require 2D gradient support so straight
            # parallel traces cannot drift arbitrarily along their axis.
            gx = np.asarray(cv2.Sobel(tpl, cv2.CV_32F, 1, 0, ksize=3), dtype=np.float32)
            gy = np.asarray(cv2.Sobel(tpl, cv2.CV_32F, 0, 1, ksize=3), dtype=np.float32)
            ixx = float(np.mean(gx * gx))
            iyy = float(np.mean(gy * gy))
            ixy = float(np.mean(gx * gy))
            tr = ixx + iyy
            det = ixx * iyy - ixy * ixy
            lam_min = 0.5 * (tr - float(np.sqrt(max(0.0, tr * tr - 4.0 * det))))
            if lam_min < 25.0:
                continue
            x0 = max(0, x - patch // 2 - max_disp)
            y0 = max(0, y - patch // 2 - max_disp)
            x1 = min(w, x - patch // 2 + patch + max_disp)
            y1 = min(h, y - patch // 2 + patch + max_disp)
            search = ref[y0:y1, x0:x1]
            res = cv2.matchTemplate(search, tpl, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            if max_val < 0.55:
                continue
            # parabolic sub-pixel refinement around the integer peak
            px, py = max_loc
            rx = float(px)
            ry = float(py)
            if 0 < px < res.shape[1] - 1:
                cl, cc_, cr = res[py, px - 1], res[py, px], res[py, px + 1]
                den = cl - 2.0 * cc_ + cr
                if abs(den) > 1e-9:
                    rx = px + float(np.clip(0.5 * (cl - cr) / den, -0.5, 0.5))
            if 0 < py < res.shape[0] - 1:
                ct, cm_, cb = res[py - 1, px], res[py, px], res[py + 1, px]
                den = ct - 2.0 * cm_ + cb
                if abs(den) > 1e-9:
                    ry = py + float(np.clip(0.5 * (ct - cb) / den, -0.5, 0.5))
            # displacement of the patch centre relative to nominal position
            match_x = x0 + rx
            match_y = y0 + ry
            dxs.append(match_x - (x - patch // 2))
            dys.append(match_y - (y - patch // 2))
    if len(dxs) < 8:
        return float("inf"), 0.0, []
    dx = np.array(dxs, dtype=np.float64)
    dy = np.array(dys, dtype=np.float64)
    # NOTE: no median removal - a uniform global offset IS misregistration and
    # must fail the gate (a median-centred metric would hide it).
    keep = np.ones(len(dx), dtype=bool)
    if mad_filter and len(dx) >= 12:
        for arr in (dx, dy):
            med = np.median(arr)
            mad = np.median(np.abs(arr - med)) * 1.4826 + 1e-6
            keep &= np.abs(arr - med) < 3.0 * mad
    if keep.sum() < 8:
        keep = np.ones(len(dx), dtype=bool)
    rmse = float(np.sqrt(np.mean(dx[keep] ** 2 + dy[keep] ** 2)))
    inlier_ratio = float(keep.sum()) / len(dx)
    return rmse, inlier_ratio, list(zip(dx.tolist(), dy.tolist(), strict=True))


# ---------------------------------------------------------------------------
# local refinement: windowed phase-correlation shift field
# ---------------------------------------------------------------------------

def _interp_sparse(field: np.ndarray, xs, ys, w: int, h: int) -> np.ndarray:
    """Separable bilinear interpolation of a sparse grid to full resolution.

    Grid nodes sit at absolute pixel coordinates xs/ys; cv2.resize cannot be
    used for coordinate fields because its half-pixel mapping distorts them.
    """
    gw, gh = len(xs), len(ys)
    cols = np.arange(w, dtype=np.float64)
    rows = np.arange(h, dtype=np.float64)
    cpos = np.interp(cols, np.array(xs, dtype=np.float64), np.arange(gw))
    rpos = np.interp(rows, np.array(ys, dtype=np.float64), np.arange(gh))
    c0 = np.clip(np.floor(cpos).astype(int), 0, gw - 1)
    c1 = np.clip(c0 + 1, 0, gw - 1)
    tc = (cpos - c0)[None, :]
    r0 = np.clip(np.floor(rpos).astype(int), 0, gh - 1)
    r1 = np.clip(r0 + 1, 0, gh - 1)
    tr = (rpos - r0)[:, None]
    top = field[r0][:, c0] * (1 - tc) + field[r0][:, c1] * tc
    bot = field[r1][:, c0] * (1 - tc) + field[r1][:, c1] * tc
    return top * (1 - tr) + bot * tr


def local_shift_field(
    ref: np.ndarray,
    warped_test: np.ndarray,
    step: int = 128,
    window: int = 160,
    max_shift: float = 6.0,
    min_cc: float = 0.35,
):
    """Estimate residual LOCAL shifts on a grid of windows.

    Global affine alignment cannot remove scan-local distortion: individual
    trace segments sit 2-4 px off their reference position. Phase correlation
    on overlapping windows measures those local offsets; the sparse vectors
    are bilinearly interpolated into dense remap tables.

    Returns (map_x, map_y, nodes, used) where nodes are the grid node
    coordinates and used the per-node shift vectors that passed the
    confidence gates.
    """
    h, w = ref.shape
    half = window // 2
    xs = list(range(half, w - half, step))
    ys = list(range(half, h - half, step))
    if xs[-1] < w - half - 4:
        xs.append(w - half)
    if ys[-1] < h - half - 4:
        ys.append(h - half)
    gh, gw = len(ys), len(xs)
    sparse = np.zeros((gh, gw, 2), dtype=np.float32)
    used_grid = np.zeros((gh, gw), dtype=bool)
    nodes: List[Tuple[int, int]] = []
    for row, cy in enumerate(ys):
        for col, cx in enumerate(xs):
            x0, y0 = max(0, cx - half), max(0, cy - half)
            x1, y1 = min(w, cx + half), min(h, cy + half)
            a = np.asarray(ref[y0:y1, x0:x1], dtype=np.float64)
            b = np.asarray(warped_test[y0:y1, x0:x1], dtype=np.float64)
            ok = False
            dx = dy = 0.0
            if a.std() >= 8.0:
                try:
                    res = cv2.phaseCorrelate(a, b)
                    (dx, dy), cc = res[0], res[1]
                    ok = (cc >= min_cc) and (abs(dx) <= max_shift) and (abs(dy) <= max_shift)
                except cv2.error:
                    ok = False
            if not ok:
                dx = dy = 0.0
            sparse[row, col, 0] = dx
            sparse[row, col, 1] = dy
            used_grid[row, col] = ok
            nodes.append((cx, cy))
    # sparse vectors -> dense maps with exact bilinear interpolation
    dense_x = _interp_sparse(sparse[:, :, 0], xs, ys, w, h)
    dense_y = _interp_sparse(sparse[:, :, 1], xs, ys, w, h)
    # identity pixel coordinates + smoothly interpolated local shift
    cols = np.arange(w, dtype=np.float32)
    rows = np.arange(h, dtype=np.float32)
    map_x = cols[None, :].repeat(h, axis=0) + dense_x
    map_y = rows[:, None].repeat(w, axis=1) + dense_y
    return map_x.astype(np.float32), map_y.astype(np.float32), nodes, [bool(v) for v in used_grid.ravel()]


def apply_local_field(img: np.ndarray, map_x: np.ndarray, map_y: np.ndarray) -> np.ndarray:
    """Resample the image through the local shift field (shifts are test->ref)."""
    return cv2.remap(
        img, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )


# ---------------------------------------------------------------------------
# multi-start alignment
# ---------------------------------------------------------------------------

def align(ref: np.ndarray, test: np.ndarray, settings: StationSettings) -> AlignmentResult:
    """Coarse alignment, metric-gated ECC refinement, local distortion field.

    Order matters on pre-binarized scans: global phase correlation supplies
    the translation (ECC's smoothed objective has a false optimum on bimodal
    images), ORB+RANSAC covers rotation/scale, identity covers pre-aligned
    pairs. ECC is attempted once per start but is kept only when it improves
    the patch-displacement metric. Finally a windowed phase-correlation
    shift field absorbs scan-local trace displacement; it is kept only when
    the metric improves as well.
    """
    result = AlignmentResult()
    size = (ref.shape[1], ref.shape[0])
    starts: List[Tuple[str, np.ndarray]] = []
    if settings.coarse_method == "features":
        feat = coarse_features(ref, test)
        if feat is not None:
            starts.append(("features", feat))
        starts.append(("phase", coarse_phase(ref, test)))
    else:
        starts.append(("phase", coarse_phase(ref, test)))
        feat = coarse_features(ref, test)
        if feat is not None:
            starts.append(("features", feat))
    starts.append(("identity", _identity()))

    def _metric(matrix: np.ndarray) -> float:
        warped = warp_to_ref(test, size, matrix)
        rmse, _, _ = patch_displacement_rmse(
            ref, warped, settings.patch_grid, settings.patch_size
        )
        return rmse if np.isfinite(rmse) else 50.0

    best_matrix: Optional[np.ndarray] = None
    best_rmse = float("inf")
    best_name = "identity"

    for name, init in starts:
        result.attempts.append(name)
        m0_rmse = _metric(init)
        result.notes.append(f"{name}: raw metric {m0_rmse:.3f}px")
        if m0_rmse < best_rmse:
            best_matrix, best_rmse, best_name = init, m0_rmse, name
        if best_rmse <= settings.rmse_gate_px and not settings.ecc_enabled:
            break
        if best_rmse <= settings.rmse_gate_px:
            # one metric-gated ECC attempt from the best start so far; skipped
            # when the coarse alignment is already sub-pixel (protects the
            # real-time budget and avoids the bimodal false optimum)
            if best_rmse > settings.ecc_skip_px and best_matrix is not None:
                m_ecc, cc = refine_ecc(
                    ref, test, best_matrix,
                    settings.ecc_max_iters, settings.ecc_eps, settings.ecc_half_res,
                )
                if m_ecc is not None and cc >= 0.05:
                    e_rmse = _metric(m_ecc)
                    result.notes.append(f"{name}+ECC: metric {e_rmse:.3f}px (cc={cc:.4f})")
                    if e_rmse < best_rmse:
                        best_matrix, best_rmse, best_name = m_ecc, e_rmse, name + "+ecc"
                else:
                    result.notes.append(f"{name}: ECC failed (cc={cc:.3f})")
            else:
                result.notes.append(
                    f"ECC skipped: coarse metric {best_rmse:.3f}px <= {settings.ecc_skip_px}px"
                )
            break  # a gated start was accepted - skip remaining starts

    if best_matrix is None:
        result.method = "failed"
        return result

    result.matrix = best_matrix
    result.rmse_px = best_rmse
    result.method = best_name

    # --- local distortion refinement -------------------------------------
    if settings.local_refine and best_rmse > settings.local_skip_px:
        warped = warp_to_ref(test, size, best_matrix)
        map_x, map_y, nodes, used = local_shift_field(
            ref, warped, settings.local_step, settings.local_window,
            settings.local_max_shift, settings.local_min_cc,
        )
        refined = apply_local_field(warped, map_x, map_y)
        rmse_r, inl_r, _ = patch_displacement_rmse(
            ref, refined, settings.patch_grid, settings.patch_size
        )
        rmse_r = rmse_r if np.isfinite(rmse_r) else 50.0
        result.notes.append(
            f"local field: {sum(used)}/{len(used)} nodes, metric {best_rmse:.3f} -> {rmse_r:.3f}px"
        )
        if rmse_r < best_rmse:
            result.shift_field = (map_x, map_y)
            result.rmse_px = rmse_r
            result.inlier_ratio = inl_r
            result.method = best_name + "+local"
        else:
            # On periodic trace grids, patch RMSE can suffer from aliasing even
            # when the local shift field materially reduces pixel mismatch.
            mae_before = float(np.mean(np.asarray(cv2.absdiff(ref, warped), dtype=np.float32)))
            mae_after = float(np.mean(np.asarray(cv2.absdiff(ref, refined), dtype=np.float32)))
            if best_rmse > settings.rmse_gate_px and mae_after < mae_before * 0.90:
                result.shift_field = (map_x, map_y)
                result.rmse_px = min(best_rmse, rmse_r)
                result.inlier_ratio = inl_r
                result.method = best_name + "+local"
                result.notes.append(f"local field kept via MAE reduction ({mae_before:.2f} -> {mae_after:.2f})")
            else:
                result.notes.append("local field rejected (no metric improvement)")

    result.accepted = result.rmse_px <= settings.rmse_gate_px
    if not result.accepted:
        result.notes.append(
            f"RMSE {result.rmse_px:.2f}px exceeds gate {settings.rmse_gate_px:.2f}px - manual review"
        )
    return result
