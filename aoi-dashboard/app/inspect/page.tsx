"use client";

import { useEffect, useRef, useState } from "react";
import { apiUrl, asset, getApiBase, setApiBase } from "../../lib/api";
import { runBrowserInspection } from "../../lib/browser_aoi";
import { CaseStudy, STAGE_LABELS, STAGE_NOTES } from "../../lib/types";
import {
  IconAlertCritical,
  IconAlertWarning,
  IconCheckCircle,
  IconDownload,
  IconShield,
  IconUpload,
} from "../components/icons";
import { RegisterTable } from "../components/panels";
import { SiteShell, useHealth } from "../components/site_shell";

interface LoadedImage {
  file: File;
  previewUrl: string;
  width: number;
  height: number;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fileToJpegDataUrl(file: File, maxDim = 1200): Promise<string> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      try {
        const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight, 1));
        const w = Math.max(1, Math.round(img.naturalWidth * scale));
        const h = Math.max(1, Math.round(img.naturalHeight * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("Canvas unavailable");
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/jpeg", 0.88));
      } catch (e) {
        reject(e);
      } finally {
        URL.revokeObjectURL(url);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`Could not encode ${file.name}`));
    };
    img.src = url;
  });
}

function openPrintablePdfReport(
  result: CaseStudy,
  refDataUrl: string | null,
  testDataUrl: string | null
) {
  const win = window.open("", "_blank");
  if (!win) {
    throw new Error("Pop-up blocked — allow pop-ups or connect the FastAPI backend for direct PDF download.");
  }
  const disp = escapeHtml(result.decision.disposition);
  const rowsHtml =
    result.register.length === 0
      ? `<tr><td colspan="8">No defects detected above minimum area.</td></tr>`
      : result.register
          .map(
            (r) =>
              `<tr>
                <td>${r.id}</td>
                <td><b>${escapeHtml(r.defect)}</b></td>
                <td>${escapeHtml(r.severity)}</td>
                <td>${escapeHtml(r.copper)}</td>
                <td>${escapeHtml(r.count)}</td>
                <td>${r.x_mm.toFixed(2)}, ${r.y_mm.toFixed(2)}</td>
                <td>${r.area_mm2.toFixed(3)}</td>
                <td>${escapeHtml((r.evidence || []).slice(0, 2).join("; ") || "-")}</td>
              </tr>`
          )
          .join("");

  const imgCard = (src: string | null | undefined, cap: string) =>
    src
      ? `<figure><img src="${src}" alt="${escapeHtml(cap)}" /><figcaption>${escapeHtml(cap)}</figcaption></figure>`
      : "";

  const html = `<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<title>Smart PCB AOI Report — ${escapeHtml(result.sample_id || "live")}</title>
<style>
  body { font-family: "Segoe UI", Arial, sans-serif; color: #0f172a; margin: 24px; font-size: 12px; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  h2 { font-size: 13px; text-transform: uppercase; letter-spacing: 0.06em; margin: 18px 0 8px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }
  .meta { color: #475569; margin-bottom: 12px; }
  .banner { padding: 10px 14px; border-radius: 6px; border: 1.5px solid #0f172a; margin-bottom: 12px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  figure { margin: 0; border: 1px solid #cbd5e1; padding: 6px; border-radius: 4px; text-align: center; page-break-inside: avoid; }
  figure img { max-width: 100%; max-height: 240px; object-fit: contain; }
  figcaption { font-size: 10.5px; color: #475569; margin-top: 4px; }
  .zoom { width: 100%; max-height: 320px; object-fit: contain; border: 1px solid #cbd5e1; border-radius: 4px; }
  table { width: 100%; border-collapse: collapse; font-size: 11px; }
  th, td { border: 1px solid #cbd5e1; padding: 5px 6px; text-align: left; }
  th { background: #f1f5f9; }
  @media print { .no-print { display: none; } body { margin: 12px; } }
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:12px;">
    <button onclick="window.print()" style="padding:8px 14px;font-weight:700;cursor:pointer;">Save / Print as PDF</button>
  </div>
  <h1>Smart PCB AOI — Optical Inspection Report</h1>
  <div class="meta">Sample: <b>${escapeHtml(result.sample_id || "live")}</b> · Run: <b>${escapeHtml(result.run_id || "stateless")}</b> · Mode: Stateless (0 DB writes)</div>
  <div class="banner">
    <b>Advisory Disposition: ${disp}</b> · ${escapeHtml(result.decision.ipc_class)} ·
    Critical: ${result.decision.counts.Critical ?? 0}, Warning: ${result.decision.counts.Warning ?? 0}, Minor: ${result.decision.counts.Minor ?? 0}
    <div style="margin-top:4px;color:#475569;">${escapeHtml(result.decision.notice || "")}</div>
  </div>
  ${refDataUrl || testDataUrl ? `<h2>Input Board Images</h2><div class="grid">${imgCard(refDataUrl, "Original KiCad / Reference Board")}${imgCard(testDataUrl, "Manufactured / Result Board")}</div>` : ""}
  <h2>Inspection Analysis (Difference &amp; Detections)</h2>
  <div class="grid">
    ${imgCard(result.stage_images?.stage_5, "Stage 5 — Directional Difference (Red=Missing, Cyan=Extra)")}
    ${imgCard(result.stage_images?.stage_9, "Stage 9 — Aligned Board with Numbered Defect Zones")}
  </div>
  ${result.zoom_gallery_url ? `<h2>Microscopic Zoom Gallery (Figure 9)</h2><img class="zoom" src="${result.zoom_gallery_url}" alt="Zoom gallery" />` : ""}
  <h2>Detected Defect Register (${result.register.length})</h2>
  <table>
    <thead><tr><th>ID</th><th>Class</th><th>Severity</th><th>Copper</th><th>N ref→test</th><th>X, Y (mm)</th><th>Area (mm²)</th><th>Evidence</th></tr></thead>
    <tbody>${rowsHtml}</tbody>
  </table>
  <h2>Mandatory Human Sign-Off</h2>
  <p>Inspector: ______________________ &nbsp;&nbsp; Disposition: [ ] ACCEPT &nbsp; [ ] REWORK &nbsp; [ ] REJECT</p>
  <p>Date: ______________ &nbsp;&nbsp; Signature: _______________________________</p>
</body>
</html>`;
  win.document.open();
  win.document.write(html);
  win.document.close();
  setTimeout(() => win.print(), 300);
}

function decisionTone(d: string): "fail" | "review" | "pass" {
  if (d === "FAIL") return "fail";
  if (d === "REVIEW") return "review";
  return "pass";
}

function DecisionIcon({ tone }: { tone: "fail" | "review" | "pass" }) {
  if (tone === "fail") return <IconAlertCritical size={24} />;
  if (tone === "review") return <IconAlertWarning size={24} />;
  return <IconCheckCircle size={24} />;
}

function ImageUploadSlot({
  title,
  subtitle,
  badge,
  value,
  onPick,
  onClear,
}: {
  title: string;
  subtitle: string;
  badge: string;
  value: LoadedImage | null;
  onPick: (file: File) => void;
  onClear: () => void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [drag, setDrag] = useState(false);

  return (
    <div
      className={`drop-card ${drag ? "drag" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        const f = e.dataTransfer.files?.[0];
        if (f) onPick(f);
      }}
    >
      <div className="drop-head">
        <div>
          <div className="kicker" style={{ fontSize: 10.5, letterSpacing: "0.14em" }}>
            {badge}
          </div>
          <h3>{title}</h3>
        </div>
        {value && (
          <button
            type="button"
            className="btn ghost"
            style={{ padding: "5px 10px", fontSize: 12 }}
            onClick={onClear}
          >
            Clear
          </button>
        )}
      </div>
      <p className="drop-sub">{subtitle}</p>

      <input
        ref={inputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/bmp"
        style={{ display: "none" }}
        aria-label={title}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onPick(f);
          e.target.value = "";
        }}
      />

      <div
        className={`preview-frame ${value ? "has-img" : ""}`}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        aria-label={`Upload ${title}`}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
      >
        {value ? (
          <img src={value.previewUrl} alt={title} />
        ) : (
          <div className="preview-empty">
            <IconUpload size={22} />
            <b>Click or drop image here</b>
            <span>PNG / JPEG · Any resolution or orientation</span>
          </div>
        )}
      </div>

      <div className="meta-bar">
        {value ? (
          <>
            <span className="mono" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {value.file.name}
            </span>
            <span className="mono" style={{ whiteSpace: "nowrap" }}>
              {value.width} × {value.height} px · {formatBytes(value.file.size)}
            </span>
          </>
        ) : (
          <span>No image selected yet</span>
        )}
      </div>
    </div>
  );
}

export default function InspectPage() {
  const [refImg, setRefImg] = useState<LoadedImage | null>(null);
  const [testImg, setTestImg] = useState<LoadedImage | null>(null);
  const [polarity, setPolarity] = useState<"auto" | "bright" | "dark">("auto");
  const [busy, setBusy] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [includePdfImages, setIncludePdfImages] = useState(true);
  const [err, setErr] = useState("");
  const [result, setResult] = useState<CaseStudy | null>(null);
  const [selectedStage, setSelectedStage] = useState(9);
  const [apiInput, setApiInput] = useState("");
  const [healthTick, setHealthTick] = useState(0);
  const { live } = useHealth(healthTick);

  useEffect(() => {
    setApiInput(getApiBase());
  }, []);

  useEffect(() => {
    return () => {
      if (refImg?.previewUrl) URL.revokeObjectURL(refImg.previewUrl);
    };
  }, [refImg]);

  useEffect(() => {
    return () => {
      if (testImg?.previewUrl) URL.revokeObjectURL(testImg.previewUrl);
    };
  }, [testImg]);

  function loadFileInto(file: File, setter: (v: LoadedImage | null) => void) {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      setter({ file, previewUrl: url, width: img.naturalWidth, height: img.naturalHeight });
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      setErr(`Could not preview image: ${file.name}`);
    };
    img.src = url;
  }

  async function loadDemoPair(kind: "kicad" | "deeppcb") {
    setErr("");
    setResult(null);
    try {
      if (kind === "kicad") {
        const [rBlob, tBlob] = await Promise.all([
          fetch(asset("/demos/pcb_reference.png")).then((r) => r.blob()),
          fetch(asset("/demos/pcb_with_6_defects.png")).then((r) => r.blob()),
        ]);
        loadFileInto(new File([rBlob], "kicad_reference.png", { type: "image/png" }), setRefImg);
        loadFileInto(new File([tBlob], "kicad_result_6defects.png", { type: "image/png" }), setTestImg);
        setPolarity("auto");
      } else {
        const [rBlob, tBlob] = await Promise.all([
          fetch(asset("/case_44000012_temp.jpg")).then((r) => r.blob()),
          fetch(asset("/case_44000012_test.jpg")).then((r) => r.blob()),
        ]);
        loadFileInto(new File([rBlob], "44000012_temp.jpg", { type: "image/jpeg" }), setRefImg);
        loadFileInto(new File([tBlob], "44000012_test.jpg", { type: "image/jpeg" }), setTestImg);
        setPolarity("auto");
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }

  async function runCompare() {
    if (!refImg || !testImg) {
      setErr("Upload both the Original KiCad / Reference image and the Result / Inspection image first.");
      return;
    }
    setBusy(true);
    setErr("");
    setResult(null);
    try {
      if (live) {
        const form = new FormData();
        form.append("reference", refImg.file);
        form.append("inspection", testImg.file);
        form.append("polarity", polarity);
        form.append("settings_patch", "{}");
        const resp = await fetch(apiUrl("/api/inspect-live"), { method: "POST", body: form });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          setErr(data.detail || data.error || `Inspection failed (HTTP ${resp.status})`);
        } else {
          setResult(data);
          setSelectedStage(9);
        }
      } else {
        // Static GitHub Pages fallback: run instant HTML5 Canvas inspection right in the browser
        const browserData = await runBrowserInspection(refImg.file, testImg.file, polarity);
        setResult(browserData);
        setSelectedStage(9);
      }
    } catch (e: unknown) {
      try {
        const browserData = await runBrowserInspection(refImg.file, testImg.file, polarity);
        setResult(browserData);
        setSelectedStage(9);
      } catch {
        setErr(e instanceof Error ? e.message : String(e));
      }
    } finally {
      setBusy(false);
    }
  }

  function downloadCsv() {
    if (!result?.register_csv) return;
    const blob = new Blob([result.register_csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `defect_register_${result.sample_id || "live"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function downloadPdf() {
    if (!result) return;
    setPdfBusy(true);
    setErr("");
    try {
      let refDataUrl: string | null = null;
      let testDataUrl: string | null = null;
      if (includePdfImages && refImg && testImg) {
        [refDataUrl, testDataUrl] = await Promise.all([
          fileToJpegDataUrl(refImg.file, 1200),
          fileToJpegDataUrl(testImg.file, 1200),
        ]);
      }

      if (live) {
        const resp = await fetch(apiUrl("/api/inspect-live/report.pdf"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            payload: result,
            reference_image: refDataUrl,
            inspection_image: testDataUrl,
            include_inputs: includePdfImages,
            include_stages: true,
            include_zoom: true,
          }),
        });
        if (!resp.ok) {
          const detail = await resp.text();
          throw new Error(detail || `PDF generation failed (HTTP ${resp.status})`);
        }
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `pcb_aoi_${result.sample_id || "live"}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
      } else {
        openPrintablePdfReport(result, refDataUrl, testDataUrl);
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setPdfBusy(false);
    }
  }

  const sizeDiffers =
    refImg && testImg && (refImg.width !== testImg.width || refImg.height !== testImg.height);
  const tone = result ? decisionTone(result.decision.disposition) : "pass";

  return (
    <SiteShell>
      <section className="page-banner">
        <div className="container">
          <div className="kicker">Station 01 · Stateless In-Memory AOI</div>
          <h1>Compare Original KiCad Layout vs Result Board</h1>
          <p>
            Upload the original KiCad / golden reference board on the left and the manufactured
            result image on the right. Both images preview immediately and are aligned across size,
            rotation, and perspective differences in memory — nothing is saved to the database.
          </p>
        </div>
      </section>

      <section className="section">
        <div className="container" style={{ display: "grid", gap: 20 }}>
          <div className="upload-grid">
            <ImageUploadSlot
              badge="Input 1 · Original"
              title="KiCad / Golden Reference Image"
              subtitle="Exported clean layout from KiCad (2D/3D render) or golden-reference board scan."
              value={refImg}
              onPick={(f) => loadFileInto(f, setRefImg)}
              onClear={() => setRefImg(null)}
            />
            <ImageUploadSlot
              badge="Input 2 · Result"
              title="Manufactured / Result Board Image"
              subtitle="Board scan, camera capture, or edited result image (different resolutions or tilt supported)."
              value={testImg}
              onPick={(f) => loadFileInto(f, setTestImg)}
              onClear={() => setTestImg(null)}
            />
          </div>

          <div className="control-bar">
            <div className="control-group">
              <label style={{ fontSize: 13, color: "var(--text-dim)" }} htmlFor="polarity-select">
                Copper polarity:
              </label>
              <select
                id="polarity-select"
                className="select-input"
                value={polarity}
                onChange={(e) => setPolarity(e.target.value as "auto" | "bright" | "dark")}
              >
                <option value="auto">Auto-detect (Recommended)</option>
                <option value="bright">Bright copper (KiCad yellow / CNC)</option>
                <option value="dark">Dark copper (DeepPCB scan)</option>
              </select>
              <span className="pill-info">
                <IconShield size={13} />
                In-memory only · No DB storage
              </span>
              {sizeDiffers && (
                <span className="pill-warn">
                  <IconAlertWarning size={13} />
                  Different sizes ({refImg.width}×{refImg.height} vs {testImg.width}×{testImg.height}) · Auto alignment
                </span>
              )}
            </div>

            <div className="control-group">
              <button type="button" className="btn ghost" disabled={busy} onClick={() => loadDemoPair("kicad")}>
                Load KiCad Demo
              </button>
              <button type="button" className="btn ghost" disabled={busy} onClick={() => loadDemoPair("deeppcb")}>
                Load DeepPCB Demo
              </button>
              <button type="button" className="btn" disabled={busy || !refImg || !testImg} onClick={runCompare}>
                {busy ? "Aligning & Inspecting..." : "Compare & Inspect"}
              </button>
            </div>
          </div>

          {!live && (
            <div className="control-bar" style={{ borderColor: "rgba(251, 191, 36, 0.35)" }}>
              <div className="control-group" style={{ flex: 1 }}>
                <span className="pill-warn">
                  <IconAlertWarning size={13} />
                  Static Browser Mode
                </span>
                <span style={{ fontSize: 12.5, color: "var(--text-dim)" }}>
                  Optional: connect your local or cloud FastAPI backend URL for full OpenCV SIFT/Homography + 6-class topology:
                </span>
              </div>
              <div className="control-group">
                <input
                  type="url"
                  aria-label="FastAPI backend URL"
                  className="select-input mono"
                  style={{ minWidth: 240 }}
                  placeholder="http://127.0.0.1:8000"
                  value={apiInput}
                  onChange={(e) => setApiInput(e.target.value)}
                />
                <button
                  type="button"
                  className="btn ghost"
                  style={{ padding: "8px 14px", fontSize: 13 }}
                  onClick={() => {
                    setApiBase(apiInput);
                    setHealthTick((t) => t + 1);
                  }}
                >
                  Connect API
                </button>
              </div>
            </div>
          )}

          {err && (
            <div className="err" role="alert">
              {err}
            </div>
          )}

          {result && (
            <div style={{ display: "grid", gap: 24 }} aria-live="polite">
              <div className="control-bar">
                <div className="control-group">
                  <span className="kicker" style={{ fontSize: 11 }}>
                    Optional Report Export
                  </span>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, color: "var(--text-dim)", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={includePdfImages}
                      onChange={(e) => setIncludePdfImages(e.target.checked)}
                    />
                    Embed original &amp; result board images in PDF
                  </label>
                </div>
                <div className="control-group">
                  {result.register_csv && (
                    <button type="button" className="btn ghost" onClick={downloadCsv}>
                      <IconDownload size={14} />
                      Download CSV
                    </button>
                  )}
                  <button type="button" className="btn" disabled={pdfBusy} onClick={downloadPdf}>
                    <IconDownload size={14} />
                    {pdfBusy ? "Building PDF Report..." : "Download PDF Report"}
                  </button>
                </div>
              </div>

              <div className="decision">
                <div className={`decision-box ${tone}`}>
                  <div className="big">
                    <DecisionIcon tone={tone} />
                    <span>{result.decision.disposition}</span>
                  </div>
                  <div style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 4 }}>
                    Advisory disposition · {result.decision.ipc_class} · Stateless run
                  </div>
                  <div className="counts">
                    <span className="c">
                      <b>{result.decision.counts.Critical ?? 0}</b> Critical
                    </span>
                    <span className="c">
                      <b>{result.decision.counts.Warning ?? 0}</b> Warning
                    </span>
                    <span className="c">
                      <b>{result.decision.counts.Minor ?? 0}</b> Minor
                    </span>
                  </div>
                  <div className="notice">{result.decision.notice}</div>
                </div>

                <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 14 }}>
                  <div>
                    <h3 className="mini">Alignment &amp; Pre-processing Summary</h3>
                    <ul style={{ margin: "6px 0 0", paddingLeft: 18, color: "var(--text-dim)", fontSize: 13.5 }}>
                      {(result.decision.reasons ?? []).map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="timing-grid" style={{ marginTop: 0 }}>
                    <div className="timing">
                      Pre-alignment
                      <b className="mono" style={{ fontSize: 13.5 }}>
                        {result.prealign?.method ?? "direct"}
                      </b>
                      inliers: {result.prealign?.inliers ?? 0}
                    </div>
                    <div className="timing">
                      Registration RMSE
                      <b>{result.alignment.rmse_px != null ? `${result.alignment.rmse_px.toFixed(2)} px` : "n/a"}</b>
                      accepted: {String(result.alignment.accepted)}
                    </div>
                    <div className="timing">
                      Copper polarity
                      <b>{result.prealign?.detected_polarity ?? "auto"}</b>
                      stored in DB: {String(result.stored_in_db ?? false)}
                    </div>
                    <div className="timing">
                      Processing time
                      <b>{result.total_ms?.toFixed(1)} ms</b>
                      {result.register_csv && (
                        <button
                          type="button"
                          onClick={downloadCsv}
                          style={{
                            marginTop: 4,
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 5,
                            background: "none",
                            border: "none",
                            padding: 0,
                            color: "var(--copper-bright)",
                            cursor: "pointer",
                            fontSize: 12.5,
                            fontWeight: 650,
                          }}
                        >
                          <IconDownload size={13} />
                          Download CSV
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              <div>
                <h3 className="mini">Side-by-Side Comparison (Difference &amp; Final Detections)</h3>
                <div className="compare-grid">
                  {result.stage_images?.stage_5 && (
                    <div className="compare-card">
                      <img src={result.stage_images.stage_5} alt="Stage 5 Directional Difference" />
                      <div className="cap">Stage 5 — Directional Difference (Red = Missing Copper, Cyan = Extra Copper)</div>
                    </div>
                  )}
                  {result.stage_images?.stage_9 && (
                    <div className="compare-card">
                      <img src={result.stage_images.stage_9} alt="Stage 9 Final Detections" />
                      <div className="cap">Stage 9 — Aligned Board with Numbered Defect Zones</div>
                    </div>
                  )}
                </div>
              </div>

              {result.zoom_gallery_url && (
                <div>
                  <h3 className="mini">Microscopic Zoom Gallery (Figure 9)</h3>
                  <img className="zoom-gallery" src={result.zoom_gallery_url} alt="Microscopic zoom gallery" />
                </div>
              )}

              <div>
                <h3 className="mini">Detected Defect Register ({result.register.length})</h3>
                {result.register.length === 0 ? (
                  <div className="panel" style={{ color: "var(--text-dim)" }}>
                    {result.decision.disposition === "REVIEW"
                      ? "Registration RMSE exceeded the station gate — boards may be different designs or excessively distorted. Please verify both images belong to the same PCB design."
                      : "No defects detected above the minimum area — board reads PASS."}
                  </div>
                ) : (
                  <RegisterTable rows={result.register} />
                )}
              </div>

              {result.stage_images && (
                <div>
                  <h3 className="mini">All 10 Processing Stages (Click to inspect)</h3>
                  <div className="stage-strip">
                    {STAGE_NOTES.map((s, i) =>
                      result.stage_images?.[s.key] ? (
                        <div
                          key={s.key}
                          role="button"
                          tabIndex={0}
                          aria-pressed={selectedStage === i}
                          className={`stage-thumb ${selectedStage === i ? "sel" : ""}`}
                          onClick={() => setSelectedStage(i)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" || e.key === " ") {
                              e.preventDefault();
                              setSelectedStage(i);
                            }
                          }}
                        >
                          <img src={result.stage_images[s.key]} alt={s.title} />
                          <div className="cap">{STAGE_LABELS[s.key]}</div>
                        </div>
                      ) : null
                    )}
                  </div>
                  {result.stage_images[`stage_${selectedStage}`] && (
                    <div className="stage-view">
                      <img
                        className="main"
                        src={result.stage_images[`stage_${selectedStage}`]}
                        alt={STAGE_NOTES[selectedStage].title}
                      />
                      <div className="stage-notes">
                        <h3>{STAGE_NOTES[selectedStage].title}</h3>
                        <p>{STAGE_NOTES[selectedStage].text}</p>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </section>
    </SiteShell>
  );
}
