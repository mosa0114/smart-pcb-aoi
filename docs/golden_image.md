# Phase 2 - Golden Image Preparation

The Golden Image is the reference against which every inspection image is
compared. Start with option one to validate the pipeline quickly, then move to
option two for scalability.

## Level one - captured golden image (fastest, most stable)

Capture an image of a **100% sound board** with the same camera, lighting and
jig used later for inspection, and adopt it as the Golden Image. Suitable for a
production line repeating a single design.

```bash
python3 scripts/golden_capture.py --camera 0 --design myboard --out-dir data/golden
```

The script implements the acquisition discipline: settling delay, inter-frame
motion check, frame averaging, manual-focus lock - and writes a metadata JSON
(design name, resolution, frames averaged, focus/lighting, px/mm scale if known).

## Level two - design-exported golden image (scalable)

Export the copper layer directly from the design software (KiCad / Altium) as a
high-resolution image at the **same resolution, orientation and scale** as the
captured image. A digital reference is free of imaging noise and is required
when the platform serves more than one board design.

## Golden tip - fiducial marks

Add **3 or 4 reference marks** (small fixed-position circles) at the board's
corners, or directly in the design file:

1. Phase 4 uses them for a pixel-accurate automatic initial alignment
   (`initial_method = "fiducials"`) before the ECC sub-pixel refinement.
2. Phase 9 uses them as independent calibration points for the px/mm scale and
   the origin position (scripts/calibrate_scale.py --method fiducials).

## This phase's output

One Golden Image per board design, at the same resolution, format and
orientation as the inspection image, with metadata: design name, creation date,
source, and the px/mm scale if known. The golden image and its metadata are
registered per station in `settings/stations/<station>.json`.
