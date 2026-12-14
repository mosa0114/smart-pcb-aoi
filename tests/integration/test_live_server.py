"""Network-level end-to-end test: a REAL server process.

Spawns the production entry point (`uvicorn api.main:app`) as a subprocess on
a free port with an isolated data directory, waits for readiness and drives
the platform exactly like an operator would over HTTP: dashboard HTML and
showcase assets, multipart inspection upload, stage artefacts, CSV register,
human sign-off, and the live case-study replay with published metrics.

This suite proves the full deployment path: process boot, static dashboard
mount, API routing, pipeline execution, artefact persistence and retrieval.
"""

import os
import socket
import subprocess
import sys
import tempfile
import time

import httpx
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

CASE_DIR = os.path.join(ROOT, "data", "case44000012")
REF_JPG = os.path.join(CASE_DIR, "44000012_temp.jpg")
TEST_JPG = os.path.join(CASE_DIR, "44000012_test.jpg")
ANN = os.path.join(
    ROOT, "data", "DeepPCB-master", "PCBData", "group44000", "44000_not", "44000012.txt"
)
DASH_INDEX = os.path.join(ROOT, "aoi-dashboard", "out", "index.html")

pytestmark = pytest.mark.skipif(
    not os.path.exists(TEST_JPG), reason="case study images not present"
)


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def server():
    port = _free_port()
    data_dir = tempfile.mkdtemp(prefix="aoi_live_server_")
    env = dict(os.environ)
    env["AOI_DATA_DIR"] = data_dir
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 60
        ready = False
        while time.time() < deadline:
            if proc.poll() is not None:
                out = proc.stdout.read().decode(errors="replace") if proc.stdout else ""
                pytest.fail(f"server process exited early:\n{out[-2000:]}")
            try:
                if httpx.get(f"{base}/api/health", timeout=2.0).status_code == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.25)
        if not ready:
            pytest.fail("server did not become ready within 60 s")
        yield {"base": base}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def test_health_over_network(server):
    r = httpx.get(f"{server['base']}/api/health", timeout=10)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["mode"] == "live-pipeline"
    assert body["opencv"]


def test_dashboard_served_over_network(server):
    if not os.path.exists(DASH_INDEX):
        pytest.skip("dashboard not built")
    r = httpx.get(server["base"] + "/", timeout=10)
    assert r.status_code == 200 and "Smart PCB AOI" in r.text
    assert httpx.get(f"{server['base']}/showcase.json", timeout=10).json()["ok"] is True
    # the UI's replay button pulls the case scan from the static root
    assert httpx.get(f"{server['base']}/case_44000012_test.jpg", timeout=10).status_code == 200


def test_full_inspection_over_network(server):
    files = {
        "reference": ("44000012_temp.jpg", _read(REF_JPG), "image/jpeg"),
        "inspection": ("44000012_test.jpg", _read(TEST_JPG), "image/jpeg"),
    }
    r = httpx.post(f"{server['base']}/api/inspect", files=files, timeout=60)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["ok"] is True
    assert len(p["register"]) == 10
    assert p["decision"]["disposition"] == "FAIL"
    assert p["decision"]["counts"] == {"Critical": 4, "Warning": 4, "Minor": 2}

    run_id = p["run_id"]
    stage = httpx.get(f"{server['base']}/api/runs/{run_id}/stage/7", timeout=10)
    assert stage.status_code == 200 and stage.headers["content-type"] == "image/png"
    csv_resp = httpx.get(f"{server['base']}/api/runs/{run_id}/register.csv", timeout=10)
    assert csv_resp.status_code == 200 and "defect" in csv_resp.text.splitlines()[0]

    sign = httpx.post(
        f"{server['base']}/api/runs/{run_id}/signoff",
        json={"operator": "Live E2E", "disposition": "REVIEW", "notes": "network test"},
        timeout=10,
    )
    assert sign.status_code == 200 and sign.json()["recorded"] is True

    listed = httpx.get(f"{server['base']}/api/runs", timeout=10).json()["runs"]
    assert any(row["id"] == run_id for row in listed)


def test_case_study_over_network(server):
    if not os.path.exists(ANN):
        pytest.skip("ground-truth annotation not present")
    p = httpx.get(f"{server['base']}/api/case-study", timeout=60).json()
    assert p["ok"] is True
    m = p["metrics"]
    assert m["tp"] == 10 and m["fp"] == 0 and m["fn"] == 0
    assert m["gt_count"] == 10
    assert m["mean_matched_iou"] >= 0.70
    assert p["published_reference"]["matched"] == "10 / 10"
    # Verify PDF report, zoom gallery, and sign-off on the live case study run
    run_id = p["run_id"]
    pdf = httpx.get(f"{server['base']}/api/runs/{run_id}/report.pdf", timeout=30)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    zoom = httpx.get(f"{server['base']}/api/runs/{run_id}/zoom.png", timeout=10)
    assert zoom.status_code == 200 and zoom.headers["content-type"] == "image/png"
    so = httpx.post(
        f"{server['base']}/api/runs/{run_id}/signoff",
        json={"operator": "Live Case Inspector", "disposition": "REJECT", "notes": "verified"},
        timeout=10,
    )
    assert so.status_code == 200 and so.json()["recorded"] is True


def test_grbl_hook_against_live_server(server):
    sys.path.insert(0, ROOT)
    from scripts.grbl_hook import trigger_once

    out = trigger_once(REF_JPG, TEST_JPG, server["base"])
    assert out["ok"] is True
    assert out["decision"]["disposition"] == "FAIL"
    assert len(out["register"]) == 10
