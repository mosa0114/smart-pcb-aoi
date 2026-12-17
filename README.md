<div align="center">

# Smart PCB AOI Platform

**Deterministic Optical Metrology & Explainable Topological AI for KiCad, CNC-Milled, Bare-Copper & Commercial Solder-Mask PCBs**

[![Smart PCB AOI CI](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/ci.yml/badge.svg)](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/pages.yml/badge.svg)](https://mosa0114.github.io/smart-pcb-aoi/)
![Python 3.11-3.13](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![OpenCV 4.8+](https://img.shields.io/badge/Vision-OpenCV%204.8%2B-5C3EE8?logo=opencv&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js 16](https://img.shields.io/badge/Dashboard-Next.js%2016-000000?logo=nextdotjs&logoColor=white)

**[Live Web Platform (GitHub Pages)](https://mosa0114.github.io/smart-pcb-aoi/)** ·
**[Live Inspection Workbench](https://mosa0114.github.io/smart-pcb-aoi/inspect/)** ·
**[Interactive Case Study](https://mosa0114.github.io/smart-pcb-aoi/case-study/)** ·
**[Methodology & Ablation](https://mosa0114.github.io/smart-pcb-aoi/method/)** ·
**[Validation PDF Report](deliverables/Smart_PCB_AOI_Validation_Report.pdf)**

</div>

> **IPC-A-600 Class 2 Decision-Support Notice:** Smart PCB AOI is a **decision-support aid, not an independent acceptance authority**. It never releases or scraps a board autonomously; a qualified human inspector must review every flagged defect and sign off the final disposition against **IPC-A-600 Class 2**.

---

## Table of Contents

1. [Project Overview & Visual Proof](#1-project-overview--visual-proof)
2. [Why No Deep Learning? Classical CV + Explainable Symbolic/Topological AI](#2-why-no-deep-learning-classical-cv--explainable-symbolictopological-ai)
3. [End-to-End Methodology (Phase A Pre-Alignment + 10-Stage AOI Core)](#3-end-to-end-methodology-phase-a-pre-alignment--10-stage-aoi-core)
4. [Master Calibrated Parameter Specification (`StationSettings`)](#4-master-calibrated-parameter-specification-stationsettings)
5. [Deep Python Codebase Walkthrough (Module by Module)](#5-deep-python-codebase-walkthrough-module-by-module)
6. [FastAPI Security Hardening & Complete 18-Endpoint Reference](#6-fastapi-security-hardening--complete-18-endpoint-reference)
7. [Worked Case Study (`44000012`), 500-Image Ablation & 18 Real Copper Tests](#7-worked-case-study-44000012-500-image-ablation--18-real-copper-tests)
8. [Automated QA Harness (64 Tests, 87.33% Coverage) & CI/CD](#8-automated-qa-harness-64-tests-8733-coverage--cicd)
9. [Quickstart (Local, Docker, Dashboard & CNC Station)](#9-quickstart-local-docker-dashboard--cnc-station)
10. [Optical Operating Envelope, Limitations & Authoritative References](#10-optical-operating-envelope-limitations--authoritative-references)

---

## 1. Project Overview & Visual Proof

**Smart PCB AOI Platform (v3.0)** is an open-source, deterministic Automated Optical Inspection (AOI) platform engineered to detect and classify all six bare-board copper defect classes (**Open circuit, Short circuit, Mouse bite, Spur, Spurious copper, and Pinhole**) on **KiCad exports, CNC isolation-milled bare copper, chemically etched FR4, commercial green solder-mask boards (3000+ px), and DeepPCB scans** in **~55 ms on a standard CPU** — with **zero GPU training**, **zero SQLite writes in stateless live mode**, and **optional 2-page visual PDF certificates**.

| Aligned Detections (`Stage 9` — DeepPCB `44000012`, `10/10 TP`, `0 FP`) | Microscopic Zoom Gallery (`Figure 9` — KiCad Yellow CNC, `6/6` Classes) |
| :---: | :---: |
| ![DeepPCB 44000012 Stage 9 Detections](aoi-dashboard/public/stages/stage_9.png) | ![KiCad Yellow CNC 6-Class Zoom Gallery](aoi-dashboard/public/demos/kicad_zoom_gallery.png) |

### Key Verified Metrics

| Metric | Verified Result | Source / Verification |
| :--- | :--- | :--- |
| **DeepPCB Case Study (`44000012`)** | **`10/10 TP` · `0 FP` · `0 FN` · Mean IoU `0.7571`** | `scripts/run_case_study.py` |
| **500-Image DeepPCB Ablation (`C4`)** | **Detection F1 `0.754` · 6-Class F1 `0.670` (`0.675` @ `IoU > 0.33`) · `3.75` FP/img** | `scripts/run_ablation.py` |
| **False-Positive Collapse (`C1 -> C4`)** | **`-99.4%` (`621.53 -> 3.75` FP/image) · `15.3×` candidate speed-up** | `data/ablation/ablation_results.json` |
| **Real Copper PCB Stress Test** | **18 scenarios across 6 board families (`3/3` Open & `3/3` Short, `0 FP` on HRIPCB; `6/6` on KiCad `270°` & WT-1 ESP32)** | Stateless `POST /api/inspect-live` (`0` DB writes) |
| **Automated QA & Security** | **`64/64` tests pass · `87.33%` `aoi/` coverage · `0` Ruff/Mypy/Bandit/Vulture/CVE issues** | `.github/workflows/ci.yml` (`Py 3.11–3.13`) |

---

## 2. Why No Deep Learning? Classical CV + Explainable Symbolic/Topological AI

Supervised deep object detectors (YOLO, Faster R-CNN, ViT) are designed for *unreferenced* recognition where no exact template exists. In bare-board PCB inspection, the engineer **already possesses the exact Golden Reference** (KiCad export, Gerber render, or master scan). Exploiting that exact reference with **Deterministic Classical Computer Vision + Rule-Based Symbolic/Topological AI** eliminates deep learning's liabilities:

| Engineering Dimension | Smart PCB AOI (Classical CV + Symbolic/Topological AI) | Black-Box Deep Learning (YOLO / Faster R-CNN / ViT) |
| :--- | :--- | :--- |
| **Training Dataset** | **Zero images required** — exact golden reference supplies ground geometry | Thousands of manually labeled defect boxes per board family |
| **Unseen PCB Generalization** | **100% instant** on brand-new KiCad, CNC bare copper, FR4, or green PCBs | Suffers domain shift without re-annotation and fine-tuning |
| **Compute & Latency** | **`~55 ms` on a single CPU core** (no GPU, small Docker image) | Requires CUDA GPU for training and low-latency inference |
| **Explainability & Audit Trail** | **Exact mathematical proof** per defect (e.g. `N: 1 -> 2`, `ring 96%`, `5x5 neck opens`) + 10 visual stage frames | Opaque confidence score (e.g. `"open: 0.71"`) |
| **Alignment Safety Gate** | **Hard `2.5 px` RMSE interlock -> `REVIEW`** (never hallucinates defects on bumped or wrong boards) | Still emits confident false detections on misaligned/blurred frames |
| **Determinism** | **Bit-for-bit identical** across runs and machines | Stochastic weights, anchor sensitivity, NMS drift |
| **IPC-A-600 Compliance** | Explicit severity rules (`Critical / Warning / Minor`) + mandatory human sign-off | Requires external rules & audit wrapper |

> **Honest Scope:** Deep learning *is* genuinely superior for **populated SMT assembly inspection** (3D solder-fillet meniscus quality, tombstoned passives, OCR silkscreen), where reflective 3D solder varies continuously even across healthy boards. For **bare-board copper metrology** with a known CAD reference, deterministic CV + Topological AI is faster, auditable, zero-training, and strictly safer.

---

## 3. End-to-End Methodology (Phase A Pre-Alignment + 10-Stage AOI Core)

```mermaid
flowchart TD
    A["Input 1: Golden Reference Board G<br/>(KiCad export, Gerber render, or master scan — any resolution)"] --> A1
    B["Input 2: Inspection Board T<br/>(Arbitrary size, 0/90/180/270° rotation, 3D camera tilt, lighting drift)"] --> A1

    subgraph PA["PHASE A · Stateless Live Pre-Alignment — aoi/perspective.py"]
      A1["A1. Anti-Aliased Scale Cap (max_dim = 1800 px, INTER_AREA)<br/>+ 6-Family Copper Polarity Detection (HSV + Green Dominance)"]
      A1 --> A2["A2. Green Solder-Mask Glare Clipping (p88)<br/>I = clip(255 * G / p88(G_ref), 0, 255)"]
      A2 --> A3["A3. 3-Hypothesis Geometric Competition (min valid-FOV MAE)<br/>SIFT(4500)+Lowe(0.75)+USAC_MAGSAC | 4-Corner Quad (x4 rot)+SIFT | 4-Rot Resize"]
      A3 --> A4["A4. Valid-FOV Mask (7x7 Erode) + Outer Backdrop Flattening<br/>+ Median/IQR Tone Match + Continuous-Tone JPEG Lock (MAE < 22)"]
    end

    A4 --> S0["Stages 0–2 (aoi/preprocess.py)<br/>Dynamic Frame Adaptation -> CLAHE (2.0, 8x8) -> Bilateral (d=5, sigma=40)"]
    S0 --> S3["Stage 3 (aoi/align.py)<br/>Multi-Start Phase/ORB -> Half-Res ECC -> Windowed Local Shift Field (160 px)"]
    S3 --> GATE{"2D Structure-Tensor<br/>(lam_min >= 25.0)<br/>Patch RMSE <= 2.5 px?"}

    GATE -- "NO (Misaligned / Wrong Board)" --> HALT["HARD STOP -> disposition = 'REVIEW'<br/>0 defect calls · recapture required"]
    GATE -- "YES (Sub-Pixel Aligned)" --> S4["Stages 4–5 (segment.py & difference.py)<br/>Otsu / Adaptive Mask (4 px border exclude) -> Signed XOR: Missing (G & ~T) | Extra (T & ~G)"]

    S4 --> S6["Stage 6 (aoi/morphology.py)<br/>Elliptical Open (3x3) -> Close (5x5) -> 8-CC Area Gate [24, 6000] px² (-99.4% FP)"]
    S6 --> S7["Stage 7 (aoi/classify.py)<br/>Largest-First Topological 6-Class Inference (20 px ROI ΔN, 5x5 Neck, 85% Ring, 5x5 Adjacency)"]
    S7 --> S8["Stages 8–9 (coordinates.py, decision.py, register.py, exports.py)<br/>Physical mm Coordinates + IPC-A-600 Class 2 (FAIL/REVIEW/PASS) + Optional 2-Page Visual PDF"]
```

### Phase A — Scale-, Rotation- & Perspective-Invariant Live Pre-Alignment (`aoi/perspective.py`)

When users upload arbitrary reference and test images to `POST /api/inspect-live`, `normalize_inspection_pair()` normalizes geometry, polarity, and illumination in four steps:

1. **Resolution & 6-Family Copper Polarity Detection (`detect_copper_polarity`):**
   - Caps `max(H_ref, W_ref)` at `1800 px` with `cv2.INTER_AREA` (preserving fine defects on `3056×2464` commercial boards).
   - Classifies commercial green solder-mask boards whenever `(G - max(R, B)) > 20` on `>= 45%` of pixels (`polarity = "bright"`).
   - Separates bright metallic/yellow copper planes (`CNC bare copper`, `tinned CNC`, `KiCad renders`: HSV `V_bright >= 150` and `V_dark >= 90` -> `"bright"`) from dark copper traces (`DeepPCB`, `etched FR4`: `dark_frac < 0.50` and `V_dark < 90` -> `"dark"`).
2. **Green Solder-Mask Silver-Pad Glare Clipping (`_to_inspection_gray`):**
   - On commercial green PCBs (HRIPCB/PKU), shiny silver pads occupy the top ~12% of pixel intensity and hijack global Otsu above the green traces. Extracting the Green channel and clipping at the **88th percentile of the reference board** places both traces and pads cleanly above substrate:
     ```text
     cap = Percentile_88(G_ref) ,   scale = 255.0 / max(cap, 1.0)
     I_ref  = clip(G_ref  * scale, 0, 255)
     I_test = clip(G_test * scale, 0, 255)
     ```
3. **Three-Candidate Geometric Competition:**
   - **Candidate 1 (`_sift_homography`):** 4,500 SIFT keypoints + Brute-Force L2 k-NN (`k=2`) + Lowe ratio (`d1 < 0.75 * d2`) + `cv2.USAC_MAGSAC` 3×3 homography (`reproj = 4.0 px`, `>= 12` inliers, `1e-4 <= |det(H_2x2)| <= 1e4`, `>= 35%` valid FOV).
   - **Candidate 2 (`find_board_quad`):** Segments the board silhouette against border median background (`L2 > 35`), extracts convex hull + `approxPolyDP` 4 corners, tests all **4 × 90° vertex cyclic shifts**, and refines with interior-masked SIFT+MAGSAC (`reproj = 3.0 px`, `>= 16` inliers).
   - **Candidate 3:** 4 right-angle rotation resizes (`0° / 90° / 180° / 270°`) for sparse-texture boards.
4. **Valid-FOV Masking, IQR Illumination Matching & Continuous-Tone Stabilization:**
   - `_warp_with_valid()` warps a solid `255` mask through `H`, erodes by `7×7`, and locks out-of-FOV pixels to `ref_gray` so `BORDER_REPLICATE` never creates false corner defects.
   - `_match_illumination()` normalizes global brightness/contrast using robust **Median & IQR** strictly inside the valid mask: `gain = clip(IQR_ref / IQR_warp, 0.70, 1.45)`, `offset = med_ref - gain * med_warp`.
   - `_stabilize_continuous_tone()` suppresses 2–6 grey-level JPEG jitter inside flat solder-mask/backdrop regions (preventing tile-CLAHE noise amplification) whenever `MAE < 22.0` using a `3×3` Gaussian difference floor `clip(1.8 * p95 + 4, 18, 28)` and `5×5` halo dilation — deliberately leaving mismatched boards (`MAE >= 22.0`) untouched so Stage 3's `2.5 px` safety gate fires cleanly.

---

### Phase B — Core Ten-Stage Deterministic AOI Pipeline (`aoi/pipeline.py`, Stages 0–9)

| Stage | Module | Exact Mathematical Operation & Engineering Rationale |
| :---: | :--- | :--- |
| **0–1** | `pipeline.py` | **Dynamic Ingestion:** Reads `uint8` grayscale pair `(I_ref, I_test)`. Automatically adapts `image_width`, `image_height`, and `origin_v_px = float(H)` to any uploaded image size so bounding boxes are never clipped. |
| **2** | `preprocess.py` | **CLAHE + Bilateral Filter:** Local contrast normalization (`clipLimit=2.0, grid=8×8`) followed by edge-preserving Bilateral smoothing (`d=5, sigmaColor=40, sigmaSpace=40`) — flattens interior noise while keeping sharp 3 px short bridges intact. |
| **3** | `align.py` | **Multi-Start Sub-Pixel Registration & `2.5 px` Safety Gate:** Evaluates FFT Phase Correlation, ORB(3000)+RANSAC (`inliers >= 35%`), and Identity; runs metric-gated half-resolution **ECC** (`max_iters=60, eps=1e-7`, skipped if `RMSE <= 1.0 px`); applies windowed local phase-correlation shift field (`160×160` windows every `128 px`, separable bilinear `_interp_sparse`, `cv2.remap`). **Acceptance metric:** `12×12` grid of `24×24` patches filtered by **2D Sobel Structure Tensor `lam_min >= 25.0`** (eliminating 1D straight-trace aperture drift), `±8 px` NCC (`>= 0.55`), 3-point parabolic sub-pixel peak refinement, and `3×MAD` outlier filter *without* median removal. **If `RMSE > 2.5 px` -> immediate halt -> `REVIEW` with `0` defects.** |
| **4** | `segment.py` | **Copper Binarization:** Global Otsu (`argmax_t ω0(t)ω1(t)[μ0(t)-μ1(t)]²`) or Adaptive Gaussian (`block=31, C=8`), polarity-aware (`copper_is_dark`), and `border_exclude_px = 4 px` outer edge zeroing. |
| **5** | `difference.py` | **Signed Directional Subtraction:** Preserves defect sign: `M_missing = G & ~T` (Red / copper loss) and `M_extra = T & ~G` (Cyan / copper gain) so loss and gain anomalies never merge. |
| **6** | `morphology.py` | **Calibrated Morphology & Area Gate:** Independently applies elliptical **Opening (`3×3`)** (erases 1–2 px alignment slivers while preserving 3 px shorts) -> **Closing (`5×5`)** (bridges fragmented blobs) -> 8-connected area filter **`24 px² <= A <= 6000 px²`** (`0.060 mm²` at `20 px/mm`). Collapses FP/image by **99.4%**. |
| **7** | `classify.py` | **Rule-Based Topological 6-Class Classifier:** Processes candidates largest-first inside a `+20 px` padded ROI window `W`, computing `ΔN = N_8(T ∩ W) - N_8(G ∩ W)` with `claimed_windows` conflict suppression (see truth table below). |
| **8** | `coordinates.py` | **Physical Board Metrology:** Converts pixel centroids & areas to millimeters from lower-left origin `(u0, v0)`: `X_mm = (u - u0)/S`, `Y_mm = (v0 - v)/S`, `A_mm² = A_px / S²`, and expands operator marked zones by `+10 px` (`0.50 mm`). |
| **9** | `decision.py`, `register.py`, `exports.py` | **IPC-A-600 Class 2 Disposition & Exports:** Priority-sorts register (`Critical -> Warning -> Minor`, area desc), recommends `FAIL` (`Critical >= 1` or `Warning >= 3`), `REVIEW` (`Warning/Minor` only, or Stage 3 gate fail), or `PASS` (`0` defects), attaches mandatory human sign-off notice, and renders Stage 0–9 PNGs, Figure 9 zoom, CSV, and optional 2-page ReportLab PDF. |

### Stage 7 Six-Class Topological Truth Table (`aoi/classify.py`)

| Class | Copper Sign | IPC Severity | Exact Mathematical Rule | Physical Meaning |
| :--- | :---: | :---: | :--- | :--- |
| **`open`** | Loss (`G & ~T`) | **Critical** | `ΔN >= +1` (unclaimed window) **OR** `5×5` elliptical neck-opening on `T ∩ W` increases component count | Trace completely severed or reduced to a fragile `<= 3 px` residual filament |
| **`short`** | Gain (`T & ~G`) | **Critical** | `ΔN <= -1` (unclaimed window) | Extra copper bridge merges two electrically separate conductors |
| **`pinhole`** | Loss (`G & ~T`) | **Minor** | `4 px` dilated surrounding ring contains **`>= 85%`** reference copper | Interior void fully enclosed inside solid copper pad/plane |
| **`mousebite`** | Loss (`G & ~T`) | **Warning** | Remaining copper loss (neither Open nor Pinhole) | Edge indentation eroding trace width while electrical continuity holds |
| **`spur`** | Gain (`T & ~G`) | **Warning** | `5×5` dilated extra blob touches `>= 1 px` of reference copper `G` | Copper protrusion attached to one conductor without bridging |
| **`spurious_copper`** | Gain (`T & ~G`) | **Minor** | `5×5` dilated extra blob touches **`0 px`** of reference copper `G` | Isolated extra copper island in insulating dielectric region |

---

## 4. Master Calibrated Parameter Specification (`StationSettings`)

All 38 tunable parameters live in a single validated dataclass (`aoi/settings.py`):

| Parameter | Default | Stage | Physical Purpose |
| :--- | :---: | :---: | :--- |
| `max_dim` | `1800 px` | Phase A | Caps ultra-high-res uploads (`INTER_AREA`) while preserving `>= 100 px²` defects |
| `clahe_clip` / `clahe_grid` | `2.0` / `8×8` | Stage 2 | Local contrast clip limit and tile grid dimensions |
| `bilateral_d` / `sigma_color` / `sigma_space` | `5` / `40` / `40` | Stage 2 | Edge-preserving denoising keeping `3 px` bridges sharp |
| `coarse_method` / `ecc_half_res` | `"phase"` / `True` | Stage 3 | FFT phase (or `"features"` ORB+RANSAC) + `0.5×` ECC (`60` iters, `1e-7`) |
| `ecc_skip_px` / `local_skip_px` | `1.0` / `1.0 px` | Stage 3 | Skip ECC/local warp when already sub-pixel (avoids bimodal false optima) |
| `patch_grid` / `patch_size` / `lam_min` | `12×12` / `24` / `25.0` | Stage 3 | 2D structure-tensor filtered NCC displacement RMSE grid |
| `rmse_gate_px` / `rmse_reject_px` | `2.5` / `25.0 px` | Stage 3 | Hard safety interlock (`RMSE > 2.5 px` -> halt & `REVIEW`) |
| `local_step` / `local_window` / `local_max_shift` | `128` / `160` / `6.0 px` | Stage 3 | Non-rigid local phase-correlation field (`min_cc = 0.35`) |
| `segmentation_method` / `border_exclude_px` | `"otsu"` / `4 px` | Stage 4 | Global Otsu (or `"adaptive"`, `block=31, C=8`) + outer border exclusion |
| `opening_px` / `closing_px` | `3` / `5 px` | Stage 6 | Elliptical `3×3` Opening (keeps 3 px shorts) & `5×5` Closing |
| `min_area_px` / `max_area_px` | `24` / `6000 px²` | Stage 6 | Calibrated minimum area (`0.060 mm²` at `20 px/mm`) |
| `count_window_margin_px` | `20 px` | Stage 7 | Padded ROI margin for local `ΔN` connected-component topology |
| `neck_opening_px` / `ring_dilate_px` / `spur_touch_px` | `2` (`5×5`) / `4 px` / `2` (`5×5`) | Stage 7 | Hairline-open recovery, `>= 85%` pinhole ring, and spur adjacency radii |
| `scale_px_per_mm` / `marking_margin_px` | `20.0` / `10 px` | Stage 8 | Pixel-to-mm calibration & `+0.50 mm` operator display zone margin |
| `fail_on_critical` / `fail_on_warning_count` | `True` / `3` | Stage 9 | IPC-A-600 Class 2 `FAIL` triggers (`>= 1` Critical or `>= 3` Warnings) |

---

## 5. Deep Python Codebase Walkthrough (Module by Module)

### Complete `aoi/` Vision Package Inventory (17 Modules · 2,614 LOC)

| Module | LOC | Core Classes & Functions | Responsibility |
| :--- | :---: | :--- | :--- |
| [`aoi/settings.py`](aoi/settings.py) | `170` | `StationSettings`, `overlay()`, `validate()`, `load()`, `save()` | Immutable-copy typed config, domain checks, JSON persistence |
| [`aoi/perspective.py`](aoi/perspective.py) | `434` | `PreAlignMeta`, `detect_copper_polarity()`, `_to_inspection_gray()`, `_sift_homography()`, `find_board_quad()`, `_warp_with_valid()`, `_match_illumination()`, `_stabilize_continuous_tone()`, `normalize_inspection_pair()` | Full Phase A geometric & photometric pre-alignment |
| [`aoi/preprocess.py`](aoi/preprocess.py) | `28` | `preprocess()` | Stage 2: CLAHE + edge-preserving Bilateral filter |
| [`aoi/align.py`](aoi/align.py) | `441` | `AlignmentResult`, `coarse_phase()`, `coarse_features()`, `refine_ecc()`, `patch_displacement_rmse()`, `_interp_sparse()`, `local_shift_field()`, `apply_local_field()`, `align()` | Stage 3: multi-start alignment, 2D tensor RMSE gate, local warp |
| [`aoi/segment.py`](aoi/segment.py) | `38` | `segment_copper()` | Stage 4: Otsu/Adaptive binarization + polarity + border exclusion |
| [`aoi/difference.py`](aoi/difference.py) | `30` | `DifferenceMasks`, `directional_difference()` | Stage 5: signed copper loss (`G & ~T`) vs gain (`T & ~G`) |
| [`aoi/morphology.py`](aoi/morphology.py) | `67` | `FilteredDifference`, `filter_difference()` | Stage 6: elliptical Open(3)/Close(5) + `[24, 6000] px²` area gate |
| [`aoi/classify.py`](aoi/classify.py) | `305` | `Candidate`, `Detection`, `_neck_opens()`, `_is_interior_hole()`, `_touches_ref_copper()`, `classify_candidates()`, `build_detection()` | Stage 7: largest-first 6-class topological classifier & conflict suppression |
| [`aoi/coordinates.py`](aoi/coordinates.py) | `46` | `BoardPoint`, `pixel_to_board()`, `area_px_to_mm2()`, `board_to_pixel()` | Stage 8: millimeter coordinate transform (lower-left origin) |
| [`aoi/decision.py`](aoi/decision.py) | `81` | `BoardDecision`, `SEVERITY`, `SIGNOFF_NOTICE`, `decide()` | Stage 9: IPC-A-600 Class 2 disposition logic & human sign-off notice |
| [`aoi/register.py`](aoi/register.py) | `53` | `RegisterRow`, `order_register()`, `build_register()` | Severity-prioritized tabular defect register builder |
| [`aoi/stages_render.py`](aoi/stages_render.py) | `252` | `render_stage_images()`, `render_zoom_gallery()` | Annotated Stage 0–9 PNGs & Figure 9 microscopic zoom panel |
| [`aoi/pipeline.py`](aoi/pipeline.py) | `229` | `StageTiming`, `InspectionResult`, `run_inspection()` | Master 10-stage orchestrator, dynamic sizing, early `REVIEW` halt |
| [`aoi/validation_match.py`](aoi/validation_match.py) | `55` | `iou()`, `greedy_match()` | Detection & class-aware greedy IoU matching (`0.50` & `0.33`) |
| [`aoi/exports.py`](aoi/exports.py) | `442` | `register_to_csv()`, `register_to_json()`, `inspection_pdf_bytes_from_payload()`, `inspection_pdf()` | CSV, JSON, and 2-page ReportLab visual PDF engine (stored + stateless) |
| [`aoi/db.py`](aoi/db.py) | `177` | `AOIDatabase` | Thread-safe SQLite audit repository for station runs & sign-offs |

### Annotated Code Highlights (Mission-Critical Python Engineering)

#### 1. Typed Settings Overlay Guarding Python's `bool`-is-`int` Trap (`aoi/settings.py`)
In Python, `isinstance(True, int)` returns `True`. `StationSettings.overlay()` explicitly rejects booleans for integer/float fields and validates domain bounds (`adaptive_block` odd `>= 3`, `min_area_px <= max_area_px`, positive scale & gates):
```python
elif isinstance(current, int):
    if isinstance(v, bool) or not isinstance(v, int):  # blocks {"opening_px": true}
        raise ValueError(f"setting '{k}' must be an integer")
    clean[k] = v
updated = replace(self, **clean)
updated.validate()
```

#### 2. Green Solder-Mask `p88` Highlight Clipping & `SIFT + USAC_MAGSAC` (`aoi/perspective.py`)
```python
def _to_inspection_gray(ref_bgr: np.ndarray, test_bgr: np.ndarray):
    if _is_green_soldermask(ref_bgr) and test_bgr.ndim == 3:
        r_ch = ref_bgr[:, :, 1].astype(np.float32)       # High-SNR Green channel
        t_ch = test_bgr[:, :, 1].astype(np.float32)
        cap = float(np.percentile(r_ch, 88))             # Clip top 12% bright silver pads
        scale = 255.0 / max(cap, 1.0)
        return (np.clip(r_ch * scale, 0.0, 255.0).astype(np.uint8),
                np.clip(t_ch * scale, 0.0, 255.0).astype(np.uint8))
    return cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY), cv2.cvtColor(test_bgr, cv2.COLOR_BGR2GRAY)
```
In `_sift_homography()`, `cv2.SIFT_create(nfeatures=4500)` + Lowe ratio (`0.75`) + `cv2.findHomography(..., cv2.USAC_MAGSAC, 4.0)` + Jacobian sanity check (`1e-4 <= |det(H[:2, :2])| <= 1e4`) aligns arbitrary `270°` rotated and 3D-tilted boards to `< 0.31 px` RMSE.

#### 3. 2D Structure-Tensor Aperture Filter & Sub-Pixel Patch RMSE (`aoi/align.py`)
Straight parallel copper traces suffer from the 1D aperture problem during template matching. `patch_displacement_rmse()` rejects 1D edges via the smaller eigenvalue of the 2×2 Sobel structure tensor (`lam_min >= 25.0`), refines NCC peaks parabolically to sub-pixel accuracy, and intentionally **does not subtract global median shift** so uniform drift fails the `2.5 px` safety gate:
```python
gx = np.asarray(cv2.Sobel(tpl, cv2.CV_32F, 1, 0, ksize=3), dtype=np.float32)
gy = np.asarray(cv2.Sobel(tpl, cv2.CV_32F, 0, 1, ksize=3), dtype=np.float32)
ixx, iyy, ixy = float(np.mean(gx * gx)), float(np.mean(gy * gy)), float(np.mean(gx * gy))
tr, det = ixx + iyy, ixx * iyy - ixy * ixy
lam_min = 0.5 * (tr - float(np.sqrt(max(0.0, tr * tr - 4.0 * det))))
if lam_min < 25.0:
    continue  # reject straight traces without 2D corner/pad support
```
Similarly, `_interp_sparse()` implements exact separable bilinear interpolation in NumPy rather than `cv2.resize()` so coordinate remap tables never suffer half-pixel boundary clamping distortion.

#### 4. Topological 6-Class Inference, Neck Recovery & Window Conflict Suppression (`aoi/classify.py`)
```python
def _neck_opens(test_mask: np.ndarray, window, settings: StationSettings) -> bool:
    x, y, w, h = window
    win = test_mask[y:y + h, x:x + w]
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * settings.neck_opening_px + 1,) * 2)  # 5x5
    opened = cv2.morphologyEx(win, cv2.MORPH_OPEN, k)
    return _count_components(opened) > _count_components(win)  # snaps <=3 px residual scan filaments

def classify_candidates(candidates, ref_mask, test_mask, settings, topology=True):
    ordered = sorted(candidates, key=lambda c: c.area_px, reverse=True)  # largest-first
    claimed_windows = []  # prevents two overlapping blobs from double-claiming one Open/Short
    for cand in ordered:
        cand.window = _clip_window(cand.bbox, settings.count_window_margin_px, ref_mask.shape)
        ref_n, test_n = _window_counts(ref_mask, test_mask, cand.window)
        delta = test_n - ref_n
        ...
```

---

## 6. FastAPI Security Hardening & Complete 18-Endpoint Reference

`api/main.py` (`941 LOC`) serves both the REST API and the static Next.js 16 dashboard (`aoi-dashboard/out/`) on one origin with production hardening:
- **OpenCV Import-Time Warm-Up:** Initializes OpenCV's thread pool & 640×640 DFT/ORB/Bilateral kernels once on boot so the first HTTP request is immediately fast.
- **Path-Traversal Defense:** `SPAStaticFiles` subclasses Starlette's `StaticFiles` (eliminating CVE-2023-29159 traversal; `/..%2F..%2Fapi%2Fmain.py` -> `404`), while `_safe_run_dir()` enforces `RUN_ID_RE = ^[A-Za-z0-9_-]{1,64}$` + `os.path.commonpath()`.
- **Upload & Validation Guards:** `MAX_UPLOAD_BYTES = 20 MB` (`413`), MIME allow-list, structured `400` responses on malformed JSON/GT/images, and `_run_lock` + `_db_lock` thread safety.
- **Zero-DB Stateless Live Inspection:** `POST /api/inspect-live` and `POST /api/inspect-live/report.pdf` process uploads solely in RAM and ephemeral `tempfile.TemporaryDirectory()` with **zero SQLite writes**.

| Method & Endpoint | Storage | Purpose |
| :--- | :---: | :--- |
| `POST /api/inspect-live` | **Stateless (`0 DB`)** | Aligns arbitrary reference & test uploads (`normalize_inspection_pair` + 10 stages) and returns inline stages, Figure 9 zoom, register & CSV |
| `POST /api/inspect-live/report.pdf` | **Stateless (`0 DB`)** | Validates base64 image payload & register and streams an optional 2-page visual ReportLab PDF certificate |
| `POST /api/inspect` | SQLite + `data/runs/` | Recorded station run (saves 10 stage PNGs, Figure 9 zoom, JSON, SQLite row) |
| `POST /api/evaluate` | SQLite + `data/runs/` | Recorded run + greedy IoU evaluation against DeepPCB ground-truth `.txt` |
| `GET /api/runs` & `GET /api/runs/{run_id}` | SQLite Read | List historical runs or retrieve full serialized run JSON |
| `GET /api/runs/{run_id}/stage/{0..9}` | Disk Read | Serve individual Stage 0–9 PNG audit frames (`_safe_run_dir` protected) |
| `GET /api/runs/{run_id}/zoom.png` | Disk Read | Serve Figure 9 microscopic zoom gallery |
| `GET /api/runs/{run_id}/register.csv` | Disk Read | Download RFC-4180 CSV defect register |
| `GET /api/runs/{run_id}/report.pdf` | Disk Read | Generate and download 2-page visual PDF inspection certificate |
| `POST /api/runs/{run_id}/signoff` | SQLite Write | Record mandatory IPC-A-600 human inspector sign-off (`404` if run missing) |
| `GET /api-root` & `GET /api/health` | Stateless | Liveness, OpenCV boot status (degraded-mode reporting), uptime, version |
| `GET` / `PUT /api/settings` | JSON File | Read or validate & persist `StationSettings` |
| `GET /api/defect-classes` | Stateless | 6-class taxonomy, severity mapping & sign-off notice |
| `GET /api/case-study` & `GET /api/ablation` | Static Read | Reproducible Case `44000012` payload & 500-image ablation benchmark JSON |

---

## 7. Worked Case Study (`44000012`), 500-Image Ablation & 18 Real Copper Tests

### A. Worked Trace — DeepPCB Case Study `44000012` (`10/10 TP`, `0 FP`, Mean IoU `0.7571`, `RMSE = 0.945 px`)

| ID | Defect Class | Severity | Copper | `N_ref -> N_test` | Position `(x, y)` mm | Area mm² | IoU | Exact Classification Proof |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `1` | **Open circuit** | Critical | Loss | `1 -> 2` | `(18.13, 25.10)` | `0.120` | `0.6861` | Topology `ΔN = +1`: trace split |
| `2` | **Short circuit** | Critical | Gain | `2 -> 1` | `(20.55, 10.90)` | `0.133` | `0.7475` | Topology `ΔN = -1`: conductors joined |
| `3` | **Open circuit** | Critical | Loss | **`1 -> 1`** | `(21.49, 13.94)` | `0.158` | `0.5870` | **`5×5` neck-opening test severed `<= 3 px` residual filament** |
| `4` | **Short circuit** | Critical | Gain | `2 -> 1` | `(28.50, 18.50)` | `0.117` | `0.6111` | Topology `ΔN = -1`: 3 px bridge survived `Open(3)` |
| `5` | Mouse bite | Warning | Loss | `1 -> 1` | `(15.86, 16.08)` | `0.090` | `0.8333` | Edge notch (`ring < 85%`, neck intact) |
| `6` | Spur | Warning | Gain | `1 -> 1` | `(21.06, 24.00)` | `0.193` | `0.8468` | `5×5` dilated blob touches 1 reference trace |
| `7` | Spur | Warning | Gain | `1 -> 1` | `(24.24, 29.20)` | `0.268` | `0.8239` | `5×5` dilated blob touches 1 reference trace |
| `8` | Mouse bite | Warning | Loss | `1 -> 1` | `(26.57, 19.83)` | `0.060` | `0.7526` | Exact calibrated floor (`24 px² = 0.060 mm²`) |
| `9` | Spurious copper | Minor | Gain | `0 -> 1` | `(12.20, 27.75)` | `0.443` | `0.8415` | Isolated copper island (`0` ref pixels touched) |
| `10` | Pinhole | Minor | Loss | `1 -> 1` | `(29.55, 29.50)` | `0.443` | `0.8415` | `4 px` dilated ring surrounded `>= 85%` by copper |

### B. Full 500-Image DeepPCB Test-Split Ablation (`3,090` GT Defects)

| Configuration | Det Prec | Det Rec | Det F1 (`0.50`) | 6-Class F1 (`0.50`) | 6-Class F1 (`IoU > 0.33`) | FP / Image | Candidate Time |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **C1** Raw difference | `0.87%` | `88.38%` | `0.017` | `0.012` | `0.012` | `621.53` | `106.06 ms` |
| **C2** + Morphology (`3/5`) | `37.31%` | `98.35%` | `0.541` | `0.342` | `0.343` | `10.21` | `9.16 ms` |
| **C3** + Min area (`24 px²`) | `61.61%` | `97.28%` | `0.754` | `0.477` | `0.479` | `3.75` | `7.21 ms` |
| **C4** + Topological AI | **`61.61%`** | **`97.28%`** | **`0.754`** | **`0.670`** | **`0.675`** | **`3.75`** | **`6.94 ms`** |

*(At official DeepPCB `IoU > 0.33`, C4 achieves `0.760` detection F1 and `0.675` 6-class F1. Published reference C4: det-F1 `0.721`, 6-class F1 `0.671`, FP/img `3.89`.)*

### C. 18-Scenario Real-World Copper PCB Stress Test (`POST /api/inspect-live` · `0` SQLite Writes)

| Board Family | Test Condition | Verified Result |
| :--- | :--- | :--- |
| **CNC-Milled Bare Copper** (Wikimedia) | Clean (`0.88×` + `3°` + brightness) & 3 defects (`0.82×` + 3D tilt) | `PASS (0 FP)` clean · `FAIL` on defects (`RMSE 0.046–0.047 px`) |
| **Chemically Etched FR4** (Wikimedia) | Clean (`90°` + `0.75×`) & 3 defects (3D tilt + contrast) | `PASS (0 FP)` clean · `FAIL` on defects (`RMSE 0.018–0.025 px`) |
| **Tinned Milled PCB on Wooden Desk** | Non-rectangular board on textured wood, `0.80×` + `-4°` + 3 defects | `FAIL`, **`0 FP` on wooden bench** (`RMSE 0.035 px`) |
| **Commercial Green Solder-Mask (`HRIPCB` `3034×1586`)** | Unmodified official Open, Short, Spur, Mouse Bite, Spurious Copper (Boards 01 & 04) | **`3/3` Open (`0 FP`)** & **`3/3` Short (`0 FP`)** via `p88` clipping |
| **KiCad Yellow CNC & WT-1 ESP32 Boards** | Clean (`90°` + `1.18×` + 3D), 6 defects (`270°` + `1.25×` + 3D), and WT-1 ESP32 | `PASS (0 FP)` clean · **`6/6` defects (`0 FP`)** |
| **Safety-Gate Stress (3 Mismatched Pairs)** | DeepPCB `12100163` (`5.43 px`), CNC vs FR4, HRIPCB 01 vs 04 | **`REVIEW` × 3** (`RMSE 5.44–8.28 px > 2.5 px`, `0` false defects) |

---

## 8. Automated QA Harness (64 Tests, 87.33% Coverage) & CI/CD

`python scripts/run_all_tests.py` runs all four test suites and exits `0` iff every check passes:

| Suite | Checks | Scope |
| :--- | :---: | :--- |
| **1. Unit, Regression & Hardening** (`test_units.py`, `test_case_study.py`, `test_hardening.py`) | `43` | All CV/topology primitives, Case `44000012` (`10/10`, `IoU >= 0.75`, latency), path traversal (`404`), upload limit (`413`), malformed inputs (`400`), settings persistence, non-640 sizing, `2.5 px` rejection gate, stateless live + PDF (`0` DB writes), multi-page routes, all 10 CLI `--help` checks |
| **2. API Integration** | `14` | Multipart uploads, 10 stage PNGs, CSV/PDF exports, GT evaluation, sign-off persistence, settings & error codes |
| **3. Live-Server E2E** | `5` | Real `uvicorn` HTTP/TCP subprocess: dashboard HTML/assets, live inspection, PDF/zoom, sign-off, GRBL mock hook |
| **4. CLI Integration** | `2` | `run_case_study.py` (`TP=10 / FP=0 / FN=0`) & `run_ablation.py --limit 60` |

**GitHub Actions CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):** Matrix across **Python 3.11, 3.12, 3.13** + **Node 20**, running `ruff` (`E,F,W,B,S`), `mypy`, `bandit -ll`, `vulture`, `detect-secrets`, `pip-audit`, `npm audit`, `pytest --cov=aoi --cov-fail-under=80` (**87.33% actual coverage**), and `scripts/check_consistency.py`.

---

## 9. Quickstart (Local, Docker, Dashboard & CNC Station)

### Local Full-Stack (FastAPI + OpenCV + ReportLab PDF + Dashboard)

```bash
pip install -r requirements.txt

# 1. Run full 64-test QA harness + consistency check
python scripts/run_all_tests.py
python scripts/check_consistency.py

# 2. Launch API + multi-page Next.js dashboard on one origin
uvicorn api.main:app --host 127.0.0.1 --port 8000

# Open:
#   http://127.0.0.1:8000/           Overview
#   http://127.0.0.1:8000/inspect/   Stateless KiCad / Copper Live Workbench + Visual PDF
#   http://127.0.0.1:8000/case-study/ DeepPCB 44000012 + KiCad Interactive Case Study
#   http://127.0.0.1:8000/method/    10-Stage Methodology & 500-Image Ablation
#   http://127.0.0.1:8000/docs       Swagger / OpenAPI UI
```

### Docker, Benchmarks, Operator Scripts & Dashboard Build

```bash
# Docker
docker build -t smart-pcb-aoi .
docker run -p 8000:8000 smart-pcb-aoi

# Offline Benchmarks & Morphology Calibration
python scripts/run_case_study.py
python scripts/run_ablation.py              # full 500-image campaign
python scripts/calibrate_morphology.py      # train-split parameter sweep
python scripts/grbl_hook.py --mock          # CNC station integration test

# Rebuild Next.js 16 Static Dashboard (outputs to aoi-dashboard/out/)
cd aoi-dashboard && npm ci && npm run typecheck && npm run build
```

### Repository Structure

```text
Smart_PCB_AOI_Platform/
├── aoi/                 # 17 pure-Python vision, topology, metrology, SQLite & ReportLab PDF modules (2,614 LOC)
├── api/main.py          # Hardened 18-endpoint FastAPI service + SPAStaticFiles mount (941 LOC)
├── aoi-dashboard/       # Multi-page Next.js 16 + React 18 + TypeScript dashboard (source + static out/)
├── scripts/             # 10 operator & validation CLI scripts (run_all_tests, run_ablation, grbl_hook, calibration)
├── tests/               # 64 automated unit, regression, hardening, API & live-server E2E tests
├── settings/stations/   # Station JSON presets (deeppcb_demo.json)
├── docs/                # CALIBRATION.md, TESTING.md, GITHUB_PAGES.md, hardware & decision specs
├── deliverables/        # Validation PDF reports, ablation JSON/CSV & DeepPCB IoU>0.33 exports
└── data/                # Offline DeepPCB dataset, Case 44000012, KiCad demos & test reports
```

---

## 10. Optical Operating Envelope, Limitations & Authoritative References

### Practical Optical Guidelines
- **Diffused Illumination:** Use a diffused ring light on bare CNC copper to avoid mirror-like specular hotspots (green solder-mask silver-pad glare is handled automatically via `p88` clipping).
- **Minimum Defect Floor:** Blobs below `24 px²` after scaling (`0.060 mm²` at `20 px/mm`) are filtered as alignment speckle; increase camera `px/mm` magnification for `< 0.15 mm` ultra-fine traces.
- **KiCad Export Tip:** Hide `F.Silkscreen / B.Silkscreen` when exporting the golden copper layer (or keep silkscreen identical in both inputs) so white text over dark keep-out zones does not introduce non-copper edges.

### Authoritative References & Sources
1. **Tang et al. (2019)** — *Online PCB Defect Detector on a New PCB Defect Dataset (DeepPCB)*, arXiv:1902.06197 · [github.com/tangsanli5201/DeepPCB](https://github.com/tangsanli5201/DeepPCB)
2. **Huang & Wei (2019)** — *A PCB Dataset for Defects Detection and Classification (HRIPCB / PKU-Market-PCB)*, Journal of Engineering
3. **IPC-A-600K (Class 2)** — *Acceptability of Printed Boards*, IPC Association Connecting Electronics Industries
4. **Lowe (2004)** — *Distinctive Image Features from Scale-Invariant Keypoints (SIFT)*, IJCV 60(2):91–110
5. **Barath et al. (2020)** — *MAGSAC++, a Fast, Reliable and Accurate Robust Estimator*, IEEE CVPR (`cv2.USAC_MAGSAC`)
6. **Evangelidis & Psarakis (2008)** — *Parametric Image Alignment Using Enhanced Correlation Coefficient Maximization (ECC)*, IEEE TPAMI 30(10):1858–1865
7. **Kuglin & Hines (1975)** — *The Phase Correlation Image Alignment Method*, IEEE Cybernetics and Society
8. **Rublee et al. (2011)** — *ORB: An Efficient Alternative to SIFT or SURF*, IEEE ICCV
9. **Zuiderveld (1994)** — *Contrast Limited Adaptive Histogram Equalization (CLAHE)*, Graphics Gems IV
10. **Tomasi & Manduchi (1998)** — *Bilateral Filtering for Gray and Color Images*, IEEE ICCV
11. **Otsu (1979)** — *A Threshold Selection Method from Gray-Level Histograms*, IEEE Trans. SMC 9(1):62–66
12. **Shi & Tomasi (1994)** — *Good Features to Track (2D Structure Tensor Minimum Eigenvalue Criterion)*, IEEE CVPR
13. **Haralick, Sternberg & Zhuang (1987)** — *Image Analysis Using Mathematical Morphology*, IEEE TPAMI 9(4):532–550
14. **OpenCV 4.x & LearnOpenCV** — [docs.opencv.org/4.x](https://docs.opencv.org/4.x/) · [github.com/spmallick/learnopencv](https://github.com/spmallick/learnopencv)
15. **Starlette CVE-2023-29159 & OWASP Path Traversal** — [GHSA-v5gw-mw7f-84px](https://github.com/encode/starlette/security/advisories/GHSA-v5gw-mw7f-84px) · [OWASP Path Traversal](https://owasp.org/www-community/attacks/Path_Traversal)
16. **FastAPI & Pydantic** — [fastapi.tiangolo.com](https://fastapi.tiangolo.com/) · [docs.pydantic.dev](https://docs.pydantic.dev/)
17. **Next.js Static Exports & ReportLab** — [nextjs.org/docs/.../static-exports](https://nextjs.org/docs/app/building-your-application/deploying/static-exports) · [docs.reportlab.com](https://docs.reportlab.com/)
18. **QA & UI Tooling** — Ruff (`astral-sh/ruff`), Mypy, Bandit, Playwright, `heydamir/unslop`, `nextlevelbuilder/ui-ux-pro-max-skill`
