export interface RegisterRow {
  id: number;
  defect: string;
  severity: "Critical" | "Warning" | "Minor" | string;
  copper: "loss" | "gain" | string;
  count: string;
  x_mm: number;
  y_mm: number;
  area_mm2: number;
  iou?: number | null;
  evidence?: string[];
}

export interface AlignmentInfo {
  method: string;
  rmse_px: number | null;
  accepted: boolean;
  notes?: string[];
}

export interface DecisionInfo {
  disposition: "PASS" | "FAIL" | "REVIEW" | string;
  counts: Record<string, number>;
  reasons?: string[];
  ipc_class: string;
  signoff_required: boolean;
  notice: string;
}

export interface CaseMetrics {
  tp: number;
  fp: number;
  fn: number;
  mean_matched_iou: number;
  gt_count: number;
}

export interface PreAlignInfo {
  method: string;
  ref_size: [number, number];
  test_orig_size: [number, number];
  inliers: number;
  perspective_corrected: boolean;
  detected_polarity: "dark" | "bright" | string;
}

export interface CaseStudy {
  run_id: string;
  sample_id: string;
  ok: boolean;
  stateless?: boolean;
  stored_in_db?: boolean;
  prealign?: PreAlignInfo;
  register_csv?: string;
  error?: string | null;
  alignment: AlignmentInfo;
  timings_ms?: Record<string, number>;
  total_ms?: number;
  decision: DecisionInfo;
  register: RegisterRow[];
  stage_images?: Record<string, string>;
  zoom_gallery_url?: string;
  report_pdf_url?: string;
  metrics?: CaseMetrics;
  published_reference?: {
    matched: string;
    tp: number;
    fp: number;
    fn: number;
    mean_iou: number;
    processing_ms: number;
  };
}

export interface AblationConfig {
  tp: number;
  fp: number;
  fn: number;
  tp6: number;
  images: number;
  precision: number;
  recall: number;
  detection_f1: number;
  six_class_f1: number;
  fp_per_image: number;
  avg_candidate_ms: number;
}

export interface PublishedRefRow {
  configuration: string;
  detection_f1: number;
  six_class_f1: number;
  fp_per_image: number;
}

export interface AblationData {
  results: Record<string, AblationConfig>;
  results_iou033?: Record<string, AblationConfig>;
  alignment_fallbacks?: number;
  published_reference: PublishedRefRow[];
  matching_note: string;
}

export const STAGE_LABELS: Record<string, string> = {
  stage_0: "0. Golden ref",
  stage_1: "1. Inspection",
  stage_2: "2. Preprocess",
  stage_3: "3. Registration",
  stage_4: "4. Copper mask",
  stage_5: "5. Difference",
  stage_6: "6. Morphology",
  stage_7: "7. Topology",
  stage_8: "8. Board coords",
  stage_9: "9. Decision",
};

export const STAGE_NOTES: { key: string; title: string; text: string }[] = [
  {
    key: "stage_0",
    title: "Stage 0 — Golden reference",
    text: "Defect-free reference board (640 x 640 grayscale). Copper appears dark against the insulating substrate.",
  },
  {
    key: "stage_1",
    title: "Stage 1 — Inspection input",
    text: "Scanned or captured milled board under test. Notice the thin horizontal bridge between the lower-centre legs.",
  },
  {
    key: "stage_2",
    title: "Stage 2 — CLAHE + bilateral denoising",
    text: "Local contrast normalisation (clip 2.0, 8x8 tiles) and edge-preserving bilateral filtering keep 3 px bridges intact.",
  },
  {
    key: "stage_3",
    title: "Stage 3 — Subpixel geometric registration",
    text: "Coarse phase/ORB+RANSAC alignment refined with metric-gated ECC and local shift field, validated against the 2.5 px RMSE gate.",
  },
  {
    key: "stage_4",
    title: "Stage 4 — Copper segmentation",
    text: "Uniform-polarity copper masks (white = copper, black = substrate) with border exclusion to prevent warp-edge slivers.",
  },
  {
    key: "stage_5",
    title: "Stage 5 — Directional logical difference",
    text: "Missing copper (red: G and not T) and extra copper (cyan: T and not G) are kept separate for topology classification.",
  },
  {
    key: "stage_6",
    title: "Stage 6 — Morphological filtering",
    text: "3 px elliptical opening removes thin registration slivers, 5 px closing consolidates fragments, and the 24 px2 area gate suppresses speckle.",
  },
  {
    key: "stage_7",
    title: "Stage 7 — Connectivity & distance transform",
    text: "Local window component counts (N_ref -> N_test), ring enclosure, adjacency, and neck-opening tests classify every candidate.",
  },
  {
    key: "stage_8",
    title: "Stage 8 — Millimetre coordinate mapping",
    text: "Centroids map to board coordinates X=(u-u0)/S, Y=(v0-v)/S with lower-left origin at the configured station scale.",
  },
  {
    key: "stage_9",
    title: "Stage 9 — Final detections & board decision",
    text: "Severity-ranked register and advisory disposition (IPC-A-600 Class 2 label), gated by mandatory human inspector sign-off.",
  },
];

export const METHOD_STEPS: { n: string; t: string; d: string }[] = [
  {
    n: "STAGES 0-2",
    t: "Acquisition & edge-preserving cleanup",
    d: "CLAHE and bilateral filtering normalise lighting while keeping thin copper links intact.",
  },
  {
    n: "STAGE 3",
    t: "Subpixel alignment + RMSE gate",
    d: "Phase correlation / ORB+RANSAC coarse alignment, ECC refinement, and local shift field checked against a 2.5 px patch-displacement gate.",
  },
  {
    n: "STAGES 4-6",
    t: "Directional difference & morphology",
    d: "Separate missing/extra copper masks cleaned with 3 px opening, 5 px closing, border exclusion, and a calibrated 24 px2 minimum area.",
  },
  {
    n: "STAGES 7-9",
    t: "Topology classification & sign-off",
    d: "Window component deltas, ring and neck-opening tests classify all six defect types, map to mm coordinates, and require human sign-off.",
  },
];

export const DEFECT_CLASSES: { cls: string; name: string; sev: string; hint: string }[] = [
  {
    cls: "open",
    name: "Open circuit",
    sev: "Critical",
    hint: "Copper loss that splits a conductor (N_ref -> N_test rises, or neck-opening severs a <=3 px thread).",
  },
  {
    cls: "short",
    name: "Short circuit",
    sev: "Critical",
    hint: "Extra copper bridging two conductors (window component count drops, e.g. 2 -> 1).",
  },
  {
    cls: "mousebite",
    name: "Mouse bite",
    sev: "Warning",
    hint: "Copper loss along a conductor boundary while the trace remains continuous.",
  },
  {
    cls: "spur",
    name: "Spur",
    sev: "Warning",
    hint: "Extra copper protruding from an existing trace without joining a neighbouring conductor.",
  },
  {
    cls: "spurious_copper",
    name: "Spurious copper",
    sev: "Minor",
    hint: "Isolated extra copper island sitting in an insulating region (0 -> 1).",
  },
  {
    cls: "pinhole",
    name: "Pinhole",
    sev: "Minor",
    hint: "Interior copper void fully surrounded by reference copper (>=85% ring enclosure).",
  },
];
