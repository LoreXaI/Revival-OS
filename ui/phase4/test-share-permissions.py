#!/usr/bin/env python3
"""Verify the standalone Samba folder-permissions editor in Firefox."""

import json
from pathlib import Path
import runpy
import socket
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE / "test-settings.py"))
browser_request = helpers["browser_request"]
eventually = helpers["eventually"]
BOOT = """
window.revivalDashboard = {request: async (path, body, signal) => {
  const options = {signal};
  if (body !== undefined) Object.assign(options, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-Revival-Admin": "1"},
    body: JSON.stringify(body),
  });
  const response = await fetch(path, options);
  const data = await response.json();
  if (response.ok) return data;
  throw Object.assign(new Error(data.message), {status: response.status});
}};
window.addEventListener("load", () => {
  document.querySelector("#share-permissions").hidden = false;
  document.dispatchEvent(new CustomEvent("revival-view", {detail: {view: "share-permissions", administrator: true}}));
});
"""


class Fixture(BaseHTTPRequestHandler):
    config = {"revision": "a" * 64, "legacy": {"name": "data", "directory": "."},
              "shares": [], "primary_groups": None,
              "groups": [{"name": "casa", "gid": 3101}, {"name": "ospiti", "gid": 3102}], "writable": True}
    calls = []
    folder_reads = []
    folder_errors = {"Casa": ["storage_busy"], "Casa/Archivio": ["volume_unavailable"] * 3}

    def log_message(self, *_):
        pass

    def reply(self, body, status=200, mime="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        if self.path == "/":
            return self.reply(
                '<!doctype html><html lang="it"><meta charset="utf-8"><title>Revival Samba fixture</title>'
                '<link rel="stylesheet" href="/share-permissions.css"><script defer src="/fixture.js"></script>'
                '<script defer src="/share-permissions.js"></script><body class="revival-dashboard"><main>'
                + (HERE / "share-permissions.html").read_text() + "</main></body></html>", mime="text/html")
        if self.path == "/fixture.js":
            return self.reply(BOOT, mime="text/javascript")
        if self.path in {"/share-permissions.js", "/share-permissions.css"}:
            mime = "text/javascript" if self.path.endswith(".js") else "text/css"
            return self.reply((HERE / self.path[1:]).read_text(), mime=mime)
        if self.path == "/api/share-permissions":
            return self.reply(self.config)
        if self.path == "/api/accounts":
            return self.reply({
                "published": True,
                "users": [{"name": "lore", "uid": 3001, "password_configured": True},
                          {"name": "vale", "uid": 3002, "password_configured": True}],
                "groups": [{"name": "casa", "gid": 3101, "members": ["lore", "vale"]},
                           {"name": "ospiti", "gid": 3102, "members": []}],
            })
        if self.path == "/api/access":
            return self.reply({"share": "data", "revision": "1" * 64,
                               "users": [{"name": "lore", "uid": 3001, "linked": True,
                                          "permission": "read", "syncing": False}]})
        url = urlsplit(self.path)
        if url.path == "/api/files":
            query = parse_qs(url.query, keep_blank_values=True)
            assert query["share"] == ["data"]
            path, = query["path"]
            self.folder_reads.append(path)
            errors = self.folder_errors.get(path)
            if errors:
                return self.reply({"message": errors.pop(0)}, 503)
            children = {"": ["Casa"], "Casa": ["Archivio"], "Casa/Archivio": []}[path]
            return self.reply({"path": path, "entries": [{"name": name, "kind": "directory"} for name in children],
                               "next_offset": None})
        self.reply({}, 404)

    def do_POST(self):
        assert self.path == "/api/share-permissions?action=save"
        assert self.headers["X-Revival-Admin"] == "1"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append(body)
        if body["revision"] != self.config["revision"]:
            return self.reply({"message": "Revisione obsoleta."}, 409)
        assert self.config["legacy"]["directory"] == "."
        self.config["shares"] = body["shares"]
        if "primary_groups" in body:
            self.config["primary_groups"] = body["primary_groups"]
        if "primary_encryption" in body:
            self.config["legacy"]["encryption"] = body["primary_encryption"]
        self.config["revision"] = "b" * 64
        self.reply(self.config)


def exercise(driver, url):
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "moz:firefoxOptions": {"args": ["-headless"], "prefs": {"network.proxy.type": 0}},
    }}})["sessionId"]
    path = f"/session/{session}"

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    def click(selector):
        run(f"document.querySelector({json.dumps(selector)}).click()")

    def set_value(selector, value):
        run(f"const input = document.querySelector({json.dumps(selector)}); input.value = {json.dumps(value)};"
            "input.dispatchEvent(new Event('input', {bubbles:true}));")

    try:
        browser_request(driver, path + "/url", {"url": url})
        eventually(lambda: run("return !document.querySelector('#share-permissions-overlap').hidden"))
        assert run("return document.querySelector('#share-permissions-overlap a[href=\"#access\"]').textContent "
                   "=== 'Utenti Samba'")
        eventually(lambda: run("return !document.querySelector('#share-permissions-add').disabled"))
        click("#share-permissions-add")
        assert Fixture.folder_reads == []
        assert "Abilitati su Samba · lore · Da abilitare su Samba · vale" in run(
            "return document.querySelector('#share-permissions-group-3101-members').textContent")
        set_value("#share-permissions-name", "Casa")
        click("#share-permissions-browse")
        assert run("return document.activeElement.id === 'share-permissions-folder-path'")
        eventually(lambda: run("return document.querySelector('#share-permissions-folder-list button')?.textContent === 'Casa'"))
        click("#share-permissions-folder-list button")
        eventually(lambda: run("return document.querySelector('#share-permissions-folder-list button')?.textContent === 'Archivio'"))
        click("#share-permissions-folder-list button")
        eventually(lambda: run("return !document.querySelector('#share-permissions-folder-retry').hidden"))
        assert run("return document.querySelector('#share-permissions-folder-path').textContent.endsWith('Casa/Archivio') && "
                   "!document.querySelector('#share-permissions-folder-back').disabled && "
                   "document.querySelector('#share-permissions-folder-use').disabled")
        click("#share-permissions-folder-retry")
        eventually(lambda: run("return !document.querySelector('#share-permissions-folder-use').disabled"))
        click("#share-permissions-folder-use")
        assert Fixture.folder_reads == ["", "Casa", "Casa"] + ["Casa/Archivio"] * 4
        set_value("#share-permissions-group-3101", "write")
        assert run("return document.querySelector('#share-permissions-encryption').value === 'required'")
        set_value("#share-permissions-encryption", "if_required")
        assert run("return !document.querySelector('#share-permissions-encryption-help').hidden")
        click("#share-permissions-save")
        eventually(lambda: "Lettura e scrittura" in run("return document.querySelector('#share-permissions-shares').textContent"))
        assert Fixture.calls == [{"revision": "a" * 64, "shares": [
            {"name": "Casa", "directory": "Casa/Archivio", "encryption": "if_required",
             "groups": [{"name": "casa", "gid": 3101, "permission": "write"}]},
        ]}]
        click('button[data-share-edit="edit"]')
        assert run("return document.querySelector('#share-permissions-encryption').value === 'if_required'")
        set_value("#share-permissions-group-3101", "read")
        Fixture.config["revision"] = "c" * 64
        click("#share-permissions-save")
        eventually(lambda: "Revisione obsoleta" in run("return document.querySelector('#share-permissions-editor-status').textContent"))
        assert run("return document.querySelector('#share-permissions-save').disabled")
        click("#share-permissions-cancel")
        click("#share-permissions-reload")
        eventually(lambda: run("return !document.querySelector('button[data-share-edit=remove]').disabled"))
        click('button[data-share-edit="remove"]')
        assert run("return document.activeElement.id === 'share-permissions-cancel' && "
                   "document.querySelector('#share-permissions-remove-text').textContent.includes('I file restano')")
        assert len(Fixture.calls) == 2
        click("#share-permissions-save")
        eventually(lambda: "rimossa" in run("return document.querySelector('#share-permissions-status').textContent"))
        assert Fixture.calls[-1] == {"revision": "c" * 64, "shares": []}
        click("#share-permissions-primary")
        assert run("return !document.querySelector('#share-permissions-primary-mode').hidden && "
                   "getComputedStyle(document.querySelector('#share-permissions-location-fields')).display === 'none' && "
                   "!document.querySelector('#share-permissions-primary-by-group').checked && "
                   "document.querySelector('#share-permissions-save').disabled")
        click("#share-permissions-primary-by-group")
        set_value("#share-permissions-group-3101", "write")
        click("#share-permissions-save")
        eventually(lambda: run("return document.querySelector('#share-permissions-legacy').textContent.includes('casa · Lettura e scrittura')"))
        assert Fixture.calls[-1] == {"revision": "b" * 64, "shares": [],
                                      "primary_encryption": "required",
                                      "primary_groups": [{"name": "casa", "gid": 3101, "permission": "write"}]}
        click("#share-permissions-primary")
        assert run("return document.querySelector('#share-permissions-primary-by-group').checked && "
                   "document.querySelector('#share-permissions-save').disabled")
        click("#share-permissions-cancel")
        click("#share-permissions-add")
        set_value("#share-permissions-directory", "Casa/Archivio")
        assert run("return document.querySelector('[data-inherited-gid=\"3101\"]').textContent.includes('data (Lettura e scrittura)')")
        click("#share-permissions-cancel")
        click("#share-permissions-primary")
        set_value("#share-permissions-group-3101", "")
        click("#share-permissions-save")
        eventually(lambda: "Solo proprietario" in run("return document.querySelector('#share-permissions-legacy').textContent"))
        assert Fixture.calls[-1]["primary_groups"] == []
        click("#share-permissions-primary")
        assert run("return document.querySelector('#share-permissions-primary-by-group').checked && "
                   "document.querySelector('#share-permissions-save').disabled")
        click("#share-permissions-primary-by-group")
        click("#share-permissions-save")
        eventually(lambda: "Accesso individuale" in run("return document.querySelector('#share-permissions-legacy').textContent"))
        assert Fixture.calls[-1]["primary_groups"] is None
        click("#share-permissions-primary")
        set_value("#share-permissions-encryption", "if_required")
        click("#share-permissions-save")
        eventually(lambda: "Cifratura su richiesta" in run("return document.querySelector('#share-permissions-legacy').textContent"))
        assert Fixture.calls[-1]["primary_encryption"] == "if_required"
        assert Fixture.calls[-1]["primary_groups"] is None
        Fixture.config["shares"] = [{"name": "Musica", "directory": "Musica",
                                     "groups": [{"name": "casa", "gid": 3101, "permission": "read"}]}]
        click("#share-permissions-reload")
        eventually(lambda: "Musica" in run("return document.querySelector('#share-permissions-shares').textContent"))
        click("#share-permissions-add")
        set_value("#share-permissions-directory", "musica/Concerti")
        assert run("return document.querySelector('[data-inherited-gid=\"3101\"]').hidden")
        set_value("#share-permissions-directory", "Musica/Concerti")
        assert run("return document.querySelector('[data-inherited-gid=\"3101\"]').textContent.includes('Musica (Sola lettura)')")
        assert run("return !document.querySelector('#share-permissions-encryption-overlap').hidden && "
                   "document.querySelector('#share-permissions-encryption-overlap').textContent.includes('data')")
        set_value("#share-permissions-encryption", "if_required")
        assert run("return document.querySelector('#share-permissions-encryption-overlap').hidden")
        click("#share-permissions-cancel")
        Fixture.config["groups"][0]["name"] = "nuovo"
        click("#share-permissions-reload")
        eventually(lambda: run("return !document.querySelector('button[data-share-edit=edit]').disabled"))
        click('button[data-share-edit="edit"]')
        assert run("return document.querySelector('label[for=share-permissions-group-3101]').textContent === 'casa' && "
                   "document.querySelector('#share-permissions-group-3101-members').textContent.includes('non è più disponibile')")
        set_value("#share-permissions-encryption", "if_required")
        click("#share-permissions-save")
        eventually(lambda: run("return !document.querySelector('#share-permissions-editor').open"))
        assert Fixture.calls[-1]["shares"][0]["groups"] == [{"name": "casa", "gid": 3101, "permission": "read"}]

        calls = len(Fixture.calls)
        reads = list(Fixture.folder_reads)
        def publications():
            return run("return document.querySelector('#share-permissions-publications').innerText")

        Fixture.config.update({
            "access_revision": "1" * 64, "mount": "read-write", "samba": "read-write",
            "nfs": {"read_client": "10.0.2.15", "write_client": "10.0.2.16", "active": "read-write"},
            "shares": [
                {"name": "Foto", "directory": "foto", "groups": [{"name": "nuovo", "gid": 3101, "permission": "write"}]},
                {"name": "Viaggi", "directory": "foto/viaggi",
                 "groups": [{"name": "nuovo", "gid": 3101, "permission": "read"},
                            {"name": "ospiti", "gid": 3102, "permission": "read"}]},
                {"name": "Altre", "directory": "foto2", "groups": []},
            ]})
        click("#share-permissions-reload")
        eventually(lambda: "Export NFS verificato" in publications())
        set_value("#share-permissions-path", "foto/viaggi")
        report = publications()
        assert all(text in report for text in (
            "data · Tramite la radice", "Utenti · lore (Sola lettura)", "Foto · Tramite foto",
            "nuovo (Lettura e scrittura)", "Viaggi · Diretta", "nuovo (Sola lettura)", "ospiti (Sola lettura)",
            "Sola lettura · 10.0.2.15", "Export NFS verificato · 10.0.2.16 · Lettura e scrittura")), report
        assert "Altre" not in report
        set_value("#share-permissions-path", "foto2")
        assert "Altre · Diretta" in publications() and "Foto · Tramite" not in publications()
        set_value("#share-permissions-path", "foto/../foto2")
        assert "percorso relativo valido" in publications()
        set_value("#share-permissions-path", "foto/viaggi")
        click('button[data-share-edit="edit"]')
        set_value("#share-permissions-group-3101", "read")
        impact = run("return document.querySelector('#share-permissions-impact').textContent")
        assert "ridotti o rimossi per nuovo" in impact and "riavvia Samba" in impact and "10.0.2.16" in impact
        click("#share-permissions-cancel")
        run("document.querySelectorAll('button[data-share-edit=remove]')[1].click()")
        impact = run("return document.querySelector('#share-permissions-impact').textContent")
        assert "Foto, data" in impact and "Altre," not in impact and "NFS restano invariate" in impact
        click("#share-permissions-cancel")
        Fixture.config.update({"writable": False, "mount": "read-only", "samba": "stopped"})
        Fixture.config["nfs"]["active"] = "stopped"
        click("#share-permissions-reload")
        eventually(lambda: "NFS fermo" in publications())
        assert "Volume dati · Sola lettura" in publications() and "Lettura e scrittura · 10.0.2.16" in publications()
        Fixture.config.update({"mount": "unknown", "samba": "unknown", "access_revision": "2" * 64})
        Fixture.config["nfs"].update({"active": "unknown", "read_client": None})
        click("#share-permissions-reload")
        eventually(lambda: "Stato dell’export NFS sconosciuto" in publications())
        assert "Volume dati · Stato sconosciuto" in publications() and "individuali sconosciuti" in publications()
        assert "Sola lettura · Sconosciuto" in publications() and "NFS fermo" not in publications()
        assert len(Fixture.calls) == calls and Fixture.folder_reads == reads
        run("document.dispatchEvent(new CustomEvent('revival-view', {detail: {view:'share-permissions', administrator:false}}))")
        assert publications() == ""
    finally:
        browser_request(driver, path, method="DELETE")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.create_server(("127.0.0.1", 0)) as available:
            port = available.getsockname()[1]
        driver = f"http://127.0.0.1:{port}"
        with subprocess.Popen(["geckodriver", "--host", "127.0.0.1", "--port", str(port)],
                              stdout=subprocess.DEVNULL) as process:
            try:
                def ready():
                    try:
                        return browser_request(driver, "/status")["ready"]
                    except OSError:
                        return False

                eventually(ready)
                exercise(driver, f"http://127.0.0.1:{server.server_port}/")
            finally:
                process.terminate()
                server.shutdown()
    print("PASS Firefox folder permissions, SMB inheritance and revocation, NFS configured/active/unknown, "
          "nested directory retry, stale groups, and revision conflict")
