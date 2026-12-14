# Smart PCB AOI Platform

Automated optical inspection (AOI) for CNC-milled printed circuit boards: a
golden-reference comparison pipeline that locates, classifies and locates-again
every copper defect on a scanned board, ranks it by severity, writes a
traceable defect register and proposes a board disposition - always gated by a
mandatory human sign-off.

The platform is a **decision support tool, not an acceptance authority**. It
never releases or scraps a board on its own; a qualified inspector signs off
every disposition against the applicable specification (IPC-A-600 Class 2 in
the shipped configuration).

---

## What it does

One inspection runs ten stages (each timed, each rendered as an image):

| # | Stage | Output |
|---|-------|--------|
| 0-1 | Inputs | golden reference + inspection scan (any size; 640x640 DeepPCB default) |
| 2 | Preprocessing | CLAHE + bilateral filtering (thin traces preserved) |
| 3 | Registration | phase correlation / ORB+RANSAC coarse + ECC fine + local shift field, 2D structure-tensor patch-displacement RMSE gate (2.5 px) |
| 4 | Segmentation | Otsu copper mask + 4 px border exclusion (adaptive thresholding available for live cameras) |
| 5 | Difference | directional missing-copper / extra-copper maps |
| 6 | Morphological filtering | open 3 / close 5, calibrated min area 24 px^2 |
| 7 | Classification | six classes from local topology: window component counts, adjacency, ring test, neck-opening test + Figure 9 zoom gallery |
| 8 | Board coordinates | mm coordinates per defect (X=(u-u0)/S, Y=(v0-v)/S) |
| 9 | Decision | severity counts -> disposition (FAIL / REVIEW / PASS) + reasons + mandatory human sign-off notice |

Six defect classes: **open** and **short** (Critical), **mousebite** and
**spur** (Warning), **spurious copper** and **pinhole** (Minor).

The classification rules read the *effect* of the difference blob on local
connectivity (component counts inside an inspection window, whether the blob
is surrounded by copper, whether a break leaves a <= 3 px neck) - no
hard-coded standard labels, no per-sample tuning.

## Quickstart

```bash
pip install -r requirements.txt

# 1. run everything the QA tester needs (4 suites, ~25 s, exit code = verdict)
python scripts/run_all_tests.py

# 2. start the service (API + dashboard on one origin)
uvicorn api.main:app --host 127.0.0.1 --port 8000

# 3. open the dashboard and press "Replay case study"
#    http://127.0.0.1:8000
```

Requirements: Python >= 3.10, OpenCV >= 4.8 (headless build is fine).
The DeepPCB validation dataset ships in `data/DeepPCB-master/PCBData/`, so
every test and demo runs out of the box, offline.

## Test harness (the tester)

`python scripts/run_all_tests.py` runs four suites and writes
`data/test_reports/test_report.txt` + `test_report.json`:

| Suite | What it proves | Checks |
|-------|----------------|--------|
| 1. unit + regression + hardening | every pipeline primitive, 44000012 case study, security/traversal/upload-limit/settings/non-640/alignment-gate/PDF/CLI-smoke checks | 40 |
| 2. API integration | full FastAPI surface in-process: multipart inspection upload, 10 stage images, CSV register, GT evaluation, sign-off gate, settings, dashboard mount, error paths | 14 |
| 3. live-server E2E | real `uvicorn` subprocess driven over HTTP/TCP: health, dashboard HTML + assets, inspection, artefacts, PDF/zoom, sign-off, Candle/GRBL hook | 5 |
| 4. CLI integration | operator tools end-to-end: `run_case_study.py` (TP=10/FP=0/FN=0 enforced) and `run_ablation.py` on a 60-pair subset | 2 |

Pass criteria highlights (asserted, not printed):

- Case study **DeepPCB 44000012**: 10/10 defects matched, FP = 0, FN = 0,
  mean matched IoU >= 0.70 (published reference: 0.7087), full pipeline
  < 400 ms (typically ~150 ms).
- Ablation: false-positive collapse after morphology (C2 FP/img << C1),
  six-class F1 lift from topology (C4 > C3).
- Every disposition carries the decision-support notice and
  `signoff_required = true`; sign-off persists in SQLite.

`--quick` skips suite 4. Exit code 0 means every suite passed.

## HTTP API (same origin as the dashboard)

| Endpoint | Purpose |
|----------|---------|
| `GET /api/health` | service + pipeline status (live/degraded, OpenCV version) |
| `GET/PUT /api/settings` | station configuration (JSON, overlay patch) |
| `GET /api/defect-classes` | the six classes + severity + decision-support notice |
| `POST /api/inspect` | full inspection: upload reference + scan (or `use_case_reference=true`) |
| `POST /api/evaluate` | inspection + metrics against a DeepPCB-style annotation |
| `GET /api/runs` | run history from SQLite |
| `GET /api/runs/{id}` | full result JSON of a run |
| `GET /api/runs/{id}/stage/{0..9}` | stage images (PNG) |
| `GET /api/runs/{id}/zoom.png` | Figure 9 microscopic zoom gallery across detected defect classes |
| `GET /api/runs/{id}/register.csv` | defect register download (CSV) |
| `GET /api/runs/{id}/report.pdf` | per-board inspection PDF report with sign-off block |
| `POST /api/runs/{id}/signoff` | record the human disposition (ACCEPT/REJECT/REWORK/REVIEW) for an existing run |
| `GET /api/case-study` | the validated case study, recomputed live per request |
| `GET /api/ablation` | ablation results + published reference + protocol note |

`GET /docs` shows the interactive OpenAPI schema.

## Dashboard & GitHub Pages

`aoi-dashboard/` is a multi-page Next.js static export (`output: 'export'`,
`trailingSlash: true`) with four dedicated routes:

- `/` — Overview & KPIs
- `/inspect/` — **Live Inspection** (dual KiCad/Reference + Result dropzones,
  instant previews, scale/rotation/perspective-invariant comparison via
  `POST /api/inspect-live`, stateless in-memory with zero DB storage, plus
  automatic browser-Canvas fallback when hosted statically on GitHub Pages)
- `/case-study/` — DeepPCB 44000012 + KiCad Yellow CNC 6-class example +
  10-stage walkthrough + 500-image ablation
- `/method/` — Architecture, SIFT/Homography alignment, 6 defect classes

The FastAPI service mounts `aoi-dashboard/out/` at `/` locally, AND
`.github/workflows/pages.yml` deploys the exact same site automatically to
**GitHub Pages** (`https://<username>.github.io/<repo>/`). See
[`docs/GITHUB_PAGES.md`](docs/GITHUB_PAGES.md) for the step-by-step publishing
guide and optional cloud API setup (`Dockerfile`).

To rebuild the dashboard after editing:

```bash
cd aoi-dashboard && npm ci && npm run typecheck && npm run build
```

## Validation campaign (results shipped with the repo)

- **Case study** - DeepPCB sample 44000012: 10/10 TP, FP = 0, FN = 0,
  mean matched IoU 0.7571 (published: 0.7087), ~52 ms warm on one CPU core.
  Register positions/areas reproduce the published values bit-for-bit.
- **Ablation** - full 500-image DeepPCB test split, greedy same-class
  matching at IoU >= 0.50 (project protocol) and official DeepPCB IoU > 0.33:

  | Configuration | det-F1 (0.50) | 6-class F1 (0.50) | FP/image | 6-class F1 (IoU>0.33) |
  |---|---|---|---|---|
  | C1 raw difference | 0.017 | 0.012 | 621.53 | 0.012 |
  | C2 + morphology | 0.541 | 0.342 | 10.21 | 0.343 |
  | C3 + calibrated min area | 0.754 | 0.477 | 3.75 | 0.479 |
  | C4 + topology classification | **0.754** | **0.670** | **3.75** | **0.675** |

  Both the qualitative structure and quantitative performance match the
  published ablation (published C4: det-F1 0.721, 6-class F1 0.671,
  FP/img 3.89).

Re-run either experiment:

```bash
python scripts/run_case_study.py                     # exit 0 <=> TP=10 FP=0 FN=0
python scripts/run_ablation.py                       # full 500-pair campaign
python scripts/run_ablation.py --limit 60            # quick subset
```

## Project layout

```
aoi/                  pipeline package (14 modules, one per concern)
api/main.py           FastAPI service + dashboard mount
aoi-dashboard/        Next.js dashboard (source + prebuilt out/)
validation/           DeepPCB dataset loader
scripts/              run_case_study.py, run_ablation.py, run_all_tests.py (the tester)
tests/                unit + case-study regression + integration suites
docs/                 TESTING.md, CALIBRATION.md
data/case44000012/    golden pair used by every demo
data/DeepPCB-master/  DeepPCB dataset (PCBData + LICENSE)
data/ablation/        shipped ablation results
data/test_reports/    tester output (json + txt)
```

## Deploying to a real station

The shipped calibration is tuned for DeepPCB binarized scans. On a real
camera line: re-calibrate px/mm against a known artifact on the CNC bed,
verify axis orientation and origin, re-check the RMSE gate, and switch
`segmentation_method` to `adaptive` for continuous-tone camera images (see
`docs/CALIBRATION.md`). The board coordinates in the register are display
coordinates (20 px/mm) until that calibration is done and verified.
