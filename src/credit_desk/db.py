"""The one state file. Everything is scoped to a run, so one run can never resume or stop another."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, active INTEGER NOT NULL DEFAULT 0, stopped INTEGER NOT NULL DEFAULT 0,
  request TEXT NOT NULL, answer TEXT NOT NULL, virtual_now TEXT, memory_version INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT NOT NULL, event_id TEXT NOT NULL, kind TEXT, payload TEXT NOT NULL, virtual_now TEXT,
  answer TEXT, received_at TEXT NOT NULL, answered_at TEXT, work_done INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (run_id, event_id));
CREATE TABLE IF NOT EXISTS stops (
  run_id TEXT NOT NULL, stop_id TEXT NOT NULL, answer TEXT NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (run_id, stop_id));
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class State:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self.folder = folder
        self._lock = threading.RLock()
        self.con = sqlite3.connect(folder / "state.db", check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=FULL")
        self.con.executescript(SCHEMA)

    def _one(self, sql: str, *args: Any) -> sqlite3.Row | None:
        with self._lock:
            return self.con.execute(sql, args).fetchone()

    def _do(self, sql: str, *args: Any) -> int:
        with self._lock:
            return self.con.execute(sql, args).rowcount

    # ---- runs
    def active_run(self) -> sqlite3.Row | None:
        return self._one("SELECT * FROM runs WHERE active=1")

    def run(self, run_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM runs WHERE run_id=?", run_id)

    def open_run(self, run_id: str, request: dict[str, Any], answer: dict[str, Any], virtual_now: str | None) -> None:
        with self._lock:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                self.con.execute("UPDATE runs SET active=0")
                self.con.execute("INSERT INTO runs(run_id,active,request,answer,virtual_now,created_at) VALUES(?,1,?,?,?,?)",
                                 (run_id, json.dumps(request), json.dumps(answer), virtual_now, utcnow()))
                self.con.execute("COMMIT")
            except BaseException:
                self.con.execute("ROLLBACK")
                raise

    def activate(self, run_id: str) -> None:
        self._do("UPDATE runs SET active=(run_id=?)", run_id)

    def advance(self, run_id: str, virtual_now: str | None) -> None:
        if virtual_now:
            self._do("UPDATE runs SET virtual_now=? WHERE run_id=?", virtual_now, run_id)

    def stopped(self, run_id: str) -> bool:
        row = self.run(run_id)
        return bool(row and row["stopped"])

    # ---- events
    def event(self, run_id: str, event_id: str) -> sqlite3.Row | None:
        return self._one("SELECT * FROM events WHERE run_id=? AND event_id=?", run_id, event_id)

    def receive(self, run_id: str, event_id: str, kind: str, payload: Any, virtual_now: str | None) -> bool:
        return self._do("INSERT OR IGNORE INTO events(run_id,event_id,kind,payload,virtual_now,received_at) VALUES(?,?,?,?,?,?)",
                        run_id, event_id, kind, json.dumps(payload), virtual_now, utcnow()) == 1

    def answer_event(self, run_id: str, event_id: str, answer: dict[str, Any]) -> dict[str, Any]:
        """Saves the first answer and returns whichever answer was first."""
        self._do("UPDATE events SET answer=?, answered_at=? WHERE run_id=? AND event_id=? AND answer IS NULL",
                 json.dumps(answer), utcnow(), run_id, event_id)
        row = self.event(run_id, event_id)
        assert row is not None
        return json.loads(row["answer"])

    def finish_event(self, run_id: str, event_id: str) -> None:
        self._do("UPDATE events SET work_done=1 WHERE run_id=? AND event_id=?", run_id, event_id)
        self._do("UPDATE runs SET memory_version=memory_version+1 WHERE run_id=?", run_id)

    def unfinished(self, run_id: str) -> list[sqlite3.Row]:
        with self._lock:
            return self.con.execute("SELECT * FROM events WHERE run_id=? AND work_done=0 ORDER BY rowid", (run_id,)).fetchall()

    # ---- stop
    def stop(self, run_id: str, stop_id: str, answer: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._do("UPDATE runs SET stopped=1 WHERE run_id=?", run_id)
            self._do("INSERT OR IGNORE INTO stops VALUES(?,?,?,?)", run_id, stop_id, json.dumps(answer), utcnow())
            row = self._one("SELECT answer FROM stops WHERE run_id=? AND stop_id=?", run_id, stop_id)
            assert row is not None
            return json.loads(row["answer"])

    # ---- the world token: its own private file, never in the database, the graph state or a trace
    def _token_path(self, run_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in run_id)[:120]
        return self.folder / f"token-{safe}.json"

    def save_world(self, run_id: str, world: dict[str, Any]) -> None:
        fd = os.open(self._token_path(run_id), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(world, f)

    def load_world(self, run_id: str) -> dict[str, Any] | None:
        p = self._token_path(run_id)
        return json.loads(p.read_text()) if p.exists() else None
