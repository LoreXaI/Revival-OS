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
  throw Object.assign(new Error(data.message), {status: response.status, code: data.error});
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
    person_reads = []
    account_group = "casa"
    samba_uid = 3001
    syncing = False
    primary_permission = "read"
    legacy_users = []
    private_error = None
    reads = []
    read_failed = False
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
            self.reads.append(self.config["revision"])
            if self.read_failed:
                return self.reply({"message": "samba_shares_unavailable"}, 503)
            return self.reply(self.config)
        if self.path.startswith("/api/"):
            self.person_reads.append(self.path)
        if self.path == "/api/accounts":
            return self.reply({
                "published": True,
                "users": [{"name": "lore", "uid": 3001, "password_configured": True},
                          {"name": "vale", "uid": 3002, "password_configured": True}],
                "groups": [{"name": self.account_group, "gid": 3101, "members": ["lore", "vale"]},
                           {"name": "ospiti", "gid": 3102, "members": []}],
            })
        if self.path == "/api/access":
            return self.reply({"share": "data", "revision": "1" * 64,
                               "users": [{"name": "lore", "uid": self.samba_uid, "linked": True, "primary_permission": self.primary_permission,
                                          "permission": "read", "syncing": self.syncing}, *self.legacy_users]})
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
        if "private_area" in body:
            change = body["private_area"]
            assert set(body) == {"revision", "private_area"} and set(change) == {"group", "gid", "mode"}
            areas = self.config["private_areas"]
            area = next((entry for entry in areas if entry["gid"] == change["gid"]), None)
            if change["mode"] == "cancel":
                assert area and area.get("pending") and area["group"] == change["group"]
                if self.private_error == "cancel_unconfirmed":
                    return self.reply(dict(self.config, private_catalog_error=True, private_volume="unavailable",
                                           private_areas=[]))
                if self.private_error:
                    return self.reply({"error": self.private_error, "message": "Cannot cancel"}, 409)
                areas.remove(area)
                self.config["revision"] = "f" * 64
                return self.reply(self.config)
            if self.private_error == "private_area_pending":
                assert area is None and change["mode"] != "off"
                areas.append(dict(change, name=f"Privato-{change['gid']}", mode="off",
                                  pending=True, available=False, members=[]))
                self.config["revision"] = "c" * 64
                return self.reply({"error": self.private_error, "message": "Interrupted"}, 503)
            if self.private_error:
                return self.reply({"message": self.private_error}, 409)
            if not area:
                area = dict(change, name=f"Privato-{change['gid']}", available=True)
                areas.append(area)
            assert area["group"] == change["group"]
            if area.get("pending"):
                assert change["mode"] in ("read", "write") and self.config["private_volume"] == "ready"
                area.update(pending=False, available=True)
            area.update(mode=change["mode"], members=[] if change["mode"] == "off" else ["hugo"])
            self.config["revision"] = "d" * 64 if body["revision"] != "d" * 64 else "e" * 64
            return self.reply(self.config)
        self.config["shares"] = body["shares"]
        if "primary_groups" in body:
            self.config["primary_groups"] = body["primary_groups"]
        if "primary_encryption" in body:
            self.config["legacy"]["encryption"] = body["primary_encryption"]
        self.config["revision"] = "b" * 64
        self.reply(self.config)


def exercise_private(run, click):
    prefix = "#share-permissions-private"
    config = Fixture.config
    ordinary = json.dumps([config[key] for key in ("legacy", "primary_groups", "shares")])

    def reload():
        click("#share-permissions-reload")
        eventually(lambda: run("return !document.querySelector('#share-permissions-reload').disabled"))

    def field(name, attribute):
        return run(f"return document.querySelector('{prefix}-{name}').{attribute}")

    def choose(name, value):
        run(f"const input = document.querySelector('{prefix}-{name}'); input.value = '{value}'; "
            "input.dispatchEvent(new Event('change', {bubbles:true}))")
        assert field(name, "value") == value

    def save(mode):
        before = config["revision"]
        calls, reads = len(Fixture.calls), len(Fixture.reads)
        choose("mode", mode)
        assert not field("save", "disabled")
        click(prefix + "-save")
        eventually(lambda: run("return !document.querySelector('#share-permissions-reload').disabled"))
        assert len(Fixture.calls) == calls + 1
        assert len(Fixture.reads) == reads + int(Fixture.private_error is not None)
        assert Fixture.calls[-1] == {"revision": before, "private_area": {"group": "nuovo", "gid": 3101, "mode": mode}}

    assert run(f"return document.querySelector('{prefix}').hidden")
    config["groups"].append({"name": "revival-admin", "gid": 3100})
    config.update(private_volume="ready", private_areas=[], writable=True, mount="read-write", samba="read-write")
    reload()
    assert "revival-admin" not in field("group", "textContent")
    summary = run(f"return document.querySelector('{prefix}').textContent")
    assert all(text in summary for text in ("cifratura SMB3 obbligatoria", "account Linux collegato a Samba",
                                            "stesso volume dati (md0)", "NFS mantiene", "visibile anche via NFS",
                                            "Resta riservato il contenuto", "sei aree"))
    assert "Volume privato" not in summary
    click("#share-permissions-primary")
    assert field("group", "disabled") and field("save", "disabled")
    click("#share-permissions-cancel")
    eventually(lambda: not field("group", "disabled"))
    assert field("save", "disabled") and not field("list", "textContent")
    choose("group", "3101")
    assert "Revocato" not in field("mode", "textContent") and "Annulla creazione" not in field("mode", "textContent")
    Fixture.private_error = "private_area_pending"
    save("write")
    Fixture.private_error = None
    message = "Creazione interrotta. Area non pubblicata."
    assert message in field("list", "textContent") and message == field("status", "textContent")
    assert "Revocato" not in field("list", "textContent")
    assert Fixture.reads[-1] == "c" * 64 and Fixture.calls[-1]["revision"] != Fixture.reads[-1]
    pending = config["private_areas"][0].copy()
    choose("group", "3101")
    assert field("save", "disabled") and not field("mode", "value")
    assert field("mode", "options.length") == 4 and "Revocato" not in field("mode", "textContent")
    assert "Annulla creazione" in field("mode", "textContent")
    choose("mode", "cancel")
    assert field("save", "textContent") == "Annulla creazione"
    choose("mode", "write")
    assert not field("save", "disabled") and field("save", "textContent") == "Riprova creazione"
    save("read")
    assert Fixture.calls[-1]["revision"] == "c" * 64 and message not in field("list", "textContent")
    assert "Privato-3101" in field("list", "textContent") and "hugo" in field("list", "textContent")
    assert field("group", "textContent").count("nuovo") == 1
    active = config["private_areas"][0]
    config["private_areas"][0] = pending
    for volume, name in (("read-only", "nuovo"), ("unavailable", "nuovo"), ("ready", "sostituto")):
        config["private_volume"] = volume
        config["groups"][0]["name"] = name
        reload()
        choose("group", "3101")
        assert not field("mode", "disabled") and field("save", "disabled")
        assert field("mode", "options.length") == 2 and "Annulla creazione" in field("mode", "textContent")
        if volume == "unavailable" or name == "sostituto":
            Fixture.private_error = "private_area_pending"
            save("cancel")
            assert "Annullamento non consentito" in field("status", "textContent")
            assert message in field("list", "textContent")
    retired = config["groups"].pop(0)
    reload()
    choose("group", "3101")
    Fixture.private_error = "cancel_unconfirmed"
    save("cancel")
    assert "non confermata" in field("status", "textContent") and message in field("list", "textContent")
    Fixture.private_error = None
    choose("group", "3101")
    save("cancel")
    assert "Creazione annullata." in field("status", "textContent") and not field("list", "textContent")
    assert "0/6" in field("state", "textContent") and "Privato-3101" not in field("group", "textContent")
    config["groups"].insert(0, retired)
    config["groups"][0]["name"] = "nuovo"
    config["private_areas"].append(pending)
    for invalid in ({"mode": "read"}, {"mode": "cancel"}, {"members": ["hugo"]}, {"available": True}, {"pending": "true"}):
        config["private_areas"][0] = dict(pending, **invalid)
        reload()
        assert field("save", "disabled") and not field("list", "textContent")
    config["private_areas"][0] = active
    active["members"] = []
    reload()
    assert "Area non pubblicata" in field("list", "textContent")
    choose("group", "3101")
    assert field("save", "disabled") and "Annulla creazione" not in field("mode", "textContent")
    save("write")
    assert "Lettura e scrittura" in field("list", "textContent")
    config["samba"] = "read-only"
    reload()
    assert "sola lettura limita" in field("state", "textContent")
    config.update(private_volume="read-only", samba="read-write")
    reload()
    choose("group", "3101")
    assert "Nuova area" not in field("group", "textContent")
    assert "Lettura e scrittura" not in field("mode", "textContent")
    save("read")
    config.update(private_volume="unavailable")
    config["private_areas"][0].update(available=False, members=[])
    config["groups"][0]["name"] = "sostituto"
    reload()
    choose("group", "3101")
    assert "Gruppo non disponibile" in field("list", "textContent")
    assert "Sola lettura" not in field("mode", "textContent")
    save("off")
    assert "Dati conservati" in field("status", "textContent")
    assert "hugo" not in field("list", "textContent")
    config["groups"][0]["name"] = "nuovo"
    config["private_areas"][0]["available"] = True
    config["private_volume"] = "ready"
    reload()
    for code, text in [("invalid", "Verifica il gruppo"), ("unavailable", "non disponibile"),
                       ("conflict", "già in uso"), ("limit", "6 aree")]:
        Fixture.private_error = "private_area_" + code
        choose("group", "3101")
        save("read")
        assert text in field("status", "textContent") and not field("group", "disabled")
        assert not field("group", "value") and field("save", "disabled")
    Fixture.read_failed = True
    choose("group", "3101")
    save("read")
    assert run("return document.querySelector('#share-permissions-add').disabled")
    assert run("return document.querySelector('#share-permissions-status').textContent.includes('Ricarica')")
    assert field("save", "disabled") and not field("list", "textContent")
    Fixture.read_failed = False
    Fixture.private_error = None
    reload()
    choose("group", "3101")
    save("write")
    assert "hugo" in field("list", "textContent")
    assert json.dumps([config[key] for key in ("legacy", "primary_groups", "shares")]) == ordinary
    areas = config["private_areas"]
    areas.extend(dict(group=f"group{i}", gid=i, name=f"Privato-{i}", mode="off", available=False, members=[])
                 for i in range(3103, 3108))
    reload()
    assert "6/6" in field("state", "textContent") and "Nuova area" not in field("group", "textContent")
    areas.append(dict(group="extra", gid=3108, name="Privato-3108", mode="off", available=False, members=[]))
    reload()
    assert field("save", "disabled") and not field("list", "textContent")
    areas.pop()
    previous = areas.pop()
    areas.append(areas[0])
    reload()
    assert run("return document.querySelector('#share-permissions-workspace').hidden")
    assert field("save", "disabled") and not field("list", "textContent")
    areas[-1] = previous
    reload()
    assert "hugo" in field("list", "textContent")
    areas[0].update(available=False, conflict=True, members=[])
    reload()
    choose("group", "3101")
    assert "Nome SMB già in uso" in field("list", "textContent") and "hugo" not in field("list", "textContent")
    assert field("mode", "options.length") == 2
    save("off")
    assert "Dati conservati" in field("status", "textContent")
    config.update(private_catalog_error=True, private_volume="unavailable", private_areas=[])
    reload()
    assert field("state", "textContent") == ("Catalogo privato non disponibile. "
                                             "Le condivisioni ordinarie restano attive secondo la loro configurazione.")
    assert not field("list", "textContent") and field("group", "disabled") and field("mode", "disabled")
    assert field("save", "disabled") and run("return !document.querySelector('#share-permissions-add').disabled")
    click("#share-permissions-primary")
    assert run("return document.querySelector('#share-permissions-editor').open")
    click("#share-permissions-cancel")
    eventually(lambda: run("return !document.querySelector('#share-permissions-reload').disabled"))
    areas[0].update(available=True, conflict=False)
    config.update(private_catalog_error=False, private_volume="ready", private_areas=areas)
    reload()
    assert not field("group", "disabled") and "Privato-3101" in field("list", "textContent")
    assert "Catalogo privato" not in field("state", "textContent")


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
        def person(name):
            set_value("#share-permissions-person", name)
            return publications()

        assert "Elenco dei gruppi cambiato" in person("lore")
        Fixture.account_group = "nuovo"

        def reload_person():
            count = len(Fixture.reads)
            click("#share-permissions-reload")
            eventually(lambda: len(Fixture.reads) == count + 1 and
                       run("return !document.querySelector('#share-permissions-person').disabled"))

        reload_person()
        before = (len(Fixture.reads), len(Fixture.person_reads), len(Fixture.calls))
        report = person("lore")
        assert all(text in report for text in (
            "Regola individuale · Sola lettura",
            "Foto · Tramite foto", "nuovo · Lettura e scrittura", "Viaggi · Diretta", "nuovo · Sola lettura",
            "SFTP ed Esplora file", "computer autorizzato")), report
        assert "ospiti" not in report
        assert "Nessun account Samba collegato" in person("vale") and "nuovo · Lettura" not in publications()
        set_value("#share-permissions-path", "foto2")
        assert "Foto · Tramite foto" not in person("lore")
        assert (len(Fixture.reads), len(Fixture.person_reads), len(Fixture.calls)) == before
        Fixture.samba_uid = 3003
        reload_person()
        assert "Identità o revisione da verificare" in publications() and "Regola individuale" not in publications()
        Fixture.samba_uid = 3001
        Fixture.syncing = True
        reload_person()
        assert "Account Samba in sincronizzazione" in publications() and "Regola individuale" not in publications()
        Fixture.syncing = False
        Fixture.primary_permission = "unavailable"
        reload_person()
        assert "Permesso principale riportato dal NAS · Non disponibile" in publications()
        Fixture.primary_permission = "read"
        Fixture.legacy_users = [{"name": "guest", "permission": "read", "primary_permission": "read"}]
        reload_person()
        assert "Account solo Samba" in person("guest") and "Regola individuale · Sola lettura" in publications()
        Fixture.legacy_users = []
        person("")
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
        assert "Identità o revisione da verificare" in person("lore") and "Regola individuale" not in publications()
        person("")
        assert len(Fixture.calls) == calls and Fixture.folder_reads == reads
        browser_request(driver, path + "/window/rect", {"width": 500, "height": 790})
        exercise_private(run, click)
        assert run("const area = document.querySelector('#share-permissions-private'); "
                   "return area.scrollWidth <= area.clientWidth")
        run("document.dispatchEvent(new CustomEvent('revival-view', {detail: {view:'share-permissions', administrator:false}}))")
        assert publications() == ""
        assert run("return document.querySelector('#share-permissions-person').options.length === 1")
        assert not run("return document.querySelector('#share-permissions-private-list').textContent")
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
    print("PASS Firefox user and folder rules, UID, GID, revision and synchronization checks, local filtering, SMB inheritance and revocation, NFS configured/active/unknown, "
          "nested directory retry, stale groups, revision conflict, private area lifecycle, interrupted creation, "
          "explicit cancellation, name conflict and unavailable private catalog")
