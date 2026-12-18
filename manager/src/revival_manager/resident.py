"""Owner-initiated HTTPS operations for the Revival dashboard protocol v1."""

import hashlib
import json
import re
import ssl
from contextlib import suppress
from dataclasses import asdict, dataclass
from enum import StrEnum
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from .device import inventory

SESSION = "__Host-revival-session"
PORT = 8443
APPS = "/api/apps"
SYSTEM = "/api/system-update"
TELEMETRY = "/api/telemetry"
WORKLOAD = TELEMETRY + "?workload=1"


def require(condition, code="PROTOCOL"):
    if not condition:
        raise ValueError("NAS_" + code)


class WorkClass(StrEnum):
    ORDINARY = "ordinary"
    BACKGROUND = "background"


def work_identifier(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", value) is not None
    )


@dataclass(frozen=True)
class DeclaredWork:
    default: WorkClass
    workloads: dict[str, WorkClass]

    @classmethod
    def parse(cls, data: object) -> "DeclaredWork":
        # The authenticated NAS admits the signed payload and profile. Check
        # the projection against the manifest size and priority vocabulary.
        require(isinstance(data, dict) and data.keys() == {"default", "workloads"})
        hints = data["workloads"]
        require(isinstance(hints, dict) and all(work_identifier(key) for key in hints))
        try:
            base = WorkClass(data["default"])
            workers = {key: WorkClass(value) for key, value in hints.items()}
        except ValueError as exc:
            raise ValueError("NAS_PROTOCOL") from exc
        require(
            base != WorkClass.BACKGROUND
            or all(value == base for value in workers.values())
        )
        require(len(json.dumps(data, separators=(",", ":"))) <= 4096)
        return cls(base, workers)


@dataclass(frozen=True)
class MaintenanceJob:
    job: str
    state: str
    overdue: bool
    percent: int | None
    smart_passed: int | None
    last_verified: str | None
    reason: str | None
    next_event: int | None


@dataclass(frozen=True)
class Activity:
    status: str | None
    job: str | None
    reason: str | None
    jobs: list[MaintenanceJob]
    signal: str | None
    sample_age: int | None
    sample_expired: bool
    md_action: str | None
    check_kib_s: int | None


def version_one(data):
    return (
        isinstance(data, dict)
        and type(data.get("schema")) is int
        and data["schema"] == 1
    )


def schedule_time(value):
    return value if type(value) is int and 0 < value <= 253402300799 else None


JOBS = ("smart-short", "smart-long", "raid-check")


def maintenance_reason(value):
    reasons = (
        "standby",
        "busy",
        "network",
        "load",
        "storage_lock",
        "storage_protection",
        "protection_pending",
        "storage_layout",
        "disk_stalled",
        "settling",
        "retry_daily",
        "retry_cooldown",
        "retry_exhausted",
        "identity",
        "clock",
        "policy",
        "policy_changed",
        "activation",
        "migration",
        "rescheduled",
        "scheduled",
        "recovered",
        "state",
        "unsupported",
        "readonly",
        "raid_checkpoint",
        "raid_unconfirmed",
        "sysfs_access",
        "sysfs_restore",
        "stopping",
        "slow_smart",
        "disk_stats",
        "mismatch",
        "failed",
    )
    return value if value in reasons else None


def maintenance_jobs(rows, active_job) -> list[MaintenanceJob]:
    jobs = []
    remaining = list(JOBS)
    if not isinstance(rows, list) or len(rows) > len(remaining):
        return []
    for row in rows:
        if not isinstance(row, dict) or row.get("job") not in remaining:
            return []
        remaining.remove(row["job"])
        state = row.get("state")
        if state == "running" and active_job != row["job"]:
            state = "observing"
        if state not in (
            "disabled",
            "scheduled",
            "pending",
            "running",
            "observing",
            "retry_wait",
            "attention",
        ):
            continue
        verified = row.get("last_verified")
        result = verified.get("result") if isinstance(verified, dict) else None
        next_event = None
        if state == "scheduled":
            next_event = schedule_time(row.get("next_appointment"))
        elif state in ("pending", "retry_wait"):
            next_event = schedule_time(row.get("next_retry"))
        progress = row.get("progress")
        percent = smart_passed = None
        # SMART counts successful members of the open turn, even between
        # attempts. A scheduled or disabled row can refer to an older turn.
        if isinstance(progress, dict) and state not in ("scheduled", "disabled"):
            done, total = progress.get("completed"), progress.get("total")
            if (
                type(done) is int
                and type(total) is int
                and 0 <= done <= total < 2**53
                and total > 0
            ):
                if row["job"] == "raid-check":
                    if state == "running":
                        percent = done * 100 // total
                elif total == 2:
                    smart_passed = done
        jobs.append(
            MaintenanceJob(
                row["job"],
                state,
                row.get("overdue") is True,
                percent,
                smart_passed,
                result if result in ("passed", "failed", "mismatch") else None,
                maintenance_reason(row.get("reason")),
                next_event,
            )
        )
    return jobs


def activity(data: dict) -> Activity:
    """Keep only displayable status. The NAS owns policy, attribution and results."""
    require(data.get("runtime") == "native")
    schedule = data.get("storage_maintenance")
    status = schedule.get("status") if version_one(schedule) else None
    if status not in ("idle", "disabled", "deferred", "running", "error", "missed"):
        status = None
    job = schedule.get("job") if status and schedule.get("job") in JOBS else None
    reason = maintenance_reason(schedule.get("reason")) if status else None
    active_job = job if status == "running" else None
    jobs = maintenance_jobs(schedule.get("jobs"), active_job) if status else []
    signal = age = speed = md_action = None
    expired = False
    work = data.get("storage_workload")
    now = data.get("uptime_seconds")
    if version_one(work) and type(now) in (int, float) and 0 <= now <= 4294967295:
        stamp = work.get("uptime_s")
        if type(stamp) is int and 0 <= stamp <= now:
            age = int(now - stamp)
            expired = now - stamp > 330
        if age is not None and not expired:
            if work.get("signal") in (
                "quiet",
                "cpu",
                "io",
                "memory",
                "mixed",
                "maintenance",
            ):
                signal = work["signal"]
            if work.get("md_action") in (
                "frozen",
                "check",
                "repair",
                "recover",
                "resync",
                "reshape",
            ):
                md_action = work["md_action"]
            rate = work.get("md_speed_kib_s")
            if (
                active_job == "raid-check"
                and md_action == "check"
                and type(rate) is int
                and 0 <= rate <= 1048576
            ):
                speed = rate
    return Activity(status, job, reason, jobs, signal, age, expired, md_action, speed)


class _LegacyTelemetry(Exception):
    """The original native gateway rejects query parameters with HTTP 400."""


class Dashboard:
    """Each request, including the first POST, is bound to the selected leaf."""

    def __init__(self, address, certificate):
        self.address = address
        self.cookie = None
        cert_path = Path(certificate)
        require(
            cert_path.is_absolute()
            and cert_path.is_file()
            and not cert_path.is_symlink()
            and cert_path.stat().st_size < 65536,
            "CERTIFICATE",
        )
        with cert_path.open("rb") as stream:
            raw = stream.read(65537)
        require(
            len(raw) < 65536
            and raw.count(b"BEGIN CERTIFICATE") == 1
            and b"PRIVATE KEY" not in raw,
            "CERTIFICATE",
        )
        self.der = ssl.PEM_cert_to_DER_cert(raw.decode("ascii").strip())
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Exact owner-provided certificate identifies a NAS even after a DHCP change.
        self.context.check_hostname = False
        self.context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        self.context.load_verify_locations(cadata=self.der)

    def call(self, path, data=None, position=None):
        host = f"{self.address}:{PORT}"
        headers = {"Connection": "close"}
        if self.cookie:
            headers["Cookie"] = self.cookie
        if data is not None:
            headers.update({"Origin": "https://" + host, "X-Revival-Admin": "1"})
            if isinstance(data, bytes):
                headers["Content-Type"] = "application/octet-stream"
            else:
                headers["Content-Type"] = "application/json"
                data = json.dumps(
                    data, ensure_ascii=False, separators=(",", ":")
                ).encode()
        if position:
            headers["X-Revival-Update"] = position
        conn = HTTPSConnection(self.address, PORT, timeout=120, context=self.context)
        try:
            conn.connect()
            require(conn.sock.getpeercert(binary_form=True) == self.der, "CERTIFICATE")
            conn.auto_open = False
            conn.request(
                "GET" if data is None else "POST", path, body=data, headers=headers
            )
            response = conn.getresponse()
            require(response.status not in (401, 403), "DENIED")
            if path == WORKLOAD and response.status == 400:
                raise _LegacyTelemetry
            require(response.status in (200, 202), "REJECTED")
            raw = response.read(1048577)
            require(len(raw) <= 1048576)
            reply = json.loads(raw)
            require(isinstance(reply, dict) and "error" not in reply)
            if path == "/api/session?action=login":
                cookie = response.getheader("Set-Cookie", "").split(";")[0]
                require(re.fullmatch(SESSION + r"=[a-f0-9]{64}", cookie), "DENIED")
                self.cookie = cookie
            return reply
        finally:
            conn.close()


def package(client, action, path, review):
    with path.open("rb") as stream:
        data = stream.read((8 << 20) + 1)
    require(0 < len(data) <= 8 << 20, "SIZE")
    digest = hashlib.sha256(data).hexdigest()
    if action == "install":
        require(review.get("sha256") == digest, "CHANGED")
    app = client.call(APPS + "?action=inspect", data).get("app")
    require(isinstance(app, dict))
    info = {
        k: app.get(k) or "" for k in ("name", "version", "current_version", "abi", "id")
    }
    require(
        all(isinstance(v, str) and len(v) <= 160 for v in info.values())
        and info["name"]
        and info["id"]
        and info["version"]
    )
    if "declared_work" in app:
        info["profile"] = app.get("profile")
        require(work_identifier(info["id"]) and work_identifier(info["profile"]))
        info["declared_work"] = asdict(DeclaredWork.parse(app["declared_work"]))
    result = {
        "sha256": digest,
        "app": info,
        "host": client.address,
        "certificate": hashlib.sha256(client.der).hexdigest(),
    }
    if action == "install":
        require(review == result, "CHANGED")
        installed = client.call(APPS + "?action=install", data).get("app")
        require(
            isinstance(installed, dict)
            and installed.get("installed") is True
            and all(installed.get(k) == info[k] for k in ("id", "name", "version")),
            "CHECK_STATE",
        )
        result["installed"] = True
    return result


def update(client, path, progress):
    state = client.call(SYSTEM)
    require(
        state.get("phase") == "empty"
        and state.get("capable") is True
        and not state.get("blocker"),
        "BUSY",
    )
    with path.open("rb") as stream:
        size = path.stat().st_size
        require(0 < size <= state["limit"], "SIZE")
        require(
            state.get("available_kib", 0) >= (size * 2 + 1023) // 1024 + 16384, "SPACE"
        )
        data = client.call(SYSTEM + "?action=begin", {"size": size})
        token, chunk = data["token"], data["chunk"]
        require(
            data.get("phase") == "uploading"
            and re.fullmatch("[0-9a-f]{32}", token)
            and type(chunk) is int
            and 0 < chunk <= 8 << 20
        )
        offset = 0
        while offset < size:
            part = stream.read(min(chunk, size - offset))
            require(part, "CHANGED")
            receipt = client.call(SYSTEM + "?action=chunk", part, f"{token}:{offset}")
            offset += len(part)
            require(
                receipt.get("bytes") == offset and receipt.get("token") == token,
                "OFFSET",
            )
            progress(f"SWUpdate {offset * 100 // size}%")
        require(not stream.read(1), "CHANGED")
        receipt = client.call(SYSTEM + "?action=verify", {"token": token})
        require(
            receipt.get("phase") in ("verifying", "ready")
            and receipt.get("token") == token
        )
        return {"phase": receipt["phase"], "bytes": offset}


def operate(device, params, password, progress):
    require(
        device
        and device["system"] == "Revival"
        and inventory(device["model"], device["address"], "Revival", device["version"])[
            "matched"
        ]
        and device["address"] == params.get("address"),
        "DEVICE",
    )
    action = params["action"]
    require(
        action in ("status", "activity", "inspect", "install", "stage")
        and params.get("consent") is True
        and params.get("offline") is False
        and params.get("demo", False) is False,
        "CONSENT",
    )
    require(password and params.get("user"), "DENIED")
    path = Path(params.get("file", ""))
    if action not in ("status", "activity"):
        require(
            path.is_absolute()
            and path.is_file()
            and not path.is_symlink()
            and path.suffix.lower() == ".swu",
            "FILE",
        )
    try:
        client = Dashboard(device["address"], params["certificate"])
        if action == "install":
            reviewed = params.get("review", {})
            require(
                reviewed.get("host") == client.address
                and reviewed.get("certificate")
                == hashlib.sha256(client.der).hexdigest(),
                "CHANGED",
            )
        try:
            login = client.call(
                "/api/session?action=login",
                {"username": params["user"], "password": password},
            )
            require(
                login.get("authenticated") is True
                and login.get("administrator") is True
                and login.get("username") == params["user"],
                "DENIED",
            )
            if action == "activity":
                try:
                    data = client.call(WORKLOAD)
                except _LegacyTelemetry:
                    data = client.call(TELEMETRY)
                return {"activity": asdict(activity(data))}
            if action == "status":
                state = client.call(SYSTEM)
                return {"phase": state["phase"], "capable": state["capable"]}
            if action == "stage":
                return update(client, path, progress)
            return package(client, action, path, params.get("review", {}))
        finally:
            if client.cookie:
                with suppress(Exception):
                    client.call("/api/session?action=logout", {})
    except ssl.SSLError as exc:
        raise ValueError("NAS_CERTIFICATE") from exc
    except (OSError, HTTPException) as exc:
        raise ValueError("NAS_CONNECTION") from exc
