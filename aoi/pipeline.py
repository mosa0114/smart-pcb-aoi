"""Pipeline orchestrator: ten stages from golden reference to board decision.

Every stage is timed; a run returns the inspection record plus stage timing,
the classified defect register and the board decision with the mandatory
human sign-off notice.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .align import AlignmentResult, align, apply_local_field, warp_to_ref
from .classify import Candidate, Detection, build_detection, classify_candidates
from .decision import BoardDecision, decide
from .difference import directional_difference
from .morphology import filter_difference
from .preprocess import preprocess
from .register import RegisterRow, build_register
from .segment import segment_copper
from .settings import StationSettings
from .stages_render import render_stage_images


@dataclass
class StageTiming:
    name: str
    ms: float


@dataclass
class InspectionResult:
    ok: bool
    error: Optional[str]
    timings: List[StageTiming]
    total_ms: float
    alignment: AlignmentResult
    detections: List[Detection]
    candidates_rejected: int
    decision: BoardDecision
    register: List[RegisterRow]
    stage_images: Dict[str, str]
    masks: Dict[str, np.ndarray] = field(default_factory=dict, repr=False)
    images: Dict[str, np.ndarray] = field(default_factory=dict, repr=False)


def _extract_candidates(
    missing: np.ndarray, extra: np.ndarray
) -> Tuple[List[Candidate], int]:
    cands: List[Candidate] = []
    rejected = 0
    for kind, mask in (("missing", missing), ("extra", extra)):
        n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if area < 1:
                continue
            x, y, w, h = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                          int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]))
            cands.append(
                Candidate(
                    kind=kind,
                    bbox=(x, y, w, h),
                    area_px=area,
                    centroid=(float(centroids[i][0]), float(centroids[i][1])),
                )
            )
    return cands, rejected


def run_inspection(
    ref_gray: np.ndarray,
    test_gray: np.ndarray,
    settings: StationSettings,
    render_dir: Optional[str] = None,
) -> InspectionResult:
    t_total0 = time.perf_counter()
    timings: List[StageTiming] = []
    images: Dict[str, np.ndarray] = {}
    masks: Dict[str, np.ndarray] = {}

    def tick(name: str, t0: float) -> None:
        timings.append(StageTiming(name, (time.perf_counter() - t0) * 1000.0))

    # adapt frame dimensions to the actual input image
    img_h, img_w = ref_gray.shape[:2]
    eff_patch: Dict[str, object] = {}
    if img_w != settings.image_width or img_h != settings.image_height:
        eff_patch["image_width"] = int(img_w)
        eff_patch["image_height"] = int(img_h)
        if settings.origin_v_px == float(settings.image_height):
            eff_patch["origin_v_px"] = float(img_h)
    eff_settings = settings.overlay(eff_patch) if eff_patch else settings

    # stage 0/1 - inputs
    t0 = time.perf_counter()
    images["stage_0"] = ref_gray
    images["stage_1"] = test_gray
    tick("0-1 input", t0)

    # stage 2 - preprocessing
    t0 = time.perf_counter()
    ref_p = preprocess(ref_gray, eff_settings)
    test_p = preprocess(test_gray, eff_settings)
    images["stage_2"] = test_p
    tick("2 preprocess", t0)

    # stage 3 - registration
    t0 = time.perf_counter()
    alignment = align(ref_p, test_p, eff_settings)
    if alignment.matrix is not None:
        test_aligned = warp_to_ref(test_p, (ref_p.shape[1], ref_p.shape[0]), alignment.matrix)
        if alignment.shift_field is not None:
            test_aligned = apply_local_field(test_aligned, *alignment.shift_field)
    else:
        test_aligned = test_p.copy()
    images["stage_3"] = test_aligned
    tick("3 registration", t0)
    if not alignment.accepted and alignment.method == "failed":
        return InspectionResult(
            ok=False, error="registration failed - manual review required",
            timings=timings, total_ms=(time.perf_counter() - t_total0) * 1000.0,
            alignment=alignment, detections=[], candidates_rejected=0,
            decision=decide([], eff_settings), register=[], stage_images={}, masks={}, images={},
        )
    if not alignment.accepted:
        # Registration RMSE exceeded station gate: halt defect calls and request recapture/review.
        review_decision = BoardDecision(
            disposition="REVIEW",
            critical_count=0,
            warning_count=0,
            minor_count=0,
            severity_by_label={},
            reasons=[
                f"registration rejected (RMSE {alignment.rmse_px:.2f} px > gate "
                f"{eff_settings.rmse_gate_px:.2f} px) - recapture or manual review required"
            ],
            ipc_class=eff_settings.ipc_class,
            signoff_required=eff_settings.require_human_signoff,
        )
        zero_mask = np.zeros_like(ref_p, dtype=np.uint8)
        masks["ref"] = zero_mask
        masks["test"] = zero_mask
        masks["missing"] = zero_mask
        masks["extra"] = zero_mask
        stage_images: Dict[str, str] = {}
        if render_dir:
            stage_images = render_stage_images(
                images=images, masks=masks, alignment=alignment,
                candidates=[], detections=[],
                dist_tf=np.zeros_like(ref_p, dtype=np.float32),
                settings=eff_settings, out_dir=render_dir,
            )
        return InspectionResult(
            ok=True,
            error=None,
            timings=timings,
            total_ms=(time.perf_counter() - t_total0) * 1000.0,
            alignment=alignment,
            detections=[],
            candidates_rejected=0,
            decision=review_decision,
            register=[],
            stage_images=stage_images,
            masks=masks,
            images=images,
        )

    # stage 4 - segmentation
    t0 = time.perf_counter()
    ref_mask = segment_copper(ref_p, eff_settings)
    test_mask = segment_copper(test_aligned, eff_settings)
    masks["ref"], masks["test"] = ref_mask, test_mask
    tick("4 segmentation", t0)

    # stage 5 - directional differences
    t0 = time.perf_counter()
    diff = directional_difference(ref_mask, test_mask)
    tick("5 difference", t0)

    # stage 6 - morphological filtering
    t0 = time.perf_counter()
    filtered = filter_difference(diff, eff_settings)
    masks["missing"], masks["extra"] = filtered.masks.missing, filtered.masks.extra
    tick("6 morphology", t0)

    # stage 7 - classification (topology inside inspection windows)
    t0 = time.perf_counter()
    candidates, rejected = _extract_candidates(masks["missing"], masks["extra"])
    classified = classify_candidates(candidates, ref_mask, test_mask, eff_settings)
    detections = [build_detection(c, eff_settings, image_shape=(img_h, img_w)) for c in classified]
    dist_tf = cv2.distanceTransform((ref_mask > 0).astype(np.uint8), cv2.DIST_L2, 3)
    tick("7 classify", t0)

    # stage 8 - board coordinates are folded into each Detection
    # stage 9 - decision
    t0 = time.perf_counter()
    decision = decide(detections, eff_settings)
    register = build_register(detections)
    tick("9 decision", t0)

    total_ms = (time.perf_counter() - t_total0) * 1000.0

    stage_images = {}
    if render_dir:
        stage_images = render_stage_images(
            images=images, masks=masks, alignment=alignment,
            candidates=classified, detections=detections,
            dist_tf=dist_tf, settings=eff_settings, out_dir=render_dir,
        )

    return InspectionResult(
        ok=True,
        error=None,
        timings=timings,
        total_ms=total_ms,
        alignment=alignment,
        detections=detections,
        candidates_rejected=rejected,
        decision=decision,
        register=register,
        stage_images=stage_images,
        masks=masks,
        images=images,
    )
