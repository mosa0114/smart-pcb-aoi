"use client";

import Link from "next/link";
import { useState } from "react";
import { asset } from "../lib/api";
import { IconArrowRight, IconBook, IconFiducial, IconLayers } from "./components/icons";
import { SiteShell } from "./components/site_shell";

const VIEWS = [
  {
    id: "stage9",
    label: "Stage 9 · Zones",
    src: "/stages/stage_9.png",
    alt: "DeepPCB 44000012 Stage 9 aligned board with 10 numbered defect zones",
    caption: "DeepPCB 44000012 · Aligned Board + Numbered Defect Zones",
  },
  {
    id: "stage5",
    label: "Stage 5 · Diff",
    src: "/stages/stage_5.png",
    alt: "DeepPCB 44000012 Stage 5 directional copper difference map",
    caption: "Directional Copper Difference · Red = Missing, Cyan = Extra",
  },
  {
    id: "zoom",
    label: "Fig 9 · Zoom",
    src: "/stages/zoom_gallery.png",
    alt: "Figure 9 microscopic zoom gallery across all six defect classes",
    caption: "Figure 9 · Microscopic Zoom Gallery (All 6 Defect Classes)",
  },
] as const;

export default function HomePage() {
  const [viewIdx, setViewIdx] = useState(0);
  const current = VIEWS[viewIdx];

  return (
    <SiteShell>
      <section className="hero">
        <div className="container">
          <div className="hero-split">
            <div>
              <div className="kicker">Smart PCB AOI v3.0 · Optical Metrology Bench</div>
              <h1>Deterministic PCB optical inspection across KiCad &amp; CNC boards</h1>
              <p className="lede">
                Compare an original KiCad or golden-reference layout against a manufactured board
                scan with automatic size, rotation, and perspective rectification — statelessly in
                memory, with full stage auditability and zero database storage.
              </p>

              <div className="hero-actions">
                <Link href="/inspect/" className="btn">
                  Open Live Inspection
                  <IconArrowRight size={14} />
                </Link>
                <Link href="/case-study/" className="btn ghost">
                  Explore Case Studies
                </Link>
              </div>

              <div className="spec-line mono">
                <span>
                  <b>ALIGNMENT</b> SIFT + MAGSAC + Phase/ECC
                </span>
                <span>
                  <b>CLASSES</b> 6 topological rules
                </span>
                <span>
                  <b>GATE</b> IPC-A-600 Class 2
                </span>
              </div>
            </div>

            <div className="optical-frame">
              <div className="optical-bar">
                <span className="mono" style={{ color: "var(--text-dim)" }}>
                  OPTICAL VIEWPORT · 44000012
                </span>
                <div className="optical-tabs" role="tablist" aria-label="Optical preview stage">
                  {VIEWS.map((v, i) => (
                    <button
                      key={v.id}
                      type="button"
                      role="tab"
                      aria-selected={viewIdx === i}
                      className={`optical-tab ${viewIdx === i ? "active" : ""}`}
                      onClick={() => setViewIdx(i)}
                    >
                      {v.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="optical-viewport">
                <img src={asset(current.src)} alt={current.alt} />
              </div>
              <div className="optical-foot">
                <div>
                  MATCHED TP
                  <b className="mono">10 / 10 (0 FP)</b>
                </div>
                <div>
                  MEAN IoU
                  <b className="mono">0.7571</b>
                </div>
                <div>
                  WARM LATENCY
                  <b className="mono">~55 ms CPU</b>
                </div>
              </div>
            </div>
          </div>

          <div className="telemetry-strip">
            <div className="telemetry-cell">
              <div className="l">Case Study 44000012</div>
              <div className="v mono">10 / 10</div>
              <div className="s">TP = 10, FP = 0, FN = 0 · Mean IoU 0.7571</div>
            </div>
            <div className="telemetry-cell">
              <div className="l">500-Image Ablation (C4)</div>
              <div className="v mono">75.4% / 67.0%</div>
              <div className="s">Det-F1 / 6-Class F1 · FP/img 3.75 (IoU ≥ 0.50)</div>
            </div>
            <div className="telemetry-cell">
              <div className="l">Warm CPU Latency</div>
              <div className="v mono">~55 ms</div>
              <div className="s">10 audit stages + Figure 9 microscopic zoom</div>
            </div>
            <div className="telemetry-cell">
              <div className="l">Stateless Live Mode</div>
              <div className="v mono">0 DB writes</div>
              <div className="s">Any resolution · Auto polarity &amp; homography</div>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="tag">Workspaces</span>
            <h2>Three dedicated stations</h2>
          </div>
          <p className="section-sub">
            Each workflow is isolated into its own page: live stateless comparison, validated
            benchmark walkthroughs, and engineering documentation.
          </p>

          <div className="station-index">
            <Link href="/inspect/" className="station-link primary">
              <span className="station-num">
                <IconFiducial size={15} />
                01 / LIVE BENCH
              </span>
              <h3>Live PCB Inspection</h3>
              <p>
                Upload an original KiCad or golden reference and a result board scan. Previews
                immediately, aligns across size or tilt differences, and keeps zero images in the
                database.
              </p>
              <span className="station-cta">
                Launch Live Bench <IconArrowRight size={13} />
              </span>
            </Link>

            <Link href="/case-study/" className="station-link">
              <span className="station-num">
                <IconLayers size={15} />
                02 / VALIDATION
              </span>
              <h3>Case Studies &amp; 10-Stage Steps</h3>
              <p>
                Walk through DeepPCB 44000012 and the KiCad Yellow CNC 6-class board across all ten
                pipeline stages, Figure 9 zoom gallery, and the 500-image ablation benchmark.
              </p>
              <span className="station-cta">
                Inspect Case Studies <IconArrowRight size={13} />
              </span>
            </Link>

            <Link href="/method/" className="station-link">
              <span className="station-num">
                <IconBook size={15} />
                03 / ARCHITECTURE
              </span>
              <h3>Platform Guide &amp; Method</h3>
              <p>
                Technical reference covering SIFT/MAGSAC perspective rectification, 2D structure
                tensor RMSE gating, topological six-class rules, and IPC-A-600 Class 2 sign-off.
              </p>
              <span className="station-cta">
                Read Architecture Guide <IconArrowRight size={13} />
              </span>
            </Link>
          </div>
        </div>
      </section>
    </SiteShell>
  );
}
