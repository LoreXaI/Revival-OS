# SPDX-License-Identifier: GPL-3.0-or-later
"""No network. Exercise profile, observer, streamed digest and rejection."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import p4_get as client


def send(message):
    return object()


def receive(data):
    return data


class File:
    def __init__(self, data):
        self.data = BytesIO(data)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.data.close()

    def readable(self):
        return True


    def readinto(self, b):
        offset = self.data.tell()
        if offset == self.raw.fd.end_of_file:
            return 0
        size = min(len(b), 122880)
        msg = client.SMB2ReadRequest()
        msg["offset"], msg["length"] = offset, size
        send(msg)
        data = receive(self.data.read(size))
        b[:len(data)] = data
        return len(data)


class TestClient(unittest.TestCase):
    def run_get(self, cipher=1, bad=False):
        data = b"fixture"*20000
        c = SimpleNamespace(dialect=785, cipher_id=cipher, server_security_mode=3, require_signing=True,
                            signing_algorithm_id=1, max_read_size=122880)
        session = SimpleNamespace(connection=c, encrypt_data=True)
        stream = File(data)
        stream.raw = SimpleNamespace(fd=SimpleNamespace(tree_connect=SimpleNamespace(session=session),
                                                        end_of_file=len(data)))
        params = dict(host="test", share="private", name="name", username="fake", password="private",
                      cap=122880, size=len(data), sha256=sha256(b"bad" if bad else data).hexdigest())
        buf = StringIO()
        observer = client.Events(122880, send, receive)
        with patch.object(client.smbclient, "register_session", return_value=session), \
             patch.object(client.smbclient, "open_file", return_value=stream), \
             patch.object(client.smbclient, "reset_connection_cache") as reset, \
             patch.object(client, "Events", return_value=observer), redirect_stdout(buf):
            try:
                client.get(params)
            finally:
                reset.assert_called_once()
                self.assertNotIn("private", buf.getvalue())
        return [json.loads(s) for s in buf.getvalue().splitlines()]

    def test_digest(self):
        rows = self.run_get()
        self.assertEqual([r["event"] for r in rows], ["start","profile","submit","recv","submit","recv","complete"])
        self.assertEqual([r["length"] for r in rows[2:-1]], [122880,122880,122880,17120])

    def test_reject(self):
        with self.assertRaises(ValueError):
            self.run_get(cipher=2)
        with self.assertRaises(ValueError):
            self.run_get(bad=True)


if __name__ == "__main__":
    unittest.main()
