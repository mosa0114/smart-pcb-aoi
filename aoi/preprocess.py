"""Stage 2 - local contrast enhancement and edge-preserving denoising."""

from __future__ import annotations

import cv2
import numpy as np

from .settings import StationSettings


def preprocess(gray: np.ndarray, settings: StationSettings) -> np.ndarray:
    """CLAHE for local contrast, then bilateral filtering to flatten scan noise.

    Bilateral filtering preserves the sharp copper/substrate transitions that
    the difference stage depends on; a Gaussian blur would round the thin
    short-circuit links before segmentation.
    """
    clahe = cv2.createCLAHE(
        clipLimit=settings.clahe_clip,
        tileGridSize=(settings.clahe_grid, settings.clahe_grid),
    )
    eq = clahe.apply(gray)
    return cv2.bilateralFilter(
        eq,
        settings.bilateral_d,
        settings.bilateral_sigma_color,
        settings.bilateral_sigma_space,
    )
