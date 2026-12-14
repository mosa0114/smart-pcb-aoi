"""Stage 5 - directional copper differences.

missing copper  = G AND NOT T   (copper present only in the golden reference)
extra copper    = T AND NOT G   (copper present only in the inspection image)

Keeping the two masks separate preserves the direction of every change, which
the classifier needs to separate loss classes (open, mouse bite, pinhole)
from gain classes (short, spur, spurious copper).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class DifferenceMasks:
    missing: np.ndarray   # copper disappeared relative to reference
    extra: np.ndarray     # copper appeared relative to reference


def directional_difference(ref_mask: np.ndarray, test_mask: np.ndarray) -> DifferenceMasks:
    ref_b = ref_mask > 0
    test_b = test_mask > 0
    return DifferenceMasks(
        missing=(ref_b & ~test_b).astype(np.uint8) * 255,
        extra=(test_b & ~ref_b).astype(np.uint8) * 255,
    )
