"""Unit tests for pipeline modules."""

import os
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from aoi.align import (  # noqa: E402
    invert_affine, patch_displacement_rmse,
)
from aoi.classify import Candidate, classify_candidates  # noqa: E402
from aoi.coordinates import board_to_pixel, pixel_to_board  # noqa: E402
from aoi.difference import directional_difference  # noqa: E402
from aoi.decision import SEVERITY  # noqa: E402
from aoi.morphology import filter_difference  # noqa: E402
from aoi.preprocess import preprocess  # noqa: E402
from aoi.segment import segment_copper  # noqa: E402
from aoi.settings import StationSettings  # noqa: E402
from aoi.validation_match import greedy_match, iou  # noqa: E402


def _settings(**kw) -> StationSettings:
    return StationSettings().overlay(kw)


# ---------------------------------------------------------------- settings
def test_settings_overlay_and_roundtrip():
    s = _settings(min_area_px=99)
    assert s.min_area_px == 99
    d = s.to_dict()
    s2 = StationSettings().overlay(d)
    assert s2.min_area_px == 99
    # overlay silently drops unknown keys (dashboard may send extras)
    assert s.overlay({"unknown_key": 1}).min_area_px == s.min_area_px


def test_recalled_defaults_match_calibration():
    s = StationSettings()
    assert s.rmse_gate_px == 2.5
    assert s.segmentation_method == "otsu"
    assert s.min_area_px == 24
    assert s.neck_opening_px == 2
    assert s.count_window_margin_px == 20
    assert s.scale_px_per_mm == 20.0
    assert s.marking_margin_px == 10


# ------------------------------------------------------------- coordinates
def test_coordinate_transform_roundtrip():
    s = StationSettings()
    px = board_to_pixel(20.56, 10.90, s)
    assert px == pytest.approx((411.2, 422.0), abs=0.01)
    pt = pixel_to_board(411.2, 422.0, s)
    assert (pt.x_mm, pt.y_mm) == pytest.approx((20.56, 10.90), abs=1e-6)


def test_area_conversion():
    s = StationSettings()
    assert s.scale_px_per_mm**2 == 400.0
    # 24 px^2 minimum area == 0.060 mm^2
    assert 24 / 400 == pytest.approx(0.060)


# ------------------------------------------------------------- alignment
def test_invert_affine():
    m = np.array([[1, 0, 5], [0, 1, -3]], dtype=np.float32)
    inv = invert_affine(m)
    assert inv == pytest.approx(np.array([[1, 0, -5], [0, 1, 3]], np.float32), abs=1e-5)


def test_patch_metric_penalises_global_offset():
    rng = np.random.default_rng(7)
    base = cv2.GaussianBlur(rng.integers(0, 255, (160, 160), dtype=np.uint8).astype(np.uint8), (7, 7), 2)
    shifted = np.roll(base, 3, axis=1)
    rmse0, _, _ = patch_displacement_rmse(base, base, 8, 24)
    rmse3, _, _ = patch_displacement_rmse(base, shifted, 8, 24)
    assert rmse0 < 0.6
    assert rmse3 > 2.0  # global offset must NOT be median-cancelled away


def test_local_field_recovers_local_distortion():
    rng = np.random.default_rng(3)
    base = cv2.GaussianBlur(rng.integers(0, 255, (200, 200), dtype=np.uint8).astype(np.uint8), (7, 7), 2)
    test = base.copy()
    test[:, 100:] = np.roll(base[:, 100:], 3, axis=1)  # right half shifted +3 px
    map_x = np.tile(np.arange(200, dtype=np.float32), (200, 1))
    map_y = np.tile(np.arange(200, dtype=np.float32).reshape(200, 1), (1, 200))
    map_x[:, 100:] -= 3.0
    fixed = cv2.remap(test, map_x, map_y, interpolation=cv2.INTER_LINEAR)
    rmse_before, _, _ = patch_displacement_rmse(base, test, 8, 24)
    rmse_after, _, _ = patch_displacement_rmse(base, fixed, 8, 24)
    assert rmse_after < rmse_before


# ------------------------------------------------------- segmentation/diff
def test_otsu_segmentation_polarity():
    img = np.full((100, 100), 230, np.uint8)
    img[30:70, 30:70] = 30      # dark copper block
    img[:5, :] = 130            # mid-tone band forces an interior Otsu threshold
    mask = segment_copper(img, _settings())
    assert mask[50, 50] == 255  # copper -> white
    assert mask[10, 10] == 0    # substrate -> black


def test_directional_difference():
    ref = np.zeros((50, 50), np.uint8)
    ref[10:40, 5:25] = 255
    test = np.zeros((50, 50), np.uint8)
    test[10:40, 15:35] = 255
    d = directional_difference(ref, test)
    assert d.missing[20, 8] == 255   # only in ref
    assert d.extra[20, 30] == 255    # only in test
    assert d.missing[20, 20] == 0 and d.extra[20, 20] == 0


def test_morphology_removes_speckle_keeps_blob():
    s = _settings()
    missing = np.zeros((100, 100), np.uint8)
    missing[5:7, 5:60] = 255          # 2 px sliver: removed by opening 3
    missing[60:80, 60:80] = 255       # 400 px block: kept
    extra = np.zeros((100, 100), np.uint8)
    diff = directional_difference(missing, extra)
    f = filter_difference(diff, s)
    assert f.masks.missing[6, 30] == 0
    assert f.masks.missing[70, 70] == 255


# ------------------------------------------------------------ classification
def _win_masks():
    """Ref: one horizontal trace. Test: same trace split in the middle."""
    ref = np.zeros((60, 120), np.uint8)
    ref[25:35, 5:115] = 255
    test = ref.copy()
    test[25:35, 55:65] = 0  # gap -> open
    return ref, test


def test_open_by_window_topology():
    ref, test = _win_masks()
    s = _settings()
    cand = Candidate(kind="missing", bbox=(55, 25, 10, 10), area_px=100, centroid=(60.0, 30.0))
    out = classify_candidates([cand], ref, test, s)
    assert out[0].label == "open"
    assert out[0].ref_count == 1 and out[0].test_count == 2


def test_short_by_window_topology():
    ref, _ = _win_masks()
    # ref: two separate traces; test: bridge joins them
    ref2 = np.zeros((60, 120), np.uint8)
    ref2[15:25, 5:115] = 255
    ref2[40:50, 5:115] = 255
    test2 = ref2.copy()
    test2[25:40, 55:60] = 255  # vertical bridge
    s = _settings()
    cand = Candidate(kind="extra", bbox=(55, 25, 5, 15), area_px=75, centroid=(57.5, 32.5))
    out = classify_candidates([cand], ref2, test2, s)
    assert out[0].label == "short"
    assert out[0].ref_count == 2 and out[0].test_count == 1


def test_pinhole_ring_test():
    ref = np.zeros((80, 80), np.uint8)
    ref[20:60, 20:60] = 255
    test = ref.copy()
    test[38:42, 38:42] = 0  # interior hole
    s = _settings()
    cand = Candidate(kind="missing", bbox=(38, 38, 4, 4), area_px=16, centroid=(40.0, 40.0))
    # area below min_area (24) is filtered upstream; force through anyway
    s = s.overlay({"min_area_px": 1})
    out = classify_candidates([cand], ref, test, s)
    assert out[0].label == "pinhole"


def test_spurious_copper_isolated():
    ref = np.zeros((80, 80), np.uint8)
    test = ref.copy()
    test[30:45, 30:45] = 255  # isolated island
    s = _settings()
    cand = Candidate(kind="extra", bbox=(30, 30, 15, 15), area_px=225, centroid=(37.5, 37.5))
    out = classify_candidates([cand], ref, test, s)
    assert out[0].label == "spurious_copper"


def test_mousebite_edge_notch():
    ref = np.zeros((60, 120), np.uint8)
    ref[20:40, 5:115] = 255
    test = ref.copy()
    test[20:28, 50:58] = 0  # notch on the top edge, trace still connected
    s = _settings()
    cand = Candidate(kind="missing", bbox=(50, 20, 8, 8), area_px=64, centroid=(54.0, 24.0))
    out = classify_candidates([cand], ref, test, s)
    assert out[0].label == "mousebite"


# --------------------------------------------------------------- decision
def test_severity_catalogue():
    assert SEVERITY["open"] == "Critical" and SEVERITY["short"] == "Critical"
    assert SEVERITY["mousebite"] == "Warning" and SEVERITY["spur"] == "Warning"
    assert SEVERITY["spurious_copper"] == "Minor" and SEVERITY["pinhole"] == "Minor"


# ---------------------------------------------------------------- matching
def test_iou_and_greedy_matching():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 10, 10)) == 0.0
    assert iou((0, 0, 10, 10), (5, 0, 10, 10)) == pytest.approx(50 / 150)
    # two detections, one GT box: the higher-IoU detection wins
    m, ud, ug = greedy_match(
        [(0, 0, 10, 10), (1, 1, 10, 10)],
        [(0, 0, 10, 10)],
        0.5, False,
    )
    assert len(m) == 1 and len(ud) == 1 and len(ug) == 0
    assert m[0][0] == 0  # IoU 1.0 detection beats the 0.68 one


def test_class_aware_matching():
    m, ud, ug = greedy_match(
        [(0, 0, 10, 10)], [(0, 0, 10, 10)], 0.5, True, [1], [2]
    )
    assert len(m) == 0 and len(ud) == 1 and len(ug) == 1


# -------------------------------------------------------------- preprocess
def test_preprocess_preserves_thin_features():
    img = np.full((60, 60), 255, np.uint8)
    img[:, 28:31] = 10  # 3 px copper line
    out = preprocess(img, _settings())
    dark = (out < 128).any(axis=0)
    assert dark[28:31].all()
