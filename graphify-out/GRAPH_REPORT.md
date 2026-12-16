# Graph Report - Smart_PCB_AOI_Platform  (2026-12-16)

## Corpus Check
- 70 files · ~44,906 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 5 file(s) not represented in the graph (top: (none) 3, .tsbuildinfo 1, .ini 1)

## Summary
- 738 nodes · 1785 edges · 36 communities (32 shown, 4 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 50 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `7f535d29`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- numpy
- inspect/page.tsx
- os
- main.py
- test_api_e2e.py
- cv2
- package.json
- StationSettings
- exports.py
- steps
- compilerOptions
- test_case_study.py
- pipeline.py
- test_hardening.py
- classify.py
- match.py
- steps
- stages_render.py
- 1. خطوات النشر على GitHub Pages (مرة واحدة فقط)
- pages.yml
- deploy
- hooks
- Smart PCB AOI Platform
- AOIDatabase
- run_inspection
- app.js
- Calibration Procedures and Records
- Phase 1 - Hardware Setup and Imaging Environment
- Phase 10 - Decision Logic and Mandatory Sign-Off
- Phase 2 - Golden Image Preparation
- with
- on
- on
- next.config.js

## God Nodes (most connected - your core abstractions)
1. `StationSettings` - 61 edges
2. `run_inspection()` - 37 edges
3. `align()` - 24 edges
4. `classify_candidates()` - 23 edges
5. `InspectPage()` - 20 edges
6. `sweep()` - 19 edges
7. `evaluate_dataset()` - 19 edges
8. `order_register()` - 18 edges
9. `greedy_match()` - 18 edges
10. `evaluate()` - 18 edges

## Surprising Connections (you probably didn't know these)
- `Adding tests` --references--> `_run_suite_cli()`  [EXTRACTED]
  docs/TESTING.md → scripts/run_all_tests.py
- `Adding tests` --references--> `run_payload()`  [INFERRED]
  docs/TESTING.md → tests/integration/test_api_e2e.py
- `case_study()` --uses--> `StationSettings`  [INFERRED]
  api/main.py → aoi/settings.py
- `evaluate()` --uses--> `StationSettings`  [INFERRED]
  api/main.py → aoi/settings.py
- `get_settings()` --uses--> `StationSettings`  [INFERRED]
  api/main.py → aoi/settings.py

## Import Cycles
- None detected.

## Communities (36 total, 4 thin omitted)

### Community 0 - "numpy"
Cohesion: 0.05
Nodes (52): align(), _metric(), AlignmentResult, apply_local_field(), coarse_features(), coarse_phase(), _identity(), _interp_sparse() (+44 more)

### Community 1 - "inspect/page.tsx"
Cohesion: 0.06
Nodes (78): CaseStudyPage(), signoff(), AblationSection(), Bar(), CONFIG_LABELS, CaseSection(), LiveSection(), replayCaseStudy() (+70 more)

### Community 2 - "os"
Cohesion: 0.05
Nodes (36): name, calibrate(), main(), save_record(), scale_from_fiducials(), check(), _load(), main() (+28 more)

### Community 3 - "main.py"
Cohesion: 0.06
Nodes (36): ablation(), api_root(), _case_pair(), case_study(), _db(), _decode_image_data_url(), defect_classes(), evaluate() (+28 more)

### Community 4 - "test_api_e2e.py"
Cohesion: 0.07
Nodes (19): 1. Unit + case-study regression (`tests/test_units.py`, `tests/test_case_study.py`), 2. API integration (`tests/integration/test_api_e2e.py`), 3. Live-server end-to-end (`tests/integration/test_live_server.py`), 4. CLI integration (`scripts/run_case_study.py`, `scripts/run_ablation.py`), Adding tests, Pass criteria (summary), Suites, Test plan - Smart PCB AOI Platform (+11 more)

### Community 5 - "cv2"
Cohesion: 0.12
Nodes (16): clean(), _kernel(), detect_copper_polarity(), find_board_quad(), _is_binary_scan(), _is_green_soldermask(), _match_illumination(), normalize_inspection_pair() (+8 more)

### Community 6 - "package.json"
Cohesion: 0.11
Nodes (22): dependencies, next@^16.5.1, react@^18.3.1, react-dom@^18.3.1, devDependencies, @types/node@^20.17.0, @types/react@^18.3.12, @types/react-dom@^18.3.1 (+14 more)

### Community 7 - "StationSettings"
Cohesion: 0.15
Nodes (11): area_px_to_mm2(), board_to_pixel(), BoardPoint, format_position(), pixel_to_board(), StationSettings, test_border_exclusion_zeros_edges(), test_features_coarse_method_supported() (+3 more)

### Community 8 - "exports.py"
Cohesion: 0.14
Nodes (8): _image_grid(), inspection_pdf_bytes_from_payload(), _load_im(), inspection_pdf_from_payload(), register_to_csv(), register_to_json(), _scaled_rl_image(), _scaled_rl_image_from_bytes()

### Community 9 - "steps"
Cohesion: 0.12
Nodes (20): runs-on, steps, jobs, dashboard-build, python-tests, python-version, runs-on, steps (+12 more)

### Community 10 - "compilerOptions"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 11 - "test_case_study.py"
Cohesion: 0.19
Nodes (10): inspection_pdf(), build_register(), order_register(), load_gt(), load_pair(), main(), _gt(), test_case_study_mean_iou() (+2 more)

### Community 12 - "pipeline.py"
Cohesion: 0.26
Nodes (8): build_detection(), Detection, BoardDecision, decide(), InspectionResult, RegisterRow, test_decision_modes_and_exports(), _det()

### Community 13 - "test_hardening.py"
Cohesion: 0.12
Nodes (3): api_client(), test_local_shift_field_does_not_clamp_image_margins(), test_stateless_live_inspect_different_sizes_and_zero_db_storage()

### Community 14 - "classify.py"
Cohesion: 0.26
Nodes (8): _clip_window(), _count_components(), _geometric_gain_label(), _geometric_loss_label(), _is_interior_hole(), _neck_opens(), _touches_ref_copper(), _window_counts()

### Community 15 - "match.py"
Cohesion: 0.29
Nodes (4): DetectionMetrics, expand_box(), iou(), match_boxes()

### Community 16 - "steps"
Cohesion: 0.24
Nodes (10): steps, steps, NEXT_PUBLIC_API_URL, NEXT_PUBLIC_BASE_PATH, env, id, name, run (+2 more)

### Community 17 - "stages_render.py"
Cohesion: 0.39
Nodes (4): _gray3(), _label_band(), render_stage_images(), render_zoom_gallery()

### Community 18 - "1. خطوات النشر على GitHub Pages (مرة واحدة فقط)"
Cohesion: 0.22
Nodes (7): 1. خطوات النشر على GitHub Pages (مرة واحدة فقط), 2. صفحات الموقع وشرحها, 3. كيف يعمل التطبيق الفعلي (`/inspect/`) على GitHub Pages؟, الخطوة 1: إنشاء مستودع جديد على GitHub, الخطوة 2: رفع المشروع من جهازك (PowerShell), الخطوة 3: تفعيل GitHub Pages, نشر واستخدام منصة Smart PCB AOI عبر GitHub Pages

### Community 19 - "pages.yml"
Cohesion: 0.22
Nodes (8): concurrency, cancel-in-progress, group, name, permissions, contents, id-token, pages

### Community 20 - "deploy"
Cohesion: 0.22
Nodes (9): runs-on, environment, needs, runs-on, name, url, jobs, build (+1 more)

### Community 21 - "hooks"
Cohesion: 0.22
Nodes (8): args, exclude, id, pass_filenames, repos, hooks, repo, rev

### Community 22 - "Smart PCB AOI Platform"
Cohesion: 0.22
Nodes (9): Dashboard & GitHub Pages, Deploying to a real station, HTTP API (same origin as the dashboard), Project layout, Quickstart, Smart PCB AOI Platform, Test harness (the tester), Validation campaign (results shipped with the repo) (+1 more)

### Community 24 - "run_inspection"
Cohesion: 0.25
Nodes (7): run_inspection(), tick(), StageTiming, case_result(), test_case_study_processing_time(), test_non_640_image_preserves_all_bboxes(), test_rejected_alignment_returns_review_without_false_defects()

### Community 25 - "app.js"
Cohesion: 0.43
Nodes (7): jfetch(), loadInspections(), loadPairs(), loadStations(), showInspection(), STAGE_LABELS, stations

### Community 26 - "Calibration Procedures and Records"
Cohesion: 0.25
Nodes (7): 1. px/mm scale (Phase 9 - critical), 2. Camera (lens undistortion, Phase 3 input), 3. Registration RMSE gate (Phase 4), 4. Morphology parameters (Phase 7 - the largest F1 lever), 5. Segmentation (Phase 5), 6. Decision rule (Phase 10), Calibration Procedures and Records

### Community 27 - "Phase 1 - Hardware Setup and Imaging Environment"
Cohesion: 0.29
Nodes (6): Camera, Capture discipline (implemented in scripts/golden_capture.py), Lighting (the most important element), Mounting jig, Phase 1 - Hardware Setup and Imaging Environment, This phase's output

### Community 28 - "Phase 10 - Decision Logic and Mandatory Sign-Off"
Cohesion: 0.33
Nodes (5): Board-level decision rule, Mandatory disclaimer, Phase 10 - Decision Logic and Mandatory Sign-Off, Six defect classes and severity, What the tool does not decide

### Community 29 - "Phase 2 - Golden Image Preparation"
Cohesion: 0.33
Nodes (5): Golden tip - fiducial marks, Level one - captured golden image (fastest, most stable), Level two - design-exported golden image (scalable), Phase 2 - Golden Image Preparation, This phase's output

### Community 30 - "with"
Cohesion: 0.33
Nodes (6): with, cache, cache-dependency-path, enablement, node-version, path

### Community 31 - "on"
Cohesion: 0.40
Nodes (5): on, pull_request, push, branches, branches

### Community 33 - "on"
Cohesion: 0.50
Nodes (4): on, push, workflow_dispatch, branches

## Knowledge Gaps
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `StationSettings` connect `StationSettings` to `numpy`, `main.py`, `test_api_e2e.py`, `test_case_study.py`, `pipeline.py`, `test_hardening.py`, `classify.py`, `stages_render.py`, `run_inspection`?**
  _High betweenness centrality (0.039) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `StationSettings` (e.g. with `align()` and `build_detection()`) actually correct?**
  _`StationSettings` has 27 INFERRED edges - model-reasoned connections that need verification._
- **Should `numpy` be split into smaller, more focused modules?**
  _Cohesion score 0.0521978021978022 - nodes in this community are weakly interconnected._
- **Why does `jobs` connect `steps` to `os`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `run_inspection()` (e.g. with `StationSettings` and `.overlay()`) actually correct?**
  _`run_inspection()` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `inspect/page.tsx` be split into smaller, more focused modules?**
  _Cohesion score 0.058678611422172455 - nodes in this community are weakly interconnected._
- **Why does `run_inspection()` connect `run_inspection` to `numpy`, `os`, `main.py`, `cv2`, `StationSettings`, `test_case_study.py`, `pipeline.py`, `test_hardening.py`, `stages_render.py`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._