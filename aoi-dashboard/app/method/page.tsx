"use client";

import Link from "next/link";
import { DEFECT_CLASSES, METHOD_STEPS, STAGE_NOTES } from "../../lib/types";
import { IconArrowRight } from "../components/icons";
import { SevBadge } from "../components/panels";
import { SiteShell } from "../components/site_shell";

export default function MethodPage() {
  return (
    <SiteShell>
      <section className="page-banner">
        <div className="container">
          <div className="kicker">Station 03 · Platform Guide &amp; Architecture</div>
          <h1>How Smart PCB AOI Inspects Boards &amp; Classifies Defects</h1>
          <p>
            A deterministic, CPU-fast computer-vision pipeline combining reference comparison with
            local copper topology — no neural network training required, transparent evidence for
            every defect, and mandatory human inspector sign-off.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container" style={{ display: "grid", gap: 32 }}>
          <div>
            <div className="section-head">
              <span className="tag">Pipeline Overview</span>
              <h2>Four Core Processing Blocks</h2>
            </div>
            <div className="method-grid">
              {METHOD_STEPS.map((s) => (
                <div key={s.n} className="method-card">
                  <div className="n">{s.n}</div>
                  <h4>{s.t}</h4>
                  <p>{s.d}</p>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="section-head">
              <span className="tag">KiCad &amp; Camera Support</span>
              <h2>Size-, Rotation-, and Perspective-Invariant Live Comparison</h2>
            </div>
            <div className="method-grid">
              <div className="method-card">
                <div className="n">STEP A · POLARITY</div>
                <h4>Automatic Copper Polarity Detection</h4>
                <p>
                  Detects whether copper is bright (KiCad yellow/gold renders or reflective CNC
                  copper) or dark (DeepPCB binary scans), with manual override available in Live
                  Inspection.
                </p>
              </div>
              <div className="method-card">
                <div className="n">STEP B · HOMOGRAPHY</div>
                <h4>SIFT + Lowe Ratio + USAC_MAGSAC</h4>
                <p>
                  Matches keypoints across different image sizes, rotations (0/90/180/270°), and 3D
                  perspective tilt, combined with 4-corner board quadrilateral rectification when a
                  board margin is present.
                </p>
              </div>
              <div className="method-card">
                <div className="n">STEP C · SAFETY GATE</div>
                <h4>2D Structure-Tensor RMSE Gate (2.5 px)</h4>
                <p>
                  Evaluates residual patch displacement only on 2D corners (eliminating 1D straight
                  trace aperture drift). If two images do not match, the platform halts and returns
                  REVIEW instead of issuing false defects.
                </p>
              </div>
              <div className="method-card">
                <div className="n">STEP D · STATELESS</div>
                <h4>In-Memory Processing (Zero DB Storage)</h4>
                <p>
                  The Live Inspection page (/inspect/) runs entirely in memory via
                  POST /api/inspect-live and returns stage images, Figure 9 zoom gallery, and CSV
                  directly without saving images to disk or SQLite.
                </p>
              </div>
            </div>
          </div>

          <div>
            <div className="section-head">
              <span className="tag">Classification Catalogue</span>
              <h2>The Six Defect Classes &amp; Severity Ranking</h2>
            </div>
            <div className="method-grid">
              {DEFECT_CLASSES.map((d) => (
                <div key={d.cls} className="method-card">
                  <h4 style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
                    <span>{d.name}</span>
                    <SevBadge sev={d.sev} />
                  </h4>
                  <p>{d.hint}</p>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="section-head">
              <span className="tag">Ten Stages</span>
              <h2>Stage-by-Stage Audit Trail</h2>
            </div>
            <div className="table-wrap">
              <table className="register">
                <thead>
                  <tr>
                    <th>Stage</th>
                    <th>Function</th>
                  </tr>
                </thead>
                <tbody>
                  {STAGE_NOTES.map((s) => (
                    <tr key={s.key}>
                      <td className="mono" style={{ whiteSpace: "nowrap" }}>
                        {s.title}
                      </td>
                      <td style={{ color: "var(--text-dim)" }}>{s.text}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 16 }}>
            <div style={{ color: "var(--text-dim)", fontSize: 14 }}>
              Compare your KiCad reference layout against a manufactured result board in memory.
            </div>
            <div style={{ display: "flex", gap: 10 }}>
              <Link href="/case-study/" className="btn ghost">
                View Case Studies
              </Link>
              <Link href="/inspect/" className="btn">
                Open Live Inspection
                <IconArrowRight size={14} />
              </Link>
            </div>
          </div>
        </div>
      </section>
    </SiteShell>
  );
}
