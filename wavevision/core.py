"""Núcleo: coordina adquisición, detección, calibración y privacidad. Arranca siempre apagado."""

from __future__ import annotations

import queue
import secrets
import threading
import time

from . import __version__, truth
from .acquisition.engine import PRIMARY, AcquisitionEngine
from .calibration import daily, protocol
from .config import Config, data_dir
from .detection import levels, states
from .detection.baseline import build_baseline
from .detection.pipeline import Pipeline
from .evaluation import bench
from .hardware import device
from .hardware.diagnostics import run_diagnostics, save_report
from .mapping import coverage as cov
from .mapping import room as rooms
from .ml.trainer import MIN_RECORDINGS, NotEnoughData, train
from .privacy.auth import Auth
from .privacy.store import Store
from .signal import dsp
from .signal.features import adaptive_window, recording_windows

TICK_S = 1.0
HISTORY_LIMIT_S = 4 * 3600
AUTO_TARGET = {"entrenar": {"reposo": 5, "movimiento": 10}, "prueba": {"reposo": 10, "movimiento": 10}}
AUTO_COUNTDOWN = {"reposo": 20, "movimiento": 12}  # tiempo para salir o entrar sin tocar el iPhone
AUTO_MAX_DISCARDS = 3


class Busy(RuntimeError):
    pass


class Broker:
    """Reparte eventos a los visores conectados por SSE."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clients: dict[queue.Queue, str] = {}

    def subscribe(self, owner="") -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=200)
        with self.lock:
            self.clients[q] = owner
        return q

    def unsubscribe(self, q) -> None:
        with self.lock:
            self.clients.pop(q, None)

    def publish(self, kind: str, data) -> None:
        with self.lock:
            clients = list(self.clients)
        for q in clients:
            try:
                q.put_nowait((kind, data))
            except queue.Full:
                self.unsubscribe(q)  # visor bloqueado: volverá a conectarse
                try:
                    q.get_nowait()
                    q.put_nowait(("cerrar", None))
                except (queue.Empty, queue.Full):
                    pass

    def close_all(self) -> None:
        self.publish("cerrar", None)

    @property
    def count(self) -> int:
        with self.lock:
            return len(self.clients)


class Core:
    def __init__(self, folder=None, source_factory=None, clock=time.monotonic, on_code=None):
        self.folder = folder or data_dir()
        self.clock = clock
        self.config = Config(self.folder / "config.json")
        self.store = Store(self.folder / "wavevision.db")
        self.auth = Auth(self.store, on_code)
        self.broker = Broker()
        kwargs = {"source_factory": source_factory} if source_factory else {}
        self.engine = AcquisitionEngine(self.config, self._on_sample, clock=clock, **kwargs)
        self.lock = threading.RLock()
        self.control = threading.RLock()  # serializa encender y apagar
        self.mode = "off"  # off | detect | record
        self.recorder: dict | None = None
        self.sequence: dict | None = None
        self.watcher: daily.Watcher | None = None
        self._notice_lock = threading.Lock()
        self._notice_shown = False
        self.pipeline: Pipeline | None = None
        self.last: dict | None = None
        self.events: list[dict] = []
        self.session_started: float | None = None
        self.session_t0 = None
        self.session_samples: list = []
        self.job: dict | None = None
        self.system = {"battery": None, "checked": 0.0}
        self.notice: str | None = None
        self._no_viewer_since: float | None = None
        self._tick_stop = threading.Event()
        self._tick_thread: threading.Thread | None = None
        self.shutdown_requested = threading.Event()
        self.room = self._load_room()
        self._ensure_profile()

    # -- inicialización --------------------------------------------------
    def _load_room(self):
        try:
            return rooms.validate(self.store.get("room") or rooms.default_room())
        except rooms.RoomError:
            return rooms.default_room()

    def _ensure_profile(self) -> int:
        pid = self.config["active_profile"]
        if self.store.profile(pid):
            return pid
        existing = self.store.profiles()
        pid = existing[0]["id"] if existing else self.store.add_profile("Principal", "Extremo opuesto al router")
        self.config.update({"active_profile": pid})
        return pid

    @property
    def profile(self) -> dict:
        return self.store.profile(self._ensure_profile())

    # -- contexto del detector -------------------------------------------
    def context(self) -> dict:
        profile = self.profile
        baseline = profile["baseline"]
        active = [m for m in self.store.models(profile["id"], full=True) if m["active"]]
        window = baseline["window_s"] if baseline else adaptive_window(self.config["window_s"], profile["period_s"])
        # Un modelo entrenado con otra ventana u otro ritmo no es comparable: se ignora.
        usable = {m["task"]: m["model"] for m in active
                  if m["window_s"] == window and m["period_s"] == (baseline or profile)["period_s"]}
        ctx = {
            "profile": profile, "baseline": baseline, "models": usable, "window_s": window,
            "period_s": (baseline or profile)["period_s"], "sensitivity": self.config["sensitivity"],
            "adjacency": rooms.adjacency(self.room),
        }
        ctx["unused"] = [m["task"] for m in active if m["task"] not in usable]
        # Cada función se valida por separado: reentrenar las zonas no invalida la prueba de movimiento.
        ctx["signatures"] = {
            "movimiento": bench.signature(baseline, usable.get("movimiento"), ctx["sensitivity"]),
            **{task: bench.signature(window, usable.get(task), ctx["period_s"]) for task in ("zona", "direccion")}}
        ctx["gates"] = self._gates(ctx)
        return ctx

    def _gates(self, ctx) -> dict:
        latest: dict = {}
        for ev in self.store.evaluations(ctx["profile"]["id"]):
            latest.setdefault(ev["task"], ev)
        out = {}
        for task in ("movimiento", "zona", "direccion"):
            ev = latest.get(task)
            stale = bool(ev and ev["signature"] != ctx["signatures"][task])
            result = ev["result"] if ev and not stale else None
            gate = bench.motion_gate(result) if task == "movimiento" else bench.class_gate(result, (result or {}).get("days", 1))
            if stale:
                gate["reasons"] = ["La configuración ha cambiado desde la última prueba ciega: repítela."]
            gate["evaluated"] = ev["created"] if ev and not stale else None
            out[task] = gate
        return out

    # -- control ---------------------------------------------------------
    def start(self) -> None:
        with self.control, self.lock:
            if self.recorder:
                raise Busy("Hay una grabación en curso.")
            if self.mode == "detect":
                return
            self.notice = None
            self._begin("detect")

    def _begin(self, mode) -> None:
        ctx = self.context()
        self.pipeline = Pipeline(ctx["baseline"], ctx["models"], ctx["gates"], ctx["sensitivity"], ctx["adjacency"])
        self.ctx = ctx
        self.last, self.events, self.session_samples = None, [], []
        self.session_started, self.session_t0 = time.time(), self.clock()
        self._no_viewer_since = None
        self.watcher = daily.Watcher(self.session_t0, ctx["window_s"]) if mode == "detect" and self.config["learn"] else None
        self.mode = mode
        self.engine.start()
        stop = self._tick_stop = threading.Event()
        self._tick_thread = threading.Thread(target=self._loop, args=(stop,), daemon=True, name="ciclo")
        self._tick_thread.start()
        threading.Thread(target=self._sync_notification, daemon=True).start()
        self._publish_state()

    def pause(self) -> None:
        with self.lock:
            if self.mode == "detect":
                self.engine.paused = True
                self.last = None
        self._publish_state()

    def resume(self) -> None:
        with self.lock:
            if self.mode == "detect" and self.engine.paused:
                ctx = self.ctx
                self.pipeline = Pipeline(ctx["baseline"], ctx["models"], ctx["gates"], ctx["sensitivity"], ctx["adjacency"])
                self.engine.paused = False
        self._publish_state()

    def stop(self, reason: str | None = None) -> None:
        """Cancela adquisición, inferencia y registro, y limpia los indicadores."""
        with self.control:
            self.sequence = None
            self._stop(reason)

    def _sync_notification(self) -> None:
        """Iguala el aviso de Android al estado actual, aunque se encienda y apague muy seguido."""
        with self._notice_lock:
            active = self.mode != "off"
            if active != self._notice_shown:
                device.notify_active(active)
                self._notice_shown = active

    def _stop(self, reason) -> None:
        with self.lock:
            if self.mode == "off":
                return
            mode, self.mode = self.mode, "off"
            self._tick_stop.set()
            samples, self.session_samples = self.session_samples, []
            events, self.events = self.events, []
            started, self.session_started = self.session_started, None
            self.recorder = None
            self.pipeline = self.last = self.watcher = None
            self.notice = reason
            save = mode == "detect" and self.config["save_history"] and samples
            pid = self.ctx["profile"]["id"]
        self.engine.stop()
        if save:
            rssi = [s.rssi for s in samples if s.usable]
            self.store.add_session(started, time.time(), pid, {
                "events": events, "samples": len(samples),
                "rssi_mean": round(dsp.mean(rssi), 1) if rssi else None,
                "rssi_std": round(dsp.std(rssi), 2) if rssi else None}, samples)
        threading.Thread(target=self._sync_notification, daemon=True).start()
        self._publish_state()

    def close(self) -> None:
        self.stop()
        self.broker.close_all()
        self.store.close()

    def reload(self) -> None:
        """Aplica un cambio de perfil, modelo o sensibilidad sin perder la sesión en curso."""
        with self.lock:
            if self.mode == "detect":
                self.ctx = ctx = self.context()
                self.pipeline = Pipeline(ctx["baseline"], ctx["models"], ctx["gates"], ctx["sensitivity"], ctx["adjacency"])
        self._publish_state()

    # -- ciclo -----------------------------------------------------------
    def _on_sample(self, sample) -> None:
        with self.lock:
            if self.mode == "detect" and self.config["save_history"]:
                if not self.session_samples or sample.t - self.session_samples[0].t < HISTORY_LIMIT_S:
                    self.session_samples.append(sample)
            elif self.mode == "record" and self.recorder and self.recorder["t0"] is not None:
                self.recorder["samples"].append(sample)
        self.broker.publish("muestra", {
            "t": round(sample.t, 3), "wall": sample.wall, "rx": sample.receiver, "rssi": sample.rssi, "link": sample.link_mbps,
            "freq": sample.freq, "band": sample.band, "ok": sample.usable, "rep": sample.repeated, "flags": sample.flags})

    def _loop(self, stop) -> None:
        while not stop.wait(TICK_S):
            try:
                self.tick()
            except Exception as exc:  # el ciclo debe sobrevivir y dejar constancia del fallo
                self.notice = f"Error interno en el ciclo de detección: {exc}"
                self.broker.publish("aviso", self.notice)

    def tick(self) -> None:
        now = self.clock()
        finished = None
        with self.lock:
            if self.mode == "record" and self.recorder:
                rec = self.recorder
                if rec["t0"] is None and now >= rec["starts"]:
                    rec["t0"] = now
                elif rec["t0"] is not None and now - rec["t0"] >= rec["seconds"]:
                    finished = rec
            elif self.mode == "detect" and not self.engine.paused:
                self._detect(now)
        if finished:
            self._finish_recording(finished)
        self._watch_system(now)
        self._publish_state()

    def _detect(self, now) -> None:
        window = self.ctx["window_s"]
        windows = self.engine.windows(window)
        info = self.engine.summary()["receivers"].get(PRIMARY)
        quality = info["quality"] if info else "sin_datos"
        band = (info["last"] or {}).get("band") if info else None
        previous = self.last["state"] if self.last else None
        self.last = self.pipeline.step(now, windows, quality, band)
        state = self.last["state"]
        if state != previous and state in states.ACTIVE_STATES | {states.INDETERMINATE, states.NO_SIGNAL}:
            if not (previous in states.MOTION_STATES and state in states.MOTION_STATES and state != states.ZONE):
                self.events.append({
                    "t": round(now - self.session_t0, 1), "wall": time.time(), "state": state,
                    "title": states.INFO[state][0], "score": self.last["score"], "zone": self.last["zone"]})
                del self.events[:-200]
        if self.watcher:
            clip = self.watcher.step(now, state)
            if clip:
                self._save_clip(*clip)

    def _watch_system(self, now) -> None:
        viewers = self.broker.count
        limit = self.config["viewer_timeout_min"] * 60
        if self.watcher and now - self.session_t0 > daily.LIMIT_S:
            self.stop("Aprendizaje diario apagado tras 12 horas. Vuelve a iniciarlo cuando quieras.")
            return
        if viewers or self.mode != "detect" or self.watcher:  # aprendiendo no hace falta tener el visor abierto
            self._no_viewer_since = None
        elif self._no_viewer_since is None:
            self._no_viewer_since = now
        elif limit and now - self._no_viewer_since > limit:
            self.stop("Detección apagada automáticamente: no había ningún visor conectado.")
            return
        if now - self.system["checked"] > 60 or not self.system["checked"]:
            self.system["checked"] = now
            threading.Thread(target=self._check_power, daemon=True).start()

    def _check_power(self) -> None:
        power = device.battery()
        self.system["battery"] = power
        if not power or self.mode == "off":
            return
        temp, pct = power.get("temp_c"), power.get("percent")
        if isinstance(temp, (int, float)) and temp >= self.config["max_temp_c"]:
            self.stop(f"Detección apagada para proteger el móvil: batería a {temp} °C.")
        elif isinstance(pct, (int, float)) and pct <= self.config["min_battery_pct"] and not power["charging"]:
            self.stop(f"Detección apagada: queda un {pct} % de batería.")

    # -- estado ----------------------------------------------------------
    def state(self) -> dict:
        with self.lock:
            recorder = self.recorder
            if self.mode == "off":
                name = states.OFF
            elif self.mode == "record":
                name = states.CALIBRATING
            elif self.engine.paused:
                name = states.PAUSED
            else:
                name = self.last["state"] if self.last else states.STARTING
            last = self.last or {}
            title, meaning = states.INFO[name]
            acquisition = self.engine.summary()
            primary = acquisition["receivers"].get(PRIMARY)
            has_signal = bool(primary and primary["last"] and primary["last"]["rssi"] is not None and name != states.NO_SIGNAL)
            ctx = getattr(self, "ctx", None) if self.mode != "off" else None
            allowed = levels.allowed_level(has_signal, bool(ctx and ctx["baseline"]), ctx["gates"] if ctx else {})
            level = levels.current_level(name, allowed)
            freq = primary["last"]["freq"] if primary and primary["last"] else None
            now = self.clock()
            return {
                "version": __version__, "mode": self.mode, "state": name, "title": title, "meaning": meaning,
                "level": level, "allowed_level": allowed,
                "score": last.get("score"), "p_motion": last.get("p_motion"), "note": last.get("note"),
                "zone": last.get("zone") if level >= 4 else None, "zone_p": last.get("zone_p") if level >= 4 else None,
                "level_shift": last.get("level_shift"), "threshold": self.pipeline.on if self.pipeline else None,
                "session_s": round(now - self.session_t0) if self.mode != "off" else None,
                "events": self.events[-12:][::-1],
                "acquisition": acquisition, "window_s": ctx["window_s"] if ctx else None,
                "calibrated": bool(ctx["baseline"]) if ctx else None,
                "link": rooms.link_geometry(self.room, freq),
                "recording": None if not recorder else {
                    "exercise": recorder["exercise"], "title": recorder["title"], "seconds": recorder["seconds"], "purpose": recorder["purpose"],
                    "waiting": round(max(0.0, recorder["starts"] - now), 1) if recorder["t0"] is None else 0,
                    "elapsed": round(now - recorder["t0"], 1) if recorder["t0"] is not None else 0,
                    "samples": len(recorder["samples"]), "label": recorder["labels"].get("movimiento"),
                    "sequence": {k: self.sequence[k] for k in ("done", "total")} if self.sequence else None},
                "job": self.job, "battery": self.system["battery"], "viewers": self.broker.count,
                "notice": self.notice, "saving": self.config["save_history"], "learning": self.watcher is not None,
                "empty": bool(self.watcher and self.watcher.empty_next is not None),
                "pending": len(self.store.clips(self.config["active_profile"], daily.KEEP_S)) if self.config["learn"] else 0,
            }

    def _publish_state(self) -> None:
        if self.broker.count:
            self.broker.publish("estado", self.state())

    def capabilities(self) -> list[dict]:
        ctx = self.context()
        gates, report = ctx["gates"], self.store.get("diagnostics")
        base = {c["name"]: dict(c) for c in (report or {}).get("capabilities", [])}
        if not base:
            from .hardware.diagnostics import capabilities as default
            base = {c["name"]: c for c in default(None, False)}

        def put(name, gate, model_needed):
            if gate["passed"]:
                base[name].update(status=truth.VERIFIED, why="Ha superado la prueba ciega con la configuración actual.")
            elif model_needed or not ctx["baseline"]:
                base[name].update(status=truth.NO_DATA, why=gate["reasons"][0])
            else:
                base[name].update(status=truth.EXPERIMENTAL, why=" ".join(gate["reasons"]))

        put("Movimiento probable", gates["movimiento"], False)
        put("Zona o puerta", gates["zona"], "zona" not in ctx["models"])
        if ctx["baseline"]:
            base["Detectar perturbaciones"].update(status=truth.EXPERIMENTAL, why="Calibrado con la habitación vacía.")
        return list(base.values())

    # -- grabación -------------------------------------------------------
    def record(self, exercise_id, purpose="entrenar", labels=None, consent=False, seconds=None, title=None, countdown=None) -> None:
        exercise = protocol.EXERCISES.get(exercise_id)
        if not exercise:
            raise ValueError("Ejercicio desconocido")
        if purpose not in ("entrenar", "prueba"):
            raise ValueError("Finalidad no válida")
        if exercise["consent"] and not consent:
            raise ValueError("Confirma que todas las personas participantes han dado su consentimiento.")
        with self.control, self.lock:
            if self.job and self.job["running"]:
                raise Busy("Espera a que termine el cálculo en curso.")
            if self.mode != "off":
                raise Busy("Detén la detección o la grabación actual antes de grabar.")
            self.notice = None
            self.recorder = {
                "exercise": exercise_id, "title": title or exercise["title"], "labels": dict(labels or exercise["labels"]),
                "purpose": purpose, "seconds": float(seconds or exercise["seconds"]), "samples": [], "t0": None,
                "starts": self.clock() + (exercise["countdown"] if countdown is None else countdown)}
            self._begin("record")

    def cancel_recording(self) -> None:
        if self.mode == "record":
            self.stop("Grabación cancelada. No se ha guardado nada.")

    def _finish_recording(self, rec) -> None:
        samples = [s for s in rec["samples"] if s.t >= rec["t0"]]
        pid = self.ctx["profile"]["id"]
        quality = self._recording_quality(samples, rec["seconds"])
        status = "descartada" if quality["problems"] else "valida"
        bands = {s.band for s in samples if s.usable and s.band}
        with self.lock:
            if self.recorder is not rec:
                return  # se canceló mientras tanto
            rid = self.store.add_recording(pid, rec["exercise"], rec["labels"], rec["purpose"], samples, rec["seconds"],
                                           bands.pop() if len(bands) == 1 else None, quality, status,
                                           "; ".join(quality["problems"]))
        with self.control:
            self._stop(None)
        if status == "valida" and rec["purpose"] == "entrenar" and rec["labels"].get("estacionaria") == "vacia":
            self.rebuild_baseline(pid)
        self.broker.publish("grabacion", {"id": rid, "exercise": rec["exercise"], "status": status, "quality": quality,
                                          "purpose": rec["purpose"], "auto": self.sequence is not None})
        self._continue_sequence(status)

    # -- aprendizaje diario -----------------------------------------------
    def _save_clip(self, kind, start, end) -> bool:
        """Guarda un fragmento pendiente de respuesta. Descarta los que no tengan calidad suficiente."""
        samples = [s for name in self.engine.streams for s in self.engine.recent(name, self.clock() - start + 1) if start <= s.t <= end]
        samples.sort(key=lambda s: s.t)
        if self._recording_quality(samples, end - start)["problems"]:
            return False
        band = next(s.band for s in samples if s.usable)
        if kind == "vacia":  # la persona ya ha dicho que no hay nadie: no hace falta preguntar
            self._learn_from(self.ctx["profile"]["id"], kind, samples, end - start, band, "vacia", None)
            return True
        self.store.add_clip(self.ctx["profile"]["id"], kind, samples, round(end - start, 1), (self.last or {}).get("score"), band,
                            daily.KEEP_S, daily.MAX_PENDING)
        return True

    def set_learning(self, enabled, consent=False) -> None:
        if enabled and not consent:
            raise ValueError("Confirma que las personas que usan la habitación lo saben y están de acuerdo.")
        if enabled and not self.profile["baseline"]:
            raise ValueError("Graba antes la habitación vacía.")
        self.config.update({"learn": bool(enabled)})
        if not enabled:
            self.store.delete_clips()
        with self.lock:
            if self.mode == "detect":
                self.watcher = daily.Watcher(self.clock(), self.ctx["window_s"]) if enabled else None
        self._publish_state()

    def answer_clip(self, cid, answer, door=None) -> None:
        clip = self.store.clip(cid)
        if clip is None:
            raise ValueError("Ese momento ya no está guardado")
        if answer != "nose":
            self._learn_from(clip["profile_id"], clip["kind"], clip["samples"], clip["seconds"], clip["band"], answer, door)
        self.store.delete_clips(cid)
        self._train_if_worth()
        self._publish_state()

    def report_missed(self, answer, door=None) -> None:
        """«Ha pasado algo y no avisó»: guarda los últimos segundos como movimiento no detectado."""
        if answer not in daily.MOVED:
            raise ValueError("Respuesta desconocida")
        with self.lock:
            if self.mode != "detect" or self.engine.paused:
                raise Busy("Solo se puede marcar con la detección en marcha.")
            seconds = self.ctx["window_s"] + 20
            samples = [s for name in self.engine.streams for s in self.engine.recent(name, seconds)]
            pid = self.ctx["profile"]["id"]
        samples.sort(key=lambda s: s.t)
        if self._recording_quality(samples, seconds)["problems"]:
            raise Busy("Todavía no hay suficientes mediciones seguidas. Espera medio minuto.")
        self._learn_from(pid, "marcado", samples, seconds, next(s.band for s in samples if s.usable), answer, door)
        self._train_if_worth()

    def _learn_from(self, pid, kind, samples, seconds, band, answer, door) -> None:
        labels = daily.labels_for(kind, answer, door)
        quality = {**self._recording_quality(samples, seconds), "verdict": daily.verdict_for(kind, answer), "kind": kind}
        self.store.add_recording(pid, daily.EXERCISE, labels, "entrenar", samples, seconds, band, quality, "valida")

    def declare_empty(self, empty) -> None:
        with self.lock:
            if not self.watcher or self.engine.paused:
                raise Busy("Enciende antes el aprendizaje y la detección.")
            if empty:
                self.watcher.declare_empty(self.clock())
            else:
                self.watcher.end_empty()
        self._publish_state()

    def _daily(self) -> list[dict]:
        return [r for r in self.store.recordings(self._ensure_profile(), "entrenar", "valida") if r["exercise"] == daily.EXERCISE]

    def _fresh_examples(self) -> int:
        """Respuestas dadas desde el último entrenamiento."""
        models = [m["created"] for m in self.store.models(self._ensure_profile())]
        return sum(r["created"] > max(models, default=0) for r in self._daily())

    def _train_if_worth(self) -> None:
        """Reentrena solo cuando hay material nuevo y sin echar a perder una validación ya superada."""
        if self._fresh_examples() < daily.TRAIN_EVERY or (self.job and self.job["running"]) or self.mode == "record":
            return
        gates = self.context()["gates"]
        ready = []
        for task in protocol.TASKS:
            if gates.get(task, {}).get("passed"):
                continue  # un modelo nuevo obligaría a repetir la prueba ciega: que lo decida la persona
            if len(self._enough(task)) >= 2:
                ready.append(task)
        if ready:
            try:
                self.train(ready, during_detection=True)
            except Busy:
                pass

    def _enough(self, task) -> set:
        """Categorías de una función con ejemplos suficientes para entrenar."""
        counts: dict = {}
        for r in self.store.recordings(self._ensure_profile(), "entrenar", "valida"):
            label = r["labels"].get(task)
            if label:
                counts[label] = counts.get(label, 0) + 1
        return {label for label, n in counts.items() if n >= MIN_RECORDINGS}

    def learning(self) -> dict:
        verdicts: dict = {}
        for r in self._daily():
            name = r["quality"].get("verdict")
            verdicts[name] = verdicts.get(name, 0) + 1
        return {"on": self.config["learn"], "pending": self.store.clips(self._ensure_profile(), daily.KEEP_S), "verdicts": verdicts,
                "fresh": self._fresh_examples(), "train_every": daily.TRAIN_EVERY,
                "empty": bool(self.watcher and self.watcher.empty_next is not None)}

    # -- modo automático --------------------------------------------------
    def _missing(self, purpose) -> dict:
        """Cuántas grabaciones válidas faltan de cada tipo en el perfil activo."""
        counts = dict.fromkeys(AUTO_TARGET[purpose], 0)
        for r in self.store.recordings(self._ensure_profile(), purpose, "valida"):
            label = r["labels"].get("movimiento")
            # Para entrenar, el reposo que cuenta es la habitación vacía: con ella se hace la referencia.
            if label == "movimiento" or (label == "reposo" and (purpose == "prueba" or r["labels"].get("estacionaria") == "vacia")):
                counts[label] += 1
        return {label: max(0, goal - counts[label]) for label, goal in AUTO_TARGET[purpose].items()}

    def draw_blind(self, task) -> tuple[str, dict]:
        """Sortea el siguiente ensayo ciego, equilibrando los ya grabados."""
        options = protocol.BLIND[task]
        counts = dict.fromkeys(options, 0)
        for r in self.store.recordings(self._ensure_profile(), "prueba", "valida"):
            if r["labels"].get(task) in counts:
                counts[r["labels"][task]] += 1
        low = min(counts.values())
        return secrets.choice([label for label, n in counts.items() if n <= low + 2]), counts

    def start_sequence(self, purpose) -> dict:
        """Encadena las grabaciones que faltan y, al acabar, entrena o evalúa sin intervención."""
        if purpose not in AUTO_TARGET:
            raise ValueError("Finalidad no válida")
        if purpose == "prueba" and not self.profile["baseline"]:
            raise ValueError("Graba antes la habitación vacía.")
        if self.mode != "off":
            raise Busy("Detén la detección o la grabación actual antes de empezar.")
        if self.job and self.job["running"]:
            raise Busy("Espera a que termine el cálculo en curso.")
        total = sum(self._missing(purpose).values())
        self.sequence = {"purpose": purpose, "done": 0, "total": total, "discards": 0, "last": None}
        self._continue_sequence(None)
        return {"total": total}

    def _continue_sequence(self, status) -> None:
        seq = self.sequence
        if seq is None:
            return
        if status == "valida":
            seq["done"] += 1
            seq["discards"] = 0
        elif status is not None:
            seq["discards"] += 1
        try:
            if seq["discards"] >= AUTO_MAX_DISCARDS:
                self.sequence = None
                self.notice = "Modo automático detenido: tres grabaciones seguidas descartadas. Revisa el WiFi del Xiaomi."
                self._publish_state()
                return
            missing = {label: n for label, n in self._missing(seq["purpose"]).items() if n}
            if not missing:
                self.sequence = None
                (self.train if seq["purpose"] == "entrenar" else self.evaluate)("movimiento")
                return
            if seq["purpose"] == "prueba":
                label = secrets.choice(list(missing))  # sigue siendo un sorteo: nadie lo conoce de antemano
            else:
                # Se alternan para que el paso del tiempo no se confunda con el movimiento.
                label = next((x for x in missing if x != seq["last"]), next(iter(missing)))
            seq["last"] = label
            countdown = AUTO_COUNTDOWN[label]
            if seq["purpose"] == "prueba":
                title, exercise = protocol.BLIND["movimiento"][label]
                self.record(exercise, "prueba", {"movimiento": label}, seconds=45, title=title, countdown=countdown)
            elif label == "reposo":
                self.record("A1", seconds=60, countdown=countdown)
            else:
                self.record("E5" if missing[label] % 2 else "E8", countdown=countdown)
        except (Busy, ValueError) as exc:
            self.sequence = None
            self.notice = str(exc)
            self._publish_state()

    @staticmethod
    def _recording_quality(samples, seconds) -> dict:
        main = [s for s in samples if s.receiver == PRIMARY]
        usable = [s for s in main if s.usable]
        flags = {f for s in main for f in s.flags}
        span = usable[-1].t - usable[0].t if len(usable) > 1 else 0.0
        longest = max((b.t - a.t for a, b in zip(usable, usable[1:])), default=seconds)
        problems = []
        if len(usable) < 5 or span < 0.7 * seconds:
            problems.append("Se recibieron muy pocas mediciones")
        elif len(usable) < 0.8 * len(main):
            problems.append("Demasiadas lecturas no válidas")
        elif longest > 10:
            problems.append(f"Hubo un hueco de {longest:.0f} s sin datos")
        if flags & {"cambio_banda", "cambio_canal", "reconexion"}:
            problems.append("El WiFi cambió de banda, de canal o se reconectó")
        return {"samples": len(main), "usable": len(usable), "longest_gap_s": round(longest, 1), "problems": problems}

    # -- calibración y entrenamiento ------------------------------------
    def _period(self, recordings) -> float | None:
        """Un único periodo de refresco para todo el perfil.

        Si se estimara por grabación, las quietas y las movidas se procesarían de forma distinta y
        el clasificador aprendería ese artefacto en lugar del movimiento.
        """
        from .acquisition.stream import estimate_refresh

        found = [estimate_refresh([s for s in r["samples"] if s.receiver == PRIMARY])["period_s"] for r in recordings]
        found = [p for p in found if p]
        # Se redondea a cuartos de segundo: si no, una grabación nueva cambiaría el valor en unas
        # centésimas y dejaría inservibles los modelos ya entrenados.
        return max(0.25, round(dsp.median(found) * 4) / 4) if found else None

    def rebuild_baseline(self, pid) -> dict | None:
        recs = self.store.recordings(pid, "entrenar", "valida", with_data=True)
        empty = [r for r in recs if r["labels"].get("estacionaria") == "vacia" and r["band"]]
        if not empty:
            self.store.set_baseline(pid, None, None)
            return None
        band = max({r["band"] for r in empty}, key=lambda b: sum(r["band"] == b for r in empty))
        period = self._period(recs)
        window = adaptive_window(self.config["window_s"], period)
        rows = []
        for r in empty:
            if r["band"] == band:
                main = [s for s in r["samples"] if s.receiver == PRIMARY]
                rows += [w["features"] for w in recording_windows(main, window, 3.0, period)]
        baseline = build_baseline(rows, window, period, band)
        if baseline:
            baseline["recordings"] = sum(r["band"] == band for r in empty)
        self.store.set_baseline(pid, baseline, period)
        return baseline

    def dataset(self, pid, task, window_s, period_s, band):
        data, groups, days = [], {}, {}
        for r in self.store.recordings(pid, "entrenar", "valida", with_data=True):
            label = r["labels"].get(task)
            if not label or (band and r["band"] != band):
                continue
            rows = bench.windows_of(r["samples"], window_s, period_s, recording_windows)
            if rows:
                groups[r["id"]], days[r["id"]] = label, r["day"]
                data += [(r["id"], label, w["features"]) for w in rows]
        return data, groups, days

    def _job(self, name, work, during_detection=False) -> None:
        with self.lock:
            if self.job and self.job["running"]:
                raise Busy("Ya hay un cálculo en curso.")
            if self.mode != "off" and not (during_detection and self.mode == "detect"):
                raise Busy("Detén la detección antes de lanzar cálculos.")
            job = self.job = {"name": name, "running": True, "progress": 0.0, "message": "Preparando", "error": None}

        def progress(fraction, message):
            job["progress"], job["message"] = round(fraction, 3), message
            self._publish_state()

        def body():
            try:
                work(progress)
                job["message"] = "Terminado"
            except (NotEnoughData, ValueError) as exc:
                job["error"] = str(exc)
            except Exception as exc:
                job["error"] = f"Error interno: {type(exc).__name__}: {exc}"
            finally:
                job["running"] = False
                self._publish_state()
                self.broker.publish("trabajo", dict(job))

        threading.Thread(target=body, daemon=True, name="calculo").start()

    def train(self, task, during_detection=False) -> None:
        """Entrena una función, o varias seguidas si se pasa una lista."""
        tasks = task if isinstance(task, list) else [task]
        if not tasks or any(t not in protocol.TASKS for t in tasks):
            raise ValueError("Función desconocida")

        def work(progress):
            pid = self.profile["id"]
            baseline = self.rebuild_baseline(pid)
            if baseline is None:
                raise NotEnoughData("Graba primero la habitación vacía (ejercicio A1).")
            for i, name in enumerate(tasks):
                data, groups, days = self.dataset(pid, name, baseline["window_s"], baseline["period_s"], baseline["band"])
                if len(tasks) > 1:  # en el entrenamiento automático se dejan fuera las categorías con pocos ejemplos
                    counts = {label: list(groups.values()).count(label) for label in groups.values()}
                    groups = {g: label for g, label in groups.items() if counts[label] >= MIN_RECORDINGS}
                    data = [row for row in data if row[0] in groups]
                    if len(set(groups.values())) < 2:
                        continue
                if not data:
                    raise NotEnoughData("Todavía no hay grabaciones válidas para esta función.")
                result = train(data, groups, days, progress=lambda f, m, i=i, name=name: progress(
                    (i + f) / len(tasks), m if len(tasks) == 1 else f"{protocol.TASKS[name][0]}: {m}"))
                result["report"]["band"] = baseline["band"]
                self.store.add_model(pid, name, result["model"], result["report"], baseline["window_s"], baseline["period_s"])
            self.reload()

        self._job(f"Entrenar: {protocol.TASKS[tasks[0]][0]}" if len(tasks) == 1 else "Aprender de lo nuevo", work, during_detection)

    def evaluate(self, task) -> None:
        if task not in protocol.BLIND:
            raise ValueError("Esta función no tiene prueba ciega")

        def work(progress):
            progress(0.2, "Reproduciendo grabaciones de prueba")
            ctx = self.context()
            if not ctx["baseline"]:
                raise NotEnoughData("Graba primero la habitación vacía (ejercicio A1).")
            recs = [r for r in self.store.recordings(ctx["profile"]["id"], "prueba", "valida", with_data=True)
                    if r["band"] == ctx["baseline"]["band"]]
            result = bench.evaluate_motion(recs, ctx) if task == "movimiento" else bench.evaluate_task(task, recs, ctx)
            if not result.get("n"):
                raise NotEnoughData(result.get("error") or "No hay ensayos ciegos grabados para esta función.")
            result["days"] = len({r["day"] for r in recs if task in r["labels"]})
            self.store.add_evaluation(ctx["profile"]["id"], task, ctx["signatures"][task], result)

        self._job(f"Evaluar: {protocol.TASKS[task][0]}", work)

    def diagnose(self, seconds=45.0) -> None:
        def work(progress):
            report = run_diagnostics(self.config, seconds, progress, self.engine.source_factory)
            self.store.put("diagnostics", report)
            save_report(report, self.folder)

        self._job("Diagnóstico", work)

    # -- laboratorio -----------------------------------------------------
    def lab_live(self, receiver=PRIMARY, seconds=120.0) -> dict:
        samples = [s for s in self.engine.recent(receiver, min(900.0, max(10.0, seconds))) if s.usable]
        summary = self.engine.summary()["receivers"].get(receiver)
        if len(samples) < 3:
            return {"ready": False, "summary": summary}
        x, t0 = [float(s.rssi) for s in samples], samples[0].t
        period = summary["refresh"]["period_s"]
        hz = 1 / period if period else None
        spectral = dsp.spectral_support(hz)
        if spectral["allowed"]:
            poll = summary["refresh"]["poll_s"]
            spectral["bins"] = [[round(f, 3), round(a, 4)] for f, a in dsp.spectrum(x[-256:], 1 / poll)]
        return {
            "ready": True, "t": [round(s.t - t0, 2) for s in samples], "link": [s.link_mbps for s in samples],
            "rtt": [s.rtt_ms for s in samples], "filters": dsp.compare_filters(x), "rolling": [round(v, 2) for v in dsp.rolling_std(x)],
            "stats": {"mean": round(dsp.mean(x), 1), "std": round(dsp.std(x), 2), "mad": dsp.mad(x), "iqr": dsp.iqr(x),
                      "range": max(x) - min(x), "entropy": round(dsp.entropy(x), 2), "cusum": round(dsp.cusum(x, dsp.median(x)), 1)},
            "update_hz": round(hz, 2) if hz else None, "summary": summary, "spectral": spectral}

    def compare(self, by="band") -> dict:
        nouns = {"band": "banda", "profile": "perfil", "position": "posición"}
        if by not in nouns:
            raise ValueError("Comparación desconocida")
        profiles = {p["id"]: p for p in self.store.profiles()}
        recs = self.store.recordings(status="valida", with_data=True)
        if by == "band":
            recs = [r for r in recs if r["profile_id"] == self._ensure_profile()]
        for r in recs:
            r["profile"] = profiles[r["profile_id"]]["name"]
            r["position"] = profiles[r["profile_id"]]["position"] or None
            r["band"] = f"{r['band'].replace('.', ',')} GHz" if r["band"] else None
        rows = bench.compare_groups(recs, adaptive_window(self.config["window_s"], self._period(recs)), self._period(recs), by)
        return {"by": by, "rows": rows, "verdict": bench.verdict(rows, nouns[by])}

    # -- cobertura -------------------------------------------------------
    def survey_point(self, x, y, z, cell, seconds=12.0) -> dict:
        for value, high in ((x, 20), (y, 20), (z, 6)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= high:
                raise ValueError("Posición no válida")
        if cell not in cov.CELLS:
            raise ValueError("Tamaño de cuadrícula no válido")
        if self.mode != "detect" or self.engine.paused:
            raise Busy("Inicia la lectura de señal antes de medir un punto.")
        samples = self.engine.recent(PRIMARY, seconds)
        stats = cov.point_stats(samples)
        if stats is None:
            raise Busy("Aún no hay mediciones suficientes en este punto. Espera unos segundos sin moverte.")
        stats["id"] = self.store.add_survey(self._ensure_profile(), x, y, z, cell, samples[-1].band, stats)
        return stats

    def survey_map(self, cell, band=None) -> dict:
        if cell not in cov.CELLS:
            raise ValueError("Tamaño de cuadrícula no válido")
        points = self.store.survey(self._ensure_profile())
        return {**cov.coverage(self.room, points, cell, band), "points": points}

    # -- habitación, perfiles y datos -----------------------------------
    def set_room(self, room) -> dict:
        clean = rooms.validate(room)
        self.store.put("room", clean)
        self.room = clean
        self._publish_state()
        return clean

    def set_config(self, changes) -> dict:
        before = self.config.as_dict()
        if "active_profile" in changes and not self.store.profile(changes["active_profile"]):
            raise ValueError("Ese perfil no existe")
        after = self.config.update(changes)
        if after["active_profile"] != before["active_profile"] or after["sensitivity"] != before["sensitivity"]:
            self.reload()
        if after["window_s"] != before["window_s"]:
            for p in self.store.profiles():
                self.rebuild_baseline(p["id"])
            self.reload()
        return after

    def recordings_changed(self, pid) -> None:
        self.rebuild_baseline(pid)
        self.reload()

    def wipe(self) -> None:
        self.stop()
        tokens = self.auth.tokens
        self.store.wipe()
        self.store.put("tokens", tokens)  # no expulsar al visor que acaba de borrar los datos
        (self.folder / "diagnostico.txt").unlink(missing_ok=True)
        self.room = rooms.default_room()
        self.config.update({"active_profile": 0, "learn": False})
        self._ensure_profile()
        self._publish_state()
