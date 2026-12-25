import http.client
import json
import threading

import pytest

from wavevision.server import app


@pytest.fixture
def web(rig):
    server = app.make_server(rig.core, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    port = server.server_address[1]

    def call(method, path, body=None, token=None, headers=None, raw=False):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Content-Type": "application/json", **(headers or {})}
        if token:
            h["Authorization"] = f"Bearer {token}"
        conn.request(method, path, json.dumps(body) if body is not None else None, h)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return (r, data) if raw else (r.status, json.loads(data) if data else None)

    call.port, call.core, call.rig = port, rig.core, rig
    yield call
    rig.core.shutdown_requested.set()
    server.shutdown()
    server.server_close()


@pytest.fixture
def token(web):
    status, data = web("POST", "/api/pair", {"code": web.core.auth.code, "bearer": True})
    assert status == 200
    return data["token"]


def test_everything_private_requires_pairing(web):
    for method, pattern, role, _ in app.ROUTES:
        path = pattern.pattern.strip("^$").replace(r"(\d+)", "1").replace("(?:/1)?", "")
        if role != "publico":
            assert web(method, path, {} if method == "POST" else None)[0] == 401, path


def test_pairing_code_is_single_use_and_rate_limited(web):
    code = web.core.auth.code
    assert web("POST", "/api/pair", {"code": code})[0] == 200
    assert web("POST", "/api/pair", {"code": code})[0] in (401, 429)
    results = [web("POST", "/api/pair", {"code": "x"})[0] for _ in range(6)]
    assert results[-1] == 429
    assert web("POST", "/api/pair", {"code": web.core.auth.code})[0] == 429


def test_cookie_is_httponly_and_works(web):
    r, _ = web("POST", "/api/pair", {"code": web.core.auth.code}, raw=True)
    cookie = r.getheader("Set-Cookie")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert web("GET", "/api/state", headers={"Cookie": cookie.split(";")[0]})[0] == 200


def test_foreign_hosts_and_origins_are_blocked(web, token):
    assert web("GET", "/api/state", token=token, headers={"Host": "evil.example:8080"})[0] == 403
    assert web("POST", "/api/control", {"action": "iniciar"}, token, {"Origin": "http://evil.example"})[0] == 403
    assert web("POST", "/api/control", {"action": "iniciar"}, token, {"Origin": f"http://127.0.0.1:{web.port}"})[0] == 200
    assert app.private_client("192.168.1.4") and not app.private_client("8.8.8.8") and not app.valid_host("")


def test_static_files_cannot_escape(web):
    for path in ("/../config.py", "/..%2fconfig.py", "/js/../../core.py", "/nada"):
        assert web("GET", path)[0] == 404


def test_receiver_token_only_ingests(web, token):
    status, data = web("POST", "/api/receivers/token", {"label": "Atajos"}, token)
    rx = data["token"]
    assert web("GET", "/api/state", token=rx)[0] == 403 and web("POST", "/api/wipe", {"confirm": "BORRAR"}, rx)[0] == 403
    sample = {"receiver": "iphone", "rssi": "-61", "source": "atajos"}
    assert web("POST", "/api/ingest", sample, rx)[1] == {"active": False}
    assert web("GET", "/api/ingest", token=rx)[1] == {"active": False}
    web("POST", "/api/control", {"action": "iniciar"}, token)
    assert web("POST", "/api/ingest", sample, rx)[1] == {"active": True}
    assert "iphone" in web("GET", "/api/state", token=token)[1]["acquisition"]["receivers"]
    assert web("POST", "/api/ingest", {"receiver": "iphone", "rssi": 50}, rx)[0] == 400


def test_revoke_invalidates_token(web, token):
    assert web("POST", "/api/devices/revoke", {}, token)[1]["revoked"] >= 1
    assert web("GET", "/api/state", token=token)[0] == 401


def test_events_stream(web, token):
    conn = http.client.HTTPConnection("127.0.0.1", web.port, timeout=5)
    conn.request("GET", "/api/events", headers={"Authorization": f"Bearer {token}"})
    r = conn.getresponse()
    assert r.getheader("Content-Type").startswith("text/event-stream")
    lines = [r.fp.readline().decode().strip() for _ in range(5)]
    assert "event: estado" in lines
    conn.close()


def test_long_empty_trial_is_a_test_recording(web, token):
    assert web("POST", "/api/calibration/blind", {"task": "movimiento", "long": True}, token)[0] == 200
    rec = web.core.recorder
    assert rec["purpose"] == "prueba" and rec["seconds"] == 1800 and rec["labels"] == {"movimiento": "reposo"}


def test_import_scan_does_not_touch_the_saved_room(web, token):
    from tests import scan

    before = web("GET", "/api/room", token=token)[1]["room"]
    status, data = web("POST", "/api/room/validate", scan.make([(0, 0), (3, 0), (3, 4), (0, 4)], [(1, 0, 0)]), token)
    assert status == 200 and data["scan"] and data["room"]["width"] == 3 and data["notes"]
    assert web("GET", "/api/room", token=token)[1]["room"] == before
    status, data = web("POST", "/api/room/validate", before, token)
    assert status == 200 and not data["scan"] and data["room"] == before
    assert web("POST", "/api/room/validate", {"hola": 1}, token)[0] == 400


def test_learning_needs_consent_and_a_reference(web, token):
    assert web("POST", "/api/config", {"learn": True}, token)[0] == 400
    assert web("POST", "/api/learn", {"enabled": True}, token)[0] == 400
    status, data = web("POST", "/api/learn", {"enabled": True, "consent": True}, token)
    assert status == 400 and "vacía" in data["error"]
    assert web("GET", "/api/learn", token=token)[1]["on"] is False
    assert web("POST", "/api/learn/5", {"answer": "entro"}, token)[0] == 400
    assert web("POST", "/api/learn/missed", {"answer": "entro"}, token)[0] == 409


def test_bad_requests(web, token):
    assert web("POST", "/api/config", {"port": 1}, token)[0] == 400
    assert web("POST", "/api/config", {"otra": 1}, token)[0] == 400
    assert web("POST", "/api/room", {"width": 3}, token)[0] == 400
    assert web("GET", "/api/lab?s=abc", token=token)[0] == 400
    assert web("GET", "/api/recordings/99", token=token)[0] == 404
    assert web("POST", "/api/calibration/record", {"exercise": "G2"}, token)[0] == 400
    r, _ = web("POST", "/api/config", None, token, {"Content-Length": "99999999"}, raw=True)
    assert r.status == 413


def test_unread_body_does_not_break_keepalive(web, token):
    conn = http.client.HTTPConnection("127.0.0.1", web.port, timeout=5)
    h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    for _ in range(2):
        conn.request("POST", "/api/calibration/cancel", '{"x": 1}', h)
        r = conn.getresponse()
        r.read()
        assert r.status == 200
    conn.close()


def test_get_endpoints(web, token):
    for path in ("/api/state", "/api/capabilities", "/api/config", "/api/diagnostics", "/api/room", "/api/rooms", "/api/profiles",
                 "/api/calibration", "/api/lab", "/api/compare?by=band", "/api/compare?by=position", "/api/survey?cell=0.5",
                 "/api/sessions", "/api/export", "/api/devices"):
        assert web("GET", path, token=token)[0] == 200, path


def test_wipe_keeps_viewer_but_needs_confirmation(web, token):
    assert web("POST", "/api/wipe", {}, token)[0] == 400
    assert web("POST", "/api/wipe", {"confirm": "BORRAR"}, token)[0] == 200
    assert web("GET", "/api/state", token=token)[0] == 200
