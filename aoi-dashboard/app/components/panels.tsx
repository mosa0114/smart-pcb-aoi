"use client";

import { CaseStudy, RegisterRow } from "../../lib/types";
import { IconAlertCritical, IconAlertWarning, IconCheckCircle, IconInfo } from "./icons";

export function SevBadge({ sev }: { sev: string }) {
  if (sev === "Critical") {
    return (
      <span className="sev critical">
        <IconAlertCritical size={12} />
        {sev}
      </span>
    );
  }
  if (sev === "Warning") {
    return (
      <span className="sev warning">
        <IconAlertWarning size={12} />
        {sev}
      </span>
    );
  }
  return (
    <span className="sev minor">
      <IconInfo size={12} />
      {sev}
    </span>
  );
}

export function RegisterTable({ rows }: { rows: RegisterRow[] }) {
  return (
    <div className="table-wrap">
      <table className="register">
        <thead>
          <tr>
            <th>ID</th>
            <th>Defect</th>
            <th>Severity</th>
            <th>Copper</th>
            <th>Topology</th>
            <th>X, Y (mm)</th>
            <th>Area (mm2)</th>
            <th>IoU</th>
            <th>Classification evidence</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="mono">{r.id}</td>
              <td style={{ fontWeight: 500 }}>{r.defect.replace("_", " ")}</td>
              <td>
                <SevBadge sev={r.severity} />
              </td>
              <td>{r.copper}</td>
              <td className="mono">{r.count}</td>
              <td className="mono">
                ({r.x_mm.toFixed(2)}, {r.y_mm.toFixed(2)})
              </td>
              <td className="mono">{r.area_mm2.toFixed(3)}</td>
              <td className="mono">{r.iou != null ? r.iou.toFixed(2) : "—"}</td>
              <td className="ev">{(r.evidence ?? []).join("; ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DecisionPanel({
  cs,
  onSignoff,
  signoffState,
}: {
  cs: CaseStudy;
  onSignoff: (operator: string, disposition: string) => void;
  signoffState: string;
}) {
  const d = cs.decision;
  const tone =
    d.disposition === "FAIL" ? "fail" : d.disposition === "REVIEW" ? "review" : "pass";
  const Icon =
    tone === "fail" ? IconAlertCritical : tone === "review" ? IconAlertWarning : IconCheckCircle;

  return (
    <div className="decision">
      <div className={`decision-box ${tone}`}>
        <div className="big">
          <Icon size={24} />
          {d.disposition}
        </div>
        <div style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 4 }}>
          Advisory board disposition · {d.ipc_class}
        </div>
        <div className="counts">
          <span className="c">
            <b>{d.counts.Critical ?? 0}</b> Critical
          </span>
          <span className="c">
            <b>{d.counts.Warning ?? 0}</b> Warning
          </span>
          <span className="c">
            <b>{d.counts.Minor ?? 0}</b> Minor
          </span>
        </div>
        <div className="notice">{d.notice}</div>
      </div>
      <div className="panel">
        <h3 className="mini">Disposition Basis</h3>
        <ul style={{ margin: "4px 0 16px", paddingLeft: 18, color: "var(--text-dim)", fontSize: 13.5 }}>
          {(d.reasons ?? []).map((r, i) => (
            <li key={i}>{r}</li>
          ))}
        </ul>
        <h3 className="mini">Inspector Sign-Off (Mandatory Gate)</h3>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = e.currentTarget as HTMLFormElement;
            const op = (f.elements.namedItem("operator") as HTMLInputElement).value;
            const dispo = (f.elements.namedItem("disposition") as HTMLSelectElement).value;
            onSignoff(op, dispo);
          }}
        >
          <div className="upload-row">
            <input
              name="operator"
              aria-label="Inspector name or ID"
              placeholder="Inspector name / ID"
              required
              className="select-input"
              style={{ flex: 1, minWidth: 160 }}
            />
            <select
              name="disposition"
              aria-label="Inspector disposition"
              defaultValue="REJECT"
              className="select-input"
            >
              <option>ACCEPT</option>
              <option>REJECT</option>
              <option>REWORK</option>
              <option>REVIEW</option>
            </select>
            <button className="btn" type="submit">
              Record sign-off
            </button>
          </div>
        </form>
        {signoffState && (
          <div role="status" aria-live="polite" style={{ marginTop: 10, fontSize: 13, color: "var(--green)" }}>
            {signoffState}
          </div>
        )}
        <div style={{ marginTop: 12, fontSize: 12, color: "var(--text-muted)" }}>
          Formal acceptance requires the applicable board specification, calibrated measurements,
          and human inspector authorization.
        </div>
      </div>
    </div>
  );
}
