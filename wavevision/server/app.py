"""Servidor HTTP local con eventos en tiempo real (SSE). Solo biblioteca estándar.

Solo atiende a la red privada, exige vinculación y comprueba Host y Origin para impedir que una
página web ajena abierta en el iPhone pueda hablar con el Xiaomi.
"""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import queue
import re
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import __version__
from ..calibration import protocol
from ..config import ConfigError
from ..core import Busy
from ..mapping import roomplan
from ..mapping.room import KINDS, RoomError, default_room, validate

WEB = Path(__file__).resolve().parent.parent / "web"
MAX_BODY = 8 * 1024 * 1024  # un escaneo LiDAR puede ocupar varios megas
COOKIE = "wv_token"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")

ROUTES: list = []


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def route(method, pattern, role="visor"):
    def wrap(fn):
        ROUTES.append((method, re.compile(f"^{pattern}$"), role, fn))
        return fn
    return wrap


def private_client(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return ip.is_loopback or ip.is_private or ip.is_link_local


def valid_host(host: str) -> bool:
    """Acepta solo direcciones IP privadas o localhost: bloquea el «DNS rebinding»."""
    name = urlsplit("//" + host).hostname or ""
    return name == "localhost" or private_client(name)


class Handler(BaseHTTPRequestHandler):
    server_version = "WaveVision"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 60
    core = None  # se asigna en make_server

    def log_message(self, *args):  # sin registro de accesos: menos datos y menos escrituras
        pass

    # -- respuesta -------------------------------------------------------
    def _headers(self, status, ctype, length=None, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _json(self, data, status=200, extra=None):
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        self._headers(status, "application/json; charset=utf-8", len(body), {"Cache-Control": "no-store", **(extra or {})})
        self.wfile.write(body)

    def _token(self):
        header = self.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            return header[7:].strip()
        try:
            morsel = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except Exception:
            return None
        return morsel.value if morsel else None

    def body(self) -> dict:
        return self._body

    def _read_body(self) -> dict:
        """Se lee siempre, aunque la ruta no lo use, para no desincronizar la conexión persistente."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as exc:
            raise ApiError(400, "Longitud no válida") from exc
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            raise ApiError(413, "Los datos son demasiado grandes")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        if "application/json" not in self.headers.get("Content-Type", ""):
            raise ApiError(415, "Se esperaba JSON")
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise ApiError(400, "JSON no válido") from exc
        if not isinstance(data, dict):
            raise ApiError(400, "Se esperaba un objeto JSON")
        return data

    # -- entrada ---------------------------------------------------------
    def _dispatch(self, method):
        try:
            if not private_client(self.client_address[0]) or not valid_host(self.headers.get("Host", "")):
                self.close_connection = True
                raise ApiError(403, "Solo se admite la red local")
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                self.close_connection = True
                raise ApiError(403, "Origen no permitido")
            url = urlsplit(self.path)
            self.query = {k: v[-1] for k, v in parse_qs(url.query).items()}
            if not url.path.startswith("/api/"):
                if method != "GET":
                    raise ApiError(405, "Método no permitido")
                return self._static(url.path)
            for verb, pattern, role, fn in ROUTES:
                match = pattern.match(url.path) if verb == method else None
                if match:
                    self._authorize(role)
                    self._body = self._read_body()
                    result = fn(self, self.core, *match.groups())
                    return None if result is NotImplemented else self._json(result if result is not None else {"ok": True})
            raise ApiError(404, "No existe")
        except ApiError as exc:
            self._fail(exc.status, str(exc))
        except (ValueError, ConfigError, RoomError) as exc:
            self._fail(400, str(exc))
        except PermissionError as exc:
            self._fail(429, str(exc))
        except Busy as exc:
            self._fail(409, str(exc))
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as exc:
            self._fail(500, f"Error interno: {type(exc).__name__}")

    def _fail(self, status, message):
        self.close_connection = True  # puede quedar cuerpo sin leer
        try:
            self._json({"error": message}, status, {"Connection": "close"})
        except OSError:
            pass

    def _authorize(self, role):
        if role == "publico":
            return
        actual = self.core.auth.role(self._token())
        if actual is None:
            raise ApiError(401, "Vincula este dispositivo con el código que muestra el Xiaomi")
        if role == "visor" and actual != "visor":
            raise ApiError(403, "Este token solo permite enviar mediciones")

    def _static(self, path):
        name = "index.html" if path == "/" else path.lstrip("/")
        target = (WEB / name).resolve()
        if not target.is_relative_to(WEB) or not target.is_file():
            raise ApiError(404, "No existe")
        stat = target.stat()
        etag = f'"{stat.st_size:x}-{int(stat.st_mtime):x}"'
        cache = {"Cache-Control": "no-cache", "ETag": etag}
        if self.headers.get("If-None-Match") == etag:
            return self._headers(304, "text/plain", 0, cache)
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith(("json", "svg+xml")):
            ctype += "; charset=utf-8"
        data = target.read_bytes()
        self._headers(200, ctype, len(data), cache)
        self.wfile.write(data)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")


# -- vinculación ---------------------------------------------------------
@route("GET", "/api/public", "publico")
def public(h, core):
    return {"name": "WaveVision 3D", "version": __version__, "paired": core.auth.role(h._token()) == "visor"}


@route("POST", "/api/pair", "publico")
def pair(h, core):
    data = h.body()
    token = core.auth.pair(data.get("code"), data.get("label") or "iPhone")
    if token is None:
        raise ApiError(401, "Código incorrecto. Mira el código actual en el Xiaomi.")
    if data.get("bearer") is True:  # app Android: guarda ella misma el token
        return {"token": token}
    h._json({"ok": True}, extra={"Set-Cookie": f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000"})
    return NotImplemented


@route("GET", "/api/devices")
def devices(h, core):
    return {"devices": core.auth.devices()}


@route("POST", "/api/devices/revoke")
def revoke(h, core):
    data = h.body()
    short = data.get("id")
    if short is not None and not re.fullmatch(r"[0-9a-f]{12}", str(short)):
        raise ApiError(400, "Dispositivo no válido")
    count = core.auth.revoke(short)
    core.broker.close_all()
    return {"revoked": count}


@route("POST", "/api/receivers/token")
def receiver_token(h, core):
    return {"token": core.auth.issue_receiver(h.body().get("label") or "Receptor")}


@route("GET", "/api/ingest", "receptor")
def ingest_status(h, core):
    """Un receptor pregunta si debe medir. Mientras la detección esté apagada, no lee nada."""
    return {"active": core.mode != "off" and not core.engine.paused}


@route("POST", "/api/ingest", "receptor")
def ingest(h, core):
    data = h.body()
    if core.mode == "off" or core.engine.paused:
        return {"active": False}
    receiver, source = str(data.get("receiver") or ""), str(data.get("source") or "externo")[:24]
    items = data.get("samples") if isinstance(data.get("samples"), list) else [data]
    if len(items) > 50:
        raise ApiError(413, "Demasiadas mediciones de una vez")
    for item in items:
        if not isinstance(item, dict):
            raise ApiError(400, "Medición no válida")
        core.engine.push(receiver, item, source)
    return {"active": True}


# -- estado y control ----------------------------------------------------
@route("GET", "/api/state")
def state(h, core):
    return core.state()


@route("GET", "/api/capabilities")
def capabilities(h, core):
    return {"capabilities": core.capabilities()}


@route("POST", "/api/control")
def control(h, core):
    action = h.body().get("action")
    actions = {"iniciar": core.start, "pausar": core.pause, "reanudar": core.resume, "detener": core.stop}
    if action == "apagar":
        core.stop()
        core.shutdown_requested.set()
        return {"ok": True}
    if action not in actions:
        raise ApiError(400, "Orden desconocida")
    actions[action]()
    return core.state()


@route("GET", "/api/events")
def events(h, core):
    h._headers(200, "text/event-stream; charset=utf-8", None, {"Cache-Control": "no-store", "Connection": "close"})
    h.close_connection = True
    token = h._token()
    q = core.broker.subscribe()

    def send(kind, data):
        h.wfile.write(f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n".encode())
        h.wfile.flush()

    try:
        h.wfile.write(b"retry: 2000\n\n")
        send("estado", core.state())
        while not core.shutdown_requested.is_set():
            try:
                kind, data = q.get(timeout=5)
            except queue.Empty:
                kind, data = "latido", {"t": time.time()}
            if kind == "cerrar" or core.auth.role(token) != "visor":
                break
            send(kind, data)
    except (OSError, ValueError):
        pass
    finally:
        core.broker.unsubscribe(q)
    return NotImplemented


@route("GET", "/api/config")
def get_config(h, core):
    return {"config": core.config.as_dict()}


@route("POST", "/api/config")
def set_config(h, core):
    if "learn" in h.body():
        raise ApiError(400, "El aprendizaje diario se activa en su propia pantalla")
    return {"config": core.set_config(h.body())}


@route("GET", "/api/diagnostics")
def get_diagnostics(h, core):
    return {"report": core.store.get("diagnostics")}


@route("POST", "/api/diagnostics")
def run_diag(h, core):
    core.diagnose()


# -- habitación ----------------------------------------------------------
@route("GET", "/api/room")
def get_room(h, core):
    return {"room": core.room, "default": default_room(),
            "kinds": [{"kind": k, "name": v[0], "w": v[1], "d": v[2], "h": v[3], "z": v[4]} for k, v in KINDS.items()]}


@route("POST", "/api/room")
def put_room(h, core):
    return {"room": core.set_room(h.body())}


@route("POST", "/api/room/validate")
def check_room(h, core):
    """Comprueba o convierte una habitación importada, sin aplicarla."""
    data = h.body()
    if "floor" not in data:
        room, notes = roomplan.convert(data, core.room)
        return {"room": room, "notes": notes, "scan": True}
    return {"room": validate(data), "notes": [], "scan": False}


@route("GET", "/api/rooms")
def list_rooms(h, core):
    return {"rooms": core.store.rooms()}


@route("POST", "/api/rooms")
def save_room(h, core):
    name = str(h.body().get("name") or core.room["name"]).strip()[:40]
    return {"id": core.store.add_room(name or "Distribución", core.room)}


@route("DELETE", r"/api/rooms/(\d+)")
def drop_room(h, core, rid):
    core.store.delete_room(int(rid))


# -- perfiles y calibración ----------------------------------------------
@route("GET", "/api/profiles")
def list_profiles(h, core):
    return {"profiles": core.store.profiles(), "active": core.profile["id"]}


@route("POST", "/api/profiles")
def add_profile(h, core):
    data = h.body()
    name = str(data.get("name") or "").strip()[:40]
    if not name:
        raise ApiError(400, "Escribe un nombre para el perfil")
    pid = core.store.add_profile(name, str(data.get("position") or "").strip()[:60])
    core.set_config({"active_profile": pid})
    return {"id": pid}


@route("DELETE", r"/api/profiles/(\d+)")
def drop_profile(h, core, pid):
    if core.mode != "off":
        raise Busy("Detén la detección antes de borrar un perfil.")
    core.store.delete_profile(int(pid))
    core.profile  # crea o elige otro si era el activo


@route("GET", "/api/calibration")
def calibration(h, core):
    pid, ctx = core.profile["id"], core.context()
    return {**protocol.as_dict(), "recordings": core.store.recordings(pid), "profile": core.profile,
            "models": core.store.models(pid), "gates": ctx["gates"], "unused": ctx["unused"],
            "missing": {purpose: core._missing(purpose) for purpose in ("entrenar", "prueba")},
            "evaluations": core.store.evaluations(pid),
            "blind": {t: {k: v[0] for k, v in options.items()} for t, options in protocol.BLIND.items()}}


@route("POST", "/api/calibration/record")
def record(h, core):
    data = h.body()
    core.record(str(data.get("exercise")), "entrenar", consent=data.get("consent") is True)


@route("POST", "/api/calibration/blind")
def blind(h, core):
    """Sortea el siguiente ensayo, equilibrando lo ya grabado. El sorteo lo hace el servidor."""
    data = h.body()
    task = data.get("task")
    options = protocol.BLIND.get(task)
    if not options:
        raise ApiError(400, "Esta función no tiene prueba ciega")
    if data.get("long") is True:  # periodo largo sin nadie: la única forma de medir falsas alarmas por hora
        core.record("A1", "prueba", {"movimiento": "reposo"}, seconds=1800, title="Habitación vacía, 30 minutos")
        return {"title": "Habitación vacía, 30 minutos"}
    label, counts = core.draw_blind(task)
    title, exercise = options[label]
    labels = {task: label}
    if task != "movimiento":
        labels["movimiento"] = "movimiento"
    core.record(exercise, "prueba", labels, seconds=45, title=title)
    return {"title": title, "counts": counts}


@route("POST", "/api/calibration/auto")
def auto(h, core):
    return core.start_sequence(h.body().get("purpose"))


@route("POST", "/api/calibration/cancel")
def cancel(h, core):
    core.cancel_recording()


@route("GET", r"/api/recordings/(\d+)")
def get_recording(h, core, rid):
    row = core.store.recording(int(rid))
    if row is None:
        raise ApiError(404, "Esa grabación no existe")
    row["samples"] = [s.to_dict() for s in row["samples"]]
    return row


@route("POST", r"/api/recordings/(\d+)")
def edit_recording(h, core, rid):
    status = h.body().get("status")
    if status not in ("valida", "descartada"):
        raise ApiError(400, "Estado no válido")
    row = core.store.recording(int(rid))
    if row is None:
        raise ApiError(404, "Esa grabación no existe")
    core.store.set_recording_status(int(rid), status)
    core.recordings_changed(row["profile_id"])


@route("DELETE", r"/api/recordings/(\d+)")
def drop_recording(h, core, rid):
    row = core.store.recording(int(rid))
    if row:
        core.store.delete_recording(int(rid))
        core.recordings_changed(row["profile_id"])


@route("GET", "/api/learn")
def learn_status(h, core):
    return core.learning()


@route("POST", "/api/learn")
def learn_toggle(h, core):
    data = h.body()
    core.set_learning(data.get("enabled") is True, data.get("consent") is True)
    return core.learning()


@route("POST", "/api/learn/empty")
def learn_empty(h, core):
    core.declare_empty(h.body().get("empty") is True)


@route("POST", "/api/learn/missed")
def learn_missed(h, core):
    core.report_missed(h.body().get("answer"), h.body().get("door"))


@route("POST", r"/api/learn/(\d+)")
def learn_answer(h, core, cid):
    core.answer_clip(int(cid), h.body().get("answer"), h.body().get("door"))


@route("POST", "/api/train")
def do_train(h, core):
    core.train(str(h.body().get("task")))


@route("POST", "/api/evaluate")
def do_evaluate(h, core):
    core.evaluate(h.body().get("task"))


@route("POST", r"/api/models/(\d+)")
def toggle_model(h, core, mid):
    try:
        core.store.activate_model(int(mid), h.body().get("active") is not False)
    except KeyError as exc:
        raise ApiError(404, "Ese modelo no existe") from exc
    core.reload()


@route("DELETE", r"/api/models/(\d+)")
def drop_model(h, core, mid):
    core.store.delete_model(int(mid))
    core.reload()


# -- laboratorio y cobertura ----------------------------------------------
@route("GET", "/api/lab")
def lab(h, core):
    return core.lab_live(h.query.get("rx", "xiaomi"), float(h.query.get("s", "120")))


@route("GET", "/api/compare")
def compare(h, core):
    return core.compare(h.query.get("by", "band"))


@route("GET", "/api/survey")
def get_survey(h, core):
    return core.survey_map(float(h.query.get("cell", "1")), h.query.get("band") or None)


@route("POST", "/api/survey")
def add_survey(h, core):
    data = h.body()
    return core.survey_point(data.get("x"), data.get("y"), data.get("z", 1.0), data.get("cell", 1.0))


@route("DELETE", r"/api/survey(?:/(\d+))?")
def drop_survey(h, core, point):
    core.store.delete_survey(core.profile["id"], int(point) if point else None)


# -- historial y datos ------------------------------------------------------
@route("GET", "/api/sessions")
def sessions(h, core):
    return {"sessions": core.store.sessions(), "saving": core.config["save_history"]}


@route("GET", r"/api/sessions/(\d+)")
def get_session(h, core, sid):
    row = core.store.session(int(sid))
    if row is None:
        raise ApiError(404, "Esa sesión no existe")
    row["samples"] = [{"t": s.t, "rssi": s.rssi, "ok": s.usable, "rx": s.receiver} for s in row["samples"]]
    return row


@route("DELETE", r"/api/sessions/(\d+)")
def drop_session(h, core, sid):
    core.store.delete_session(int(sid))


@route("GET", "/api/export")
def export(h, core):
    body = json.dumps(core.store.export(), ensure_ascii=False).encode()
    h._headers(200, "application/json; charset=utf-8", len(body), {
        "Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="wavevision-{time.strftime("%Y%m%d")}.json"'})
    h.wfile.write(body)
    return NotImplemented


@route("POST", "/api/wipe")
def wipe(h, core):
    if h.body().get("confirm") != "BORRAR":
        raise ApiError(400, "Falta la confirmación")
    core.wipe()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def handle_error(self, request, client_address):  # cortes de conexión del móvil: normales
        pass


def make_server(core, host="0.0.0.0", port=None) -> Server:
    handler = type("BoundHandler", (Handler,), {"core": core})
    return Server((host, core.config["port"] if port is None else port), handler)


def serve_until_stopped(core, server) -> None:
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True)
    thread.start()
    try:
        while not core.shutdown_requested.wait(0.5):
            pass
    finally:
        server.shutdown()
        server.server_close()
        core.close()
