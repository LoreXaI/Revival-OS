"""Local, single-writer journal. Only observation and file operations are runnable."""

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from enum import StrEnum, auto
from contextlib import contextmanager
from pathlib import Path
from filelock import FileLock, Timeout
from platformdirs import user_data_path, user_cache_path
from ..device import PROFILE

DATA = user_data_path("RevivalManager", appauthor=False)
CACHE = user_cache_path("RevivalManager", appauthor=False)


class State(StrEnum):
    CREATED = auto()
    PREFLIGHT = auto()
    BLOCKED = auto()
    READY = auto()
    AWAITING_CONFIRMATION = auto()
    RUNNING = auto()
    WAITING_FOR_USER = auto()
    VERIFYING = auto()
    COMPLETED = auto()
    FAILED = auto()
    INTERRUPTED = auto()
    RECOVERY_REQUIRED = auto()


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def changes(previous, current):
    """Callers supply observed input AND output digests per independent check."""
    return sorted(
        k
        for k in previous.keys() | current.keys()
        if k not in previous
        or k not in current
        or digest(previous[k]) != digest(current[k])
    )


def plan(operation, target=None):
    steps = PROFILE["plans"][operation]
    blockers = []
    if operation not in ("build", "developer"):
        if not target or target.get("model") != PROFILE["model"]:
            blockers.append("MODEL")
        if "qts" in steps and (
            not target
            or target.get("system") != "QTS"
            or target.get("version") != PROFILE["qts_lab"]
        ):
            blockers.append("QTS_BASELINE")
        if "revival" in steps and (not target or target.get("system") != "Revival"):
            blockers.append("REVIVAL_REQUIRED")
        blockers.extend(["UNVERIFIED_TARGET", "MANUAL_ONLY"])
    if "release" in steps:
        blockers.append("AUTHENTICATED_INPUT_REQUIRED")
    return dict(
        dry_run=True,
        operation=operation,
        profile=PROFILE["id"],
        steps=steps,
        blockers=blockers,
        authorized=False,
    )


class Journal:
    def __init__(self, root=DATA):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS events(job TEXT, at TEXT, operation TEXT, state TEXT, fingerprint TEXT, code TEXT);
            CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT);
            """)

        try:
            with FileLock(str(self.root / "job.lock"), timeout=0):
                self.reconcile()
        except Timeout:
            pass

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.root / "manager.db")
        try:
            with db:
                yield db
        finally:
            db.close()

    def get(self, key, default=None):
        with self.db() as db:
            row = db.execute(
                "SELECT value FROM settings WHERE name=?", (key,)
            ).fetchone()
            return json.loads(row[0]) if row else default

    def put(self, key, value):
        with self.db() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value))
            )

    def events(self):
        with self.db() as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM events ORDER BY rowid DESC LIMIT 500"
                )
            ]

    def record(self, job, op, state, fingerprint, code=""):
        with self.db() as db:
            db.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?)",
                (
                    job,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    op,
                    state.name,
                    fingerprint,
                    code,
                ),
            )

    def reconcile(self):
        with self.db() as db:
            rows = db.execute(
                "SELECT job,operation,state,fingerprint FROM events WHERE rowid IN (SELECT max(rowid) FROM events GROUP BY job)"
            ).fetchall()
        for job, op, state, fp in rows:
            if state in ("CREATED", "PREFLIGHT", "READY", "RUNNING", "VERIFYING"):
                self.record(job, op, State.INTERRUPTED, fp, "CHECK_OUTPUT")

    def run(self, op, inputs, work, verify):
        with FileLock(str(self.root / "job.lock"), timeout=0):
            self.reconcile()
            job = uuid.uuid4().hex
            fp = digest([1, PROFILE, inputs])

            def emit(state, code=""):
                self.record(job, op, state, fp, code)

            emit(State.CREATED)
            try:
                emit(State.PREFLIGHT)
                (self.root / "jobs" / job).mkdir(parents=True, mode=0o700)
                emit(State.READY)
                emit(State.RUNNING)
                result = work()
                emit(State.VERIFYING)
                if not verify(result):
                    raise ValueError("OUTPUT")
                fp = digest([fp, result])
                if isinstance(result, dict) and result.get("blockers"):
                    emit(State.BLOCKED, result["blockers"][0])
                else:
                    emit(State.COMPLETED)
                return result
            except Exception as exc:
                emit(State.FAILED, type(exc).__name__)
                raise
