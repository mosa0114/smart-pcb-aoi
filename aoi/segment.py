"""Stage 4 - copper segmentation into binary masks.

Otsu is the default for pre-binarized scan sources such as DeepPCB: adaptive
thresholding reconstructs scan-line texture inside large copper regions and
distorts the copper fraction. The adaptive method remains available for live
camera stations with uneven illumination.
"""

from __future__ import annotations

import cv2
import numpy as np

from .settings import StationSettings


def segment_copper(gray: np.ndarray, settings: StationSettings) -> np.ndarray:
    """Return a copper mask where copper = 255, substrate = 0."""
    dark_copper = bool(getattr(settings, "copper_is_dark", True))
    if settings.segmentation_method == "otsu":
        thr, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        copper = ((gray < thr) if dark_copper else (gray >= thr)).astype(np.uint8) * 255
    elif settings.segmentation_method == "adaptive":
        mode = cv2.THRESH_BINARY_INV if dark_copper else cv2.THRESH_BINARY
        ad = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            mode, settings.adaptive_block, settings.adaptive_c,
        )
        copper = np.asarray(ad, dtype=np.uint8)
    else:  # pragma: no cover - guarded by settings validation
        raise ValueError(f"unknown segmentation method: {settings.segmentation_method}")
    b = int(getattr(settings, "border_exclude_px", 0))
    if b > 0 and copper.shape[0] > 2 * b and copper.shape[1] > 2 * b:
        copper[:b, :] = 0
        copper[-b:, :] = 0
        copper[:, :b] = 0
        copper[:, -b:] = 0
    return copper
