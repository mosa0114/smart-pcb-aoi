# Calibration Procedures and Records

Every calibratable parameter lives in a station settings file
(`settings/stations/<station>.json`); nothing is hard-coded in the pipeline.
Calibration is per hardware station and must be repeated whenever the hardware
changes. Current DeepPCB demo-station calibration records:

## 1. px/mm scale (Phase 9 - critical)

**Never** assume the scale from the camera's nominal resolution or a display
convention. Measure it:

```bash
# known-length target (ruler bar / machined coupon)
python3 scripts/calibrate_scale.py --image capture.png --method target \
    --length-mm 50 --span 120 300 1080 300 --station station1

# fiducial marks with known board coordinates
python3 scripts/calibrate_scale.py --image capture.png --method fiducials \
    --fiducials-px 412.0 88.2 541.6 96.4 ... --fiducials-mm 20.6 4.4 27.1 4.8 ...
```

The record (scale, method, image, UTC timestamp, invalidation warning) is
written to `settings/calibration/<station>_scale.json` and referenced by the
station settings.

DeepPCB demo station: coordinates are **reported** at the project display scale
S = 20 px/mm (origin lower-left) to remain comparable with the case-study
register; the native scan resolution is ~48 px/mm per the DeepPCB authors.

## 2. Camera (lens undistortion, Phase 3 input)

```bash
python3 scripts/calibrate_camera.py --frames-dir frames/ --cols 9 --rows 6 --square-mm 3
```

Stores camera matrix + distortion coefficients + RMS reprojection error in
`settings/calibration/<station>_camera.json`; the pipeline applies undistortion
automatically when `preprocess.camera_matrix_path` points at the record.

## 3. Registration RMSE gate (Phase 4)

The specification starts the gate at 1.0 px and requires experimental
recalibration per rig. Measured on 30 DeepPCB training scans, the native
alignment residual has median 1.32 px / p90 2.18 px / max 2.50 px, so the demo
station sets `rmse_reject_threshold_px: 2.5`. Sanity checks that the gate still
rejects gross failures: a 15% scale error and 8-12 px shifts measure 4-48 px and
are rejected for recapture.

## 4. Morphology parameters (Phase 7 - the largest F1 lever)

```bash
python3 scripts/calibrate_morphology.py --n-pairs 40 \
    --opens 3 5 --closes 5 7 --min-areas 24 50 80 100 138
```

Runs (open, close, min-area) triples against a calibration split and maximises
Detection F1 at IoU 0.50. Result on 40 DeepPCB train pairs (3/5 kernels):
minimum area 50 px^2 is optimal (Detection F1 74.8%) vs 24 px^2 (71.2%) and
138 px^2 (52.5%). The deployed demo station keeps the published 24 px^2 to
retain the case-study sample's smallest mouse bite (0.060 mm^2); the sweep table
is stored at `results/morphology_sweep.csv` as calibration evidence.

## 5. Segmentation (Phase 5)

`method: otsu` for scan-sourced / already near-binarised imagery (the DeepPCB
station); `method: adaptive` (block 41, C 10) for raw camera stations with
illumination gradients. The polarity contract is fixed: copper = 255.

## 6. Decision rule (Phase 10)

`rule: fail_if_severity` with `fail_severity: Critical` is the default
(FAIL if at least one Critical defect is present). `rule: fail_if_count`
supports per-class count limits. The standard label (`IPC-A-600 Class 2` in the
demo) and the disclaimer text are settings, never hard-coded facts.
