"use client";

import { AblationData } from "../../lib/types";

const CONFIG_LABELS: Record<string, string> = {
  C1_raw_diff: "1. Raw difference",
  C2_morph: "2. + Morphological filtering",
  C3_min_area: "3. + Calibrated minimum area",
  C4_topology: "4. + Topology-based classification",
};

function Bar({ label, value, max, red }: { label: string; value: number; max: number; red?: boolean }) {
  return (
    <div className="bar-row">
      <div className="bar-label">
        <span>{label}</span>
        <span className="mono">{(value * 100).toFixed(1)}%</span>
      </div>
      <div className={`bar ${red ? "red" : ""}`}>
        <div style={{ width: `${Math.min(100, (value / max) * 100)}%` }} />
      </div>
    </div>
  );
}

export function AblationSection({ data }: { data: AblationData | null }) {
  if (!data) {
    return (
      <div className="panel" style={{ color: "var(--text-dim)" }}>
        Loading ablation results...
      </div>
    );
  }
  const order = ["C1_raw_diff", "C2_morph", "C3_min_area", "C4_topology"];
  return (
    <div style={{ display: "grid", gap: 22 }}>
      <div className="abl-grid">
        {order.map((k) => {
          const r = data.results[k];
          return (
            <div key={k} className="panel">
              <h4 style={{ margin: "0 0 10px", fontSize: 14.5 }}>{CONFIG_LABELS[k]}</h4>
              <Bar label="Detection F1 (IoU >= 0.50)" value={r.detection_f1} max={1} />
              <Bar label="Six-class F1" value={r.six_class_f1} max={1} />
              <Bar label="False positives / image (scaled)" value={Math.min(1, r.fp_per_image / 600)} max={1} red />
              <div className="mono" style={{ fontSize: 12, color: "var(--text-dim)" }}>
                FP/img {r.fp_per_image.toFixed(2)} - precision {(r.precision * 100).toFixed(1)}% - recall{" "}
                {(r.recall * 100).toFixed(1)}% - {r.images} images
              </div>
            </div>
          );
        })}
      </div>

      <div className="table-wrap">
        <table className="register">
          <thead>
            <tr>
              <th>Configuration</th>
              <th>Detection F1 (this repro)</th>
              <th>Detection F1 (published chart)</th>
              <th>Six-class F1 (this repro)</th>
              <th>Six-class F1 (published chart)</th>
              <th>FP / image (this repro)</th>
              <th>FP / image (published chart)</th>
            </tr>
          </thead>
          <tbody>
            {order.map((k, i) => {
              const r = data.results[k];
              const p = data.published_reference[i];
              return (
                <tr key={k}>
                  <td>{CONFIG_LABELS[k].replace(/^\d\. /, "")}</td>
                  <td className="mono">{(r.detection_f1 * 100).toFixed(1)}%</td>
                  <td className="mono">{(p.detection_f1 * 100).toFixed(1)}%</td>
                  <td className="mono">{(r.six_class_f1 * 100).toFixed(1)}%</td>
                  <td className="mono">{(p.six_class_f1 * 100).toFixed(1)}%</td>
                  <td className="mono">{r.fp_per_image.toFixed(2)}</td>
                  <td className="mono">{p.fp_per_image.toFixed(2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="notice" style={{ marginTop: 0 }}>
        {data.matching_note}
      </div>
    </div>
  );
}
