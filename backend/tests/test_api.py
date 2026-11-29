import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.omr.audiveris import AudiverisEngine

STUBS = Path(__file__).parent / "stubs"
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def client():
    return TestClient(main.app)


def wait(client, jid, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/omr/jobs/{jid}").json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.1)
    raise AssertionError("job timed out")


def test_health_lists_engines(client):
    j = client.get("/api/health").json()
    ids = {e["id"] for e in j["engines"]}
    assert "audiveris" in ids
    assert all("available" in e for e in j["engines"])


def test_rejects_wrong_format(client):
    r = client.post("/api/omr/jobs", files={"file": ("x.png", b"not an image at all, just text", "image/png")})
    assert r.status_code == 415
    assert r.json()["detail"]["code"] == "unsupported_input"


def test_rejects_corrupt_pdf(client):
    r = client.post("/api/omr/jobs", files={"file": ("x.pdf", b"%PDF-1.4\n garbage garbage", "application/pdf")})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "corrupt_file"


def test_rejects_corrupt_png(client):
    r = client.post("/api/omr/jobs", files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 50, "image/png")})
    assert r.status_code == 422


def test_unknown_engine(client):
    png = next(iter(sorted(FIXTURES.glob("*.png"))), None)
    if png is None:
        pytest.skip("no fixtures yet")
    r = client.post("/api/omr/jobs", files={"file": ("a.png", png.read_bytes(), "image/png")}, data={"engine": "nope"})
    assert r.status_code == 400


def test_audiveris_unavailable_is_reported(client, monkeypatch):
    monkeypatch.setenv("AUDIVERIS_CMD", "/definitely/not/here")
    png = next(iter(sorted(FIXTURES.glob("*.png"))), None)
    if png is None:
        pytest.skip("no fixtures yet")
    r = client.post("/api/omr/jobs", files={"file": ("a.png", png.read_bytes(), "image/png")}, data={"engine": "audiveris"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "engine_unavailable"
    assert "Audiveris" in r.json()["detail"]["message"]


def test_audiveris_plumbing_with_stub(client, monkeypatch):
    """Proves the subprocess + MusicXML + MIDI pipeline; the stub does NOT recognize anything."""
    monkeypatch.setenv("AUDIVERIS_CMD", str(STUBS / "fake_audiveris.sh"))
    monkeypatch.setattr("app.omr.audiveris.java_version", lambda: "stub")
    png = next(iter(sorted(FIXTURES.glob("*.png"))), None)
    data = png.read_bytes() if png else None
    if data is None:
        import cv2, numpy as np
        data = cv2.imencode(".png", np.full((50, 50), 255, np.uint8))[1].tobytes()
    r = client.post("/api/omr/jobs", files={"file": ("a.png", data, "image/png")}, data={"engine": "audiveris"})
    assert r.status_code == 202, r.text
    j = wait(client, r.json()["jobId"])
    assert j["status"] == "done", j
    res = j["result"]
    assert res["engine"] == "audiveris" and res["supportsHighlight"] is False
    assert len(res["notes"]) == 4 and res["timeSignatures"][0]["numerator"] == 3
    assert any("highlight" in w for w in res["warnings"])
    midi = client.get(res["midiUrl"])
    assert midi.status_code == 200 and midi.content[:4] == b"MThd"


def test_audiveris_failure_surfaces_log(client, monkeypatch):
    monkeypatch.setenv("AUDIVERIS_CMD", str(STUBS / "fail_audiveris.sh"))
    monkeypatch.setattr("app.omr.audiveris.java_version", lambda: "stub")
    import cv2, numpy as np
    data = cv2.imencode(".png", np.full((50, 50), 255, np.uint8))[1].tobytes()
    r = client.post("/api/omr/jobs", files={"file": ("a.png", data, "image/png")}, data={"engine": "audiveris"})
    j = wait(client, r.json()["jobId"])
    assert j["status"] == "failed"
    assert j["error"]["code"] == "recognition_failed" and "could not find any staff" in j["error"]["details"]


def test_availability_without_install(monkeypatch):
    monkeypatch.setenv("AUDIVERIS_CMD", "/nope")
    a = AudiverisEngine().availability()
    assert not a.available and "not found" in a.reason and a.hint
