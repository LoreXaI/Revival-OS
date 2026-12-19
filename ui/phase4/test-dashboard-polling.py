#!/usr/bin/env python3
"""Verify dashboard polling and role transitions in Firefox with a controlled browser clock."""

import argparse
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import runpy
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE / "test-settings.py"))
browser_request = helpers["browser_request"]
eventually = helpers["eventually"]

CLOCK = b"""
(() => {
  let now = 0;
  let nextTimer = 0;
  const timers = new Map();
  const starts = [];
  const replies = [];
  let ignoreNextAbort = false;
  window.setTimeout = (callback, delay = 0, ...args) => {
    timers.set(++nextTimer, {at: now + delay, callback: () => callback(...args)});
    return nextTimer;
  };
  window.clearTimeout = id => timers.delete(id);
  Object.defineProperty(performance, "now", {value: () => now});
  AbortSignal.timeout = delay => {
    const timer = new AbortController();
    setTimeout(() => timer.abort(new DOMException("Test timeout", "TimeoutError")), delay);
    return timer.signal;
  };
  const fetchResponse = window.fetch;
  window.fetch = async (path, options) => {
    if (path !== "/api/telemetry") return fetchResponse(path, options);
    starts.push(now);
    const request = starts.length;
    options.signal.addEventListener("abort", () => {
      sessionStorage.setItem("test-telemetry-abort", String(request));
    }, {once: true});
    if (ignoreNextAbort) {
      ignoreNextAbort = false;
      options = {...options, signal: undefined};
    }
    const response = await fetchResponse(path, options);
    replies.push(now);
    return response;
  };
  window.testClock = {
    starts, replies,
    ignoreNextAbort: () => { ignoreNextAbort = true; },
    advance(milliseconds) {
      now += milliseconds;
      const due = [...timers].filter(([, timer]) => timer.at <= now).sort((a, b) => a[1].at - b[1].at);
      for (const [id, timer] of due) {
        if (timers.delete(id)) timer.callback();
      }
    },
  };
})();
"""


SettingsFixture = helpers["Fixture"]


class Fixture(SettingsFixture):
    def log_message(self, *_):
        pass

    def do_GET(self):
        request = urlsplit(self.path)
        path = request.path
        server = self.server
        if path == "/":
            index = (server.public / "index.html").read_bytes()
            return self.write(200, index.replace(b"</head>", b'<script src="/polling-clock.js"></script></head>'),
                              "text/html")
        if path == "/polling-clock.js":
            return self.write(200, CLOCK, "text/javascript")
        if not path.startswith("/api/"):
            asset = server.public / path.lstrip("/")
            content_types = {".css": "text/css", ".html": "text/html", ".js": "text/javascript"}
            if asset.parent == server.public and asset.is_file() and asset.suffix in content_types:
                return self.write(200, asset.read_bytes(), content_types[asset.suffix])
            return self.write(404, {})
        server.requests.append(path)
        if path == "/api/session":
            if server.session_gate:
                assert server.session_gate.wait(12), "Fixture session gate timed out"
            if server.role in ("certificate", "certificate-admin"):
                return self.write(404, {})
            return self.write(200, {"authenticated": True, "username": server.username,
                                    "administrator": server.role == "administrator"})
        if path == "/api/admin":
            if server.role == "certificate":
                return self.write(403, {"result": "denied"})
            if server.admin_unavailable:
                return self.write(503, {})
        if path == "/api/files" and server.file_gate:
            assert server.file_gate.wait(12), "Fixture files gate timed out"
        if path == "/api/telemetry":
            server.telemetry_queries.append(request.query)
            if request.query == "workload=1" and server.workload_error:
                return self.write(server.workload_error, {})
            if server.telemetry_gate:
                assert server.telemetry_gate.wait(12), "Fixture telemetry gate timed out"
            if server.telemetry_error:
                return self.write(server.telemetry_error, {})
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass


def exercise(driver, fixture):
    fixture.telemetry_queries = []
    fixture.workload_error = None
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "moz:firefoxOptions": {"args": ["-headless"], "prefs": {"network.proxy.type": 0}},
    }}})["sessionId"]
    path = f"/session/{session}"
    url = f"http://127.0.0.1:{fixture.server_port}/"

    def navigate(destination):
        browser_request(driver, path + "/url", {"url": url + destination})

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    def advance(milliseconds):
        run(f"testClock.advance({milliseconds})")

    def wait_refresh(count, state="online"):
        eventually(lambda: fixture.requests.count("/api/telemetry") == count and run(
            "return document.querySelector('#telemetry-refresh')?.getAttribute('aria-disabled') === 'false' && "
            f"document.querySelector('#connection-state')?.dataset.state === '{state}'"))

    def ready():
        return run("return document.querySelector('#telemetry-refresh')?.getAttribute('aria-disabled') === 'false'")

    def show_tab(visible):
        run(("delete document.hidden;" if visible else
             "Object.defineProperty(document, 'hidden', {configurable: true, value: true});") +
            "document.dispatchEvent(new Event('visibilitychange'))")

    def text(selector):
        return run(f"return document.querySelector('{selector}').textContent")

    def apps_root():
        return run("return document.querySelector('#apps-root')?.textContent")

    try:
        fixture.session_gate = threading.Event()
        navigate("login.html")
        run("sessionStorage.setItem('revival.native-session', 'admin:admin')")
        navigate("")
        eventually(lambda: fixture.requests == ["/api/session"])
        advance(0)
        assert fixture.requests == ["/api/session"]
        fixture.session_gate.set()
        eventually(ready)
        advance(0)
        wait_refresh(1)
        assert fixture.requests[:3] == ["/api/session", "/api/admin", "/api/telemetry"]
        for count in range(2, 6):
            advance(14_999)
            assert fixture.requests.count("/api/telemetry") == count - 1
            advance(1)
            wait_refresh(count)
        assert run("return testClock.starts") == [0, 15_000, 30_000, 45_000, 60_000]

        show_tab(False)
        advance(60_000)
        assert fixture.requests.count("/api/telemetry") == 5
        show_tab(True)
        eventually(ready)
        advance(0)
        wait_refresh(6)
        waiting = "In attesa di un secondo campione"
        assert text("#summary dd") == waiting  # Long browser pause even though NAS uptime advanced just 5 s.

        fixture.telemetry_error = 503
        advance(15_000)
        wait_refresh(7, "stale")
        advance(29_999)
        assert fixture.requests.count("/api/telemetry") == 7
        advance(1)
        wait_refresh(8, "stale")
        advance(59_999)
        assert fixture.requests.count("/api/telemetry") == 8
        fixture.telemetry_error = None
        advance(1)
        wait_refresh(9)
        assert text("#summary dd") == waiting
        advance(15_000)
        wait_refresh(10)
        assert text("#summary dd") == "70 % su 5 s"

        fixture.telemetry_gate = threading.Event()
        run("const refresh = document.querySelector('#telemetry-refresh'); refresh.click(); refresh.click();")
        eventually(lambda: fixture.requests.count("/api/telemetry") == 11)
        advance(6_999)
        assert not ready()
        advance(1)
        wait_refresh(11, "stale")
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None

        fixture.telemetry_gate = threading.Event()
        run("testClock.ignoreNextAbort(); document.querySelector('#telemetry-refresh').click();")
        eventually(lambda: fixture.requests.count("/api/telemetry") == 12)
        run("location.hash = 'logs'")
        eventually(lambda: run("return document.querySelector('#logs')?.hidden === false"))
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None
        eventually(lambda: run("return testClock.replies.length === 11"))
        assert run("return document.querySelector('#connection-state').dataset.state === 'stale'")
        advance(120_000)
        assert fixture.requests.count("/api/telemetry") == 12

        run("location.hash = 'overview'")
        eventually(ready)
        fixture.telemetry_gate = threading.Event()
        advance(0)
        eventually(lambda: fixture.requests.count("/api/telemetry") == 13)
        fixture.username = "other"
        run("window.dispatchEvent(new Event('revival-session-check'))")
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#overview'"))
        assert run("return sessionStorage.getItem('test-telemetry-abort') === '13'")
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None
        assert fixture.requests.count("/api/telemetry") == 13

        fixture.role = "files"
        fixture.username = "reader"
        fixture.requests.clear()
        run("sessionStorage.setItem('revival.native-session', 'files:reader')")
        navigate("#overview")
        eventually(lambda: fixture.requests.count("/api/files") == 1 and
                   run("return document.querySelector('#files')?.hidden === false"))
        advance(120_000)
        assert fixture.requests == ["/api/session", "/api/files"]

        fixture.file_gate = threading.Event()
        fixture.session_gate = threading.Event()
        run("document.querySelector('#files-reload').click()")
        eventually(lambda: fixture.requests.count("/api/files") == 2)
        run("window.dispatchEvent(new Event('revival-session-check'))")
        eventually(lambda: fixture.requests.count("/api/session") == 2)
        fixture.file_gate.set()
        fixture.file_gate = None
        assert run("return document.querySelector('#files-status').textContent === 'Lettura delle condivisioni…'")
        fixture.session_gate.set()
        fixture.session_gate = None
        eventually(lambda: run("return document.querySelector('#files-status').textContent === "
                               "'Nessuna condivisione accessibile.'"))
        assert fixture.requests.count("/api/files") == 2
        assert "/api/telemetry" not in fixture.requests

        fixture.role = "certificate"
        fixture.requests.clear()
        navigate("?certificate=1#overview")
        eventually(ready)
        advance(0)
        wait_refresh(1)
        assert fixture.requests == ["/api/session", "/api/admin", "/api/telemetry"]
        assert run("return document.querySelector('#native-session-actions').hidden")
        SettingsFixture.telemetry_override = {"raid": [
            {"name": "md0", "level": "raid1", "state": "active", "members": 2, "degraded": 1,
             "sync_action": "recover"},
        ]}
        try:
            for route in ("storage", "storage/disks"):
                run(f"location.hash = '{route}'")
                eventually(lambda: run(f"return location.hash === '#{route}' && !document.querySelector('#storage').hidden"))
                advance(30_000)
                assert "/api/storage-layout" not in fixture.requests
                assert run("return document.querySelector('#raid-open-recovery').hidden")
        finally:
            SettingsFixture.telemetry_override = {}

        fixture.role = "certificate-admin"
        fixture.requests.clear()
        navigate("?certificate-owner=1#services/sftp")
        eventually(lambda: "/api/remote" in fixture.requests)
        assert run("return document.title === 'SFTP amministrativo · Revival OS' && "
                   "document.querySelector('#view-nav a[href=\"#services/media\"]').hidden && "
                   "document.querySelector('#view-nav a[href=\"#network-view/https\"]').hidden")
        assert "/api/sftp-data" not in fixture.requests

        fixture.role = "administrator"
        fixture.username = "admin"
        fixture.admin_unavailable = True
        fixture.requests.clear()
        run("sessionStorage.setItem('revival.native-session', 'admin:admin')")
        navigate("?admin-retry=1#accounts")
        eventually(lambda: run("return document.querySelector('#session-check-message').textContent.includes('Nuovo tentativo')"))
        assert fixture.requests == ["/api/session", "/api/admin"]
        fixture.admin_unavailable = False
        advance(15_000)
        eventually(lambda: "/api/accounts" in fixture.requests)
        assert fixture.requests.count("/api/admin") == 2 and "/api/telemetry" not in fixture.requests

        fixture.requests.clear()
        fixture.telemetry_queries.clear()
        SettingsFixture.telemetry_override = {
            "uptime_seconds": 500,
            "storage_workload": {"schema": 1, "uptime_s": 170, "signal": "maintenance",
                                 "md_action": "check", "md_speed_kib_s": 64},
        }
        navigate("?maintenance-cached=1#storage/maintenance")
        eventually(lambda: "/api/admin" in fixture.requests and ready())
        advance(0)
        wait_refresh(1)
        assert "64 KiB/s" in text("#maintenance-workload")
        fixture.workload_error = 503
        advance(15_000)
        wait_refresh(2, "stale")
        assert "Campione scaduto" in text("#maintenance-workload")
        assert "KiB/s" not in text("#maintenance-workload")
        assert fixture.telemetry_queries == ["workload=1", "workload=1"]
        SettingsFixture.telemetry_override = {}

        for error in (400, 403, 401):
            fixture.requests.clear()
            fixture.telemetry_queries.clear()
            fixture.workload_error = error
            navigate(f"?maintenance-gateway={error}#storage/maintenance")
            eventually(lambda: "/api/admin" in fixture.requests and ready())
            advance(0)
            if error == 400:
                wait_refresh(2)
                assert "Verifica RAID" in text("#maintenance-status")
                assert "non disponibile" in text("#maintenance-workload")
                advance(15_000)
                wait_refresh(3)
                assert fixture.telemetry_queries == ["workload=1", "", ""]
            elif error == 403:
                wait_refresh(1, "stale")
                assert fixture.telemetry_queries == ["workload=1"]
            else:
                eventually(lambda: fixture.requests.count("/api/session") >= 2)
                assert fixture.telemetry_queries == ["workload=1"]
        fixture.workload_error = None
        fixture.telemetry_error = 503
        for route, status, message in (
            ("maintenance", "#maintenance-status", "Stato della manutenzione non disponibile"),
            ("events", "#storage-event-window", "Registro non disponibile"),
        ):
            fixture.requests.clear()
            navigate(f"?storage-unavailable={route}#storage/{route}")
            eventually(lambda: "/api/admin" in fixture.requests and ready())
            advance(0)
            wait_refresh(1, "stale")
            assert run(f"const status = document.querySelector('{status}'); "
                       f"return !status.closest('[hidden]') && status.textContent === '{message}'")
            if route == "maintenance":
                assert run("return !document.querySelector('#maintenance-settings').hidden")

        fixture.requests.clear()
        navigate("?storage-backoff=1#overview")
        eventually(ready)
        advance(0)
        wait_refresh(1, "stale")
        run("location.hash = 'storage/maintenance'")
        eventually(lambda: run("return document.querySelector('#maintenance-settings')?.closest('[hidden]') === null"))
        run("location.hash = 'storage/events'")
        eventually(lambda: run("const status = document.querySelector('#storage-event-window'); "
                               "return !status.closest('[hidden]') && status.textContent === 'Registro non disponibile'"))
        assert fixture.requests.count("/api/telemetry") == 1

        fixture.requests.clear()
        fixture.telemetry_error = 401
        navigate("?apps-telemetry-refused=1#apps")
        eventually(lambda: run("return document.querySelector('#apps-system-message')?.textContent.includes('Riprova')"))
        eventually(lambda: fixture.requests.count("/api/session") >= 2)
        assert fixture.requests.count("/api/telemetry") == 1
        fixture.telemetry_error = None
        run("document.querySelector('#apps-system-refresh').click()")
        eventually(lambda: apps_root() == "Sola lettura · noload")
        assert fixture.requests.count("/api/telemetry") == 2

        fixture.requests.clear()
        SettingsFixture.telemetry_override = {"mounts": [None, {"name": "/", "journal_replay_disabled": True}]}
        navigate("?apps=1#apps")
        eventually(lambda: apps_root() == "Stato non rilevato")
        assert fixture.requests.count("/api/telemetry") == 1
        eventually(lambda: "/api/system-update" in fixture.requests)
        advance(60_000)
        assert fixture.requests.count("/api/telemetry") == 1

        fixture.telemetry_error = 503
        run("document.querySelector('#apps-system-refresh').click()")
        eventually(lambda: run("return document.querySelector('#apps-system-message').textContent.includes('Ultimi dati')"))
        assert apps_root() == "Stato non rilevato" and fixture.requests.count("/api/telemetry") == 2
        fixture.telemetry_error = None

        SettingsFixture.telemetry_override = {"mounts": [{"name": "/", "readonly": "false"}]}
        fixture.telemetry_gate = threading.Event()
        run("const reload = document.querySelector('#apps-system-refresh'); reload.click(); reload.click()")
        eventually(lambda: fixture.requests.count("/api/telemetry") == 3)
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None
        eventually(lambda: run("return document.querySelector('#apps-system-message').hidden"))
        assert apps_root() == "Stato non rilevato" and fixture.requests.count("/api/telemetry") == 3

        SettingsFixture.telemetry_override = {"mounts": [{"name": "/", "readonly": False, "journal_replay_disabled": "true"}]}
        fixture.telemetry_gate = threading.Event()
        run("testClock.ignoreNextAbort(); document.querySelector('#apps-system-refresh').click()")
        eventually(lambda: fixture.requests.count("/api/telemetry") == 4)
        run("location.hash = 'logs'")
        eventually(lambda: run("return document.querySelector('#logs')?.hidden === false"))
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None
        eventually(lambda: run("return testClock.replies.length === 4"))
        assert apps_root() == "Stato non rilevato"
        advance(60_000)
        assert fixture.requests.count("/api/telemetry") == 4
        run("location.hash = 'apps'")
        eventually(lambda: apps_root() == "Lettura e scrittura")
        assert fixture.requests.count("/api/telemetry") == 5

        fixture.telemetry_gate = threading.Event()
        run("document.querySelector('#apps-system-refresh').click()")
        eventually(lambda: fixture.requests.count("/api/telemetry") == 6)
        show_tab(False)
        eventually(lambda: run("return sessionStorage.getItem('test-telemetry-abort') === '6'"))
        fixture.telemetry_gate.set()
        fixture.telemetry_gate = None
        advance(60_000)
        assert fixture.requests.count("/api/telemetry") == 6
        show_tab(True)
        eventually(lambda: fixture.requests.count("/api/telemetry") == 7 and
                   run("return document.querySelector('#apps-system-message').hidden"))

        SettingsFixture.telemetry_override = {}
        fixture.requests.clear()
        navigate("?apps-cached=1#overview")
        eventually(ready)
        advance(0)
        wait_refresh(1)
        run("location.hash = 'apps'")
        eventually(lambda: apps_root() == "Sola lettura · noload")
        assert fixture.requests.count("/api/telemetry") == 1

        SettingsFixture.update["phase"] = "trial"
        run("location.hash = 'logs'")
        eventually(lambda: run("return document.querySelector('#logs')?.hidden === false"))
        run("location.hash = 'apps'")
        eventually(lambda: run("return document.querySelector('#system-update-status').textContent.includes('Nuova root avviata')"))
        SettingsFixture.update["phase"] = "installed"
        SettingsFixture.telemetry_override = {"release": "test-nuova-root"}
        advance(2000)
        eventually(lambda: run("return document.querySelector('#apps-release').textContent === 'Revival OS test-nuova-root'"))
        assert fixture.requests.count("/api/telemetry") == 2
        advance(60_000)
        assert fixture.requests.count("/api/telemetry") == 2
        SettingsFixture.update["phase"] = "empty"
        SettingsFixture.telemetry_override = {}

        fixture.requests.clear()
        navigate("?metrics=1#overview")
        eventually(ready)

        def sample(delay, uptime, busy, total, state="healthy", action="idle", age=30, **override):
            SettingsFixture.telemetry_override = {
                "uptime_seconds": uptime,
                "cpu": {"busy_ticks": busy, "total_ticks": total},
                "storage_health": {"schema": 1, "uptime_seconds": uptime - age,
                                   "raid": {"state": state, "sync_action": action, "degraded": int(state == "degraded")}},
                **override,
            }
            count = fixture.requests.count("/api/telemetry")
            advance(delay)
            wait_refresh(count + 1)

        def ports(step):
            return [{"name": f"eth{i}", "state": "up", "rx_bytes": (1 + i) * 15360 * step, "tx_bytes": 0}
                    for i in range(2)]

        raid = "#volume-overview .volume-facts div:last-child dd"
        swap = "#resources dl div:last-child dd"
        sample(0, 1000, 700, 1000, network=ports(0))
        assert text("#summary dd") == waiting
        assert text(raid) == "Regolare · 30 s fa"
        run("const summary = document.querySelector('#resources summary'); summary.focus(); summary.click()")
        assert text("#resources dd") == "1 min 0,19 · 5 min 0,16 · 15 min 0,12"
        assert text("#resources dl div:nth-child(2) dd") == "236 MiB su 506 MiB"
        assert text(swap) == "Dato non disponibile"
        sample(15_000, 1015, 1750, 2500, "busy", "check", network=ports(1)[::-1],
               memory={"swap_total_bytes": 0, "swap_free_bytes": 0})
        assert text("#summary dd") == "70 % su 15 s"
        assert text(raid) == "Verifica in corso · 30 s fa"
        assert text(swap) == "Assente"
        assert run("return document.activeElement.matches('#resources[open] summary')")
        assert text("#overview-traffic") == "Ricezione 3 KiB/s · Invio 0 KiB/s"
        run("location.hash = 'network-view'")
        eventually(lambda: run("return !document.querySelector('#network-view').hidden"))
        assert text("#network-period") == "Velocità Ethernet su 15 s"
        assert run("return Array.from(document.querySelectorAll('#network tbody td:nth-child(3), "
                   "#network tbody td:nth-child(4)'), cell => cell.textContent)") == [
                       "1 KiB/s", "0 KiB/s", "2 KiB/s", "0 KiB/s"]
        run("location.hash = 'overview'")
        eventually(lambda: run("return !document.querySelector('#overview').hidden"))
        show_tab(False)
        advance(600_000)
        assert fixture.requests.count("/api/telemetry") == 2
        show_tab(True)
        eventually(ready)
        sample(0, 1615, 16750, 62500, age=600, memory={"swap_total_bytes": 1048576, "swap_free_bytes": 2 * 1048576})
        assert text("#summary dd") == waiting
        assert text(raid) == "Ultima rilevazione · Regolare · 10 min fa"
        assert text(swap) == "Dato non disponibile"
        sample(15_000, 1630, 16750, 64000, "busy", "resync",
               memory={"swap_total_bytes": 4 * 1048576, "swap_free_bytes": 3 * 1048576})
        assert text("#summary dd") == "0 % su 15 s"
        assert text(raid) == "Risincronizzazione · 30 s fa"
        assert text(swap) == "1 MiB usati su 4 MiB"
        run("location.hash = 'hardware'")
        eventually(lambda: run("return !document.querySelector('#hardware').hidden"))
        assert text("#hardware-cpu") == "0 % su 15 s"
        sample(15_000, 1661, 18000, 66500)
        assert text("#hardware-cpu") == waiting
        run("location.hash = 'overview'")
        eventually(lambda: run("return !document.querySelector('#overview').hidden"))
        sample(15_000, 1676, 0, 0, "degraded", "recover", 330)
        assert text("#summary dd") == waiting
        assert text(raid) == "Degradato · Ricostruzione · 5 min fa"
        sample(31_000, 1706, 2100, 3000, "busy", "unknown", 331)
        assert text("#summary dd") == "70 % su 30 s"
        assert text(raid) == "Ultima rilevazione · Operazione in corso · 5 min fa"
        sample(31_001, 1721, 3150, 4500, "unmanaged", "check", -1)
        assert text("#summary dd") == waiting
        assert text(raid) == "Array non gestito · Età sconosciuta"
        for health in (None, {"schema": 2, "raid": {"state": "healthy"}}):
            sample(15_000, 1736, 4200, 6000, storage_health=health)
            assert text(raid) == "Dato non disponibile · Età sconosciuta"
            assert text("#volume-overview span") == "Spazio usato 25 %"
        SettingsFixture.telemetry_override = {}

        fixture.requests.clear()
        navigate("?downloads=1#services/torrents")
        eventually(lambda: run("return document.querySelector('#torrents-service')?.dataset.state === 'online'"))
        assert "/api/telemetry" not in fixture.requests
        show_tab(False)
        requests = fixture.requests.copy()
        advance(120_000)
        assert fixture.requests == requests

        SettingsFixture.layout_unavailable_once = True
        SettingsFixture.layout["boot_recovery"] = [{
            "volume": "primary", "name": "Volume dati principale", "active": False,
            "phase": "missing", "message": "Membro assente o non identificato.",
        }]
        try:
            fixture.requests.clear()
            navigate("?recovery=1#storage")
            eventually(ready)
            advance(0)
            eventually(lambda: fixture.requests.count("/api/storage-layout") == 1 and
                       run("return !document.querySelector('#raid-recovery-freshness').hidden"))
            advance(15_000)
            wait_refresh(2)
            assert fixture.requests.count("/api/storage-layout") == 1
            advance(15_001)
            wait_refresh(3)
            eventually(lambda: fixture.requests.count("/api/storage-layout") == 2 and
                       "Membro assente" in text("#raid-recovery-list"))
            show_tab(False)
            requests = fixture.requests.copy()
            advance(120_000)
            assert fixture.requests == requests
        finally:
            SettingsFixture.layout.pop("boot_recovery", None)
            SettingsFixture.layout_unavailable_once = False
    finally:
        for gate in (fixture.session_gate, fixture.telemetry_gate, fixture.file_gate):
            if gate:
                gate.set()
        browser_request(driver, path, method="DELETE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", type=Path, help="directory with prepared or extracted dashboard assets")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="revival-polling-") as directory:
        public = args.public or Path(directory)
        if not args.public:
            mask = os.umask(0o077)
            try:
                helpers["build_public"](public, packages=True, media=True)
            finally:
                os.umask(mask)
            assert all(asset.stat().st_mode & 0o777 == 0o644 for asset in public.iterdir())
        with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as fixture:
            fixture.public = public
            fixture.role = "administrator"
            fixture.username = "admin"
            fixture.requests = []
            fixture.session_gate = fixture.telemetry_gate = fixture.file_gate = None
            fixture.telemetry_error = None
            fixture.admin_unavailable = False
            threading.Thread(target=fixture.serve_forever, daemon=True).start()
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
                    exercise(driver, fixture)
                finally:
                    process.terminate()
                    fixture.shutdown()
    print("PASS Firefox telemetry cadence, backoff, timeout, hidden views, delayed reads and session roles")


if __name__ == "__main__":
    main()
