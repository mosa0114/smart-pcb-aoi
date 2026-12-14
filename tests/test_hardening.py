"""Hardening, security, edge-case, and coverage tests for Smart PCB AOI."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aoi.align import align, local_shift_field  # noqa: E402
from aoi.classify import Detection  # noqa: E402
from aoi.decision import decide  # noqa: E402
from aoi.exports import inspection_pdf, register_to_csv, register_to_json  # noqa: E402
from aoi.pipeline import run_inspection  # noqa: E402
from aoi.segment import segment_copper  # noqa: E402
from aoi.settings import StationSettings  # noqa: E402

CASE_DIR = os.path.join(ROOT, "data", "case44000012")
REF_JPG = os.path.join(CASE_DIR, "44000012_temp.jpg")
TEST_JPG = os.path.join(CASE_DIR, "44000012_test.jpg")


@pytest.fixture(scope="module")
def api_client():
    os.environ["AOI_DATA_DIR"] = tempfile.mkdtemp(prefix="aoi_hardening_")
    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ------------------------------------------------------- security (items 1-3)
def test_path_traversal_blocked(api_client):
    for bad_url in (
        "/..%2F..%2Fapi%2Fmain.py",
        "/..%5C..%5Capi%5Cmain.py",
        "/api/runs/..%2F..%2Fdata%2Fablation",
    ):
        r = api_client.get(bad_url)
        assert r.status_code in {400, 404}, f"{bad_url} returned {r.status_code}"
        assert "FastAPI(" not in r.text


def test_run_id_validation_rejects_bad_chars(api_client):
    for bad_id in ("bad..id", "bad!id", "bad$id"):
        assert api_client.get(f"/api/runs/{bad_id}").status_code == 400
        assert api_client.post(
            f"/api/runs/{bad_id}/signoff",
            json={"operator": "Tester", "disposition": "ACCEPT"},
        ).status_code == 400


def test_upload_size_limit_returns_413(api_client):
    big = b"\x00" * (21 * 1024 * 1024)
    r = api_client.post(
        "/api/inspect",
        files={"inspection": ("huge.jpg", big, "image/jpeg")},
        data={"use_case_reference": "true"},
    )
    assert r.status_code == 413


def test_malformed_inputs_return_400_not_500(api_client):
    with open(TEST_JPG, "rb") as fh:
        img_bytes = fh.read()
    # malformed settings_patch JSON
    r1 = api_client.post(
        "/api/inspect",
        files={"inspection": ("t.jpg", img_bytes, "image/jpeg")},
        data={"use_case_reference": "true", "settings_patch": "{broken"},
    )
    assert r1.status_code == 400
    # invalid setting value type
    r2 = api_client.put("/api/settings", json={"min_area_px": "not-an-int"})
    assert r2.status_code == 400
    # malformed ground truth file
    r3 = api_client.post(
        "/api/evaluate",
        files={
            "inspection": ("t.jpg", img_bytes, "image/jpeg"),
            "ground_truth": ("bad.txt", b"a b c d e\n", "text/plain"),
        },
        data={"use_case_reference": "true"},
    )
    assert r3.status_code == 400


def test_api_root_reachable(api_client):
    r = api_client.get("/api-root")
    assert r.status_code == 200
    assert "text/plain" in r.headers["content-type"]
    assert "Smart PCB AOI" in r.text


# ------------------------------------------------------- settings persistence (item 4)
def test_settings_persistence_applied(api_client):
    orig = api_client.get("/api/settings").json()["min_area_px"]
    try:
        r = api_client.put("/api/settings", json={"min_area_px": 77})
        assert r.status_code == 200
        assert api_client.get("/api/settings").json()["min_area_px"] == 77
    finally:
        api_client.put("/api/settings", json={"min_area_px": orig})


def test_signoff_requires_existing_run(api_client):
    r = api_client.post(
        "/api/runs/does_not_exist_123/signoff",
        json={"operator": "QA", "disposition": "ACCEPT"},
    )
    assert r.status_code == 404


# ------------------------------------------------------- pipeline correctness (items 5-7)
def test_non_640_image_preserves_all_bboxes():
    ref = cv2.resize(cv2.imread(REF_JPG, cv2.IMREAD_GRAYSCALE), (1024, 1024), interpolation=cv2.INTER_NEAREST)
    test = cv2.resize(cv2.imread(TEST_JPG, cv2.IMREAD_GRAYSCALE), (1024, 1024), interpolation=cv2.INTER_NEAREST)
    res = run_inspection(ref, test, StationSettings())
    assert res.ok
    assert len(res.detections) >= 8
    for det in res.detections:
        x, y, w, h = det.bbox
        assert w > 0 and h > 0, f"zero-size bbox produced on 1024x1024 image: {det.bbox}"
        assert x >= 0 and y >= 0 and x + w <= 1024 and y + h <= 1024


def test_rejected_alignment_returns_review_without_false_defects():
    ref = cv2.imread(REF_JPG, cv2.IMREAD_GRAYSCALE)
    other = os.path.join(
        ROOT, "data", "DeepPCB-master", "PCBData", "group92000", "92000", "92000001_test.jpg"
    )
    if not os.path.exists(other):
        pytest.skip("secondary DeepPCB pair not present")
    unrelated = cv2.imread(other, cv2.IMREAD_GRAYSCALE)
    res = run_inspection(ref, unrelated, StationSettings())
    assert res.ok
    assert res.alignment.accepted is False
    assert res.decision.disposition == "REVIEW"
    assert len(res.detections) == 0
    assert any("registration rejected" in reason.lower() for reason in res.decision.reasons)


def test_local_shift_field_does_not_clamp_image_margins():
    rng = np.random.default_rng(11)
    base = cv2.GaussianBlur(rng.integers(0, 255, (640, 640), dtype=np.uint8), (7, 7), 2)
    map_x, map_y, _, _ = local_shift_field(base, base)
    # Border coordinates must stay near their true pixel index (not clamped to 80 or 560)
    assert abs(float(map_x[10, 5]) - 5.0) < 1.0
    assert abs(float(map_x[10, 635]) - 635.0) < 1.0
    assert abs(float(map_y[5, 10]) - 5.0) < 1.0
    assert abs(float(map_y[635, 10]) - 635.0) < 1.0


def test_border_exclusion_zeros_edges():
    img = np.zeros((100, 100), dtype=np.uint8)  # all dark copper
    img[10:20, 10:20] = 255
    mask = segment_copper(img, StationSettings().overlay({"border_exclude_px": 4}))
    assert mask[:4, :].sum() == 0
    assert mask[-4:, :].sum() == 0
    assert mask[:, :4].sum() == 0
    assert mask[:, -4:].sum() == 0


def test_features_coarse_method_supported():
    ref = cv2.imread(REF_JPG, cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(TEST_JPG, cv2.IMREAD_GRAYSCALE)
    al = align(ref, test, StationSettings().overlay({"coarse_method": "features"}))
    assert al.accepted is True
    assert al.rmse_px <= 2.5


def test_decision_modes_and_exports():
    s = StationSettings()
    assert decide([], s).disposition == "PASS"

    def _det(label: str) -> Detection:
        return Detection(
            label=label, class_id=3, bbox=(0, 0, 10, 10), blob_bbox=(0, 0, 6, 6),
            area_px=36, area_mm2=0.09, centroid=(5.0, 5.0), x_mm=0.25, y_mm=31.75,
            copper="loss", count_change="1 -> 1", ref_count=1, test_count=1, evidence=["edge"],
        )

    assert decide([_det("mousebite")], s).disposition == "REVIEW"
    assert decide([_det("mousebite")] * 3, s).disposition == "FAIL"

    # Full render + PDF + CSV + JSON export smoke test
    ref = cv2.imread(REF_JPG, cv2.IMREAD_GRAYSCALE)
    test = cv2.imread(TEST_JPG, cv2.IMREAD_GRAYSCALE)
    with tempfile.TemporaryDirectory() as tmp:
        res = run_inspection(ref, test, s, render_dir=tmp)
        assert os.path.exists(os.path.join(tmp, "zoom_gallery.png"))
        csv_text = register_to_csv(res.register)
        assert "id,defect,severity" in csv_text.splitlines()[0]
        json_text = register_to_json(res.register)
        assert '"open"' in json_text
        pdf_path = os.path.join(tmp, "out.pdf")
        inspection_pdf(res, run_id="unit_test", sample_id="44000012", stages_dir=tmp, out_path=pdf_path)
        with open(pdf_path, "rb") as fh:
            assert fh.read(4) == b"%PDF"


def test_pdf_and_zoom_endpoints(api_client):
    with open(TEST_JPG, "rb") as fh:
        img_bytes = fh.read()
    r = api_client.post(
        "/api/inspect",
        files={"inspection": ("44000012_test.jpg", img_bytes, "image/jpeg")},
        data={"use_case_reference": "true"},
    )
    assert r.status_code == 200
    body = r.json()
    run_id = body["run_id"]
    pdf = api_client.get(f"/api/runs/{run_id}/report.pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    zoom = api_client.get(f"/api/runs/{run_id}/zoom.png")
    assert zoom.status_code == 200
    assert zoom.headers["content-type"] == "image/png"


def test_stateless_live_inspect_different_sizes_and_zero_db_storage(api_client):
    before_runs = api_client.get("/api/runs").json()["runs"]
    ref_img = cv2.imread(REF_JPG)
    test_img = cv2.imread(TEST_JPG)
    # Resize inspection to a completely different resolution (900x820) + rotate 90 deg
    test_rot = cv2.resize(cv2.rotate(test_img, cv2.ROTATE_90_CLOCKWISE), (900, 820))
    ok1, ref_buf = cv2.imencode(".jpg", ref_img)
    ok2, tst_buf = cv2.imencode(".jpg", test_rot)
    assert ok1 and ok2

    r = api_client.post(
        "/api/inspect-live",
        files={
            "reference": ("ref.jpg", ref_buf.tobytes(), "image/jpeg"),
            "inspection": ("test_900x820_rot90.jpg", tst_buf.tobytes(), "image/jpeg"),
        },
        data={"polarity": "auto"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["stateless"] is True
    assert body["stored_in_db"] is False
    assert body["prealign"]["perspective_corrected"] is True
    assert body["stage_images"]["stage_9"].startswith("data:image/png;base64,")
    assert "id,defect,severity" in body["register_csv"]
    # Confirm ZERO new records were written to SQLite
    after_runs = api_client.get("/api/runs").json()["runs"]
    assert len(after_runs) == len(before_runs)


def test_multi_page_dashboard_routes_served(api_client):
    for route in ("/", "/inspect/", "/case-study/", "/method/"):
        r = api_client.get(route)
        assert r.status_code == 200, f"route {route} returned {r.status_code}"
        assert "text/html" in r.headers["content-type"]
        assert "Smart PCB AOI" in r.text


def test_stateless_live_pdf_export_embeds_images_and_defects(api_client):
    import base64

    ref_path = os.path.join(ROOT, "data", "user_pcb_demo", "pcb_reference.png")
    tst_path = os.path.join(ROOT, "data", "user_pcb_demo", "pcb_with_6_defects.png")
    with open(ref_path, "rb") as fh:
        ref_bytes = fh.read()
    with open(tst_path, "rb") as fh:
        tst_bytes = fh.read()

    before = len(api_client.get("/api/runs").json().get("runs", []))
    live_resp = api_client.post(
        "/api/inspect-live",
        files={
            "reference": ("kicad_ref.png", ref_bytes, "image/png"),
            "inspection": ("kicad_defects.png", tst_bytes, "image/png"),
        },
        data={"polarity": "auto", "settings_patch": "{}"},
    )
    assert live_resp.status_code == 200
    payload = live_resp.json()
    assert payload["ok"] is True
    assert payload["stored_in_db"] is False

    ref_b64 = "data:image/png;base64," + base64.b64encode(ref_bytes).decode("ascii")
    tst_b64 = "data:image/png;base64," + base64.b64encode(tst_bytes).decode("ascii")

    pdf_resp = api_client.post(
        "/api/inspect-live/report.pdf",
        json={
            "payload": payload,
            "reference_image": ref_b64,
            "inspection_image": tst_b64,
            "include_inputs": True,
            "include_stages": True,
            "include_zoom": True,
        },
    )
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers["content-type"]
    assert pdf_resp.content.startswith(b"%PDF")
    # Embedded reference + inspection + Stage 5 + Stage 9 + Zoom + register table produces > 30 KB
    assert len(pdf_resp.content) > 30_000

    # Must remain completely stateless (0 DB writes)
    after = len(api_client.get("/api/runs").json().get("runs", []))
    assert after == before

    # Malformed image data URL must return 400 (never 500)
    bad_resp = api_client.post(
        "/api/inspect-live/report.pdf",
        json={"payload": payload, "reference_image": "not-a-valid-data-url"},
    )
    assert bad_resp.status_code == 400


# ------------------------------------------------------- CLI smoke test (item 12)
def test_all_operator_scripts_cli_help():
    scripts_dir = os.path.join(ROOT, "scripts")
    scripts = sorted(f for f in os.listdir(scripts_dir) if f.endswith(".py"))
    assert len(scripts) >= 8
    for name in scripts:
        proc = subprocess.run(
            [sys.executable, os.path.join(scripts_dir, name), "--help"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=30,
        )
        assert proc.returncode == 0, f"{name} --help failed:\n{proc.stdout.decode(errors='replace')}"
