import { CaseStudy, RegisterRow } from "./types";

function loadImageElement(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`Failed to decode image ${file.name}`));
    };
    img.src = url;
  });
}

function otsuThreshold(gray: Uint8Array): number {
  const hist = new Uint32Array(256);
  for (let i = 0; i < gray.length; i++) hist[gray[i]]++;
  const total = gray.length;
  let sum = 0;
  for (let t = 0; t < 256; t++) sum += t * hist[t];
  let sumB = 0;
  let wB = 0;
  let maxVar = -1;
  let bestT = 128;
  for (let t = 0; t < 256; t++) {
    wB += hist[t];
    if (wB === 0) continue;
    const wF = total - wB;
    if (wF === 0) break;
    sumB += t * hist[t];
    const mB = sumB / wB;
    const mF = (sum - sumB) / wF;
    const v = wB * wF * (mB - mF) * (mB - mF);
    if (v > maxVar) {
      maxVar = v;
      bestT = t;
    }
  }
  return bestT;
}

function erode3x3(mask: Uint8Array, w: number, h: number): Uint8Array {
  const out = new Uint8Array(w * h);
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      let ok = 1;
      for (let dy = -1; dy <= 1 && ok; dy++) {
        const row = (y + dy) * w;
        for (let dx = -1; dx <= 1; dx++) {
          if (!mask[row + x + dx]) {
            ok = 0;
            break;
          }
        }
      }
      out[y * w + x] = ok;
    }
  }
  return out;
}

function dilate3x3(mask: Uint8Array, w: number, h: number): Uint8Array {
  const out = new Uint8Array(w * h);
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      let hit = 0;
      for (let dy = -1; dy <= 1 && !hit; dy++) {
        const row = (y + dy) * w;
        for (let dx = -1; dx <= 1; dx++) {
          if (mask[row + x + dx]) {
            hit = 1;
            break;
          }
        }
      }
      out[y * w + x] = hit;
    }
  }
  return out;
}

interface Blob {
  copper: "loss" | "gain";
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  area: number;
  cx: number;
  cy: number;
}

function extractBlobs(mask: Uint8Array, w: number, h: number, copper: "loss" | "gain", minArea = 24): Blob[] {
  const visited = new Uint8Array(w * h);
  const blobs: Blob[] = [];
  const stack: number[] = [];
  for (let i = 0; i < w * h; i++) {
    if (!mask[i] || visited[i]) continue;
    visited[i] = 1;
    stack.push(i);
    let area = 0;
    let sx = 0;
    let sy = 0;
    let x0 = w;
    let y0 = h;
    let x1 = 0;
    let y1 = 0;
    while (stack.length > 0) {
      const idx = stack.pop()!;
      const x = idx % w;
      const y = (idx - x) / w;
      area++;
      sx += x;
      sy += y;
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (y < y0) y0 = y;
      if (y > y1) y1 = y;
      for (let dy = -1; dy <= 1; dy++) {
        const ny = y + dy;
        if (ny < 0 || ny >= h) continue;
        for (let dx = -1; dx <= 1; dx++) {
          const nx = x + dx;
          if (nx < 0 || nx >= w) continue;
          const ni = ny * w + nx;
          if (mask[ni] && !visited[ni]) {
            visited[ni] = 1;
            stack.push(ni);
          }
        }
      }
    }
    if (area >= minArea && area <= 6000) {
      blobs.push({ copper, x0, y0, x1, y1, area, cx: sx / area, cy: sy / area });
    }
  }
  return blobs;
}

/**
 * Pure client-side HTML5 Canvas inspection fallback when hosted on static GitHub Pages
 * without a connected Python FastAPI backend.
 */
export async function runBrowserInspection(
  refFile: File,
  testFile: File,
  polarity: "auto" | "bright" | "dark"
): Promise<CaseStudy> {
  const t0 = performance.now();
  const [refImg, testImg] = await Promise.all([loadImageElement(refFile), loadImageElement(testFile)]);
  const maxDim = 768;
  const scale = Math.min(1, maxDim / Math.max(refImg.naturalWidth, refImg.naturalHeight));
  const w = Math.max(32, Math.round(refImg.naturalWidth * scale));
  const h = Math.max(32, Math.round(refImg.naturalHeight * scale));

  const cRef = document.createElement("canvas");
  cRef.width = w;
  cRef.height = h;
  const ctxRef = cRef.getContext("2d")!;
  ctxRef.drawImage(refImg, 0, 0, w, h);
  const dRef = ctxRef.getImageData(0, 0, w, h).data;

  const cTest = document.createElement("canvas");
  cTest.width = w;
  cTest.height = h;
  const ctxTest = cTest.getContext("2d")!;
  ctxTest.drawImage(testImg, 0, 0, w, h);
  const dTest = ctxTest.getImageData(0, 0, w, h).data;

  const gRef = new Uint8Array(w * h);
  const gTest = new Uint8Array(w * h);
  let brightColored = 0;
  for (let i = 0; i < w * h; i++) {
    const r = dRef[i * 4];
    const g = dRef[i * 4 + 1];
    const b = dRef[i * 4 + 2];
    gRef[i] = Math.round(0.299 * r + 0.587 * g + 0.114 * b);
    const maxC = Math.max(r, g, b);
    const minC = Math.min(r, g, b);
    if (maxC > 140 && maxC - minC > 60) brightColored++;

    const tr = dTest[i * 4];
    const tg = dTest[i * 4 + 1];
    const tb = dTest[i * 4 + 2];
    gTest[i] = Math.round(0.299 * tr + 0.587 * tg + 0.114 * tb);
  }

  const thrRef = otsuThreshold(gRef);
  const thrTest = otsuThreshold(gTest);
  let darkFrac = 0;
  for (let i = 0; i < w * h; i++) if (gRef[i] < thrRef) darkFrac++;
  const detectedPolarity =
    brightColored / (w * h) >= 0.25 ? "bright" : darkFrac / (w * h) < 0.48 ? "dark" : "bright";
  const isDark = polarity === "auto" ? detectedPolarity === "dark" : polarity === "dark";

  const mRef = new Uint8Array(w * h);
  const mTest = new Uint8Array(w * h);
  const border = 4;
  for (let y = border; y < h - border; y++) {
    for (let x = border; x < w - border; x++) {
      const i = y * w + x;
      mRef[i] = (isDark ? gRef[i] < thrRef : gRef[i] >= thrRef) ? 1 : 0;
      mTest[i] = (isDark ? gTest[i] < thrTest : gTest[i] >= thrTest) ? 1 : 0;
    }
  }

  const rawMiss = new Uint8Array(w * h);
  const rawExtra = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i++) {
    if (mRef[i] && !mTest[i]) rawMiss[i] = 1;
    if (mTest[i] && !mRef[i]) rawExtra[i] = 1;
  }
  const miss = dilate3x3(erode3x3(rawMiss, w, h), w, h);
  const extra = dilate3x3(erode3x3(rawExtra, w, h), w, h);

  const blobs = [...extractBlobs(miss, w, h, "loss"), ...extractBlobs(extra, w, h, "gain")];
  const S = 20.0;
  const register: RegisterRow[] = blobs.map((b, idx) => {
    const isLoss = b.copper === "loss";
    // Classify interior vs boundary in browser preview mode
    let ringTotal = 0;
    let ringCopper = 0;
    for (let y = Math.max(0, b.y0 - 3); y <= Math.min(h - 1, b.y1 + 3); y++) {
      for (let x = Math.max(0, b.x0 - 3); x <= Math.min(w - 1, b.x1 + 3); x++) {
        if (x >= b.x0 && x <= b.x1 && y >= b.y0 && y <= b.y1) continue;
        ringTotal++;
        if (mRef[y * w + x]) ringCopper++;
      }
    }
    const ringFrac = ringTotal > 0 ? ringCopper / ringTotal : 0;
    let defect = isLoss ? "mousebite" : "spur";
    let severity: "Critical" | "Warning" | "Minor" = "Warning";
    if (isLoss && ringFrac >= 0.85) {
      defect = "pinhole";
      severity = "Minor";
    } else if (!isLoss && ringFrac <= 0.05) {
      defect = "spurious_copper";
      severity = "Minor";
    }
    return {
      id: idx + 1,
      defect,
      severity,
      copper: b.copper,
      count: "browser",
      x_mm: Number((b.cx / S).toFixed(2)),
      y_mm: Number(((h - b.cy) / S).toFixed(2)),
      area_mm2: Number((b.area / (S * S)).toFixed(3)),
      evidence: ["Client-side browser preview (connect Python FastAPI backend for full 6-class topology)"],
    };
  });

  // Render Stage 5 directional diff + Stage 9 annotated result as data URLs
  const c5 = document.createElement("canvas");
  c5.width = w;
  c5.height = h;
  const ctx5 = c5.getContext("2d")!;
  const img5 = ctx5.createImageData(w, h);
  for (let i = 0; i < w * h; i++) {
    let r = mRef[i] || mTest[i] ? 35 : 235;
    let g = r;
    let b = r;
    if (miss[i]) {
      r = 230;
      g = 60;
      b = 60;
    } else if (extra[i]) {
      r = 60;
      g = 220;
      b = 230;
    }
    img5.data[i * 4] = r;
    img5.data[i * 4 + 1] = g;
    img5.data[i * 4 + 2] = b;
    img5.data[i * 4 + 3] = 255;
  }
  ctx5.putImageData(img5, 0, 0);

  const c9 = document.createElement("canvas");
  c9.width = w;
  c9.height = h;
  const ctx9 = c9.getContext("2d")!;
  ctx9.drawImage(testImg, 0, 0, w, h);
  ctx9.lineWidth = 2;
  ctx9.font = "bold 13px monospace";
  blobs.forEach((b, i) => {
    ctx9.strokeStyle = b.copper === "loss" ? "#e63c3c" : "#3cdce6";
    const pad = 8;
    const bx = Math.max(0, b.x0 - pad);
    const by = Math.max(0, b.y0 - pad);
    const bw = Math.min(w - bx, b.x1 - b.x0 + pad * 2);
    const bh = Math.min(h - by, b.y1 - b.y0 + pad * 2);
    ctx9.strokeRect(bx, by, bw, bh);
    ctx9.fillStyle = "#ffffff";
    ctx9.fillText(String(i + 1), bx + 2, Math.max(13, by - 3));
  });

  const warn = register.filter((r) => r.severity === "Warning").length;
  const minor = register.filter((r) => r.severity === "Minor").length;
  const disposition = warn >= 3 ? "FAIL" : warn > 0 || minor > 0 ? "REVIEW" : "PASS";
  const csvLines = [
    "id,defect,severity,copper,count_ref_to_test,x_mm,y_mm,area_mm2,iou_vs_annotation",
    ...register.map((r) => `${r.id},${r.defect},${r.severity},${r.copper},${r.count},${r.x_mm},${r.y_mm},${r.area_mm2},`),
  ].join("\n");

  return {
    run_id: `browser_${Date.now().toString(36)}`,
    sample_id: testFile.name.replace(/\.[^.]+$/, ""),
    ok: true,
    stateless: true,
    stored_in_db: false,
    prealign: {
      method: "browser-canvas-resize",
      ref_size: [w, h],
      test_orig_size: [testImg.naturalWidth, testImg.naturalHeight],
      inliers: 0,
      perspective_corrected: false,
      detected_polarity: detectedPolarity,
    },
    alignment: {
      method: "browser-canvas",
      rmse_px: 0,
      accepted: true,
      notes: ["Running in browser-only static GitHub Pages mode; connect FastAPI backend for SIFT+ECC+topology."],
    },
    total_ms: Number((performance.now() - t0).toFixed(1)),
    decision: {
      disposition,
      counts: { Critical: 0, Warning: warn, Minor: minor },
      reasons: [
        "Browser-only preview mode (GitHub Pages static mode): connect a FastAPI backend URL above for full SIFT/Homography perspective alignment and 6-class Open/Short topology.",
      ],
      ipc_class: "IPC-A-600 Class 2",
      signoff_required: true,
      notice:
        "Decision support output (Browser preview mode). Not an acceptance authority: connect the Python OpenCV backend and obtain qualified-inspector sign-off for production use.",
    },
    register,
    stage_images: {
      stage_0: cRef.toDataURL("image/png"),
      stage_1: cTest.toDataURL("image/png"),
      stage_5: c5.toDataURL("image/png"),
      stage_9: c9.toDataURL("image/png"),
    },
    register_csv: csvLines,
  };
}
