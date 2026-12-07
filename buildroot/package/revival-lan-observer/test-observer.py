#!/usr/bin/env python3
"""Exercise the mTLS and read-only behavior of the Lighttpd observer profile."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def checked(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=15)


def issue_certificates(run, *, administrator_test=False, extra_server_ip=None):
    for authority in ("ca", "foreign"):
        checked("openssl", "req", "-x509", "-days", "1", "-newkey", "ec",
                "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-subj", f"/CN={authority}",
                "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign",
                "-keyout", run / f"{authority}.key", "-out", run / f"{authority}.crt")
    certificates = [("server", "ca", "serverAuth"), ("client", "ca", "clientAuth"),
                    ("foreign-client", "foreign", "clientAuth")]
    if administrator_test:
        certificates.append(("observer", "ca", "clientAuth"))
    for name, authority, usage in certificates:
        checked("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-nodes", "-subj", f"/CN={name}", "-keyout", run / f"{name}.key",
                "-out", run / f"{name}.csr")
        extensions = run / "extensions"
        alternative = f",IP:{extra_server_ip}" if name == "server" and extra_server_ip else ""
        extensions.write_text(f"subjectAltName=IP:127.0.0.1{alternative}\nextendedKeyUsage={usage}\n")
        checked("openssl", "x509", "-req", "-days", "1", "-in", run / f"{name}.csr",
                "-CA", run / f"{authority}.crt", "-CAkey", run / f"{authority}.key",
                "-CAcreateserial", "-out", run / f"{name}.crt", "-extfile", extensions)
    shutil.copyfile(run / "ca.crt", run / "client-ca.crt")


def test(root, args):
    public, run = root / "public", root / "run"
    public.mkdir()
    run.mkdir()
    issue_certificates(run)
    checked("cc", "-std=c11", "-O2", REPO / "ui/phase4/telemetry.c", "-o", root / "telemetry")
    for source, destination in (("phase4/observer.html", "index.html"), ("phase4/observer.js", "observer.js"),
                                ("phase4/settings.js", "settings.js"), ("phase4/settings.css", "settings.css"),
                                ("static/style.css", "style.css")):
        shutil.copyfile(REPO / "ui" / source, public / destination)

    wrapper = root / "telemetry.cgi"
    wrapper.write_text((HERE / "telemetry-cgi").read_text().replace("/bin/busybox timeout", shutil.which("timeout"))
                       .replace("/usr/libexec/revival-telemetry", str(root / "telemetry")))
    wrapper.chmod(0o700)
    media = root / "media.cgi"
    media.write_text('#!/bin/sh\nprintf "Content-Type: text/plain\\r\\n\\r\\n%s" "$REQUEST_METHOD"\n')
    media.chmod(0o700)
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    config = root / "test.conf"
    config.write_text((HERE / "lighttpd.conf").read_text().replace("@ADDRESS@", "127.0.0.1")
                      .replace("8443", str(port)).replace("@CREDENTIAL_DIR@", str(run))
                      .replace("/usr/share/revival-observer/public", str(public))
                      .replace("/usr/libexec/revival-observer/telemetry.cgi", str(wrapper)) +
                      f'\n$HTTP["url"] == "/api/media" {{\n'
                      f'    alias.url = ("/api/media" => "{media}")\n'
                      '    cgi.assign = (".cgi" => "")\n}\n')

    def request(path, certificate="client", method="GET", scheme="https"):
        command = ["curl", "--noproxy", "*", "-sS", "--max-time", "3", "--cacert", str(run / "ca.crt"),
                   "-X", method, "-w", "\n%{http_code}", "-D", str(root / "headers")]
        if certificate:
            command.extend(["--cert", str(run / f"{certificate}.crt"), "--key", str(run / f"{certificate}.key")])
        if method == "POST":
            command.extend(["--data-raw", "fixture"])
        response = subprocess.run([*command, f"{scheme}://127.0.0.1:{port}{path}"],
                                  capture_output=True, text=True, timeout=5)
        body, _, status = response.stdout.rpartition("\n")
        return status, body, response.returncode

    checked(args.server, "-tt", "-m", args.modules, "-f", config)
    with (root / "server.log").open("w+") as log:
        process = subprocess.Popen([args.server, "-D", "-m", args.modules, "-f", config],
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(20):
                status, page, code = request("/")
                if status == "200" and not code:
                    break
                if process.poll() is not None:
                    raise RuntimeError("Lighttpd failed to start")
                time.sleep(0.1)
            else:
                raise ValueError("authenticated page did not open")
            assert "Telemetria Linux" in page
            assert "content-security-policy:" in (root / "headers").read_text().lower()
            for endpoint in ("/observer.js", "/settings.js", "/settings.css", "/style.css"):
                assert request(endpoint)[::2] == ("200", 0)
            status, body, code = request("/api/telemetry")
            assert (status, code) == ("200", 0), body
            metrics = json.loads(body)
            assert metrics["mode"] == "read-only" and metrics["memory"]["total_bytes"] > 0
            assert metrics["runtime"] == "native"
            for endpoint in ("/", "/api/telemetry"):
                assert request(endpoint, certificate=None)[0] == "000"
                assert request(endpoint, certificate="foreign-client")[0] == "000"
            assert request("/", scheme="http", certificate=None)[0] == "000"
            assert request("/api/telemetry", method="POST")[0] in {"403", "405"}
            assert request("/api/media?action=start", method="POST") == ("200", "POST", 0)
            assert request("/api/media/extra", method="POST")[0] == "403"
            assert request("/api/telemetry/extra")[0] == "404"
            assert request("/telemetry.cgi")[0] == "404"
            print(f"PASS mTLS, static observer and unprivileged telemetry (uid={os.geteuid()})")
            print("PASS missing/untrusted certificates, plain HTTP, POST and unexpected paths rejected")
        except Exception:
            log.seek(0)
            print(log.read())
            raise
        finally:
            process.terminate()
            process.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("server", type=Path)
    parser.add_argument("modules", type=Path)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("run unprivileged")
    with tempfile.TemporaryDirectory(prefix="revival-observer-") as directory:
        test(Path(directory), args)


if __name__ == "__main__":
    main()
