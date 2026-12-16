<div align="center">

# Smart PCB AOI Platform

**Deterministic Optical Inspection for KiCad, CNC-Milled, Bare-Copper & Commercial Solder-Mask PCBs**

[![Smart PCB AOI CI](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/ci.yml/badge.svg)](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/ci.yml)
[![GitHub Pages](https://github.com/mosa0114/smart-pcb-aoi/actions/workflows/pages.yml/badge.svg)](https://mosa0114.github.io/smart-pcb-aoi/)
![Python 3.11-3.13](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![Next.js 16](https://img.shields.io/badge/Dashboard-Next.js%2016-000000?logo=nextdotjs&logoColor=white)
![OpenCV](https://img.shields.io/badge/Vision-OpenCV%204.8%2B-5C3EE8?logo=opencv&logoColor=white)
[![Graphify Knowledge Graph](https://img.shields.io/badge/Graphify-738%20Nodes%20%C2%B7%201785%20Edges-d97736)](https://mosa0114.github.io/smart-pcb-aoi/graph.html)

**[Live Website (GitHub Pages)](https://mosa0114.github.io/smart-pcb-aoi/)** ·
**[Live Inspection Bench](/inspect/) → [Open Live](https://mosa0114.github.io/smart-pcb-aoi/inspect/)** ·
**[Interactive Codebase Graph (Graphify)](https://mosa0114.github.io/smart-pcb-aoi/graph.html)** ·
**[Graphify Report](graphify-out/GRAPH_REPORT.md)** ·
**[Validation PDF Report](deliverables/Smart_PCB_AOI_Validation_Report.pdf)**

</div>

> **Decision Support Notice:** Smart PCB AOI is a **decision support tool, not an independent acceptance authority**. It never releases or scraps a board autonomously; a qualified human inspector must review every defect and sign off the final board disposition against the applicable standard (**IPC-A-600 Class 2** in the shipped configuration).

<details>
<summary><b>ملخص سريع بالعربية (Arabic Overview)</b></summary>

منصة **Smart PCB AOI** هي نظام فحص بصري آلي حتمي (Deterministic بدون تدريب شبكات عصبية) للوحات الدوائر المطبوعة (**KiCad**، النحاس المكشوف المحفور بـ **CNC**، لوحات **FR4** المطبوعة كيميائياً، واللوحات التجارية الخضراء **Solder-Mask**).

- **الموقع المباشر (GitHub Pages):** [https://mosa0114.github.io/smart-pcb-aoi/](https://mosa0114.github.io/smart-pcb-aoi/)
- **خريطة بنية الكود التفاعلية (Graphify):** [https://mosa0114.github.io/smart-pcb-aoi/graph.html](https://mosa0114.github.io/smart-pcb-aoi/graph.html)
- **المزايا الأساسية:**
  - مقارنة فورية لصورتين (صورة المرجع الأصلية من KiCad + صورة اللوحة الناتجة) **بأي مقاس أو دوران أو ميل منظوري** عبر `SIFT + USAC_MAGSAC`.
  - عمل **Stateless بالكامل في الذاكرة** بدون تخزين صورك في قاعدة البيانات (`POST /api/inspect-live`).
  - تصدير **تقرير PDF اختياري** مدمج فيه الصور الأصلية ومراحل التحليل ومعرض التكبير المجهري وجدول العيوب الكامل (`POST /api/inspect-live/report.pdf`).
  - تصنيف 6 فئات عيوب طوبولوجياً (`open`, `short`, `mousebite`, `spur`, `spurious_copper`, `pinhole`) مع بوابة أمان `2.5 px RMSE` وقرار `IPC-A-600 Class 2` وتوقيع فاحص إلزامي.

</details>

---

## Table of Contents

1. [Visual Highlights](#1-visual-highlights)
2. [System Architecture & End-to-End Flow](#2-system-architecture--end-to-end-flow)
3. [Codebase Knowledge Graph (Graphify)](#3-codebase-knowledge-graph-graphify)
4. [Ten-Stage Inspection Pipeline & Six Defect Classes](#4-ten-stage-inspection-pipeline--six-defect-classes)
5. [Multi-Page Dashboard & GitHub Pages](#5-multi-page-dashboard--github-pages)
6. [Quickstart (Local, Docker & GitHub Pages)](#6-quickstart-local-docker--github-pages)
7. [HTTP API Reference](#7-http-api-reference)
8. [Validation Benchmarks & Real-Board Stress Testing](#8-validation-benchmarks--real-board-stress-testing)
9. [Automated QA Test Harness (64 Tests)](#9-automated-qa-test-harness-64-tests)
10. [Project Layout & Station Calibration](#10-project-layout--station-calibration)

---

## 1. Visual Highlights

| Aligned Detections (`Stage 9` — DeepPCB 44000012, 10/10 TP) | Microscopic Zoom Gallery (`Figure 9` — KiCad Yellow CNC, 6/6 Classes) |
| :---: | :---: |
| ![DeepPCB 44000012 Stage 9 Detections](aoi-dashboard/public/stages/stage_9.png) | ![KiCad Yellow CNC 6-Class Zoom Gallery](aoi-dashboard/public/demos/kicad_zoom_gallery.png) |

---

## 2. System Architecture & End-to-End Flow

```mermaid
flowchart TD
    A["Input 1: Original KiCad / Golden Reference<br/>(Any resolution or format)"] --> C
    B["Input 2: Manufactured / Result Board<br/>(Different size, 0/90/180/270° rotation, 3D tilt)"] --> C

    subgraph PRE["Stateless Pre-Alignment — aoi/perspective.py"]
      C["Copper Polarity & Board Family Detection<br/>(Bright CNC/KiCad · Green Solder-Mask · Dark FR4/DeepPCB)"]
      C --> D["SIFT + Lowe Ratio + USAC_MAGSAC Homography<br/>+ 4-Corner Quad Rectification & Valid-FOV Mask"]
      D --> E["Robust Median/IQR Illumination Matching<br/>+ Flat-Region CLAHE Noise Stabilization"]
    end

    E --> S2["Stage 2: CLAHE + Bilateral Edge-Preserving Denoise"]
    S2 --> S3["Stage 3: Phase/ORB Coarse + ECC Fine + Local Shift Field"]
    S3 --> GATE{"2D Structure-Tensor<br/>RMSE <= 2.5 px?"}

    GATE -- "No (Mismatched / Distorted)" --> REV["Halt Inspection -> REVIEW<br/>(0 false defect listings · recapture required)"]
    GATE -- "Yes (Aligned)" --> S4["Stage 4-6: Otsu/Adaptive Mask -> Directional Diff -> Morphology (3/5, min 24 px²)"]

    S4 --> S7["Stage 7: Topological 6-Class Classifier<br/>(Window component counts, ring test, neck-opening test)"]
    S7 --> S8["Stage 8-9: Board mm Coordinates + IPC-A-600 Class 2 Gate<br/>(FAIL / REVIEW / PASS + Mandatory Human Sign-Off)"]

    S8 --> OUT1["Live Web Workbench (/inspect/)<br/>10 Stage Frames + Figure 9 Zoom · 0 DB Writes"]
    S8 --> OUT2["Optional Visual PDF Report<br/>(POST /api/inspect-live/report.pdf)"]
    S8 --> OUT3["CSV / JSON Register + CNC GRBL Hook<br/>(scripts/grbl_hook.py)"]
```

---

## 3. Codebase Knowledge Graph (Graphify)

This repository is indexed with **[Graphify](https://github.com/graphify-labs/graphify)** (`graphifyy`) using deterministic Tree-sitter AST parsing and Louvain community detection — zero LLM guesswork and zero import cycles.

| Metric | Value | Source |
| :--- | :--- | :--- |
| **Indexed Source Files** | `70` files (`~44,906` words across Python, TypeScript, CSS, YAML, Markdown) | [`graphify-out/GRAPH_REPORT.md`](graphify-out/GRAPH_REPORT.md) |
| **Knowledge Graph Size** | **`738` nodes · `1,785` edges · `36` architectural communities** | [`graphify-out/graph.json`](graphify-out/graph.json) |
| **Extraction Quality** | `97% EXTRACTED` · `3% INFERRED` (avg confidence `0.92`) · `0% AMBIGUOUS` | Tree-sitter AST |
| **Import Cycles** | **None detected (`0`)** | Verified acyclic architecture |
| **Interactive Graph UI** | **[Open Live Interactive Knowledge Graph](https://mosa0114.github.io/smart-pcb-aoi/graph.html)** | [`graphify-out/graph.html`](graphify-out/graph.html) |

### Core Architectural Abstractions (Graphify God Nodes)

| Rank | Symbol | Module | Graph Connections | Role |
| :---: | :--- | :--- | :---: | :--- |
| 1 | `StationSettings` | [`aoi/settings.py`](aoi/settings.py) | `61` edges | Central immutable configuration + JSON overlay across API, pipeline, and tests |
| 2 | `run_inspection()` | [`aoi/pipeline.py`](aoi/pipeline.py) | `37` edges | Orchestrates all 10 timed inspection stages, metrics, and stage rendering |
| 3 | `align()` | [`aoi/align.py`](aoi/align.py) | `24` edges | Coarse phase/ORB + ECC fine registration + local shift field + 2.5 px RMSE gate |
| 4 | `classify_candidates()` | [`aoi/classify.py`](aoi/classify.py) | `23` edges | Topological 6-class defect classification with human-readable evidence strings |
| 5 | `InspectPage()` | [`aoi-dashboard/app/inspect/page.tsx`](aoi-dashboard/app/inspect/page.tsx) | `20` edges | Stateless dual-image KiCad/result bench, browser fallback, and optional PDF export |
| 6 | `normalize_inspection_pair()` | [`aoi/perspective.py`](aoi/perspective.py) | `16` edges | Scale/rotation/perspective SIFT homography + polarity + solder-mask normalization |
| 7 | `inspection_pdf_bytes_from_payload()` | [`aoi/exports.py`](aoi/exports.py) | `8` edges | In-memory ReportLab visual PDF builder (input boards, stages, zoom gallery, register) |

To refresh the knowledge graph locally after editing code:

```bash
pip install graphifyy
graphify update . --force
graphify query "How does inspect-live align rotated KiCad boards and export PDF?"
```

---

## 4. Ten-Stage Inspection Pipeline & Six Defect Classes

Every inspection executes ten deterministic, individually timed stages and renders an audit image for each stage:

| Stage | Name | Operation & Output |
| :---: | :--- | :--- |
| **0–1** | **Inputs** | Golden reference + inspection scan (any size; `640×640` DeepPCB default; up to `1800 px` normalized live) |
| **2** | **Preprocessing** | CLAHE local contrast + edge-preserving bilateral filtering (preserves thin traces and short links) |
| **3** | **Registration** | Phase correlation / ORB+RANSAC coarse + ECC fine + local shift field; **2D structure-tensor patch-displacement RMSE gate (`2.5 px`)** |
| **4** | **Segmentation** | Otsu copper mask + `4 px` border exclusion (`adaptive` thresholding available for uneven live camera lighting) |
| **5** | **Difference** | Directional missing-copper (red) / extra-copper (cyan) difference maps |
| **6** | **Morphology** | Opening `3×3` / closing `5×5`, calibrated minimum defect area `24 px²` |
| **7** | **Classification** | Six classes from local copper topology (window component counts, adjacency, interior ring test, `<= 3 px` neck-opening test) + Figure 9 zoom gallery |
| **8** | **Coordinates** | Physical board coordinates in mm per defect: `X = (u - u0) / S`, `Y = (v0 - v) / S` |
| **9** | **Decision** | Severity tally (`Critical / Warning / Minor`) → advisory `FAIL / REVIEW / PASS` + reasons + mandatory human sign-off notice |

### Six Topological Defect Classes

| Class | Severity | Copper Delta | Topological Evidence Rule |
| :--- | :---: | :---: | :--- |
| **`open`** | **Critical** | Loss | Local window component count rises (`N_test > N_ref`), or neck-opening test reveals a broken trace |
| **`short`** | **Critical** | Gain | Local window component count drops (`N_test < N_ref`) — two distinct conductors bridged |
| **`mousebite`** | **Warning** | Loss | Edge notch biting into a conductor while the trace remains electrically connected |
| **`spur`** | **Warning** | Gain | Copper protrusion touching existing copper without bridging to another net |
| **`spurious_copper`** | **Minor** | Gain | Isolated extra copper island completely surrounded by insulating substrate |
| **`pinhole`** | **Minor** | Loss | Circular/interior copper void completely surrounded by copper (`100%` ring test) |

---

## 5. Multi-Page Dashboard & GitHub Pages

`aoi-dashboard/` is a **Next.js 16.5.1** static export (`output: 'export'`, `trailingSlash: true`) styled with a high-contrast precision metrology design system (matte graphite surfaces, single etched-copper accent, WCAG AA/AAA text contrast, geometric SVG severity icons, tabular numbers, and full keyboard accessibility):

| Route | Station | Capabilities |
| :--- | :--- | :--- |
| **`/`** | **Overview** | Asymmetric metrology hero with interactive optical viewport (`Stage 9`, `Stage 5`, `Figure 9 Zoom`), telemetry strip, and station index |
| **`/inspect/`** | **01 · Live Bench** | Dual drag-and-drop slots (Original KiCad/Reference vs Result Board), instant preview, automatic size/rotation/perspective alignment (`POST /api/inspect-live`), **0 DB storage**, **optional visual PDF export**, CSV download, and automatic HTML5 Canvas browser fallback on static GitHub Pages |
| **`/case-study/`** | **02 · Validation** | Interactive walkthrough of **DeepPCB 44000012** (`10/10`) and **KiCad Yellow CNC** (`6/6` classes), all 10 stage frames, Figure 9 zoom gallery, human sign-off panel, and 500-image ablation charts |
| **`/method/`** | **03 · Architecture** | Pipeline blocks, SIFT/MAGSAC homography explanation, 6-class severity catalogue, and 10-stage audit reference |
| **`/graph.html`** | **Knowledge Graph** | Live interactive **Graphify** visualization of all 738 codebase nodes and 36 communities |

FastAPI serves `aoi-dashboard/out/` directly at `/` locally, while [`.github/workflows/pages.yml`](.github/workflows/pages.yml) deploys the exact same multi-page site automatically to **GitHub Pages**. See [`docs/GITHUB_PAGES.md`](docs/GITHUB_PAGES.md) for deployment details.

---

## 6. Quickstart (Local, Docker & GitHub Pages)

### Option A — Local Full-Stack (FastAPI + OpenCV + ReportLab PDF + Dashboard)

```bash
pip install -r requirements.txt

# 1. Verify everything (all 4 QA suites, 64 tests, exit code = verdict)
python scripts/run_all_tests.py

# 2. Start the platform (API + multi-page dashboard on one origin)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# 3. Open in your browser:
#    http://127.0.0.1:8000/           (Overview)
#    http://127.0.0.1:8000/inspect/   (Live KiCad / Copper Inspection + PDF Export)
#    http://127.0.0.1:8000/docs       (Interactive OpenAPI / Swagger)
```

> **Requirements:** Python `>= 3.11`, OpenCV `>= 4.8` (headless build supported). The DeepPCB validation dataset ships in `data/DeepPCB-master/PCBData/`, so all tests and demos run completely offline out of the box.

### Option B — Docker Container

```bash
docker build -t smart-pcb-aoi .
docker run -p 8000:8000 smart-pcb-aoi
```

### Option C — Rebuild the Next.js Dashboard

```bash
cd aoi-dashboard
npm ci
npm run typecheck
npm run build
```

---

## 7. HTTP API Reference

All routes share the same origin as the dashboard (`GET /docs` serves the live Swagger UI):

| Method & Endpoint | Storage | Purpose |
| :--- | :---: | :--- |
| `POST /api/inspect-live` | **Stateless (0 DB)** | Compare arbitrary reference & result images across any size, rotation (`0/90/180/270°`), perspective tilt, or polarity; returns inline stages, Figure 9 zoom, register & CSV |
| `POST /api/inspect-live/report.pdf` | **Stateless (0 DB)** | Optional in-memory ReportLab PDF report embedding original & result images, Stage 5, Stage 9, Figure 9 zoom gallery, defect register with evidence, and human sign-off block |
| `POST /api/inspect` | SQLite + `data/runs/` | Recorded station inspection (upload pair or set `use_case_reference=true`) |
| `POST /api/evaluate` | SQLite + `data/runs/` | Recorded inspection + IoU evaluation against a DeepPCB-format ground-truth `.txt` file |
| `GET /api/runs` & `GET /api/runs/{id}` | SQLite | List inspection history or fetch a specific run JSON |
| `GET /api/runs/{id}/stage/{0..9}` | Disk | Retrieve individual PNG audit frames (Stages 0–9) |
| `GET /api/runs/{id}/zoom.png` | Disk | Retrieve Figure 9 microscopic zoom gallery |
| `GET /api/runs/{id}/register.csv` | Disk | Download defect register as CSV |
| `GET /api/runs/{id}/report.pdf` | Disk | Download per-board PDF inspection report with sign-off block |
| `POST /api/runs/{id}/signoff` | SQLite | Record mandatory human inspector disposition (`ACCEPT / REWORK / REJECT / REVIEW`) |
| `GET /api/health` | — | Service + OpenCV pipeline status (`live-pipeline` / `degraded`) |
| `GET` / `PUT /api/settings` | JSON | Inspect or patch station parameters (`StationSettings` validated overlay) |
| `GET /api/defect-classes` | — | Six defect classes, severity rules, and decision-support notice |
| `GET /api/case-study` & `GET /api/ablation` | — | Live-recomputed DeepPCB `44000012` case study & 500-image ablation benchmark |

---

## 8. Validation Benchmarks & Real-Board Stress Testing

### A. DeepPCB Case Study (`44000012`) & 500-Image Ablation Study

- **Case study (`44000012`)**: **10/10 TP**, `FP = 0`, `FN = 0`, mean matched **IoU `0.7571`** (published reference: `0.7087`), `~55 ms` warm latency on a single CPU core.
- **Full 500-image DeepPCB test split ablation** (greedy same-class matching at `IoU >= 0.50` and official DeepPCB protocol `IoU > 0.33`):

| Configuration | det-F1 (`0.50`) | 6-class F1 (`0.50`) | FP / image | 6-class F1 (`IoU > 0.33`) |
| :--- | :---: | :---: | :---: | :---: |
| **C1** Raw difference | `0.017` | `0.012` | `621.53` | `0.012` |
| **C2** + Morphological filtering | `0.541` | `0.342` | `10.21` | `0.343` |
| **C3** + Calibrated minimum area | `0.754` | `0.477` | `3.75` | `0.479` |
| **C4** + Topology classification | **`0.754`** | **`0.670`** | **`3.75`** | **`0.675`** |

*(Published reference C4: det-F1 `0.721`, 6-class F1 `0.671`, FP/img `3.89`.)*

Re-run either benchmark offline:

```bash
python scripts/run_case_study.py           # exit 0 <=> TP=10 FP=0 FN=0
python scripts/run_ablation.py             # full 500-pair DeepPCB campaign
python scripts/run_ablation.py --limit 60  # quick 60-pair subset
```

### B. Real-World Multi-Board Copper Stress Test (`POST /api/inspect-live`)

Verified across **6 distinct real PCB families** (all with `0` SQLite writes):

| Board Family | Test Condition | Verified Result |
| :--- | :--- | :--- |
| **CNC-Milled Bare Copper** (Wikimedia) | Scale `0.88×` + `3°` rot + brightness shift (clean) & `3D` perspective + 3 defects | `PASS (0 FP)` clean · `FAIL` on defects (`RMSE 0.047 px`) |
| **Chemically Etched FR4** (Wikimedia) | `90°` rot + `0.75×` scale (clean) & `3D` perspective + contrast + 3 defects | `PASS (0 FP)` clean · `FAIL` on defects (`RMSE 0.025 px`) |
| **Tinned Milled PCB on Wooden Desk** | Non-rectangular board on textured wood, `0.80×` scale + `-4°` rot + 3 defects | `FAIL`, `0 FP` on wooden background (`RMSE 0.035 px`) |
| **Commercial Green Solder-Mask** (`HRIPCB / PKU`, `3034×1586`) | Unmodified official open, short, spur, mouse-bite, spurious copper pairs (Boards 01 & 04) | **3/3 `open` (0 FP)**, **3/3 `short` (0 FP)** on both boards |
| **KiCad Yellow CNC Boards** | Clean (`90°` + `1.18×` + perspective) & 6-class defects (`270°` + `1.25×` + perspective) | `PASS (0 FP)` clean · **6/6 defects (0 FP)** |
| **Mismatched Boards Safety Gate** | CNC vs FR4 & HRIPCB 01 vs HRIPCB 04 | `REVIEW` (`0` false defects, `RMSE 7.7–8.3 px > 2.5 px`) |

---

## 9. Automated QA Test Harness (64 Tests)

`python scripts/run_all_tests.py` runs four complete suites and writes `data/test_reports/test_report.txt` + `test_report.json`:

| Suite | Scope | Checks |
| :--- | :--- | :---: |
| **1. Unit, Regression & Hardening** | Pipeline primitives, DeepPCB `44000012` benchmark, path-traversal prevention, upload limits, settings validation, non-640 sizing, RMSE rejection gate, stateless live inspection + PDF export, CLI `--help` smoke checks | `43` |
| **2. API Integration** | Full FastAPI surface in-process: multipart uploads, 10 stage frames, CSV/PDF exports, GT evaluation, sign-off persistence, settings, static dashboard routes, 400/404/413 error paths | `14` |
| **3. Live-Server E2E** | Real `uvicorn` subprocess driven over HTTP/TCP: health, dashboard HTML + assets, live inspection, PDF/zoom artefacts, sign-off, Candle/GRBL hook | `5` |
| **4. CLI Integration** | Operator scripts end-to-end: `run_case_study.py` (`TP=10 / FP=0 / FN=0`) and `run_ablation.py --limit 60` (`C2 << C1` FP collapse) | `2` |

**CI & Security Gates ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):** `ruff` (`E,F,W,B,S`), `mypy`, `bandit -ll`, `vulture`, `pip-audit`, `npm audit`, `pytest --cov=aoi --cov-fail-under=80` (**87.3% coverage**), and `scripts/check_consistency.py`.

---

## 10. Project Layout & Station Calibration

```text
Smart_PCB_AOI_Platform/
├── aoi/                     # Core 10-stage inspection package (17 modules, 0 import cycles)
│   ├── perspective.py       # SIFT/MAGSAC homography, polarity, green solder-mask & CLAHE stabilization
│   ├── align.py             # Phase/ORB coarse + ECC fine + local shift field + 2.5 px RMSE gate
│   ├── classify.py          # Topological 6-class defect rules + evidence generation
│   ├── exports.py           # CSV, JSON, and in-memory visual ReportLab PDF builder
│   └── pipeline.py          # 10-stage orchestrator (run_inspection)
├── api/main.py              # FastAPI server (stateless live + recorded runs + static mount)
├── aoi-dashboard/           # Multi-page Next.js 16 dashboard (source + prebuilt out/)
├── graphify-out/            # Graphify AST knowledge graph (GRAPH_REPORT.md, graph.json, graph.html)
├── scripts/                 # Operator CLI: run_all_tests, run_case_study, run_ablation, grbl_hook, calibration
├── tests/                   # 64 unit, regression, hardening, API integration & live-server E2E tests
├── validation/              # DeepPCB dataset loader & IoU matching protocol
├── docs/                    # CALIBRATION.md, TESTING.md, GITHUB_PAGES.md, hardware & decision specs
├── deliverables/            # Validation report PDF, ablation CSV/JSON, DeepPCB IoU>0.33 zip
└── data/                    # DeepPCB benchmark dataset, case44000012, user KiCad demo, test reports
```

### Deploying to a Physical CNC / Camera Station

The shipped station defaults (`settings/stations/deeppcb_demo.json`) are calibrated for `20 px/mm` DeepPCB scans. On a physical camera station:
1. Run `scripts/calibrate_camera.py` (lens undistortion) and `scripts/calibrate_scale.py` (`px/mm` scale against a known fiducial target).
2. Verify axis orientation and board origin `(u0, v0)` and re-check the `2.5 px` RMSE registration gate.
3. For uneven real-world lighting, use diffused ring lighting and test `segmentation_method = "adaptive"` (see [`docs/CALIBRATION.md`](docs/CALIBRATION.md) and [`docs/hardware_setup.md`](docs/hardware_setup.md)).
4. Connect Candle / GRBL via [`scripts/grbl_hook.py`](scripts/grbl_hook.py) to trigger automatic post-mill board capture.
