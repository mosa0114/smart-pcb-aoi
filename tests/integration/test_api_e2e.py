"""End-to-end API integration tests (in-process ASGI, real pipeline).

Exercises the real FastAPI application with real multipart image uploads and
the real OpenCV pipeline: full inspection, run artefacts, stage images, CSV
export, ground-truth evaluation, the human sign-off gate, the settings
service and the statically-served dashboard. Nothing is mocked.

Pass criteria for the validated case study (DeepPCB 44000012):
10/10 matched defects, FP = 0, FN = 0, mean matched IoU >= 0.70.
"""

import csv
import io
import os

import cv2
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

CASE_DIR = os.path.join(ROOT, "data", "case44000012")
REF_JPG = os.path.join(CASE_DIR, "44000012_temp.jpg")
TEST_JPG = os.path.join(CASE_DIR, "44000012_test.jpg")
ANN = os.path.join(
    ROOT, "data", "DeepPCB-master", "PCBData", "group44000", "44000_not", "44000012.txt"
)
DASH_INDEX = os.path.join(ROOT, "aoi-dashboard", "out", "index.html")

EXPECTED_LABELS = sorted(
    ["mousebite", "mousebite", "open", "open", "pinhole",
     "short", "short", "spur", "spur", "spurious_copper"]
)

pytestmark = pytest.mark.skipif(
    not os.path.exists(TEST_JPG), reason="case study images not present"
)


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def client():
    from api.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def run_payload(client):
    """One full inspection shared by all artefact tests (runs once)."""
    files = {
        "reference": ("44000012_temp.jpg", _read(REF_JPG), "image/jpeg"),
        "inspection": ("44000012_test.jpg", _read(TEST_JPG), "image/jpeg"),
    }
    r = client.post("/api/inspect", files=files, data={"settings_patch": "{}"})
    assert r.status_code == 200, r.text
    return r.json()


# ----------------------------------------------------------------- service
def test_health_reports_live_pipeline(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["mode"] == "live-pipeline"
    assert body["opencv"]  # OpenCV version string present


def test_defect_class_catalogue(client):
    body = client.get("/api/defect-classes").json()
    classes = body["classes"]
    assert [c["id"] for c in classes] == [1, 2, 3, 4, 5, 6]
    names = {c["name"] for c in classes}
    assert names == {"open", "short", "mousebite", "spur", "spurious_copper", "pinhole"}
    assert {c["severity"] for c in classes} == {"Critical", "Warning", "Minor"}
    assert "decision support" in body["decision_support_notice"].lower()


def test_settings_service_roundtrip(client):
    body = client.get("/api/settings").json()
    assert body["rmse_gate_px"] == 2.5
    assert body["segmentation_method"] == "otsu"
    r = client.put("/api/settings", json={"min_area_px": 24, "unknown_key": 123})
    assert r.status_code == 200
    assert r.json()["settings"]["min_area_px"] == 24
    assert "unknown_key" not in r.json()["settings"]  # overlay drops junk


# ------------------------------------------------------- full inspection
def test_full_inspection_upload_pair(client, run_payload):
    p = run_payload
    assert p["ok"] is True and p["error"] is None
    assert p["sample_id"] == "44000012_test"
    assert p["total_ms"] > 0 and p["total_ms"] < 1000.0
    assert p["alignment"]["accepted"] is True
    assert p["alignment"]["method"] in {"phase", "features", "fiducials"}

    register = p["register"]
    assert len(register) == 10
    assert sorted(row["defect"] for row in register) == EXPECTED_LABELS
    for row in register:
        assert row["severity"] in {"Critical", "Warning", "Minor"}
        assert row["copper"] in {"loss", "gain"}
        assert row["evidence"], f"register row {row['id']} lacks classification evidence"
        assert 0.0 < row["area_mm2"] < 100.0

    dec = p["decision"]
    assert dec["disposition"] == "FAIL"
    assert dec["counts"] == {"Critical": 4, "Warning": 4, "Minor": 2}
    assert dec["signoff_required"] is True
    assert "decision support" in dec["notice"].lower()
    assert dec["ipc_class"] == "IPC-A-600 Class 2"

    assert sorted(p["stage_images"].keys()) == sorted(f"stage_{i}" for i in range(10))
    assert "3 registration" in p["timings_ms"]


def test_inspection_replay_with_case_reference(client):
    files = {"inspection": ("44000012_test.jpg", _read(TEST_JPG), "image/jpeg")}
    r = client.post(
        "/api/inspect", files=files, data={"use_case_reference": "true"}
    )
    assert r.status_code == 200
    assert len(r.json()["register"]) == 10


def test_inspection_error_paths(client):
    # no reference at all
    r = client.post(
        "/api/inspect",
        files={"inspection": ("44000012_test.jpg", _read(TEST_JPG), "image/jpeg")},
    )
    assert r.status_code == 400
    # corrupt image bytes
    r = client.post(
        "/api/inspect",
        files={"inspection": ("bad.jpg", b"not-an-image", "image/jpeg")},
        data={"use_case_reference": "true"},
    )
    assert r.status_code == 400
    # mismatched sizes
    small = cv2.resize(cv2.imread(TEST_JPG, cv2.IMREAD_GRAYSCALE), (320, 320))
    ok, buf = cv2.imencode(".jpg", small)
    assert ok
    r = client.post(
        "/api/inspect",
        files={"inspection": ("small.jpg", buf.tobytes(), "image/jpeg")},
        data={"use_case_reference": "true"},
    )
    assert r.status_code == 400
    assert "sizes differ" in r.json()["detail"]


# --------------------------------------------------------- run artefacts
def test_run_is_persisted_and_listed(client, run_payload):
    run_id = run_payload["run_id"]
    runs = client.get("/api/runs").json()["runs"]
    ids = [r["id"] for r in runs]
    assert run_id in ids
    row = next(r for r in runs if r["id"] == run_id)
    assert row["disposition"] == "FAIL"
    assert row["critical"] == 4 and row["warning"] == 4 and row["minor"] == 2

    fetched = client.get(f"/api/runs/{run_id}").json()
    assert len(fetched["register"]) == 10


def test_stage_images_served_as_png(client, run_payload):
    run_id = run_payload["run_id"]
    for i in range(10):
        r = client.get(f"/api/runs/{run_id}/stage/{i}")
        assert r.status_code == 200, f"stage {i}"
        assert r.headers["content-type"] == "image/png"
        assert len(r.content) > 500
    for bad in ("11", "abc"):
        assert client.get(f"/api/runs/{run_id}/stage/{bad}").status_code == 400
    assert client.get("/api/runs/nonexistentrun/stage/0").status_code == 404


def test_register_csv_export(client, run_payload):
    run_id = run_payload["run_id"]
    r = client.get(f"/api/runs/{run_id}/register.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][0] == "id" and rows[0][1] == "defect"
    assert len(rows) == 11  # header + 10 defects
    assert [row[0] for row in rows[1:]] == [str(i) for i in range(1, 11)]
    assert client.get("/api/runs/nonexistentrun/register.csv").status_code == 404


def test_signoff_gate(client, run_payload):
    run_id = run_payload["run_id"]
    r = client.post(
        f"/api/runs/{run_id}/signoff",
        json={"operator": "QA Tester", "disposition": "REJECT", "notes": "integration test"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["recorded"] is True
    assert "advisory only" in body["notice"].lower()
    assert any(s["operator"] == "QA Tester" for s in body["signoffs"])
    # validation of the request body
    assert client.post(f"/api/runs/{run_id}/signoff", json={"disposition": "ACCEPT"}).status_code == 400
    assert client.post(
        f"/api/runs/{run_id}/signoff", json={"operator": "X", "disposition": "MAYBE"}
    ).status_code == 400


# ------------------------------------------------- evaluation vs GT + metrics
@pytest.mark.skipif(not os.path.exists(ANN), reason="ground-truth annotation not present")
def test_evaluate_against_ground_truth(client):
    files = {
        "reference": ("44000012_temp.jpg", _read(REF_JPG), "image/jpeg"),
        "inspection": ("44000012_test.jpg", _read(TEST_JPG), "image/jpeg"),
        "ground_truth": ("44000012.txt", _read(ANN), "text/plain"),
    }
    r = client.post("/api/evaluate", files=files, data={"iou_threshold": "0.5"})
    assert r.status_code == 200, r.text
    m = r.json()["metrics"]
    assert m["gt_count"] == 10
    assert m["tp"] == 10 and m["fp"] == 0 and m["fn"] == 0
    assert m["mean_matched_iou"] >= 0.70
    assert len(m["per_register_iou"]) == 10


@pytest.mark.skipif(not os.path.exists(ANN), reason="ground-truth annotation not present")
def test_case_study_endpoint_replays_published_results(client):
    p = client.get("/api/case-study").json()
    assert p["ok"] is True
    assert p["sample_id"] == "44000012"
    m = p["metrics"]
    assert m["tp"] == 10 and m["fp"] == 0 and m["fn"] == 0
    assert m["gt_count"] == 10
    assert m["mean_matched_iou"] >= 0.70
    assert p["total_ms"] < 400.0
    assert p["published_reference"]["tp"] == 10
    assert len(p["register"]) == 10
    assert p["stage_images"]["stage_9"].startswith("/api/runs/")


def test_ablation_endpoint(client):
    body = client.get("/api/ablation").json()
    assert len(body["results"]) == 4
    c1 = body["results"]["C1_raw_diff"]
    c2 = body["results"]["C2_morph"]
    c4 = body["results"]["C4_topology"]
    assert c2["fp_per_image"] < c1["fp_per_image"] * 0.1   # FP collapse after morphology
    assert c4["six_class_f1"] > body["results"]["C3_min_area"]["six_class_f1"]  # topology lift
    assert len(body["published_reference"]) == 4
    assert "IoU" in body["matching_note"]


# ----------------------------------------------------------- dashboard
@pytest.mark.skipif(not os.path.exists(DASH_INDEX), reason="dashboard not built")
def test_dashboard_served_from_same_origin(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Smart PCB AOI" in r.text
    showcase = client.get("/showcase.json").json()
    assert showcase["ok"] is True
    # the replay button fetches the case scan from the static root
    assert client.get("/case_44000012_test.jpg").status_code == 200
    assert client.get("/stages/stage_9.png").status_code == 200
