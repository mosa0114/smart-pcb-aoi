/* Smart PCB AOI dashboard logic (vanilla JS, relative URLs only). */
const $ = (id) => document.getElementById(id);
let stations = [];
let currentInspection = null;

const STAGE_LABELS = {
  stage_0_reference: "Stage 0 - Golden reference",
  stage_1_inspection: "Stage 1 - Inspection input",
  stage_2_preprocess: "Stage 2 - CLAHE + bilateral",
  stage_3_registration: "Stage 3 - ECC registration overlay",
  stage_4_masks: "Stage 4 - Copper masks G | T",
  stage_5_difference: "Stage 5 - Directional difference",
  stage_6_filtered: "Stage 6 - Morphology + min area",
  stage_7_topology: "Stage 7 - Connectivity + distance transform",
  stage_8_coordinates: "Stage 8 - Board coordinates (mm)",
  stage_9_detection: "Stage 9 - Detection result",
};

async function jfetch(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return r.json();
}

async function loadStations() {
  const data = await jfetch("/api/stations");
  stations = data.stations || [];
  const sel = $("station-select");
  sel.innerHTML = "";
  stations.forEach(s => {
    const o = document.createElement("option");
    o.value = s.station_id; o.textContent = s.station_id;
    sel.appendChild(o);
  });
}

async function loadPairs() {
  const data = await jfetch("/api/dataset/pairs?limit=200");
  const sel = $("pair-select");
  sel.innerHTML = "";
  data.pairs.forEach(p => {
    const o = document.createElement("option");
    o.value = p; o.textContent = p;
    sel.appendChild(o);
  });
  if (data.pairs.includes("group44000/44000/44000012")) {
    sel.value = "group44000/44000/44000012";   // case-study sample first
  }
}

async function loadInspections() {
  const data = await jfetch("/api/inspections");
  const ul = $("inspection-list");
  ul.innerHTML = "";
  (data.inspections || []).forEach(insp => {
    const li = document.createElement("li");
    const label = insp.rejected ? "REJ" : (insp.decision || "-");
    const counts = insp.counts && insp.counts.by_severity
      ? `${insp.counts.by_severity.Critical || 0}C/${insp.counts.by_severity.Warning || 0}W/${insp.counts.by_severity.Minor || 0}M`
      : "";
    li.innerHTML = `<span>${insp.inspection_id}<br>
        <span class="num" style="color:var(--muted)">${insp.timestamp_utc} - ${counts}</span></span>
        <span class="pill ${label}">${label}</span>`;
    li.onclick = () => showInspection(insp.inspection_id);
    if (currentInspection === insp.inspection_id) li.classList.add("active");
    ul.appendChild(li);
  });
}

async function showInspection(id) {
  currentInspection = id;
  $("empty-state").classList.add("hidden");
  $("detail").classList.remove("hidden");
  const rec = await jfetch(`/api/inspections/${id}`);
  document.querySelectorAll("#inspection-list li").forEach(li =>
    li.classList.toggle("active", li.textContent.startsWith(id)));

  // decision banner
  const banner = $("decision-banner");
  banner.classList.remove("fail", "pass");
  if (rec.rejected) {
    $("decision-text").textContent = "REJECTED";
    $("decision-text").className = "decision FAIL";
    $("decision-standard").textContent = rec.reject_reason || "";
    $("decision-rule").textContent = "The image failed the registration quality gates and must be recaptured.";
    banner.classList.add("fail");
  } else {
    const d = rec.decision || {};
    $("decision-text").textContent = d.decision || "-";
    $("decision-text").className = `decision ${d.decision || ""}`;
    $("decision-standard").textContent = `Reference standard shown: ${d.standard_label || "-"} (configurable setting)`;
    $("decision-rule").textContent = d.rule || "";
    banner.classList.add((d.decision || "").toLowerCase());
  }
  $("decision-disclaimer").textContent =
    rec.decision ? rec.decision.disclaimer : "";

  // meta chips
  const counts = rec.counts || {};
  const sev = counts.by_severity || {};
  const al = rec.alignment || {};
  $("meta-row").innerHTML = `
    <span class="meta-chip">Defects <b>${counts.total || 0}</b></span>
    <span class="meta-chip">Critical <b>${sev.Critical || 0}</b></span>
    <span class="meta-chip">Warning <b>${sev.Warning || 0}</b></span>
    <span class="meta-chip">Minor <b>${sev.Minor || 0}</b></span>
    <span class="meta-chip">Processing <b class="num">${(rec.total_ms || 0).toFixed(0)} ms</b></span>
    <span class="meta-chip">Registration RMSE <b class="num">${al.rmse_px ?? "-"} px</b></span>
    <span class="meta-chip">Station <b>${rec.station_id}</b></span>`;

  // stage images
  const thumbs = $("stage-thumbs");
  thumbs.innerHTML = "";
  const stages = ["stage_0_reference", "stage_1_inspection", "stage_2_preprocess",
    "stage_3_registration", "stage_4_masks", "stage_5_difference",
    "stage_6_filtered", "stage_7_topology", "stage_8_coordinates",
    "stage_9_detection"];
  let first = true;
  stages.forEach(name => {
    const img = document.createElement("img");
    img.src = `/api/inspections/${id}/stages/${name}.png`;
    img.title = STAGE_LABELS[name] || name;
    img.onclick = () => {
      $("stage-main").src = img.src;
      $("stage-caption").textContent = STAGE_LABELS[name] || name;
      document.querySelectorAll("#stage-thumbs img").forEach(t => t.classList.remove("active"));
      img.classList.add("active");
    };
    thumbs.appendChild(img);
    if (first) {
      $("stage-main").src = img.src;
      $("stage-caption").textContent = STAGE_LABELS[name];
      img.classList.add("active");
      first = false;
    }
  });

  // register table
  const body = $("register-body");
  body.innerHTML = "";
  (rec.register || []).forEach(d => {
    const tr = document.createElement("tr");
    tr.className = `row-${(d.severity || "").toLowerCase()}`;
    tr.innerHTML = `<td>${d.defect_id}</td>
      <td>${(d.defect_class || "").replace(/_/g, " ")}</td>
      <td><span class="pill ${d.severity}">${d.severity}</span></td>
      <td><span class="pill ${d.direction}">${d.direction}</span></td>
      <td class="num">${d.connectivity || ""}</td>
      <td class="num">${(+d.x_mm).toFixed(2)}</td>
      <td class="num">${(+d.y_mm).toFixed(2)}</td>
      <td class="num">${(+d.area_mm2).toFixed(3)}</td>`;
    body.appendChild(tr);
  });

  // timings
  const tt = $("timings-table");
  const t = rec.timings_ms || {};
  tt.innerHTML = "<thead><tr><th>Stage</th><th>Time (ms)</th></tr></thead><tbody>" +
    Object.entries(t).map(([k, v]) =>
      `<tr><td>${k}</td><td class="num">${(+v).toFixed(1)}</td></tr>`).join("") +
    `<tr><td><b>Total</b></td><td class="num"><b>${(rec.total_ms || 0).toFixed(1)}</b></td></tr>`;

  // downloads
  $("dl-csv").href = `/api/inspections/${id}/register.csv`;
  $("dl-json").href = `/api/inspections/${id}/register.json`;
  $("dl-pdf").href = `/api/inspections/${id}/report.pdf`;

  loadInspections();
}

$("btn-run").onclick = async () => {
  const pair = $("pair-select").value;
  const station = $("station-select").value;
  $("run-status").textContent = "Processing...";
  try {
    const fd = new FormData();
    fd.append("pair_id", pair);
    fd.append("station_id", station);
    const data = await jfetch("/api/inspect", { method: "POST", body: fd });
    $("run-status").textContent = `Done in ${data.summary.total_ms.toFixed(0)} ms`;
    await showInspection(data.inspection_id);
  } catch (e) {
    $("run-status").textContent = "Failed: " + e.message;
  }
};

$("btn-upload").onclick = async () => {
  const refF = $("file-ref").files[0];
  const tstF = $("file-test").files[0];
  if (!refF || !tstF) {
    $("run-status").textContent = "Select both a reference and an inspection image.";
    return;
  }
  const fd = new FormData();
  fd.append("ref", refF);
  fd.append("test", tstF);
  fd.append("station_id", $("station-select").value);
  $("run-status").textContent = "Processing...";
  try {
    const data = await jfetch("/api/inspect_upload", { method: "POST", body: fd });
    $("run-status").textContent = `Done in ${data.summary.total_ms.toFixed(0)} ms`;
    await showInspection(data.inspection_id);
  } catch (e) {
    $("run-status").textContent = "Failed: " + e.message;
  }
};

$("btn-settings").onclick = async () => {
  const station = $("station-select").value;
  $("settings-title").textContent = `Station settings - ${station}`;
  const s = await jfetch(`/api/settings/${station}`);
  $("settings-json").value = JSON.stringify(s, null, 2);
  $("settings-status").textContent = "";
  $("settings-modal").classList.remove("hidden");
};

$("btn-settings-close").onclick = () => $("settings-modal").classList.add("hidden");

$("btn-settings-save").onclick = async () => {
  const station = $("station-select").value;
  try {
    const patch = JSON.parse($("settings-json").value);
    await jfetch(`/api/settings/${station}`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    $("settings-status").textContent = "Saved.";
  } catch (e) {
    $("settings-status").textContent = "Invalid JSON or save failed: " + e.message;
  }
};

loadStations().then(() => { loadPairs(); loadInspections(); });
