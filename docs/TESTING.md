# Test plan - Smart PCB AOI Platform

This document describes the test harness, what each suite proves, the pass
criteria, and how to run and read the results. The one-command entry point is:

```bash
python scripts/run_all_tests.py          # all four suites (~25 s)
python scripts/run_all_tests.py --quick  # suites 1-3 only
```

Exit code 0 means every suite passed. Reports are written to
`data/test_reports/test_report.txt` (human-readable) and
`test_report.json` (machine-readable, per-test outcomes and durations).

## Suites

### 1. Unit + case-study regression (`tests/test_units.py`, `tests/test_case_study.py`)

Proves every pipeline primitive in isolation and pins the validated case
study as a regression fence:

- settings overlay round-trip and calibrated defaults (RMSE gate 2.5 px,
  Otsu segmentation, min area 24 px^2, neck opening 2 px, 20 px/mm scale);
- coordinate transform round-trip and area conversion (24 px^2 = 0.060 mm^2);
- affine inversion, patch-displacement RMSE behaviour (a global offset must
  not be median-cancelled away), local shift-field recovery;
- Otsu polarity, directional difference, morphology speckle removal;
- all six classification rules (window topology open/short, ring-test
  pinhole, isolated spurious copper, edge-notch mousebite);
- severity catalogue, IoU + greedy matching incl. class-aware matching;
- preprocess thin-feature preservation (3 px copper lines survive).

Case-study regression (DeepPCB 44000012, real images + official annotation):

- 10/10 matches, 0 FP, 0 FN; mean matched IoU >= 0.70;
- full pipeline < 400 ms;
- decision FAIL with Critical=4, Warning=4, Minor=2 and the exact label set;
- register positions (mm) reproduce the published entries; smallest
  catalogued defect = 0.060 mm^2;
- sign-off notice present (`signoff_required`, decision-support wording).

### 2. API integration (`tests/integration/test_api_e2e.py`)

Drives the real FastAPI application in-process (ASGI, via TestClient) with
real multipart uploads and the real OpenCV pipeline. Mutable state (runs,
SQLite, saved settings) goes to a fresh temporary directory
(`tests/integration/conftest.py`), so the station's `data/` stays clean.

Covered: health (live-pipeline mode), defect-class catalogue with
decision-support notice, settings GET/PUT round-trip, full inspection
upload pair (10 register rows, evidence present, FAIL decision, stage URL
set), case-reference replay mode, error paths (no reference, corrupt image,
size mismatch), run persistence + history listing, all 10 stage images as
PNG, CSV export (header + 10 rows, sequential ids), sign-off gate (valid,
missing operator, invalid disposition), evaluation against the official
ground truth (TP=10 FP=0 FN=0, mean IoU >= 0.70), live case-study endpoint
(recomputed per request, published reference attached), ablation endpoint
(4 configurations, FP collapse, topology lift), dashboard served from the
same origin (HTML, showcase.json, public assets).

### 3. Live-server end-to-end (`tests/integration/test_live_server.py`)

Boots the production entry point as a real `uvicorn` subprocess on a free
port with an isolated data directory and waits for readiness. All calls go
over HTTP/TCP exactly as an operator's browser would:

- health check reports the live pipeline;
- dashboard HTML + showcase assets served by the same process;
- multipart inspection upload -> 200 with 10 register rows and FAIL
  decision; stage PNG, CSV register and run history retrievable over the
  network; sign-off recorded;
- case-study endpoint reproduces 10/10 with mean IoU >= 0.70.

This suite is the deployment smoke test: process boot, static mount,
routing, pipeline execution, artefact persistence, retrieval.

### 4. CLI integration (`scripts/run_case_study.py`, `scripts/run_ablation.py`)

Runs the actual operator tools as subprocesses and checks their outputs:

- `run_case_study.py`: exit code 0 (the tool itself returns non-zero unless
  TP=10, FP=0, FN=0) and its JSON record carries the same metrics;
- `run_ablation.py --limit 60`: four configurations over a 60-pair dataset
  subset, each with `images == 60`, and the false-positive collapse after
  morphological filtering (C2 FP/image < C1 FP/image).

The full 500-pair ablation can be re-run with `python scripts/run_ablation.py`
(~10 min on one CPU core); shipped results live in `data/ablation/`.

## Pass criteria (summary)

| Criterion | Threshold |
|---|---|
| Case-study matches | TP = 10, FP = 0, FN = 0 |
| Mean matched IoU | >= 0.70 (published: 0.7087) |
| Processing time per board | < 400 ms (typical ~150 ms) |
| Ablation structure | FP/image collapse after morphology; six-class F1 lift from topology |
| Governance | decision-support notice + mandatory sign-off on every disposition |
| Harness verdict | exit code 0, zero failed checks |

## Troubleshooting

- **Port conflicts (suite 3)**: the server picks a free ephemeral port;
  conflicts are unlikely. Set a proxy whitelist if your environment blocks
  loopback connections.
- **`pipeline unavailable` in /api/health**: OpenCV failed to import; check
  `pip install -r requirements.txt` (headless build works everywhere).
- **Case-study tests skip**: the golden pair or the annotation is missing;
  both ship under `data/` - restore them (dataset root:
  `data/DeepPCB-master/PCBData`, annotation:
  `group44000/44000_not/44000012.txt`).
- **Slow ablation suite**: suite 4 uses a 60-pair subset by design; use
  `--quick` for the fastest loop.

## Adding tests

- Pipeline primitives: `tests/test_units.py` (no I/O, synthetic arrays).
- API behaviour: `tests/integration/test_api_e2e.py` (TestClient; reuse the
  module-scoped `run_payload` fixture for artefact tests to avoid re-running
  the pipeline).
- Deployment checks: `tests/integration/test_live_server.py` (keep the
  fixture-based server lifecycle; do not hardcode ports).
- New CLI tools: add a check block in `scripts/run_all_tests.py::_run_suite_cli`.
