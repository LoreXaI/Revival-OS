# SPDX-License-Identifier: GPL-3.0-or-later
"""One authenticated GET on the private P4 listener. Input only via supervisor pipe."""
from hashlib import file_digest
from importlib.metadata import version
import json
import logging
import re
import sys
import time

import smbclient
from smbprotocol.connection import Connection, Ciphers, Dialects, SigningAlgorithms
from smbprotocol.open import Open, SMB2ReadRequest

PORT = 1445


def emit(event, **fields):
    print(json.dumps(dict(event=event, ns=time.monotonic_ns(), **fields)), flush=True)


def check(ok):
    if not ok:
        raise ValueError("fixture or profile mismatch")


class Events:
    """Observe successful send() and _read_response() returns on this one client thread."""

    def __init__(self, cap, send=Connection.send, receive=Open._read_response):
        self.cap = cap
        self.send = send.__code__
        self.receive = receive.__code__
        self.pending = self.completed = 0

    def __call__(self, frame, event, result):
        if event != "return" or result is None:
            return
        if frame.f_code is self.send:
            message = frame.f_locals["message"]
            if isinstance(message, SMB2ReadRequest):
                offset = message["offset"].get_value()
                size = message["length"].get_value()
                check(not self.pending and offset == self.completed and 0 < size <= self.cap)
                self.pending = size
                emit("submit", offset=offset, length=size)
        elif frame.f_code is self.receive:
            n = len(result)
            check(0 < n <= self.pending)
            emit("recv", offset=self.completed, length=n)
            self.completed += n
            self.pending = 0


def profile(session, cap):
    c = session.connection
    ok = bool(c.dialect == Dialects.SMB_3_1_1 and c.cipher_id == Ciphers.AES_128_CCM
              and c.server_security_mode & 2 and c.require_signing and session.encrypt_data
              and c.max_read_size == cap and c.signing_algorithm_id in (None, SigningAlgorithms.AES_CMAC))
    emit("profile", compatible=ok, dialect=c.dialect, cipher_id=c.cipher_id,
         signing_algorithm_id=c.signing_algorithm_id, server_requires_signing=bool(c.server_security_mode & 2),
         client_requires_signing=c.require_signing, encrypted=session.encrypt_data, read_max_bytes=c.max_read_size)
    check(ok)


def get(config):
    check(version("smbprotocol") == "1.17.0")
    host, share, name = (config[k] for k in ("host", "share", "name"))
    check(all(re.fullmatch(r"[a-zA-Z0-9_.-]+", part) and part not in (".", "..") for part in (host, share, name)))
    cap, size = config["cap"], config["size"]
    check(cap in (122880, 131072, 262144, 8388608) and size > 0 and re.fullmatch("[0-9a-f]{64}", config["sha256"]))
    check(config["username"] and config["password"])
    cache = {}
    options = dict(username=config["username"], password=config["password"], port=PORT,
                   encrypt=True, require_signing=True, connection_cache=cache)
    events = Events(cap)
    emit("start", version="1.17.0")
    try:
        session = smbclient.register_session(host, **options)
        profile(session, cap)
        path = "\\\\" + "\\".join((host, share, name))
        with smbclient.open_file(path, mode="rb", **options) as stream:
            check(stream.raw.fd.tree_connect.session is session)
            check(stream.raw.fd.end_of_file == size and sys.getprofile() is None)
            sys.setprofile(events)
            try:
                digest = file_digest(stream, "sha256").hexdigest()
            finally:
                sys.setprofile(None)
            check(not events.pending and events.completed == size)
            check(digest == config["sha256"])
    finally:
        smbclient.reset_connection_cache(connection_cache=cache)
    emit("complete", verified=True, size=events.completed)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        get(json.load(sys.stdin))
    except Exception as exc:
        emit("failed", exception_class=type(exc).__name__)
        sys.exit(1)
