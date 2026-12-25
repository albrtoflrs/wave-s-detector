"""Almacenamiento local en SQLite. Todo queda en el Xiaomi, fuera del repositorio."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import zlib
from pathlib import Path

from ..acquisition.sample import Sample

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, position TEXT NOT NULL DEFAULT '', created REAL NOT NULL,
  baseline TEXT, period_s REAL);
CREATE TABLE IF NOT EXISTS recordings(
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  exercise TEXT NOT NULL, labels TEXT NOT NULL, purpose TEXT NOT NULL, created REAL NOT NULL, day TEXT NOT NULL,
  seconds REAL NOT NULL, band TEXT, n INTEGER NOT NULL, quality TEXT NOT NULL, status TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS models(
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  task TEXT NOT NULL, created REAL NOT NULL, active INTEGER NOT NULL DEFAULT 0,
  window_s REAL NOT NULL, period_s REAL, model TEXT NOT NULL, report TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evaluations(
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  task TEXT NOT NULL, created REAL NOT NULL, signature TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY, started REAL NOT NULL, ended REAL, profile_id INTEGER, summary TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS survey(
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  x REAL NOT NULL, y REAL NOT NULL, z REAL NOT NULL, cell REAL NOT NULL, band TEXT, created REAL NOT NULL, stats TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clips(
  id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, created REAL NOT NULL, seconds REAL NOT NULL, score REAL, band TEXT, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS rooms(id INTEGER PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL, room TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

_FIELDS = ("t", "wall", "receiver", "source", "rssi", "freq", "link_mbps", "rx_mbps", "rtt_ms", "connected", "repeated", "flags")


def pack(samples, t0=None) -> bytes:
    t0 = samples[0].t if samples and t0 is None else (t0 or 0.0)
    rows = [[round(s.t - t0, 3)] + [getattr(s, f) for f in _FIELDS[1:]] for s in samples]
    return zlib.compress(json.dumps(rows, separators=(",", ":")).encode())


def unpack(blob: bytes) -> list[Sample]:
    return [Sample(**dict(zip(_FIELDS, row))) for row in json.loads(zlib.decompress(blob))]


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()
        fresh = not self.path.exists()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        if fresh:
            os.chmod(self.path, 0o600)
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA secure_delete=ON")
            self.db.executescript(SCHEMA)

    def close(self):
        with self.lock:
            self.db.close()

    def _run(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args)

    def _all(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _one(self, sql, args=()):
        rows = self._all(sql, args)
        return rows[0] if rows else None

    # -- clave/valor -----------------------------------------------------
    def get(self, key, default=None):
        row = self._one("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(row["value"]) if row else default

    def put(self, key, value):
        self._run("INSERT INTO kv VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, json.dumps(value, ensure_ascii=False)))

    # -- perfiles --------------------------------------------------------
    def add_profile(self, name, position=""):
        return self._run("INSERT INTO profiles(name,position,created) VALUES(?,?,?)", (name, position, time.time())).lastrowid

    def profiles(self):
        rows = self._all(
            "SELECT p.*, (SELECT COUNT(*) FROM recordings r WHERE r.profile_id=p.id AND r.status='valida') AS recordings "
            "FROM profiles p ORDER BY id")
        for r in rows:
            r["baseline"] = json.loads(r["baseline"]) if r["baseline"] else None
        return rows

    def profile(self, pid):
        return next((p for p in self.profiles() if p["id"] == pid), None)

    def set_baseline(self, pid, baseline, period_s):
        self._run("UPDATE profiles SET baseline=?, period_s=? WHERE id=?",
                  (json.dumps(baseline) if baseline else None, period_s, pid))

    def delete_profile(self, pid):
        self._run("DELETE FROM profiles WHERE id=?", (pid,))

    # -- grabaciones -----------------------------------------------------
    def add_recording(self, pid, exercise, labels, purpose, samples, seconds, band, quality, status, note=""):
        now = time.time()
        return self._run(
            "INSERT INTO recordings(profile_id,exercise,labels,purpose,created,day,seconds,band,n,quality,status,note,data)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, exercise, json.dumps(labels), purpose, now, time.strftime("%Y-%m-%d", time.localtime(now)), seconds,
             band, len(samples), json.dumps(quality), status, note, pack(samples))).lastrowid

    def recordings(self, pid=None, purpose=None, status=None, with_data=False):
        cols = "*" if with_data else "id,profile_id,exercise,labels,purpose,created,day,seconds,band,n,quality,status,note"
        where, args = [], []
        for column, value in (("profile_id", pid), ("purpose", purpose), ("status", status)):
            if value is not None:
                where.append(f"{column}=?")
                args.append(value)
        clause = " WHERE " + " AND ".join(where) if where else ""
        rows = self._all(f"SELECT {cols} FROM recordings{clause} ORDER BY id", args)
        for r in rows:
            r["labels"], r["quality"] = json.loads(r["labels"]), json.loads(r["quality"])
            if with_data:
                r["samples"] = unpack(r.pop("data"))
        return rows

    def recording(self, rid):
        row = self._one("SELECT * FROM recordings WHERE id=?", (rid,))
        if row:
            row["labels"], row["quality"] = json.loads(row["labels"]), json.loads(row["quality"])
            row["samples"] = unpack(row.pop("data"))
        return row

    def set_recording_status(self, rid, status):
        self._run("UPDATE recordings SET status=? WHERE id=?", (status, rid))

    def delete_recording(self, rid):
        self._run("DELETE FROM recordings WHERE id=?", (rid,))

    # -- modelos ---------------------------------------------------------
    def add_model(self, pid, task, model, report, window_s, period_s):
        with self.lock, self.db:
            self.db.execute("UPDATE models SET active=0 WHERE profile_id=? AND task=?", (pid, task))
            return self.db.execute(
                "INSERT INTO models(profile_id,task,created,active,window_s,period_s,model,report) VALUES(?,?,?,1,?,?,?,?)",
                (pid, task, time.time(), window_s, period_s, json.dumps(model), json.dumps(report))).lastrowid

    def models(self, pid, full=False):
        rows = self._all("SELECT * FROM models WHERE profile_id=? ORDER BY id DESC", (pid,))
        for r in rows:
            r["report"], model = json.loads(r["report"]), json.loads(r.pop("model"))
            if full:
                r["model"] = model
        return rows

    def activate_model(self, mid, active=True):
        with self.lock, self.db:
            row = self.db.execute("SELECT profile_id, task FROM models WHERE id=?", (mid,)).fetchone()
            if row is None:
                raise KeyError(mid)
            self.db.execute("UPDATE models SET active=0 WHERE profile_id=? AND task=?", tuple(row))
            if active:
                self.db.execute("UPDATE models SET active=1 WHERE id=?", (mid,))

    def delete_model(self, mid):
        self._run("DELETE FROM models WHERE id=?", (mid,))

    # -- evaluaciones ----------------------------------------------------
    def add_evaluation(self, pid, task, signature, result):
        self._run("INSERT INTO evaluations(profile_id,task,created,signature,result) VALUES(?,?,?,?,?)",
                  (pid, task, time.time(), signature, json.dumps(result)))

    def evaluations(self, pid):
        rows = self._all("SELECT * FROM evaluations WHERE profile_id=? ORDER BY id DESC LIMIT 60", (pid,))
        for r in rows:
            r["result"] = json.loads(r["result"])
        return rows

    # -- fragmentos por responder ----------------------------------------
    def add_clip(self, pid, kind, samples, seconds, score, band, keep_s, limit):
        with self.lock, self.db:
            self.db.execute("INSERT INTO clips(profile_id,kind,created,seconds,score,band,data) VALUES(?,?,?,?,?,?,?)",
                            (pid, kind, time.time(), seconds, score, band, pack(samples)))
            self.db.execute("DELETE FROM clips WHERE created<? OR id NOT IN (SELECT id FROM clips ORDER BY id DESC LIMIT ?)",
                            (time.time() - keep_s, limit))

    def clips(self, pid, keep_s):
        return self._all("SELECT id,kind,created,seconds,score,band FROM clips WHERE profile_id=? AND created>=? ORDER BY id DESC",
                         (pid, time.time() - keep_s))

    def clip(self, cid):
        row = self._one("SELECT * FROM clips WHERE id=?", (cid,))
        if row:
            row["samples"] = unpack(row.pop("data"))
        return row

    def delete_clips(self, cid=None):
        if cid is None:
            self._run("DELETE FROM clips")
        else:
            self._run("DELETE FROM clips WHERE id=?", (cid,))

    # -- sesiones voluntarias -------------------------------------------
    def add_session(self, started, ended, pid, summary, samples):
        self._run("INSERT INTO sessions(started,ended,profile_id,summary,data) VALUES(?,?,?,?,?)",
                  (started, ended, pid, json.dumps(summary, ensure_ascii=False), pack(samples)))

    def sessions(self):
        rows = self._all("SELECT id,started,ended,profile_id,summary FROM sessions ORDER BY id DESC LIMIT 200")
        for r in rows:
            r["summary"] = json.loads(r["summary"])
        return rows

    def session(self, sid):
        row = self._one("SELECT * FROM sessions WHERE id=?", (sid,))
        if row:
            row["summary"], row["samples"] = json.loads(row["summary"]), unpack(row.pop("data"))
        return row

    def delete_session(self, sid):
        self._run("DELETE FROM sessions WHERE id=?", (sid,))

    # -- cobertura -------------------------------------------------------
    def add_survey(self, pid, x, y, z, cell, band, stats):
        return self._run("INSERT INTO survey(profile_id,x,y,z,cell,band,created,stats) VALUES(?,?,?,?,?,?,?,?)",
                         (pid, x, y, z, cell, band, time.time(), json.dumps(stats))).lastrowid

    def survey(self, pid):
        rows = self._all("SELECT * FROM survey WHERE profile_id=? ORDER BY id", (pid,))
        for r in rows:
            r["stats"] = json.loads(r["stats"])
        return rows

    def delete_survey(self, pid, point=None):
        if point is None:
            self._run("DELETE FROM survey WHERE profile_id=?", (pid,))
        else:
            self._run("DELETE FROM survey WHERE profile_id=? AND id=?", (pid, point))

    # -- distribuciones --------------------------------------------------
    def add_room(self, name, room):
        return self._run("INSERT INTO rooms(name,created,room) VALUES(?,?,?)",
                         (name, time.time(), json.dumps(room, ensure_ascii=False))).lastrowid

    def rooms(self):
        rows = self._all("SELECT * FROM rooms ORDER BY id DESC LIMIT 50")
        for r in rows:
            r["room"] = json.loads(r["room"])
        return rows

    def delete_room(self, rid):
        self._run("DELETE FROM rooms WHERE id=?", (rid,))

    # -- exportar y borrar ----------------------------------------------
    def export(self) -> dict:
        def rows(items):
            return [{**r, "samples": [s.to_dict() for s in r["samples"]]} for r in items]

        profiles = self.profiles()
        sessions = [self.session(s["id"]) for s in self.sessions()]
        return {
            "format": "wavevision-export", "version": 1, "exported": time.time(),
            "room": self.get("room"), "rooms": self.rooms(), "profiles": profiles,
            "recordings": rows(self.recordings(with_data=True)), "sessions": rows(sessions),
            "models": [m for p in profiles for m in self.models(p["id"], full=True)],
            "evaluations": [e for p in profiles for e in self.evaluations(p["id"])],
            "survey": [s for p in profiles for s in self.survey(p["id"])],
        }

    def wipe(self) -> None:
        with self.lock:
            with self.db:
                for table in ("clips", "evaluations", "models", "survey", "recordings", "profiles", "sessions", "rooms", "kv"):
                    self.db.execute(f"DELETE FROM {table}")
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
