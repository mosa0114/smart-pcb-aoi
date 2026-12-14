"""Regression test: the 44000012 case study must reproduce published results."""

import os
import sys

import cv2
import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

from aoi.pipeline import run_inspection  # noqa: E402
from aoi.register import build_register, order_register  # noqa: E402
from aoi.settings import StationSettings  # noqa: E402
from aoi.validation_match import greedy_match  # noqa: E402

CASE_DIR = os.path.join(ROOT, "data", "case44000012")
ANN = os.path.join(ROOT, "data", "DeepPCB-master", "PCBData", "group44000", "44000_not", "44000012.txt")

pytestmark = pytest.mark.skipif(
    not (os.path.exists(os.path.join(CASE_DIR, "44000012_temp.jpg")) and os.path.exists(ANN)),
    reason="case study data not present",
)


@pytest.fixture(scope="module")
def case_result():
    ref = cv2.imread(os.path.join(CASE_DIR, "44000012_temp.jpg"), cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(os.path.join(CASE_DIR, "44000012_test.jpg"), cv2.IMREAD_GRAYSCALE)
    settings = StationSettings()
    return run_inspection(ref, test, settings), settings


def _gt():
    boxes, classes = [], []
    with open(ANN) as fh:
        for line in fh:
            p = line.split()
            if len(p) != 5:
                continue
            x1, y1, x2, y2, t = map(int, p)
            boxes.append((x1, y1, x2 - x1, y2 - y1))
            classes.append(t)
    return boxes, classes


def test_case_study_ten_for_ten(case_result):
    result, _ = case_result
    assert result.ok
    ordered = order_register(result.detections)
    gt_boxes, gt_classes = _gt()
    matches, un_d, un_g = greedy_match(
        [d.bbox for d in ordered], gt_boxes, 0.5, True,
        [d.class_id for d in ordered], gt_classes,
    )
    assert len(matches) == 10
    assert len(un_d) == 0
    assert len(un_g) == 0


def test_case_study_mean_iou(case_result):
    result, _ = case_result
    ordered = order_register(result.detections)
    gt_boxes, gt_classes = _gt()
    matches, _, _ = greedy_match(
        [d.bbox for d in ordered], gt_boxes, 0.5, True,
        [d.class_id for d in ordered], gt_classes,
    )
    mean_iou = float(np.mean([v for _, _, v in matches]))
    assert mean_iou >= 0.70  # published: 0.7087


def test_case_study_processing_time(case_result):
    _, settings = case_result
    ref = cv2.imread(os.path.join(CASE_DIR, "44000012_temp.jpg"), cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(os.path.join(CASE_DIR, "44000012_test.jpg"), cv2.IMREAD_GRAYSCALE)
    # Warm-up eliminates one-time OpenCV thread-pool/kernel initialization jitter
    run_inspection(ref, test, settings)
    times = [run_inspection(ref, test, settings).total_ms for _ in range(5)]
    median_ms = float(np.median(times))
    assert median_ms < 200.0, f"median warm processing time {median_ms:.1f} ms >= 200 ms ({times})"


def test_case_study_decision_fail_with_two_opens_two_shorts(case_result):
    result, _ = case_result
    labels = sorted(d.label for d in result.detections)
    assert labels == ["mousebite", "mousebite", "open", "open", "pinhole",
                      "short", "short", "spur", "spur", "spurious_copper"]
    assert result.decision.disposition == "FAIL"
    assert result.decision.critical_count == 4
    assert result.decision.warning_count == 4
    assert result.decision.minor_count == 2


def test_register_positions_and_areas(case_result):
    result, _ = case_result
    register = build_register(result.detections)
    by_pos = {(round(r.x_mm, 1), round(r.y_mm, 1)): r for r in register}
    # published register entries
    expected = {
        (18.1, 25.1): "open",
        (20.6, 10.9): "short",
        (21.5, 13.9): "open",
        (28.5, 18.5): "short",
        (15.9, 16.1): "mousebite",
        (21.1, 24.0): "spur",
        (24.2, 29.2): "spur",
        (26.6, 19.8): "mousebite",
        (12.2, 27.8): "spurious_copper",
        (29.6, 29.5): "pinhole",
    }
    for pos, label in expected.items():
        assert pos in by_pos, f"missing register entry at {pos}"
        assert by_pos[pos].defect == label
    # minimum catalogued defect: 0.060 mm^2 mouse bite
    areas = [r.area_mm2 for r in register]
    assert min(areas) == pytest.approx(0.060, abs=0.01)


def test_signoff_notice_present(case_result):
    result, _ = case_result
    assert result.decision.signoff_required
    assert "decision support" in result.decision.notice.lower()
