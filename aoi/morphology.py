"""Stage 6 - morphological filtering of the difference masks.

Opening (3 px) suppresses thin registration slivers along intact edges;
closing (5 px) consolidates fragments of the same defect; the area filter
(catalogued minimum 24 px^2 at the 20 px/mm display scale, equivalent to
0.060 mm^2) removes residual speckle.

Element sizes are station-calibrated: a narrower opening would keep edge
noise, a wider one can erase thin short-circuit links (the 44000012 bridge is
3 px thick and survives the 3 px opening exactly).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .difference import DifferenceMasks
from .settings import StationSettings


def _kernel(size: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


@dataclass
class FilteredDifference:
    masks: DifferenceMasks
    removed_speckle_px: int


def filter_difference(
    diff: DifferenceMasks,
    settings: StationSettings,
) -> FilteredDifference:
    def clean(mask: np.ndarray) -> np.ndarray:
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _kernel(settings.opening_px))
        closed = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, _kernel(settings.closing_px))
        return closed

    missing = clean(diff.missing)
    extra = clean(diff.extra)

    min_area = settings.min_area_px
    max_area = settings.max_area_px
    removed = 0
    for name in ("missing", "extra"):
        mask = missing if name == "missing" else extra
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        keep = np.zeros_like(mask)
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if min_area <= area <= max_area:
                keep[labels == i] = 255
            else:
                removed += area
        if name == "missing":
            missing = keep
        else:
            extra = keep

    return FilteredDifference(
        masks=DifferenceMasks(missing=missing, extra=extra),
        removed_speckle_px=removed,
    )
