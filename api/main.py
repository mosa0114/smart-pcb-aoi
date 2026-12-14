"""Smart PCB AOI - FastAPI service.

One process serves both the API and the dashboard (static export) on the
same origin, locally and in the cloud. The pipeline itself is CPU-bound and
runs behind a lock; a full 640x640 inspection takes ~50-200 ms.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aoi import __version__  # noqa: E402
from aoi.settings import DATA_DIR as AOI_DATA_DIR, StationSettings  # noqa: E402

# cv2 / numpy are imported lazily: if the native libraries cannot be mapped
# in the runtime environment the API still boots and reports the exact
# import error through /api/health (degraded mode) instead of exiting.
cv2: Any
np: Any
run_inspection: Any = None
build_register: Any = None
order_register: Any = None
greedy_match: Any = None

try:
    import cv2 as _cv2  # noqa: E402
    import numpy as _np  # noqa: E402
    cv2 = _cv2
    np = _np
    # Warm up OpenCV thread pool & 640x640 DFT/ORB kernels once at import so the first HTTP request is fast.
    _w_dummy = np.zeros((640, 640), dtype=np.uint8)
    _w_dummy[20:60, 20:60] = 255
    cv2.bilateralFilter(_w_dummy, 5, 40, 40)
    cv2.phaseCorrelate(np.asarray(_w_dummy, dtype=np.float64), np.asarray(_w_dummy, dtype=np.float64))
    cv2.warpAffine(_w_dummy, np.array([[1, 0, 0], [0, 1, 0]], dtype=np.float32), (640, 640))
    cv2.Sobel(_w_dummy[:24, :24], cv2.CV_32F, 1, 0, ksize=3)
    cv2.ORB_create(500).detectAndCompute(_w_dummy, None)
    cv2.matchTemplate(_w_dummy[:40, :40], _w_dummy[:24, :24], cv2.TM_CCOEFF_NORMED)
    del _w_dummy
    _CV_ERROR = None
except Exception as _cv_exc:  # pragma: no cover - environment specific
    cv2 = None
    np = None
    _CV_ERROR = f"{type(_cv_exc).__name__}: {_cv_exc}"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB per uploaded file
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg", "application/octet-stream", ""}
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _require_pipeline():
    """Import the pipeline on first use; raise a readable error if cv2 failed."""
    global run_inspection, build_register, order_register, greedy_match
    if _CV_ERROR is not None:
        raise HTTPException(status_code=503, detail=f"pipeline unavailable: {_CV_ERROR}")
    try:
        from aoi.pipeline import run_inspection  # noqa: F401
        from aoi.register import build_register, order_register  # noqa: F401
        from aoi.validation_match import greedy_match  # noqa: F401
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"pipeline import failed: {exc}") from exc


PLATFORM_ROOT = ROOT
# static assets ship read-only inside the package; mutable state (runs, SQLite,
# settings) goes to AOI_DATA_DIR ($DATA_DIR in the cloud).
STATIC_DATA_DIR = os.environ.get("AOI_STATIC_DATA_DIR", os.path.join(PLATFORM_ROOT, "data"))
DATA_DIR = AOI_DATA_DIR
RUNS_DIR = os.path.join(DATA_DIR, "runs")
ABLATION_JSON = os.path.join(STATIC_DATA_DIR, "ablation", "ablation_results.json")
CASE_DIR = os.path.join(STATIC_DATA_DIR, "case44000012")
ANN_DIR = os.path.join(STATIC_DATA_DIR, "DeepPCB-master", "PCBData", "group44000", "44000_not")
DIST_DIR = os.path.join(PLATFORM_ROOT, "aoi-dashboard", "out")

DB_PATH = os.path.join(DATA_DIR, "aoi_runs.db")
_db_lock = threading.Lock()
_run_lock = threading.Lock()
START_TIME = time.time()


# ---------------------------------------------------------------------------
# database
# ---------------------------------------------------------------------------

def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with _db_lock:
        conn = _db()
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                sample_id TEXT,
                created_at TEXT,
                disposition TEXT,
                critical INTEGER, warning INTEGER, minor INTEGER,
                total_ms REAL, mean_iou REAL,
                result_path TEXT
            );
            CREATE TABLE IF NOT EXISTS signoffs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT,
                operator TEXT,
                disposition TEXT,
                notes TEXT,
                created_at TEXT
            );
            """
        )
        conn.commit()
        conn.close()


_init_db()


def _record_run(
    run_id: str,
    sample_id: str,
    disposition: str,
    counts: Dict[str, int],
    total_ms: float,
    mean_iou: Optional[float],
    result_path: str,
) -> None:
    with _db_lock:
        conn = _db()
        conn.execute(
            "INSERT OR REPLACE INTO runs "
            "(id, sample_id, created_at, disposition, critical, warning, minor, total_ms, mean_iou, result_path) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                run_id, sample_id, datetime.now(timezone.utc).isoformat(), disposition,
                counts.get("Critical", 0), counts.get("Warning", 0), counts.get("Minor", 0),
                total_ms, mean_iou, result_path,
            ),
        )
        conn.commit()
        conn.close()


def _run_exists(run_id: str) -> bool:
    with _db_lock:
        conn = _db()
        row = conn.execute("SELECT 1 FROM runs WHERE id=?", (run_id,)).fetchone()
        conn.close()
    return row is not None


# ---------------------------------------------------------------------------
# helpers & validation
# ---------------------------------------------------------------------------

def _safe_run_dir(run_id: str) -> str:
    """Validate run_id against a strict allowlist and enforce RUNS_DIR containment."""
    if not RUN_ID_RE.match(run_id):
        raise HTTPException(status_code=400, detail="invalid run_id format")
    base = os.path.realpath(RUNS_DIR)
    candidate = os.path.realpath(os.path.join(RUNS_DIR, run_id))
    if os.path.commonpath([base, candidate]) != base or candidate == base:
        raise HTTPException(status_code=400, detail="invalid run_id path")
    return candidate


async def _read_upload_bytes(upload: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read an uploaded file with a hard byte cap to prevent memory exhaustion."""
    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"uploaded file exceeds {max_bytes // (1024 * 1024)} MB limit",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _read_image(data: bytes, content_type: Optional[str] = None):
    _require_pipeline()
    if content_type is not None:
        ct = content_type.split(";")[0].strip().lower()
        if ct and ct not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=400, detail=f"unsupported image content type: {ct}")
    if not data:
        raise HTTPException(status_code=400, detail="empty image file")
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise HTTPException(status_code=400, detail="unsupported or corrupt image file")
    return img


def _read_color_image(data: bytes, content_type: Optional[str] = None):
    _require_pipeline()
    if content_type is not None:
        ct = content_type.split(";")[0].strip().lower()
        if ct and ct not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=400, detail=f"unsupported image content type: {ct}")
    if not data:
        raise HTTPException(status_code=400, detail="empty image file")
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="unsupported or corrupt image file")
    return img


def _png_file_to_data_url(path: str) -> str:
    with open(path, "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _case_pair() -> tuple:
    _require_pipeline()
    ref = cv2.imread(os.path.join(CASE_DIR, "44000012_temp.jpg"), cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(os.path.join(CASE_DIR, "44000012_test.jpg"), cv2.IMREAD_GRAYSCALE)
    if ref is None or test is None:
        raise HTTPException(status_code=500, detail="case study assets missing")
    return ref, test


def _parse_settings_patch(raw: str) -> Dict[str, Any]:
    if not raw or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"invalid settings_patch JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=400, detail="settings_patch must be a JSON object")
    return parsed


def _parse_ground_truth(text: str) -> tuple[list, list]:
    gt_boxes, gt_classes = [], []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.replace(",", " ").split()
        if len(parts) != 5:
            raise HTTPException(
                status_code=400,
                detail=f"invalid ground_truth line {lineno}: expected 5 integers (x1 y1 x2 y2 class_id)",
            )
        try:
            x1, y1, x2, y2, cls_id = map(int, parts)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"invalid ground_truth line {lineno}: non-integer value",
            ) from exc
        if x2 <= x1 or y2 <= y1 or not (1 <= cls_id <= 6):
            raise HTTPException(
                status_code=400,
                detail=f"invalid ground_truth line {lineno}: invalid box or class_id",
            )
        gt_boxes.append((x1, y1, x2 - x1, y2 - y1))
        gt_classes.append(cls_id)
    return gt_boxes, gt_classes


def _register_payload(result, iou_by_id: Optional[Dict[int, float]] = None) -> List[Dict[str, Any]]:
    ordered = order_register(result.detections)
    rows = build_register(result.detections, iou_by_id or {})
    for i, det in enumerate(ordered, start=1):
        rows[i - 1].evidence = det.evidence
    return [
        {
            "id": r.id,
            "defect": r.defect,
            "severity": r.severity,
            "copper": r.copper,
            "count": r.count,
            "x_mm": r.x_mm,
            "y_mm": r.y_mm,
            "area_mm2": r.area_mm2,
            "iou": r.iou,
            "evidence": r.evidence,
        }
        for r in rows
    ]


def _serialize_result(
    result,
    run_id: str,
    sample_id: str,
    settings: StationSettings,
    iou_by_id: Optional[Dict[int, float]] = None,
) -> Dict[str, Any]:
    sev = {
        "Critical": result.decision.critical_count,
        "Warning": result.decision.warning_count,
        "Minor": result.decision.minor_count,
    }
    return {
        "run_id": run_id,
        "sample_id": sample_id,
        "ok": result.ok,
        "error": result.error,
        "alignment": {
            "method": result.alignment.method,
            "rmse_px": (
                None
                if result.alignment.rmse_px is None or not np.isfinite(result.alignment.rmse_px)
                else round(result.alignment.rmse_px, 3)
            ),
            "accepted": result.alignment.accepted,
            "notes": result.alignment.notes,
        },
        "timings_ms": {t.name: round(t.ms, 2) for t in result.timings},
        "total_ms": round(result.total_ms, 1),
        "decision": {
            "disposition": result.decision.disposition,
            "counts": sev,
            "reasons": result.decision.reasons,
            "ipc_class": result.decision.ipc_class,
            "signoff_required": result.decision.signoff_required,
            "notice": result.decision.notice,
        },
        "register": _register_payload(result, iou_by_id),
        "settings": settings.to_dict(),
    }


def _stage_urls(run_id: str) -> Dict[str, str]:
    return {f"stage_{i}": f"/api/runs/{run_id}/stage/{i}" for i in range(10)}


# ---------------------------------------------------------------------------
# app
# ---------------------------------------------------------------------------

app = FastAPI(title="Smart PCB AOI", version=__version__)

# Allow GitHub Pages (https://<user>.github.io) or local dev frontends to talk to this API.
_cors_origins = os.environ.get("AOI_CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _cors_origins if o.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api-root", include_in_schema=False)
def api_root():
    return Response("Smart PCB AOI API. See /docs", media_type="text/plain")


@app.get("/api/health")
def health():
    return {
        "status": "ok" if _CV_ERROR is None else "degraded",
        "version": __version__,
        "python": sys.version.split()[0],
        "opencv": None if cv2 is None else cv2.__version__,
        "uptime_s": round(time.time() - START_TIME, 1),
        "mode": "live-pipeline" if _CV_ERROR is None else "degraded",
        "pipeline_error": _CV_ERROR,
    }


@app.get("/api/settings")
def get_settings():
    return StationSettings.load().to_dict()


@app.put("/api/settings")
def put_settings(patch: Dict[str, Any]):
    try:
        s = StationSettings.load().overlay(patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    path = s.save()
    return {"saved": path, "settings": s.to_dict()}


@app.get("/api/defect-classes")
def defect_classes():
    return {
        "classes": [
            {"id": 1, "name": "open", "display": "Open circuit", "severity": "Critical",
             "copper": "loss", "rule": "window component count rises - trace interrupted; neck-opening test recovers residual-line breaks"},
            {"id": 2, "name": "short", "display": "Short circuit", "severity": "Critical",
             "copper": "gain", "rule": "window component count drops - two conductors joined"},
            {"id": 3, "name": "mousebite", "display": "Mouse bite", "severity": "Warning",
             "copper": "loss", "rule": "edge notch on a conductor, trace remains connected"},
            {"id": 4, "name": "spur", "display": "Spur", "severity": "Warning",
             "copper": "gain", "rule": "protrusion reaching existing copper, no join"},
            {"id": 5, "name": "spurious_copper", "display": "Spurious copper", "severity": "Minor",
             "copper": "gain", "rule": "isolated copper island in an insulating region"},
            {"id": 6, "name": "pinhole", "display": "Pinhole", "severity": "Minor",
             "copper": "loss", "rule": "copper loss fully surrounded by copper"},
        ],
        "decision_support_notice": (
            "The platform is a decision support tool, not an acceptance authority: "
            "a qualified inspector signs off every disposition against the applicable specification."
        ),
    }


@app.post("/api/inspect")
async def inspect(
    reference: Optional[UploadFile] = File(None),
    inspection: UploadFile = File(...),
    use_case_reference: bool = Form(False),
    settings_patch: str = Form("{}"),
):
    """Run one full inspection.

    Either upload a golden reference image or set use_case_reference=true to
    borrow the 44000012 golden reference (demo mode).
    """
    _require_pipeline()
    patch = _parse_settings_patch(settings_patch)
    try:
        settings = StationSettings.load().overlay(patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    test_bytes = await _read_upload_bytes(inspection)
    if reference is not None and reference.filename:
        ref_bytes = await _read_upload_bytes(reference)
        ref = _read_image(ref_bytes, reference.content_type)
        sample_id = os.path.splitext(os.path.basename(inspection.filename or "inspection"))[0]
    elif use_case_reference:
        ref, _ = _case_pair()
        sample_id = os.path.splitext(os.path.basename(inspection.filename or "inspection"))[0] + "_vs_44000012ref"
    else:
        raise HTTPException(status_code=400, detail="upload a reference image or set use_case_reference=true")

    test = _read_image(test_bytes, inspection.content_type)
    if ref.shape != test.shape:
        raise HTTPException(status_code=400, detail=f"image sizes differ: reference {ref.shape} vs inspection {test.shape}")

    run_id = uuid.uuid4().hex[:12]
    run_dir = _safe_run_dir(run_id)
    os.makedirs(run_dir, exist_ok=True)

    with _run_lock:
        result = run_inspection(ref, test, settings, render_dir=os.path.join(run_dir, "stages"))
    if not result.ok:
        return JSONResponse(status_code=422, content={
            "run_id": run_id, "ok": False, "error": result.error,
            "alignment": {
                "method": result.alignment.method,
                "rmse_px": (
                    None
                    if result.alignment.rmse_px is None or not np.isfinite(result.alignment.rmse_px)
                    else round(result.alignment.rmse_px, 3)
                ),
                "accepted": result.alignment.accepted,
                "notes": result.alignment.notes,
            },
        })

    payload = _serialize_result(result, run_id, sample_id, settings)
    payload["stage_images"] = _stage_urls(run_id)
    if "zoom_gallery" in result.stage_images:
        payload["zoom_gallery_url"] = f"/api/runs/{run_id}/zoom.png"
    payload["report_pdf_url"] = f"/api/runs/{run_id}/report.pdf"

    result_path = os.path.join(run_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    sev = payload["decision"]["counts"]
    _record_run(run_id, sample_id, payload["decision"]["disposition"], sev, result.total_ms, None, result_path)
    return payload


@app.post("/api/inspect-live")
async def inspect_live_stateless(
    reference: UploadFile = File(...),
    inspection: UploadFile = File(...),
    polarity: str = Form("auto"),
    settings_patch: str = Form("{}"),
):
    """Stateless, size- and perspective-invariant inspection (no DB or disk storage).

    Accepts a KiCad/reference image and a result/inspection image of *any*
    resolution, aspect ratio, rotation (0/90/180/270 deg), or perspective tilt.
    Renders stage images and the Figure 9 zoom gallery in a temporary directory
    and returns them inline as data URLs without saving images or records to
    the database.
    """
    _require_pipeline()
    from aoi.exports import register_to_csv
    from aoi.perspective import normalize_inspection_pair, prealign_meta_dict

    if polarity not in {"auto", "dark", "bright"}:
        raise HTTPException(status_code=400, detail="polarity must be auto|dark|bright")

    patch = _parse_settings_patch(settings_patch)
    ref_bytes = await _read_upload_bytes(reference)
    test_bytes = await _read_upload_bytes(inspection)
    ref_bgr = _read_color_image(ref_bytes, reference.content_type)
    test_bgr = _read_color_image(test_bytes, inspection.content_type)

    with _run_lock:
        ref_gray, test_gray, meta = normalize_inspection_pair(ref_bgr, test_bgr)
        copper_is_dark = (meta.detected_polarity == "dark") if polarity == "auto" else (polarity == "dark")
        try:
            settings = StationSettings.load().overlay({**patch, "copper_is_dark": copper_is_dark})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        with tempfile.TemporaryDirectory(prefix="aoi_stateless_") as tmp_dir:
            result = run_inspection(ref_gray, test_gray, settings, render_dir=tmp_dir)
            if not result.ok:
                return JSONResponse(status_code=422, content={
                    "ok": False,
                    "stateless": True,
                    "error": result.error,
                    "prealign": prealign_meta_dict(meta),
                })

            stage_urls = {
                f"stage_{i}": _png_file_to_data_url(os.path.join(tmp_dir, f"stage_{i}.png"))
                for i in range(10)
                if os.path.exists(os.path.join(tmp_dir, f"stage_{i}.png"))
            }
            zoom_path = os.path.join(tmp_dir, "zoom_gallery.png")
            zoom_url = _png_file_to_data_url(zoom_path) if os.path.exists(zoom_path) else None

    sample_id = os.path.splitext(os.path.basename(inspection.filename or "inspection"))[0]
    run_id = f"live_{uuid.uuid4().hex[:10]}"
    payload = _serialize_result(result, run_id, sample_id, settings)
    payload["stateless"] = True
    payload["stored_in_db"] = False
    payload["prealign"] = prealign_meta_dict(meta)
    payload["stage_images"] = stage_urls
    if zoom_url:
        payload["zoom_gallery_url"] = zoom_url
    payload["register_csv"] = register_to_csv(result.register)
    return payload


_DATA_URL_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|webp|bmp);base64,([A-Za-z0-9+/=\s]+)$")


def _decode_image_data_url(data_url: Any, *, max_bytes: int = 10 * 1024 * 1024) -> Optional[bytes]:
    if not isinstance(data_url, str) or not data_url:
        return None
    m = _DATA_URL_RE.match(data_url.strip())
    if not m:
        raise HTTPException(status_code=400, detail="invalid image data URL (expected PNG/JPEG base64)")
    b64_part = m.group(1)
    if len(b64_part) > int(max_bytes * 1.4):
        raise HTTPException(status_code=413, detail="embedded image exceeds 10 MB limit")
    try:
        raw = base64.b64decode(b64_part, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"invalid base64 image payload: {exc}") from exc
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail="embedded image exceeds 10 MB limit")
    return raw


@app.post("/api/inspect-live/report.pdf")
def inspect_live_report_pdf(body: Dict[str, Any]):
    """Generate an optional, stateless PDF report embedding images and defects in memory.

    Accepts the JSON payload returned by ``POST /api/inspect-live`` plus optional
    ``reference_image`` / ``inspection_image`` data URLs and returns a downloadable
    PDF without writing anything to disk or SQLite.
    """
    from aoi.exports import inspection_pdf_bytes_from_payload

    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="request body must be a JSON object")
    raw_payload = body.get("payload")
    payload: Dict[str, Any] = raw_payload if isinstance(raw_payload, dict) else body
    if not isinstance(payload.get("decision"), dict):
        raise HTTPException(status_code=400, detail="missing inspection decision payload")

    include_inputs = bool(body.get("include_inputs", True))
    include_stages = bool(body.get("include_stages", True))
    include_zoom = bool(body.get("include_zoom", True))

    embedded: Dict[str, bytes] = {}
    if include_inputs:
        ref_raw = _decode_image_data_url(body.get("reference_image"))
        if ref_raw:
            embedded["reference"] = ref_raw
        tst_raw = _decode_image_data_url(body.get("inspection_image"))
        if tst_raw:
            embedded["inspection"] = tst_raw

    if include_stages and isinstance(payload.get("stage_images"), dict):
        stages = payload["stage_images"]
        for key in ("stage_0", "stage_3", "stage_5", "stage_9"):
            raw = _decode_image_data_url(stages.get(key))
            if raw:
                embedded[key] = raw

    if include_zoom:
        zoom_raw = _decode_image_data_url(payload.get("zoom_gallery_url"))
        if zoom_raw:
            embedded["zoom_gallery"] = zoom_raw

    try:
        pdf_bytes = inspection_pdf_bytes_from_payload(payload, embedded_images=embedded)
    except RuntimeError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc

    raw_name = str(payload.get("sample_id") or payload.get("run_id") or "live")
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("._-") or "live"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pcb_aoi_{safe_name}.pdf"'},
    )


@app.post("/api/evaluate")
async def evaluate(
    reference: Optional[UploadFile] = File(None),
    inspection: UploadFile = File(...),
    ground_truth: UploadFile = File(...),
    use_case_reference: bool = Form(False),
    iou_threshold: float = Form(0.5),
):
    """Inspection + metric evaluation against a ground-truth annotation file.

    Ground truth format per line: x1 y1 x2 y2 class_id (DeepPCB style).
    """
    _require_pipeline()
    if not (0.0 < iou_threshold <= 1.0):
        raise HTTPException(status_code=400, detail="iou_threshold must be in (0, 1]")
    settings = StationSettings.load()
    test_bytes = await _read_upload_bytes(inspection)
    if reference is not None and reference.filename:
        ref_bytes = await _read_upload_bytes(reference)
        ref = _read_image(ref_bytes, reference.content_type)
    elif use_case_reference:
        ref, _ = _case_pair()
    else:
        raise HTTPException(status_code=400, detail="upload a reference image or set use_case_reference=true")
    test = _read_image(test_bytes, inspection.content_type)
    if ref.shape != test.shape:
        raise HTTPException(status_code=400, detail=f"image sizes differ: reference {ref.shape} vs inspection {test.shape}")

    gt_bytes = await _read_upload_bytes(ground_truth, max_bytes=2 * 1024 * 1024)
    gt_boxes, gt_classes = _parse_ground_truth(gt_bytes.decode("utf-8", errors="replace"))

    run_id = uuid.uuid4().hex[:12]
    run_dir = _safe_run_dir(run_id)
    os.makedirs(run_dir, exist_ok=True)
    with _run_lock:
        result = run_inspection(ref, test, settings, render_dir=os.path.join(run_dir, "stages"))
    if not result.ok:
        return JSONResponse(status_code=422, content={"ok": False, "error": result.error})

    ordered = order_register(result.detections)
    matches, un_d, un_g = greedy_match(
        [d.bbox for d in ordered], gt_boxes, iou_threshold, True,
        [d.class_id for d in ordered], gt_classes,
    )
    mean_iou = float(np.mean([v for _, _, v in matches])) if matches else None
    payload = _serialize_result(
        result, run_id, "evaluated", settings,
        {di + 1: round(v, 3) for di, _, v in matches},
    )
    payload["stage_images"] = _stage_urls(run_id)
    if "zoom_gallery" in result.stage_images:
        payload["zoom_gallery_url"] = f"/api/runs/{run_id}/zoom.png"
    payload["report_pdf_url"] = f"/api/runs/{run_id}/report.pdf"
    payload["metrics"] = {
        "iou_threshold": iou_threshold,
        "tp": len(matches), "fp": len(un_d), "fn": len(un_g),
        "mean_matched_iou": None if mean_iou is None else round(mean_iou, 4),
        "gt_count": len(gt_boxes),
        "per_register_iou": {di + 1: round(v, 3) for di, _, v in matches},
    }
    result_path = os.path.join(run_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    _record_run(run_id, "evaluated", payload["decision"]["disposition"], payload["decision"]["counts"], result.total_ms, mean_iou, result_path)
    return payload


@app.get("/api/runs")
def list_runs(limit: int = 50):
    limit = max(1, min(limit, 500))
    with _db_lock:
        conn = _db()
        rows = conn.execute(
            "SELECT id, sample_id, created_at, disposition, critical, warning, minor, total_ms, mean_iou "
            "FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        conn.close()
    return {"runs": [dict(r) for r in rows]}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run_dir = _safe_run_dir(run_id)
    path = os.path.join(run_dir, "result.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="run not found")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


@app.get("/api/runs/{run_id}/stage/{index}")
def get_stage(run_id: str, index: str):
    run_dir = _safe_run_dir(run_id)
    if not index.isdigit() or not (0 <= int(index) <= 9):
        raise HTTPException(status_code=400, detail="stage index must be 0-9")
    path = os.path.join(run_dir, "stages", f"stage_{int(index)}.png")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="stage image not found")
    return FileResponse(path, media_type="image/png")


@app.get("/api/runs/{run_id}/zoom.png")
def get_zoom_gallery(run_id: str):
    run_dir = _safe_run_dir(run_id)
    path = os.path.join(run_dir, "stages", "zoom_gallery.png")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="zoom gallery image not found")
    return FileResponse(path, media_type="image/png")


@app.get("/api/runs/{run_id}/register.csv")
def register_csv(run_id: str):
    run_dir = _safe_run_dir(run_id)
    path = os.path.join(run_dir, "result.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="run not found")
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "defect", "severity", "copper", "count_ref_to_test", "x_mm", "y_mm", "area_mm2", "iou_vs_annotation"])
    for r in payload.get("register", []):
        w.writerow([r["id"], r["defect"], r["severity"], r["copper"], r["count"],
                    r["x_mm"], r["y_mm"], r["area_mm2"], r["iou"] if r.get("iou") is not None else ""])
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=defect_register_{run_id}.csv"},
    )


@app.get("/api/runs/{run_id}/report.pdf")
def report_pdf(run_id: str):
    """Generate and serve a per-inspection PDF report with sign-off block."""
    run_dir = _safe_run_dir(run_id)
    result_path = os.path.join(run_dir, "result.json")
    if not os.path.exists(result_path):
        raise HTTPException(status_code=404, detail="run not found")
    with open(result_path, encoding="utf-8") as fh:
        payload = json.load(fh)
    from aoi.exports import inspection_pdf_from_payload

    pdf_path = os.path.join(run_dir, f"inspection_report_{run_id}.pdf")
    stages_dir = os.path.join(run_dir, "stages")
    try:
        inspection_pdf_from_payload(payload, stages_dir, pdf_path)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"inspection_report_{run_id}.pdf",
    )


@app.post("/api/runs/{run_id}/signoff")
def signoff(run_id: str, body: Dict[str, Any]):
    """Record the human disposition (mandatory release gate)."""
    _safe_run_dir(run_id)
    if not _run_exists(run_id):
        raise HTTPException(status_code=404, detail="run not found")
    operator = str(body.get("operator", "")).strip()
    disposition = str(body.get("disposition", "")).strip().upper()
    if not operator:
        raise HTTPException(status_code=400, detail="operator name required")
    if disposition not in {"ACCEPT", "REJECT", "REWORK", "REVIEW"}:
        raise HTTPException(status_code=400, detail="disposition must be ACCEPT|REJECT|REWORK|REVIEW")
    with _db_lock:
        conn = _db()
        conn.execute(
            "INSERT INTO signoffs (run_id, operator, disposition, notes, created_at) VALUES (?,?,?,?,?)",
            (run_id, operator, disposition, str(body.get("notes", "")), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
        rows = conn.execute("SELECT * FROM signoffs WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        conn.close()
    return {
        "recorded": True,
        "notice": "Human sign-off recorded. The software disposition is advisory only.",
        "signoffs": [dict(r) for r in rows],
    }


@app.get("/api/case-study")
def case_study():
    """The validated DeepPCB 44000012 case study, replayed live."""
    _require_pipeline()
    ref, test = _case_pair()
    settings = StationSettings.load()
    run_id = f"case_{uuid.uuid4().hex[:8]}"
    run_dir = _safe_run_dir(run_id)
    os.makedirs(run_dir, exist_ok=True)
    with _run_lock:
        result = run_inspection(ref, test, settings, render_dir=os.path.join(run_dir, "stages"))
    if not result.ok:
        raise HTTPException(status_code=500, detail=result.error)

    gt_boxes, gt_classes = [], []
    ann = os.path.join(ANN_DIR, "44000012.txt")
    if os.path.exists(ann):
        with open(ann, encoding="utf-8") as fh:
            for line in fh:
                p = line.split()
                if len(p) != 5:
                    continue
                x1, y1, x2, y2, t = map(int, p)
                gt_boxes.append((x1, y1, x2 - x1, y2 - y1))
                gt_classes.append(t)

    ordered = order_register(result.detections)
    matches, un_d, un_g = greedy_match(
        [d.bbox for d in ordered], gt_boxes, 0.5, True,
        [d.class_id for d in ordered], gt_classes,
    )
    mean_iou = float(np.mean([v for _, _, v in matches])) if matches else 0.0
    payload = _serialize_result(
        result, run_id, "44000012", settings,
        {di + 1: round(v, 3) for di, _, v in matches},
    )
    payload["metrics"] = {
        "tp": len(matches), "fp": len(un_d), "fn": len(un_g),
        "mean_matched_iou": round(mean_iou, 4), "gt_count": len(gt_boxes),
    }
    payload["published_reference"] = {
        "matched": "10 / 10", "tp": 10, "fp": 0, "fn": 0,
        "mean_iou": 0.7087, "processing_ms": 148.1,
    }
    payload["stage_images"] = _stage_urls(run_id)
    if "zoom_gallery" in result.stage_images:
        payload["zoom_gallery_url"] = f"/api/runs/{run_id}/zoom.png"
    payload["report_pdf_url"] = f"/api/runs/{run_id}/report.pdf"

    result_path = os.path.join(run_dir, "result.json")
    with open(result_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    _record_run(run_id, "44000012", payload["decision"]["disposition"], payload["decision"]["counts"], result.total_ms, mean_iou, result_path)
    return payload


@app.get("/api/ablation")
def ablation():
    if not os.path.exists(ABLATION_JSON):
        raise HTTPException(status_code=404, detail="ablation results missing - run scripts/run_ablation.py")
    with open(ABLATION_JSON, encoding="utf-8") as fh:
        data = json.load(fh)
    data["published_reference"] = [
        {"configuration": "Raw difference", "detection_f1": 0.019, "six_class_f1": 0.007, "fp_per_image": 532.83},
        {"configuration": "After morphological filtering", "detection_f1": 0.532, "six_class_f1": 0.181, "fp_per_image": 10.80},
        {"configuration": "With calibrated minimum area", "detection_f1": 0.769, "six_class_f1": 0.260, "fp_per_image": 3.51},
        {"configuration": "With topology-based classification", "detection_f1": 0.721, "six_class_f1": 0.671, "fp_per_image": 3.89},
    ]
    data["matching_note"] = (
        "This reproduction uses the project protocol: greedy same-class matching at IoU >= 0.50 "
        "(and also exports official DeepPCB IoU > 0.33 metrics). "
        "The qualitative progression - false-positive collapse after morphology and a six-class "
        "F1 jump from topology - reproduces on both."
    )
    return data


# ---------------------------------------------------------------------------
# dashboard static export (Next.js `out/`) with traversal-safe SPA fallback
# ---------------------------------------------------------------------------

class SPAStaticFiles(StaticFiles):
    """StaticFiles mount that prevents path traversal and falls back only for SPA routes."""

    async def get_response(self, path: str, scope) -> Response:
        raw_req_path = scope.get("path", "")
        norm_parts = path.replace("\\", "/").split("/")
        if (
            ".." in norm_parts
            or "\\" in raw_req_path
            or ".." in raw_req_path
            or (norm_parts and norm_parts[0] == "api")
        ):
            raise StarletteHTTPException(status_code=404, detail="Not Found")
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404:
                leaf = norm_parts[-1] if norm_parts else ""
                if "." not in leaf:
                    return await super().get_response("index.html", scope)
            raise


if os.path.isdir(DIST_DIR):
    app.mount("/", SPAStaticFiles(directory=DIST_DIR, html=True), name="dashboard")
