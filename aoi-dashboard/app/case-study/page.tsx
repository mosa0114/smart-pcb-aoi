"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiUrl, asset } from "../../lib/api";
import { AblationData, CaseStudy } from "../../lib/types";
import { AblationSection } from "../components/ablation";
import { CaseSection } from "../components/case_live";
import { IconArrowRight } from "../components/icons";
import { SiteShell, useHealth } from "../components/site_shell";

export default function CaseStudyPage() {
  const { live } = useHealth();
  const [activeExample, setActiveExample] = useState<"deeppcb" | "kicad">("deeppcb");
  const [cs, setCs] = useState<CaseStudy | null>(null);
  const [ablation, setAblation] = useState<AblationData | null>(null);
  const [signoffState, setSignoffState] = useState("");

  useEffect(() => {
    (async () => {
      let loaded = false;
      try {
        const c = await fetch(apiUrl("/api/case-study")).then((r) => r.json());
        if (c?.ok) {
          setCs(c);
          loaded = true;
        }
      } catch {
        /* fallback */
      }
      if (!loaded) {
        try {
          const s = await fetch(asset("/showcase.json")).then((r) => r.json());
          if (s?.ok) setCs(s);
        } catch {
          /* ignore */
        }
      }
      try {
        const a = await fetch(apiUrl("/api/ablation")).then((r) => r.json());
        if (a?.results) setAblation(a);
        else throw new Error("no results");
      } catch {
        try {
          const a = await fetch(asset("/showcase-ablation.json")).then((r) => r.json());
          if (a?.results) setAblation(a);
        } catch {
          /* ignore */
        }
      }
    })();
  }, []);

  async function signoff(operator: string, disposition: string) {
    if (!cs?.run_id) {
      setSignoffState("No active inspection run loaded.");
      return;
    }
    try {
      const resp = await fetch(apiUrl(`/api/runs/${encodeURIComponent(cs.run_id)}/signoff`), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operator, disposition, notes: "case study review" }),
      });
      const res = await resp.json();
      setSignoffState(
        resp.ok && res.recorded
          ? `Sign-off recorded for ${cs.run_id}: ${disposition} by ${operator}.`
          : res?.detail || "Sign-off storage unavailable."
      );
    } catch {
      setSignoffState("Sign-off storage unavailable (static GitHub Pages showcase mode).");
    }
  }

  return (
    <SiteShell>
      <section className="page-banner">
        <div className="container">
          <div className="kicker">Station 02 · Case Studies &amp; 500-Image Validation</div>
          <h1>Two Validated Board Examples &amp; Ten-Stage Walkthrough</h1>
          <p>
            Inspect the published DeepPCB 44000012 benchmark (10/10 matched defects) alongside a
            real KiCad 3D yellow-copper CNC board carrying all six defect classes, followed by the
            full 500-image ablation study.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="example-tabs" role="tablist" aria-label="Validated board examples">
            <button
              type="button"
              role="tab"
              aria-selected={activeExample === "deeppcb"}
              className={`tab-btn ${activeExample === "deeppcb" ? "active" : ""}`}
              onClick={() => setActiveExample("deeppcb")}
            >
              Example 1 · DeepPCB 44000012 (10 / 10 Defects)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeExample === "kicad"}
              className={`tab-btn ${activeExample === "kicad" ? "active" : ""}`}
              onClick={() => setActiveExample("kicad")}
            >
              Example 2 · KiCad Yellow CNC Board (6 / 6 Classes)
            </button>
          </div>

          {activeExample === "deeppcb" ? (
            <CaseSection cs={cs} live={live} onSignoff={signoff} signoffState={signoffState} />
          ) : (
            <div style={{ display: "grid", gap: 24 }}>
              <div className="compare-grid">
                <div className="compare-card">
                  <img src={asset("/demos/pcb_reference.png")} alt="KiCad Original Reference Board" />
                  <div className="cap">Original KiCad Golden Reference (Bright Yellow Copper / Brown Substrate)</div>
                </div>
                <div className="compare-card">
                  <img src={asset("/demos/pcb_with_6_defects.png")} alt="KiCad Board with 6 Injected Defects" />
                  <div className="cap">Result Board Containing All 6 Defect Classes (Open, Short, Spur, Mouse Bite, Pinhole, Spurious Copper)</div>
                </div>
              </div>
              <div>
                <h3 className="mini">Verified Detection Output — 6 / 6 Defect Classes (0 False Positives)</h3>
                <img
                  className="zoom-gallery"
                  src={asset("/demos/kicad_zoom_gallery.png")}
                  alt="KiCad 6-class microscopic zoom gallery"
                />
              </div>
              <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16 }}>
                <div style={{ color: "var(--text-dim)", fontSize: 14 }}>
                  Test this KiCad pair or upload your own KiCad layout and camera/result image.
                </div>
                <Link href="/inspect/" className="btn">
                  Try it in Live Inspection
                  <IconArrowRight size={14} />
                </Link>
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-head">
            <span className="tag">Benchmark Validation</span>
            <h2>Ablation study on the 500-image DeepPCB test split</h2>
          </div>
          <p className="section-sub">
            Four successive configurations isolate each stage on all 500 official DeepPCB test
            pairs: C4 achieves 75.4% Detection F1, 67.0% Six-Class F1, and 3.75 FP/image at
            IoU ≥ 0.50 (and 76.0% / 67.5% under the official DeepPCB IoU &gt; 0.33 protocol).
          </p>
          <AblationSection data={ablation} />
        </div>
      </section>
    </SiteShell>
  );
}
