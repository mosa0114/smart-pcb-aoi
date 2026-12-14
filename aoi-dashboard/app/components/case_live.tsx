"use client";

import { useState } from "react";
import { apiUrl, asset } from "../../lib/api";
import { CaseStudy, STAGE_LABELS, STAGE_NOTES } from "../../lib/types";
import { RegisterTable, DecisionPanel } from "./panels";

function stageUrl(cs: CaseStudy | null, idx: number, live: boolean) {
  const key = `stage_${idx}`;
  if (live && cs?.stage_images?.[key]) return apiUrl(cs.stage_images[key]);
  return asset(`/stages/${key}.png`);
}

export function StageGallery({ cs, live }: { cs: CaseStudy | null; live: boolean }) {
  const [sel, setSel] = useState(9);
  const note = STAGE_NOTES[sel];
  return (
    <div>
      <div className="stage-strip">
        {STAGE_NOTES.map((s, i) => (
          <div
            key={s.key}
            role="button"
            tabIndex={0}
            aria-pressed={sel === i}
            className={`stage-thumb ${sel === i ? "sel" : ""}`}
            onClick={() => setSel(i)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setSel(i);
              }
            }}
          >
            <img src={stageUrl(cs, i, live)} alt={s.title} />
            <div className="cap">{STAGE_LABELS[s.key]}</div>
          </div>
        ))}
      </div>
      <div className="stage-view">
        <img className="main" src={stageUrl(cs, sel, live)} alt={note.title} />
        <div className="stage-notes">
          <h3>{note.title}</h3>
          <p>{note.text}</p>
          {cs?.alignment && (
            <div className="timing">
              Registration
              <b>
                {cs.alignment.method} - {cs.alignment.rmse_px?.toFixed(2)} px RMSE
              </b>
              accepted: {String(cs.alignment.accepted)}
            </div>
          )}
          {cs?.timings_ms && (
            <div className="timing" style={{ marginTop: 10 }}>
              Image processing time
              <b>{cs.total_ms?.toFixed(1)} ms</b>
              reference: 148.1 ms
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function CaseSection({
  cs,
  live,
  onSignoff,
  signoffState,
}: {
  cs: CaseStudy | null;
  live: boolean;
  onSignoff: (operator: string, disposition: string) => void;
  signoffState: string;
}) {
  if (!cs) {
    return (
      <div className="panel" style={{ color: "var(--text-dim)" }}>
        Loading case study from the inspection service...
      </div>
    );
  }
  const m = cs.metrics;
  const zoomSrc = live && cs.zoom_gallery_url ? apiUrl(cs.zoom_gallery_url) : asset("/stages/zoom_gallery.png");
  return (
    <div style={{ display: "grid", gap: 26 }}>
      <StageGallery cs={cs} live={live} />
      <div>
        <h3 className="mini">Microscopic zoom gallery — all detected defect classes (Figure 9)</h3>
        <img className="zoom-gallery" src={zoomSrc} alt="Microscopic zoom gallery of detected defect classes" />
      </div>
      <div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 8 }}>
          <h3 className="mini" style={{ margin: 0 }}>Defect register - DeepPCB {cs.sample_id}</h3>
          {live && cs.run_id && (
            <div style={{ display: "flex", gap: 12, fontSize: 13 }}>
              <a href={apiUrl(`/api/runs/${encodeURIComponent(cs.run_id)}/register.csv`)} download>
                Download CSV
              </a>
              <a href={apiUrl(`/api/runs/${encodeURIComponent(cs.run_id)}/report.pdf`)} target="_blank" rel="noreferrer">
                Download PDF report
              </a>
            </div>
          )}
        </div>
        <RegisterTable rows={cs.register} />
      </div>
      <DecisionPanel cs={cs} onSignoff={onSignoff} signoffState={signoffState} />
      {m && (
        <div className="timing-grid">
          <div className="timing">
            Matched defects
            <b>
              {m.tp} / {m.gt_count}
            </b>
            TP={m.tp} FP={m.fp} FN={m.fn}
          </div>
          <div className="timing">
            Mean matched IoU
            <b>{m.mean_matched_iou?.toFixed(4)}</b>
            published: 0.7087
          </div>
          <div className="timing">
            Processing time
            <b>{cs.total_ms?.toFixed(1)} ms</b>
            published: 148.1 ms
          </div>
          <div className="timing">
            Registration RMSE
            <b>{cs.alignment.rmse_px?.toFixed(2)} px</b>
            gate: 2.5 px
          </div>
        </div>
      )}
    </div>
  );
}

export function LiveSection() {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<CaseStudy | null>(null);
  const [useGolden, setUseGolden] = useState(true);
  const [brightCopper, setBrightCopper] = useState(false);
  const [fileName, setFileName] = useState("");
  const [refFileName, setRefFileName] = useState("");
  const [liveSignoffState, setLiveSignoffState] = useState("");

  async function submitFormData(form: FormData) {
    setBusy(true);
    setErr("");
    setResult(null);
    setLiveSignoffState("");
    try {
      const res = await fetch("/api/inspect", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok || data.error) {
        setErr(data.detail || data.error || `service returned ${res.status}`);
      } else {
        setResult(data);
      }
    } catch (e2: unknown) {
      const msg = e2 instanceof Error ? e2.message : String(e2);
      setErr(msg);
    } finally {
      setBusy(false);
    }
  }

  async function run(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData();
    const inspFile = (e.currentTarget.elements.namedItem("inspection") as HTMLInputElement | null)?.files?.[0];
    const refFile = (e.currentTarget.elements.namedItem("reference") as HTMLInputElement | null)?.files?.[0];

    if (!inspFile) {
      await replayCaseStudy();
      return;
    }
    form.append("inspection", inspFile);
    if (useGolden) {
      form.append("use_case_reference", "true");
    } else if (refFile) {
      form.append("reference", refFile);
      form.append("use_case_reference", "false");
    } else {
      setErr("Upload a golden reference image or check 'compare against the 44000012 golden reference'.");
      return;
    }
    form.append("settings_patch", JSON.stringify({ copper_is_dark: !brightCopper }));
    await submitFormData(form);
  }

  async function replayCaseStudy() {
    setBusy(true);
    setErr("");
    try {
      const form = new FormData();
      form.append("use_case_reference", "true");
      const blob = await fetch("/case_44000012_test.jpg").then((r) => r.blob());
      form.append("inspection", new File([blob], "case_44000012_test.jpg", { type: "image/jpeg" }));
      await submitFormData(form);
    } catch (e2: unknown) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
      setBusy(false);
    }
  }

  async function signoffLive(operator: string, disposition: string) {
    if (!result?.run_id) return;
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(result.run_id)}/signoff`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ operator, disposition, notes: "live inspection sign-off" }),
      });
      const data = await resp.json();
      setLiveSignoffState(
        resp.ok && data.recorded
          ? `Sign-off recorded for ${result.run_id}: ${disposition} by ${operator}.`
          : data?.detail || "Sign-off failed."
      );
    } catch {
      setLiveSignoffState("Sign-off storage unavailable.");
    }
  }

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <form onSubmit={run}>
        <div className="upload-row">
          <label className="file-label">
            <input
              type="file"
              name="inspection"
              accept="image/png,image/jpeg"
              onChange={(e) => setFileName(e.target.files?.[0]?.name ?? "")}
            />
            {fileName ? `Inspection: ${fileName}` : "Choose inspection image (PNG / JPEG)"}
          </label>
          {!useGolden && (
            <label className="file-label">
              <input
                type="file"
                name="reference"
                accept="image/png,image/jpeg"
                onChange={(e) => setRefFileName(e.target.files?.[0]?.name ?? "")}
              />
              {refFileName ? `Reference: ${refFileName}` : "Choose golden reference (PNG / JPEG)"}
            </label>
          )}
          <label className="check">
            <input type="checkbox" checked={useGolden} onChange={(e) => setUseGolden(e.target.checked)} />
            compare against the 44000012 golden reference
          </label>
          {!useGolden && (
            <label className="check">
              <input type="checkbox" checked={brightCopper} onChange={(e) => setBrightCopper(e.target.checked)} />
              bright copper (yellow / CNC render)
            </label>
          )}
          <button className="btn" type="submit" disabled={busy}>
            {busy ? "Inspecting..." : "Run inspection"}
          </button>
          <button className="btn ghost" type="button" disabled={busy} onClick={replayCaseStudy}>
            {busy ? "..." : "Replay case study"}
          </button>
        </div>
        <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--text-dim)" }}>
          The inspection runs on this server against the live OpenCV pipeline (~50-200 ms). Uncheck
          the reference box to upload your own golden reference board image.
        </div>
        {err && <div className="err">{err}</div>}
      </form>

      {result && (
        <div style={{ display: "grid", gap: 18 }}>
          <DecisionPanel cs={result} onSignoff={signoffLive} signoffState={liveSignoffState} />
          <div className="panel">
            <div className="timing-grid" style={{ marginTop: 0 }}>
              <div className="timing">
                Run id
                <b className="mono" style={{ fontSize: 13 }}>
                  {result.run_id}
                </b>
              </div>
              <div className="timing">
                Total time
                <b>{result.total_ms?.toFixed(1)} ms</b>
              </div>
              <div className="timing">
                Registration
                <b>
                  {result.alignment.method} - {result.alignment.rmse_px?.toFixed(2)} px
                </b>
              </div>
              <div className="timing">
                Exports
                <div style={{ display: "flex", gap: 12, marginTop: 4, fontSize: 13 }}>
                  <a href={`/api/runs/${encodeURIComponent(result.run_id)}/register.csv`} download>
                    CSV register
                  </a>
                  <a href={`/api/runs/${encodeURIComponent(result.run_id)}/report.pdf`} target="_blank" rel="noreferrer">
                    PDF report
                  </a>
                </div>
              </div>
            </div>
          </div>
          <div>
            <h3 className="mini">Detected defects</h3>
            {result.register.length === 0 ? (
              <div className="panel" style={{ color: "var(--text-dim)" }}>
                {result.decision.disposition === "REVIEW"
                  ? "Registration did not pass the RMSE gate — board flagged for REVIEW / recapture."
                  : "No defects above the catalogued minimum area - board reads PASS."}
              </div>
            ) : (
              <RegisterTable rows={result.register} />
            )}
          </div>
          {result.zoom_gallery_url && (
            <div>
              <h3 className="mini">Microscopic zoom gallery</h3>
              <img className="zoom-gallery" src={result.zoom_gallery_url} alt="Microscopic zoom gallery for this run" />
            </div>
          )}
          <div>
            <h3 className="mini">Stage images for this run</h3>
            <div className="stage-strip">
              {[0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => (
                <a key={i} className="stage-thumb" href={stageUrl(result, i, true)} target="_blank" rel="noreferrer">
                  <img src={stageUrl(result, i, true)} alt={`stage ${i}`} />
                  <div className="cap">{STAGE_LABELS[`stage_${i}`]}</div>
                </a>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
