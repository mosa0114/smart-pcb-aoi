# Phase 1 - Hardware Setup and Imaging Environment

The image-processing algorithms depend heavily on the captured image quality, so
the hardware setup is built and locked in **before** any software calibration.

## Camera

- High-resolution USB camera, 1080p or higher, with **manual focus** (disable
  autofocus: automatic refocusing between captures invalidates both alignment
  and scale). A USB digital microscope is an alternative for fine-pitch work.
- Mounted **perpendicular (90 degrees)** above the board. A tilted camera
  introduces perspective distortion that later complicates the geometric
  calibration (Phase 9).

## Lighting (the most important element)

- **White ring light with a diffuser** (thin white sheet or milky acrylic) to
  prevent direct specular glare on the copper surface.
- Glare is a common cause of false defects at the difference stage: a reflection
  that hides copper in the reference appears as copper loss in the inspection
  image. The Phase 12 field trial quantifies this with crossed polarising
  filters (before/after imaging).

## Mounting jig

- A simple corner jig on the workbench keeps the board in roughly the same
  position for every capture, which simplifies coarse alignment.
- **Matte black background** under and around the board: improves the contrast
  between the board edge and the background, enabling ROI detection.

## Capture discipline (implemented in scripts/golden_capture.py)

1. Settling delay after any mechanical motion (default 2 s).
2. Inter-frame motion check: consecutive frames are compared; if the mean
   absolute difference exceeds the threshold the capture is rejected.
3. Frame averaging (default 8 frames) to reduce sensor noise.
4. Lens undistortion is applied downstream via the checkerboard calibration
   record (scripts/calibrate_camera.py).

## This phase's output

Photos of the full setup plus an initial calibration file recording camera
resolution, lens-to-board distance, manual focus settings and lighting type.
**Any later change to these settings invalidates the px/mm scale calibration
(Phase 9) and forces recalibration.**
