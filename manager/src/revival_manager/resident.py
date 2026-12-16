"""Owner-initiated HTTPS operations for the Revival dashboard protocol v1."""

import hashlib
import json
import re
import ssl
from contextlib import suppress
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from .device import inventory

SESSION = "__Host-revival-session"
PORT = 8443
APPS = "/api/apps"
SYSTEM = "/api/system-update"


def require(condition, code="PROTOCOL"):
    if not condition:
        raise ValueError("NAS_" + code)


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
        action in ("status", "inspect", "install", "stage")
        and params.get("consent") is True
        and params.get("offline") is False,
        "CONSENT",
    )
    require(password and params.get("user"), "DENIED")
    path = Path(params.get("file", ""))
    if action != "status":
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
