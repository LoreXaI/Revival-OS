#!/usr/bin/env python3
"""Verify the standalone file explorer against its typed API in Firefox."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import socket
import subprocess
import threading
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
  throw Object.assign(new Error(data.error), {status: response.status});
}};
window.addEventListener("load", () => {
  document.querySelector("#files").hidden = false;
  document.dispatchEvent(new CustomEvent("revival-view", {detail: {view: "files", administrator: true}}));
});
"""


def entry(name, kind="file", writable=True):
    return {
        "name": name, "kind": kind, "mtime": 1700000000, "size": 1536,
        "can_rename": writable, "can_move": writable, "can_delete": writable,
        "can_receive": writable and kind == "directory",
    }


class Fixture(BaseHTTPRequestHandler):
    folders = {
        ("data", ""): [entry("alpha.txt"), entry("docs", "directory"), entry("locked", "directory", False)],
        ("data", "docs"): [entry("inside.txt")],
        ("data", "locked"): [],
        ("archivio", ""): [entry("consulta.txt", writable=False)],
        ("@volume", ""): [entry("Download", "directory"), entry("Multimedia", "directory"), entry("Archivio", "directory")],
        ("@volume", "Download"): [entry("trasferimento.mp4"), entry("Documenti", "directory")],
        ("@volume", "Multimedia"): [],
        ("@volume", "Multimedia/Video"): [],
        ("@volume", "Archivio"): [entry("da-conservare.txt")],
        ("@volume", "amule"): [entry("completato.iso", writable=False)],
    }
    calls = []
    reads = []
    revoked = False
    amule_visible = True
    media_destinations = []
    mkdir_entered = threading.Event()
    mkdir_release = threading.Event()

    def log_message(self, *_):
        pass

    def reply(self, body, status=200, mime="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self.reply(
                '<!doctype html><html lang="it"><meta charset="utf-8"><title>Revival Files fixture</title>'
                '<link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="/settings.css">'
                '<link rel="stylesheet" href="/files.css"><script defer src="/fixture.js"></script>'
                '<script defer src="/files.js"></script><body class="revival-dashboard"><main>'
                + (HERE / "files.html").read_text() + "</main></body></html>", mime="text/html")
        if url.path == "/fixture.js":
            return self.reply(BOOT, mime="text/javascript")
        if url.path in {"/files.js", "/files.css", "/style.css", "/settings.css"}:
            mime = "text/javascript" if url.path.endswith(".js") else "text/css"
            path = HERE.parent / "static" / "style.css" if url.path == "/style.css" else HERE / url.path[1:]
            return self.reply(path.read_text(), mime=mime)
        if url.path != "/api/files":
            return self.reply({}, 404)
        self.reads.append(url.query)
        if self.revoked:
            return self.reply([{"name": "archivio", "permission": "read"}])
        if not url.query:
            return self.reply([{"name": "data", "permission": "write"}, {"name": "archivio", "permission": "read"},
                               {"name": "@volume", "permission": "write"}])
        query = parse_qs(url.query, keep_blank_values=True)
        share, path, offset = query["share"][0], query["path"][0], int(query["offset"][0])
        items = self.folders.get((share, path))
        if items is None:
            return self.reply({"error": "not_found"}, 404)
        volume = share == "@volume"
        writable = (share == "data" and path != "locked") or (volume and path != "amule")
        if volume and not path and self.amule_visible:
            items = [*items, entry("amule", "directory", False)]
        limit = 2 if not path else len(items)
        next_offset = offset + limit if offset + limit < len(items) else None
        self.reply({"share": share, "path": path, "entries": items[offset:offset + limit],
                    "writable": writable, "next_offset": next_offset, "volume": volume,
                    "media_destinations": self.media_destinations if volume and path == "amule" else [],
                    "amule_completed": volume and path == "amule", "amule_visible": volume and self.amule_visible})

    def do_POST(self):
        assert self.headers["X-Revival-Admin"] == "1"
        action, = parse_qs(urlsplit(self.path).query)["action"]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append((action, body))
        share, path = body["share"], body["path"]
        if self.revoked:
            return self.reply({"error": "forbidden"}, 403)
        items = self.folders[(share, path)]
        if action == "mkdir":
            assert share == "@volume" and path == "Download"
            self.mkdir_entered.set()
            assert self.mkdir_release.wait(10)
            items.append(entry(body["name"], "directory"))
            self.folders[(share, path + "/" + body["name"])] = []
            return self.reply({"ok": True})
        selected = next(item for item in items if item["name"] == body["name"])
        if action == "rename":
            if any(item["name"] == body["new_name"] for item in items):
                return self.reply({"error": "name_conflict"}, 409)
            selected["name"] = body["new_name"]
        elif action == "move":
            items.remove(selected)
            self.folders[(body["share"], body["destination"])].append(selected)
        else:
            assert action == "delete"
            if selected["kind"] == "directory" and self.folders[(body["share"], selected["name"])]:
                return self.reply({"error": "not_empty"}, 409)
            items.remove(selected)
        self.reply({"ok": True})


def exercise(driver, url):
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "moz:firefoxOptions": {"args": ["-headless"], "prefs": {"network.proxy.type": 0}},
    }}})["sessionId"]
    path = f"/session/{session}"

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    def click(selector):
        run(f"document.querySelector({json.dumps(selector)}).click()")

    def wait_text(selector, label):
        eventually(lambda: label in run(f"return document.querySelector({json.dumps(selector)}).textContent"))

    def choose(name):
        click(f'input[aria-label="Seleziona {name}"]')

    def select_share(name):
        run("const picker = document.querySelector('#files-share');"
            f"picker.value = {json.dumps(name)}; picker.dispatchEvent(new Event('change'));")

    def navigate(directory):
        click("#files-edit")
        assert run("return document.activeElement.id === 'files-path'")
        run(f"document.querySelector('#files-path').value = {json.dumps(directory)};"
            "document.querySelector('#files-address').requestSubmit()")

    def edit_name(name):
        run("const input = document.querySelector('#files-new-name');"
            f"input.value = {json.dumps(name)}; input.dispatchEvent(new Event('input'));")

    def drag(name, target, shortcut=False):
        source, destination = run("const row = name => [...document.querySelectorAll('#files-entries tr')].find(row => "
            "row.querySelector('input').getAttribute('aria-label') === 'Seleziona ' + name);"
            "const center = element => { const bounds = element.getBoundingClientRect(); "
            "return [Math.round(bounds.left + bounds.width/2), Math.round(bounds.top + bounds.height/2)]; }; "
            f"const source = row({json.dumps(name)}).querySelector('.files-grip');"
            f"const target = {'document.querySelector' if shortcut else 'row'}({json.dumps(target)});"
            "return [center(source), center(target)];")

        def pointer_move(position, duration=0):
            return {"type": "pointerMove", "origin": "viewport", "duration": duration,
                    "x": position[0], "y": position[1]}

        def pointer(actions):
            browser_request(driver, path + "/actions", {"actions": [
                {"type": "pointer", "id": "mouse", "parameters": {"pointerType": "mouse"}, "actions": actions},
            ]})

        pointer([pointer_move(source), {"type": "pointerDown", "button": 0}, pointer_move(destination, 140)])
        highlighted = run("return Boolean(document.querySelector('#files [data-drop]'))")
        pointer([{"type": "pointerUp", "button": 0}])
        assert not run("return Boolean(document.querySelector('#files [data-drop]'))")
        return highlighted

    try:
        browser_request(driver, path + "/url", {"url": url})
        wait_text("#files-location", "Volume dati")
        wait_text("#files-permission", "Lettura e scrittura")
        assert run("return !document.querySelector('#files-mkdir').disabled && !!document.querySelector('.files-grip')")
        assert run("return document.querySelector('#files-share').selectedOptions[0].textContent") == "Volume dati"
        reads = len(Fixture.reads)
        resources = run("return performance.getEntriesByType('resource').length")
        click("#files-other summary")
        wait_text("#files-other-help", "Apri Volumi e RAID")
        click("#files-other summary")
        eventually(lambda: run("return !document.querySelector('#files-other-help').textContent"))
        run("window.snapshots = 0; window.revivalDashboard.knownOtherDisks = () => { window.snapshots++;"
            "return {at: performance.now(), disks: [{device:'/dev/sdf',model:'Supporto 6',size_bytes:1073741824}]}; };")
        assert run("return window.snapshots === 0")
        click("#files-other summary")
        wait_text("#files-other-disks", "Supporto 6")
        assert run("return window.snapshots === 1 && !document.querySelector('#files-other-disks button') && "
                   "!document.querySelector('#files-share').textContent.includes('Supporto 6')")
        run("document.dispatchEvent(new CustomEvent('revival-view',{detail:{view:'files',administrator:false}}))")
        assert run("return document.querySelector('#files-other').hidden && !document.querySelector('#files-other-disks li')")
        run("document.dispatchEvent(new CustomEvent('revival-view',{detail:{view:'files',administrator:true}}))")
        assert len(Fixture.reads) == reads
        assert run("return performance.getEntriesByType('resource').length") == resources
        click('#files-shortcuts [data-file-path="amule"]')
        wait_text("#files-entries", "completato.iso")
        wait_text("#files-guidance", "sola lettura")
        assert "Completati aMule" in run("return document.querySelector('#files-location').textContent")
        click('#files-shortcuts [data-file-path="Download"]')
        wait_text("#files-entries", "trasferimento.mp4")
        assert run("return [...document.querySelectorAll('[data-file-action]')].every(button => button.hidden)")
        click("#files-entries tr:first-child td:nth-child(2)")
        assert run("return document.querySelector('#files-summary').textContent === 'trasferimento.mp4' && "
                   "document.querySelector('#files-entries tr[data-selected] input').checked && "
                   "document.querySelector('[data-file-action=rename]').getClientRects().length > 0")
        click("#files-clear")
        assert run("return !document.querySelector('#files-entries input:checked') && "
                   "document.activeElement.getAttribute('aria-label') === 'Seleziona trasferimento.mp4'")
        click("#files-mkdir")
        assert run("return document.activeElement.id === 'files-new-name' && document.querySelector('#files-operation-confirm').disabled")
        edit_name("Lavoro")
        click("#files-operation-confirm")
        assert Fixture.mkdir_entered.wait(5)
        wait_text("#files-operation-status", "Operazione in corso")
        assert run("return document.querySelector('#files-operation-form').getAttribute('aria-busy') === 'true' && "
                   "document.querySelector('#files-operation-confirm').disabled && document.querySelector('#files-mkdir').disabled")
        Fixture.mkdir_release.set()
        wait_text("#files-status", "Cartella creata")
        assert Fixture.calls[-1] == ("mkdir", {"share": "@volume", "path": "Download", "name": "Lavoro"})
        assert run("return document.activeElement.getAttribute('aria-label') === 'Seleziona Lavoro'")
        assert drag("trasferimento.mp4", '#files-shortcuts [data-file-path=""]', shortcut=True)
        wait_text("#files-destination-location", "Volume dati")
        click("#files-destination-more")
        wait_text("#files-destination-entries", "Archivio")
        run("[...document.querySelectorAll('#files-destination-entries button')].find(button => button.textContent === 'Archivio').click()")
        wait_text("#files-destination-location", "Archivio")
        assert run("return !document.querySelector('#files-operation-confirm').disabled")
        click('#files-destination-shortcuts [data-file-path="Multimedia"]')
        wait_text("#files-destination-location", "Multimedia")
        click("#files-operation-cancel")
        assert not drag("trasferimento.mp4", '#files-shortcuts [data-file-path="amule"]', shortcut=True)
        assert drag("trasferimento.mp4", '#files-shortcuts [data-file-path="Multimedia"]', shortcut=True)
        wait_text("#files-destination-location", "Multimedia")
        assert len(Fixture.calls) == 1
        click("#files-operation-confirm")
        wait_text("#files-status", "Elemento spostato")
        assert Fixture.calls[-1] == ("move", {"share": "@volume", "path": "Download", "name": "trasferimento.mp4",
                                              "destination": "Multimedia"})
        click('#files-shortcuts [data-file-path="Multimedia"]')
        wait_text("#files-entries", "trasferimento.mp4")
        run("document.querySelector('[aria-label=\"Sposta trasferimento.mp4\"]').focus()")
        browser_request(driver, path + "/actions", {"actions": [
            {"type": "key", "id": "key", "actions": [
                {"type": "keyDown", "value": "\ue007"}, {"type": "keyUp", "value": "\ue007"},
            ]},
        ]})
        wait_text("#files-destination-location", "Multimedia")
        click('#files-destination-shortcuts [data-file-path="Download"]')
        wait_text("#files-destination-location", "Download")
        click("#files-operation-cancel")
        assert len(Fixture.calls) == 2
        Fixture.amule_visible = False
        click('#files-shortcuts [data-file-path=""]')
        wait_text("#files-location", "Volume dati")
        click("#files-more")
        wait_text("#files-entries", "Archivio")
        run("[...document.querySelectorAll('#files-entries .files-name')].find(button => button.textContent === 'Archivio').click()")
        wait_text("#files-entries", "da-conservare.txt")
        assert run("return !!document.querySelector('#files-shortcuts [data-file-path=Archivio]')")
        choose("da-conservare.txt")
        assert run("return !document.querySelector('[data-file-action=move]').disabled")
        assert not run("return Boolean(document.querySelector('#files-shortcuts [data-file-path=amule]'))")
        select_share("data")
        wait_text("#files-entries", "alpha.txt")
        assert not run("return document.querySelector('#files-more').hidden")
        click("#files-more")
        wait_text("#files-entries", "locked")
        choose("alpha.txt")
        click('[data-file-action="rename"]')
        assert run("return document.activeElement.id === 'files-new-name'")
        edit_name("docs")
        click("#files-operation-confirm")
        wait_text("#files-operation-status", "esiste già")
        edit_name("caffè & file.txt")
        click("#files-operation-confirm")
        wait_text("#files-status", "Nome aggiornato")
        assert run("return document.activeElement.getAttribute('aria-label') === 'Seleziona caffè & file.txt'")
        click('[data-file-action="move"]')
        wait_text("#files-operation-status", "diversa dall’origine")
        click("#files-destination-entries button")
        wait_text("#files-destination-location", "docs")
        assert len(Fixture.calls) == 4
        click("#files-operation-cancel")
        click("#files-more")
        wait_text("#files-entries", "locked")
        assert not drag("caffè & file.txt", "locked")
        assert not run("return document.querySelector('#files-operation').open")
        assert drag("caffè & file.txt", "docs")
        wait_text("#files-destination-location", "docs")
        assert len(Fixture.calls) == 4
        click("#files-operation-confirm")
        wait_text("#files-status", "Elemento spostato")
        assert Fixture.calls[-1] == ("move", {"share": "data", "path": "", "name": "caffè & file.txt", "destination": "docs"})
        choose("docs")
        click('[data-file-action="delete"]')
        assert run("return document.activeElement.id === 'files-operation-cancel'")
        click("#files-operation-confirm")
        wait_text("#files-operation-status", "contiene ancora")
        click("#files-operation-cancel")
        click("#files-entries .files-name")
        wait_text("#files-entries", "caffè & file.txt")
        choose("caffè & file.txt")
        click('[data-file-action="delete"]')
        click("#files-operation-confirm")
        wait_text("#files-status", "Elemento eliminato")
        assert "caffè & file.txt" not in run("return document.querySelector('#files-entries').textContent")
        select_share("archivio")
        wait_text("#files-entries", "consulta.txt")
        assert not run("return !!document.querySelector('.files-delete')")
        assert "Download" not in run("return document.querySelector('#files-shortcuts').textContent")
        choose("consulta.txt")
        assert run("return [...document.querySelectorAll('[data-file-action]')].every(button => button.disabled)")
        assert run("return document.querySelector('#files-mkdir').disabled")
        wait_text("#files-permission", "Sola lettura")
        wait_text("#files-guidance", "serve l’accesso in scrittura")
        Fixture.amule_visible = True
        Fixture.media_destinations = ["Multimedia/Musica", "Multimedia/Video"]
        Fixture.folders[("@volume", "amule")].append({
            **entry("video.mkv", writable=False), "can_move_to_media": True,
        })
        select_share("@volume")
        eventually(lambda: run("return Boolean(document.querySelector('#files-shortcuts [data-file-path=amule]'))"))
        click('#files-shortcuts [data-file-path="amule"]')
        wait_text("#files-entries", "video.mkv")
        choose("completato.iso")
        assert run("return document.querySelector('[data-file-action=move]').disabled")
        choose("video.mkv")
        click("[data-file-action=move]")
        wait_text("#files-destination-entries", "Multimedia/Video")
        assert run("return document.querySelector('#files-operation-confirm').disabled")
        run("[...document.querySelectorAll('#files-destination-entries button')]"
            ".find(button => button.textContent === 'Multimedia/Video').click()")
        click("#files-operation-confirm")
        wait_text("#files-status", "Elemento spostato")
        assert not run("return document.querySelector('#files-operation').open")
        assert Fixture.calls[-1] == ("move", {"share": "@volume", "path": "amule",
                                             "name": "video.mkv", "destination": "Multimedia/Video"})
        assert [item["name"] for item in Fixture.folders[("@volume", "Multimedia/Video")]] == ["video.mkv"]
        Fixture.folders[("data", "")] = [entry("Attività & foto", "directory")]
        Fixture.folders[("data", "Attività & foto")] = [entry("2026", "directory")]
        Fixture.folders[("data", "Attività & foto/2026")] = [entry("Mare.jpg"), entry("Sera.jpg")]
        select_share("data")
        wait_text("#files-shortcuts", "Attività & foto")
        reads = len(Fixture.reads)
        navigate("../altro")
        wait_text("#files-status", "separati da una barra")
        click("#files-address-cancel")
        assert len(Fixture.reads) == reads
        navigate("/Attività & foto/2026")
        wait_text("#files-entries", "Mare.jpg")
        assert len(Fixture.reads) == reads + 1
        click("#files-up")
        wait_text("#files-entries", "2026")
        click("#files-entries .files-name")
        wait_text("#files-entries", "Sera.jpg")
        reads = len(Fixture.reads)
        click("#files-list")
        run("const filter = document.querySelector('#files-filter'); filter.value = 'MARE';"
            "filter.dispatchEvent(new Event('input'))")
        assert run("return document.querySelectorAll('#files-entries tr:not([hidden])').length === 1")
        click("#files-grid")
        assert len(Fixture.reads) == reads
        writes = len(Fixture.calls)
        click('[aria-label="Elimina Mare.jpg"]')
        wait_text("#files-operation-item", "Attività & foto / 2026 / Mare.jpg")
        assert run("return document.activeElement.id === 'files-operation-cancel'")
        click("#files-operation-cancel")
        assert len(Fixture.calls) == writes
        click('[aria-label="Elimina Mare.jpg"]')
        click("#files-operation-confirm")
        wait_text("#files-status", "Elemento eliminato")
        assert Fixture.calls[-1] == ("delete", {"share": "data", "path": "Attività & foto/2026", "name": "Mare.jpg"})
        click('[aria-label="Elimina Sera.jpg"]')
        Fixture.revoked = True
        click("#files-operation-confirm")
        wait_text("#files-status", "Ricarica le posizioni")
        assert not run("return !!document.querySelector('#files-entries tr, #files-share option, #files-shortcuts button')")
        assert Fixture.folders[("data", "Attività & foto/2026")][0]["name"] == "Sera.jpg"
        Fixture.revoked = False
        click("#files-reload")
        wait_text("#files-shortcuts", "Download")
        browser_request(driver, path + "/window/rect", {"width": 390, "height": 780})
        assert run("return document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    finally:
        Fixture.mkdir_release.set()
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
    print("PASS Firefox cached admin disks, adaptive roots, paths, local filter and views, mkdir, moves, rename, delete, read-only and revocation")
