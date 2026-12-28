#!/usr/bin/env python3
"""Exercise the prepared native UI and Download Station in Firefox on loopback."""
import argparse
from base64 import b64decode
from http.server import ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import runpy
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import parse_qs, urlsplit

web = Path(__file__).resolve().parent
repo = web.parents[2]
sys.path.insert(0, str(repo / "ui/phase4"))
dashboard = runpy.run_path(str(repo / "ui/phase4/test-settings.py"))
Fixture = dashboard["Fixture"]
browser_request = dashboard["browser_request"]
eventually = dashboard["eventually"]


class BrowserFixture(Fixture):
    engine = {"installed": False, "running": False}
    actions = []
    calls = []
    link_reply = (202, {"results": [{"ok": True}]})
    engine_reads = []
    ports_supported = True
    download_offsets = []
    start_polls_due = 0
    fail_engine_once = False
    fail_download_once = False
    fail_native_once = set()
    live_status_release = None
    live_status_requested = threading.Event()
    english_dictionary_release = None
    localized_dictionary_requested = threading.Event()
    fail_localized_dictionary = False
    unavailable_assets = set()
    asset_revision = None
    native_session = True
    supports_cancel_partial = True
    packaged_assets = None
    amule_settings = {
        "domain": "amule", "title": "aMule", "revision": "2" * 64,
        "values": {"incoming_dir": "completati", "temp_dir": "temporanei"},
        "fields": [
            {"key": "incoming_dir", "label": "Completati e condivisi eD2k", "type": "string"},
            {"key": "temp_dir", "label": "Temporanei", "type": "string"},
        ],
        "dirty": False, "drift": False, "can_rollback": False,
    }
    queue = [
        {"hash": "1" * 32, "name": "Debian ARM Archive.iso", "size_bytes": 2048,
         "completed_bytes": 1024, "speed_bytes_per_second": 1552384,
         "progress": {"percent": 50}, "status": "downloading",
         "priority": "normal", "category_index": 0, "sources": {"total": 42, "transferring": 3}},
    ]

    def do_GET(self):  # pylint: disable=invalid-name
        request = urlsplit(self.path)
        if request.path == "/api/amule":
            self.calls.append(request.path)
            action, = parse_qs(request.query).get("action", ["status"])
            self.engine_reads.append(action)
            if action == "ports" and not BrowserFixture.ports_supported:
                return self.write(400, {"error": "request"})
            if BrowserFixture.fail_engine_once:
                BrowserFixture.fail_engine_once = False
                return self.write(503, {"error": "amule_unavailable"})
            if BrowserFixture.start_polls_due:
                BrowserFixture.start_polls_due -= 1
                if not BrowserFixture.start_polls_due:
                    self.engine.update(running=True, api_ready=True, transition=False)
            return self.write(200, {**self.engine, "peer_ports": None} if action == "summary" else self.engine)
        if request.path == "/api/config":
            domain = parse_qs(request.query).get("domain", [""])[0]
            if domain == "amule":
                return self.write(200, self.amule_settings)
            if not domain:
                return self.write(200, {"domains": [{"domain": "amule", "title": "aMule"}]})
        if request.path.startswith("/amule/api/v1/"):
            operation = request.path[len("/amule/api/v1/"):]
            self.calls.append(request.path)
            if operation in self.fail_native_once:
                self.fail_native_once.remove(operation)
                return self.write(503, {"error": "amule_unavailable"})
            delayed_status = BrowserFixture.live_status_release if operation == "status" else None
            if delayed_status is not None:
                BrowserFixture.live_status_requested.set()
                delayed_status.wait(10)
            if operation == "downloads":
                if BrowserFixture.fail_download_once:
                    BrowserFixture.fail_download_once = False
                    return self.write(503, {"error": "amule_unavailable"})
                query = parse_qs(request.query)
                offset, = query.get("offset", ["0"])
                limit, = query.get("limit", ["100"])
                offset, limit = int(offset), int(limit)
                self.download_offsets.append(offset)
                return self.write(200, {
                    "downloads": self.queue[offset:offset + limit],
                    "total": len(self.queue), "offset": offset, "limit": limit,
                })
            if operation.startswith("downloads/"):
                digest = operation.removeprefix("downloads/")
                for item in self.queue:
                    if item["hash"] == digest:
                        return self.write(200, {**item, "ecid": 20, "directory": "/storage/temp"})
            responses = {
                "auth/session": {"role": "admin", **({"cancel_partial": True} if self.supports_cancel_partial else {})},
                "status": {
                    "speeds": {"download_speed_bytes_per_second": 1552384,
                               "upload_speed_bytes_per_second": 126976},
                    "kad": {"state": "connected"},
                },
                "categories": {"categories": []},
                "shared": {"shared": [], "total": 0},
                "search": {"searches": []},
                "clients": {"clients": []},
                "servers": {"servers": []},
            }
            if operation in responses:
                try:
                    return self.write(200, responses[operation])
                except BrokenPipeError:
                    if delayed_status is None:
                        raise
                    return
            return self.write(404, {"error": {"code": "empty_fixture"}})
        if request.path.startswith("/amule/"):
            name = request.path[len("/amule/"):] or "index.html"
            if BrowserFixture.asset_revision and name != "index.html":
                prefix = "assets/" + BrowserFixture.asset_revision + "/"
                if not name.startswith(prefix):
                    self.send_response(302)
                    self.send_header("Location", "/amule/" + prefix + name)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                name = name.removeprefix(prefix)
            if name in BrowserFixture.unavailable_assets:
                return self.write(503, {})
            dictionary_release = BrowserFixture.english_dictionary_release
            if name == "i18n/en.json" and dictionary_release is not None:
                dictionary_release.wait(10)
            if name == "i18n/it.json":
                BrowserFixture.localized_dictionary_requested.set()
                if BrowserFixture.fail_localized_dictionary:
                    return self.write(503, {})
            asset = (self.packaged_assets / name).resolve()
            if asset.is_relative_to(self.packaged_assets) and asset.is_file():
                self.send_response(200)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Type", mimetypes.guess_type(asset)[0] or "application/octet-stream")
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                 "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
                                 "base-uri 'self'; form-action 'none'")
                self.end_headers()
                try:
                    self.wfile.write(asset.read_bytes())
                except (BrokenPipeError, ConnectionResetError):
                    if dictionary_release is None or name != "i18n/en.json":
                        raise
                return
            return self.write(404, {})
        return super().do_GET()

    def do_POST(self):  # pylint: disable=invalid-name
        request = urlsplit(self.path)
        if request.path not in {"/api/amule", "/amule/api/v1/downloads"}:
            return super().do_POST()
        if self.headers.get("X-Revival-Admin") != "1":
            return self.write(403, {})
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if request.path == "/api/amule":
            action, = parse_qs(request.query)["action"]
            self.actions.append((action, body))
            BrowserFixture.start_polls_due = 2 if action == "start" else 0
            self.engine.update(transition=action == "start", api_ready=False, running=False)
            return self.write(202, {"accepted": True, "action": action})
        self.actions.append(("downloads", body))
        return self.write(*self.link_reply)

    def do_PATCH(self):  # pylint: disable=invalid-name
        if not urlsplit(self.path).path.startswith("/amule/api/v1/downloads/"):
            return self.write(404, {})
        if self.headers.get("X-Revival-Admin") != "1":
            return self.write(403, {})
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.actions.append(("downloads-patch", body))
        return self.write(200, body)

    def do_DELETE(self):  # pylint: disable=invalid-name
        prefix = "/amule/api/v1/downloads/"
        path = urlsplit(self.path).path
        if not self.supports_cancel_partial or not path.startswith(prefix):
            return self.write(404, {})
        if self.headers.get("X-Revival-Admin") != "1":
            return self.write(403, {})
        digest = path.removeprefix(prefix)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        for item in self.queue:
            if item["hash"] != digest or item["status"] == "completed":
                continue
            expected = {"confirmed_target": {
                "ecid": 20, "name": item["name"], "directory": "/storage/temp", "status": item["status"],
            }}
            if body != expected:
                return self.write(409, {})
            self.actions.append(("downloads-delete", digest))
            self.queue.remove(item)
            return self.write(204, b"", "text/plain")
        return self.write(404, {})


def exercise(driver, base, screenshots):
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "moz:firefoxOptions": {
            "args": ["-headless"], "prefs": {"network.proxy.type": 0, "intl.accept_languages": "it"},
        },
    }}})["sessionId"]
    path = f"/session/{session}"

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    def screenshot(name):
        if screenshots:
            image = browser_request(driver, path + "/screenshot")
            (screenshots / name).write_bytes(b64decode(image))

    try:
        browser_request(driver, path + "/window/rect", {"width": 1170, "height": 830})
        browser_request(driver, path + "/url", {"url": base + "/login.html"})
        run("sessionStorage.setItem('revival.native-session', 'admin:admin')")
        browser_request(driver, path + "/url", {"url": base + "/#services/torrents"})
        eventually(lambda: BrowserFixture.calls.count("/api/amule") == 1)
        assert run("return document.querySelector('#amule-download-engine').hidden")
        BrowserFixture.engine.update(installed=True, running=False, enabled=True, reason="stopped",
                                     last_error="raid_unavailable",
                                     download_bps=0, upload_bps=0, downloads=1)
        BrowserFixture.engine["peer_ports"] = {
            "tcp": 4662, "udp": 4672, "server_udp": 4665,
            "tcp_listening": True, "udp_listening": True, "server_udp_bound": False,
            "external_reachability": None,
        }
        run("location.hash='#services'")
        eventually(lambda: run("return !document.querySelector('#services').hidden"))
        run("location.hash='#services/torrents'")
        eventually(lambda: run("return !document.querySelector('#amule-download-engine').hidden"))
        assert run("return document.querySelector('#amule-open').hidden")
        assert run("return document.querySelector('#amule-engine-reason').textContent.startsWith('Ultimo errore') && "
                   "!document.querySelector('[data-amule-action=start]').disabled")

        def reload_dashboard():
            eventually(lambda: run("return !document.querySelector('#torrents-reload').disabled"))
            run("document.querySelector('#torrents-reload').click()")

        BrowserFixture.engine.update(reason="thermal_unavailable")
        reload_dashboard()
        eventually(lambda: run("return document.querySelector('#amule-engine-reason').textContent.includes('Controllo termico')"))
        assert run("return document.querySelector('[data-amule-action=start]').disabled")
        BrowserFixture.fail_engine_once = True
        reload_dashboard()
        eventually(lambda: run("return document.querySelector('#amule-engine-status').textContent === 'Stato non aggiornato'"))
        assert run("return document.querySelector('[data-amule-action=start]').disabled && "
                   "document.querySelector('#amule-engine-reason').hidden")
        BrowserFixture.engine.update(reason="stopped", last_error=None)
        reload_dashboard()
        eventually(lambda: run("return !document.querySelector('[data-amule-action=start]').disabled"))
        run("document.querySelector('[data-amule-action=start]').click()")
        eventually(lambda: ("start", {}) in BrowserFixture.actions)
        eventually(lambda: run("return document.querySelector('#amule-engine-status').textContent === 'Operazione in corso'"))
        eventually(lambda: run("return !document.querySelector('#amule-open').hidden"))
        eventually(lambda: run("return document.querySelector('#amule-engine-queue').textContent === '1'"))
        BrowserFixture.fail_download_once = True
        reload_dashboard()
        eventually(lambda: run("return document.querySelector('#amule-engine-live-message').textContent.includes('Ultimi dati delle')"))
        assert run("return document.querySelector('#amule-engine-status').textContent === 'Attivo' && "
                   "document.querySelector('[data-amule-action=start]').disabled && "
                   "document.querySelector('#amule-engine-queue').textContent === '1'")
        assert set(BrowserFixture.engine_reads) == {"summary"}
        BrowserFixture.engine.update(reason="stopping", transition=True, api_ready=False)
        reload_dashboard()
        eventually(lambda: run("return document.querySelector('#amule-engine-status').textContent === 'Arresto in corso'"))
        assert run("return document.querySelector('[data-amule-action=start]').disabled && "
                   "document.querySelector('[data-amule-action=stop]').disabled && "
                   "document.querySelector('#amule-engine-reason').textContent.includes('motore') && "
                   "document.querySelector('#amule-engine-live-message').hidden")
        BrowserFixture.engine.update(reason="running", transition=False, api_ready=True)
        reload_dashboard()
        eventually(lambda: run("return !document.querySelector('#amule-open').hidden"))
        BrowserFixture.live_status_release = threading.Event()
        try:
            reload_dashboard()
            assert BrowserFixture.live_status_requested.wait(3)
            BrowserFixture.engine.update(api_ready=False, reason="api_unavailable")
            reload_dashboard()
            eventually(lambda: run("return document.querySelector('#amule-engine-reason').textContent.includes('Motore attivo')"))
            assert run("return document.querySelector('#amule-engine-live-message').textContent.includes('Ultimi dati delle') && "
                       "document.querySelector('#amule-engine-queue').textContent === '1'")
        finally:
            BrowserFixture.live_status_release.set()
            BrowserFixture.live_status_release = None
            BrowserFixture.live_status_requested.clear()
        assert run("return document.querySelector('#amule-engine-status').textContent === 'Attivo' && "
                   "document.querySelector('[data-amule-action=start]').disabled && document.querySelector('#amule-open').hidden")
        BrowserFixture.engine.update(api_ready=True, reason="running")
        # Summary retries API readiness at eight seconds, beyond the default fixture deadline.
        time.sleep(2)
        eventually(lambda: run("return !document.querySelector('#amule-open').hidden"))
        BrowserFixture.fail_native_once.add("auth/session")
        BrowserFixture.english_dictionary_release = threading.Event()
        try:
            run("document.querySelector('#amule-open').click()")
            assert BrowserFixture.localized_dictionary_requested.wait(3)
        finally:
            BrowserFixture.english_dictionary_release.set()
            BrowserFixture.english_dictionary_release = None
        eventually(lambda: run("return Boolean(document.querySelector('#app .placeholder-error button'))"))
        BrowserFixture.fail_download_once = True
        run("document.querySelector('#app .placeholder-error button').click()")
        eventually(lambda: run("return Boolean(document.querySelector('.revival-summary'))"))
        eventually(lambda: run("return document.activeElement.matches('.revival-nav [aria-current=page]')"))
        eventually(lambda: run("return document.body.innerText.includes('Impossibile aggiornare i dati di aMule')"))
        assert run("return document.body.innerText.includes('Coda temporaneamente indisponibile') && "
                   "!document.body.innerText.includes('Ancora nulla qui')")
        BrowserFixture.live_status_release = threading.Event()
        try:
            run("const button=document.querySelector('.revival-status button'); button.focus(); button.click()")
            assert BrowserFixture.live_status_requested.wait(3)
            eventually(lambda: run("return document.body.innerText.includes('Debian ARM Archive.iso')"))
        finally:
            BrowserFixture.live_status_release.set()
            BrowserFixture.live_status_release = None
        eventually(lambda: run("return document.activeElement.matches('.revival-nav [aria-current=page]')"))
        BrowserFixture.fail_download_once = True
        run("document.dispatchEvent(new Event('visibilitychange'))")
        eventually(lambda: run("return document.body.innerText.includes('Impossibile aggiornare i dati di aMule') && "
                               "document.body.innerText.includes('Debian ARM Archive.iso')"))
        run("document.querySelector('.revival-status button').click()")
        eventually(lambda: run("return !document.querySelector('.revival-status')"))
        assert run("return document.querySelector('.revival-brand h1').textContent === 'Revival · aMule'")
        eventually(lambda: run("return document.querySelector('.revival-summary').textContent.includes('Connessa')"))
        BrowserFixture.fail_localized_dictionary = True
        try:
            fallback = browser_request(driver, path + "/execute/async", {
                "script": "const done=arguments[0]; import('./js/i18n.js?test-fallback')"
                          ".then(module => done(module.t('app_loading')), error => done(error.message))",
                "args": [],
            })
            assert fallback == "Loading…", fallback
        finally:
            BrowserFixture.fail_localized_dictionary = False
        assert not any(url.endswith("/events") or url.endswith("/auth/login") for url in BrowserFixture.calls)
        assert run("return document.querySelector('.row-actions button.btn-danger').title === 'Annulla download'")
        screenshot("amule-transfers-fixture.png")
        for index in range(2, 102):
            BrowserFixture.queue.append({**BrowserFixture.queue[0], "hash": f"{index:032x}",
                                         "name": f"Elemento di prova {index}",
                                         "status": "completed" if index == 100 else "downloading"})
        def add_link(value):
            run("const input=document.querySelector('#amule-link'); input.value=" + json.dumps(value) +
                "; input.dispatchEvent(new Event('input',{bubbles:true})); input.form.requestSubmit()")

        link = "ed2k://|file|Demo%20AICH|9023306514|" + "2" * 32 + "|h=" + "A" * 32 + "|/"
        add_link("ed2k://|file|invalido|123|hash|/")
        assert run("return document.querySelector('#amule-link-message').textContent.includes('non valido')")
        assert not any(action == "downloads" for action, _ in BrowserFixture.actions)
        BrowserFixture.link_reply = (409, {"error": "storage_protection_active"})
        add_link(link)
        eventually(lambda: run("return document.querySelector('#amule-link-message').textContent.includes('protezione del volume')"))
        assert run("return document.querySelector('#amule-link').value") == link
        BrowserFixture.link_reply = (207, {"results": [{"ok": False, "error": {"code": "already_shared"}}]})
        add_link(link)
        eventually(lambda: run("return document.querySelector('#amule-link-message').textContent === 'File già presente in Condivisi.'"))
        assert run("return document.querySelector('#amule-link').value") == link
        BrowserFixture.link_reply = (202, {"results": [{"ok": True}]})
        add_link(link)
        eventually(lambda: ("downloads", {"links": [link]}) in BrowserFixture.actions)
        eventually(lambda: run("return document.querySelector('#amule-link').value === '' && "
                               "!!document.querySelector('#amule-link-message').textContent"))
        assert sum(action == "downloads" for action, _ in BrowserFixture.actions) == 3
        eventually(lambda: run("return Boolean(document.querySelector('.revival-pagination'))"))
        run("document.querySelector('.revival-pagination button:last-child').click()")
        eventually(lambda: 100 in BrowserFixture.download_offsets)
        eventually(lambda: run("return document.body.innerText.includes('Elemento di prova 101')"))
        run("document.querySelector('.row-actions button[title=Ferma]').click()")
        eventually(lambda: ("downloads-patch", {"action": "stop"}) in BrowserFixture.actions)
        run("document.querySelector('.row-actions button[title=\"Annulla download\"]').click()")
        eventually(lambda: run("return document.querySelector('.modal-msg')?.textContent === "
                               "'Annullare il download di “Elemento di prova 101”? I dati parziali verranno eliminati.'"))
        run("document.querySelector('.modal-actions button:first-child').click()")
        assert not any(action == "downloads-delete" for action, _ in BrowserFixture.actions)
        assert run("return document.body.innerText.includes('Elemento di prova 101')")
        run("document.querySelector('.name span[title=\"Elemento di prova 101\"]').click()")
        eventually(lambda: run("return Boolean(document.querySelector('.detail-actions button.btn-danger'))"))
        run("document.querySelector('.detail-actions button.btn-danger').click()")
        eventually(lambda: run("return Boolean(document.querySelector('.modal-msg'))"))
        run("document.querySelector('.modal-actions button.btn-primary').click()")
        eventually(lambda: ("downloads-delete", f"{101:032x}") in BrowserFixture.actions)
        eventually(lambda: run("return !document.body.innerText.includes('Elemento di prova 101')"))
        assert len(BrowserFixture.queue) == 100
        assert any(item["status"] == "completed" and item["hash"] == f"{100:032x}" for item in BrowserFixture.queue)
        eventually(lambda: run("return Boolean(document.querySelector('.row-actions button[title=\"Rimuovi dalla lista\"]'))"))
        assert run("return !document.querySelector('.row-actions button[title=\"Rimuovi dalla lista\"]')"
                   ".parentElement.querySelector('.btn-danger')")
        reads = BrowserFixture.calls.count("/amule/api/v1/status")
        run("Object.defineProperty(document,'hidden',{value:true,configurable:true});"
            "document.dispatchEvent(new Event('visibilitychange'));")
        time.sleep(15.1)
        assert BrowserFixture.calls.count("/amule/api/v1/status") == reads
        run("delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));")
        eventually(lambda: BrowserFixture.calls.count("/amule/api/v1/status") > reads)
        run("document.querySelector('.revival-nav a[href=\"#/search\"]').click()")
        eventually(lambda: run("return document.querySelector('.revival-nav a[aria-current=page]').textContent.includes('Ricerca')"))
        eventually(lambda: run("return Boolean(document.querySelector('.search-form'))"))
        browser_request(driver, path + "/window/rect", {"width": 475, "height": 780})
        assert run("return document.documentElement.scrollWidth <= window.innerWidth")
        screenshot("amule-search-mobile-fixture.png")
        BrowserFixture.fail_native_once.add("clients")
        run("document.querySelector('.revival-nav a[href=\"#/clients\"]').click()")
        eventually(lambda: run("return document.body.innerText.includes('Elenco peer temporaneamente indisponibile')"))
        assert run("return !document.querySelector('.revival-view .tab-badge')")
        BrowserFixture.fail_native_once.add("servers")
        run("document.querySelector('.revival-nav a[href=\"#/networks\"]').click()")
        eventually(lambda: run("return document.body.innerText.includes('Elenco server temporaneamente indisponibile')"))
        eventually(lambda: run("return document.querySelector('.revival-connectivity')?.textContent.includes('In ascolto')"))
        assert run("return document.querySelector('.revival-connectivity').textContent.includes('Non verificata')")
        assert BrowserFixture.engine_reads.count("ports") == 1
        run("document.querySelector('.revival-connectivity button').click()")
        eventually(lambda: BrowserFixture.engine_reads.count("ports") == 2)
        assert "status" not in BrowserFixture.engine_reads
        BrowserFixture.ports_supported = False
        eventually(lambda: run("return !document.querySelector('.revival-connectivity button').disabled"))
        run("document.querySelector('.revival-connectivity button').click()")
        eventually(lambda: BrowserFixture.engine_reads[-2:] == ["ports", "status"])
        BrowserFixture.engine.update(running=True, payload_mounts="separate")
        run("document.querySelector('.revival-nav a[href=\"/#settings/amule\"]').click()")
        eventually(lambda: run("return location.hash === '#settings/amule' && document.body.innerText.includes('Completati e condivisi eD2k')"))
        eventually(lambda: run("return document.querySelector('#settings-fields').innerText.includes('mount distinti')"))
        BrowserFixture.engine.update(payload_mounts="shared")
        run("document.querySelector('#settings-reload').click()")
        eventually(lambda: run("return document.querySelector('#settings-fields').innerText.includes('rinomina il file sul posto')"))
        BrowserFixture.engine.update(running=False, payload_mounts="unknown")
        run("document.querySelector('#settings-reload').click()")
        eventually(lambda: run("return document.querySelector('#settings-fields small[id$=\"-mounts\"]').hidden"))
        BrowserFixture.supports_cancel_partial = False
        deletes = sum(action == "downloads-delete" for action, _ in BrowserFixture.actions)
        browser_request(driver, path + "/url", {"url": base + "/amule/"})
        eventually(lambda: run("return Boolean(document.querySelector('.row-actions button[title=Ferma]'))"))
        assert run("return !document.querySelector('.row-actions button.btn-danger')")
        run("document.querySelector('.name span[title=\"Debian ARM Archive.iso\"]').click()")
        eventually(lambda: run("return Boolean(document.querySelector('.detail-actions button'))"))
        assert run("return !document.querySelector('.detail-actions button.btn-danger') && "
                   "[...document.querySelectorAll('.detail-actions button')].some(button => button.textContent.includes('Ferma'))")
        assert sum(action == "downloads-delete" for action, _ in BrowserFixture.actions) == deletes
        BrowserFixture.asset_revision = "a" * 64
        BrowserFixture.unavailable_assets.add("js/app.js")
        try:
            browser_request(driver, path + "/url", {"url": base + "/amule/?asset-failure"})
            eventually(lambda: run("return document.querySelector('#amule-start-status')?.textContent === "
                                   "'Impossibile caricare aMule.' && "
                                   "document.querySelector('#app .placeholder-error a').textContent === 'Ricarica'"))
        finally:
            BrowserFixture.unavailable_assets.clear()
        BrowserFixture.english_dictionary_release = threading.Event()
        try:
            run("document.querySelector('#app .placeholder-error a').click()")
            eventually(lambda: run("return Boolean(document.querySelector('.row-actions button[title=Ferma]'))"),
                       timeout=9)
            assert not BrowserFixture.english_dictionary_release.is_set()
        finally:
            BrowserFixture.english_dictionary_release.set()
            BrowserFixture.english_dictionary_release = None
        BrowserFixture.unavailable_assets.add("js/views/shared.js")
        try:
            run("document.querySelector('.revival-nav a[href=\"#/shared\"]').click()")
            eventually(lambda: run("return document.querySelector('.revival-view .placeholder-error button')"
                                   "?.textContent === 'Ricarica'"))
        finally:
            BrowserFixture.unavailable_assets.clear()
        run("document.querySelector('.revival-view .placeholder-error button').click()")
        eventually(lambda: run("return document.querySelector('.revival-nav [aria-current=page]')"
                               "?.getAttribute('href') === '#/shared' && "
                               "Boolean(document.querySelector('.revival-view .placeholder-info'))"))
    finally:
        browser_request(driver, path, method="DELETE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    BrowserFixture.packaged_assets = args.assets.resolve(strict=True)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temporary, ThreadingHTTPServer(("127.0.0.1", 0), BrowserFixture) as server:
        BrowserFixture.public = Path(temporary)
        dashboard["build_public"](BrowserFixture.public, packages=True, media=True)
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
                exercise(driver, f"http://127.0.0.1:{server.server_port}", args.screenshots)
            finally:
                process.terminate()
                server.shutdown()
    print("PASS Firefox: package discovery, service controls, eD2k add, confirmed single download cancellation, "
          "completed rows preserved, search, shared settings and recovery from stalled or missing web assets")


if __name__ == "__main__":
    main()
