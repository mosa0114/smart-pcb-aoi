"""Station settings with JSON persistence and overlay patches.

All tuned values live here so the pipeline is reproducible and the
dashboard can display the exact configuration used for a run.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Dict

PLATFORM_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("AOI_DATA_DIR", os.path.join(PLATFORM_ROOT, "data"))
SETTINGS_PATH = os.path.join(DATA_DIR, "station_settings.json")


@dataclass
class StationSettings:
    """Inspection station configuration.

    Values follow the calibration decisions recorded during the
    DeepPCB validation campaign (see docs/calibration.md).
    """

    # --- registration -------------------------------------------------
    coarse_method: str = "phase"          # phase | features | fiducials
    ecc_enabled: bool = True
    ecc_max_iters: int = 60
    ecc_eps: float = 1e-7
    ecc_half_res: bool = True             # ECC at half resolution for speed
    rmse_gate_px: float = 2.5             # patch-displacement RMSE gate (recalibrated)
    rmse_reject_px: float = 25.0          # hard reject: unusable registration
    patch_grid: int = 12                  # NCC patch displacement grid (grid x grid)
    patch_size: int = 24

    # --- local distortion refinement -----------------------------------
    local_refine: bool = True             # windowed phase-correlation shift field
    local_step: int = 128                 # field node spacing (px)
    local_window: int = 160               # correlation window size (px)
    local_max_shift: float = 6.0          # reject node shifts beyond this
    local_min_cc: float = 0.35            # minimum window correlation peak
    ecc_skip_px: float = 1.0              # skip ECC below this residual (bimodal scans degrade)
    local_skip_px: float = 1.0            # skip local field below this residual

    # --- preprocessing ------------------------------------------------
    clahe_clip: float = 2.0
    clahe_grid: int = 8
    bilateral_d: int = 5
    bilateral_sigma_color: int = 40
    bilateral_sigma_space: int = 40

    # --- segmentation -------------------------------------------------
    segmentation_method: str = "otsu"     # otsu (binarized scans) | adaptive (live cameras)
    adaptive_block: int = 31
    adaptive_c: int = 8
    border_exclude_px: int = 4            # exclude warp-border slivers (px)
    copper_is_dark: bool = True           # True for DeepPCB dark-copper scans; False for bright/yellow copper renders

    # --- morphology / candidates --------------------------------------
    opening_px: int = 3
    closing_px: int = 5
    min_area_px: int = 24                 # calibrated minimum candidate area
    max_area_px: int = 6000

    # --- classification ------------------------------------------------
    count_window_margin_px: int = 20      # inspection window margin for topology counts
    neck_opening_px: int = 2              # neck-opening test radius (open recovery)
    neck_max_px: int = 3                  # neck <= this -> broken
    ring_dilate_px: int = 4               # pinhole surround test
    spur_touch_px: int = 2                # adjacency test radius

    # --- board coordinates ---------------------------------------------
    scale_px_per_mm: float = 20.0         # display scale (DeepPCB scan ~48 px/mm)
    origin_u_px: float = 0.0              # lower-left origin of the 640x640 frame
    origin_v_px: float = 640.0
    image_width: int = 640
    image_height: int = 640
    marking_margin_px: int = 10           # marked defect zone margin: 0.50 mm at 20 px/mm (calibrated)

    # --- decision -------------------------------------------------------
    fail_on_critical: bool = True
    fail_on_warning_count: int = 3        # FAIL if >= this many warnings
    ipc_class: str = "IPC-A-600 Class 2"
    require_human_signoff: bool = True

    # --- paths ------------------------------------------------------------
    data_dir: str = field(default_factory=lambda: DATA_DIR)
    output_dir: str = field(default_factory=lambda: os.path.join(DATA_DIR, "runs"))

    # ---------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def overlay(self, patch: Dict[str, Any]) -> "StationSettings":
        """Return a copy with run-specific overrides applied and type-checked."""
        if patch is None:
            return replace(self)
        if not isinstance(patch, dict):
            raise ValueError("settings patch must be a JSON object")
        by_name = {f.name: f for f in fields(self)}
        clean: Dict[str, Any] = {}
        for k, v in patch.items():
            if k not in by_name:
                continue
            current = getattr(self, k)
            if isinstance(current, bool):
                if not isinstance(v, bool):
                    raise ValueError(f"setting '{k}' must be a boolean")
                clean[k] = v
            elif isinstance(current, int):
                if isinstance(v, bool) or not isinstance(v, int):
                    raise ValueError(f"setting '{k}' must be an integer")
                clean[k] = v
            elif isinstance(current, float):
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    raise ValueError(f"setting '{k}' must be a number")
                clean[k] = float(v)
            elif isinstance(current, str):
                if not isinstance(v, str):
                    raise ValueError(f"setting '{k}' must be a string")
                clean[k] = v
            else:
                clean[k] = v
        updated = replace(self, **clean)
        updated.validate()
        return updated

    def validate(self) -> None:
        """Validate domain constraints for station settings."""
        if self.coarse_method not in {"phase", "features", "fiducials"}:
            raise ValueError(f"invalid coarse_method: {self.coarse_method!r}")
        if self.segmentation_method not in {"otsu", "adaptive"}:
            raise ValueError(f"invalid segmentation_method: {self.segmentation_method!r}")
        if self.adaptive_block < 3 or self.adaptive_block % 2 == 0:
            raise ValueError("adaptive_block must be an odd integer >= 3")
        if self.border_exclude_px < 0:
            raise ValueError("border_exclude_px must be >= 0")
        if self.opening_px < 1 or self.closing_px < 1:
            raise ValueError("opening_px and closing_px must be >= 1")
        if self.min_area_px < 1 or self.max_area_px < self.min_area_px:
            raise ValueError("min_area_px must be >= 1 and <= max_area_px")
        if self.scale_px_per_mm <= 0:
            raise ValueError("scale_px_per_mm must be > 0")
        if self.rmse_gate_px <= 0 or self.rmse_reject_px <= 0:
            raise ValueError("rmse_gate_px and rmse_reject_px must be > 0")
        if self.fail_on_warning_count < 1:
            raise ValueError("fail_on_warning_count must be >= 1")

    def save(self, path: str | None = None) -> str:
        self.validate()
        path = path or SETTINGS_PATH
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)
        return path

    @classmethod
    def load(cls, path: str | None = None) -> "StationSettings":
        path = path or SETTINGS_PATH
        base = cls()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            base = base.overlay(data)
        return base


DEFAULT_SETTINGS = StationSettings()
