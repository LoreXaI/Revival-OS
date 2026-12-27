#!/usr/bin/env python3
"""Check the native login controls in Firefox against the typed session contract."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import threading
from urllib.parse import parse_qs, urlsplit

from dashboard_assets import build_public

HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE / "test-settings.py"))
browser_request = helpers["browser_request"]
eventually = helpers["eventually"]
ASSETS = helpers["ASSETS"]


class Fixture(BaseHTTPRequestHandler):
    public = None
    password = "admin"
    actions = []
    session_valid = True
    session_unavailable = False
    session_user = "admin"
    session_admin = True
    session_reads = 0
    session_gate = None
    login_status = None

    def log_message(self, *_):
        pass

    def reply(self, value, status=200, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, media_type = ASSETS[path]
            self.send_response(200)
            self.send_header("Content-Type", media_type)
            self.end_headers()
            self.wfile.write((self.public / name).read_bytes())
        elif path == "/api/session":
            type(self).session_reads += 1
            gate = self.session_gate
            if gate:
                assert gate.wait(10), "Fixture session gate timed out"
            if self.session_unavailable:
                return self.reply({}, 503)
            authenticated = self.session_valid and self.headers.get("Cookie") == "__Host-fixture=session"
            self.reply({"authenticated": authenticated, "username": self.session_user,
                        "default_password": type(self).password == "admin", "administrator": self.session_admin})
        else:
            self.reply({}, 404)

    def do_POST(self):
        request = urlsplit(self.path)
        assert request.path == "/api/session"
        assert self.headers.get("Content-Type") == "application/json"
        assert self.headers.get("X-Revival-Admin") == "1"
        assert self.headers.get("Origin") == f"https://127.0.0.1:{self.server.server_port}"
        action = parse_qs(request.query)["action"][0]
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.actions.append(action)
        cookie = "; Path=/; Secure; HttpOnly; SameSite=Strict"
        if action == "login":
            if self.login_status:
                return self.reply({}, self.login_status)
            if body != {"username": "admin", "password": type(self).password}:
                return self.reply({}, 401)
            type(self).session_valid = True
            return self.reply({"authenticated": True, "username": "admin", "administrator": True},
                              cookie="__Host-fixture=session" + cookie)
        assert self.headers.get("Cookie") == "__Host-fixture=session"
        if action == "password":
            assert set(body) == {"current_password", "new_password"}
            assert body["current_password"] == type(self).password
            type(self).password = body["new_password"]
        else:
            assert action == "logout" and body == {}
        self.reply({"authenticated": False}, cookie="__Host-fixture=; Max-Age=0" + cookie)


def exercise(driver, url):
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "acceptInsecureCerts": True,
        "moz:firefoxOptions": {"args": ["-headless"], "prefs": {"network.proxy.type": 0}},
    }}})["sessionId"]
    path = f"/session/{session}"

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    def login(password):
        eventually(lambda: run("return document.querySelector('#login-fields')?.disabled === false"))
        run("const f = document.querySelector('#login-form'); f.elements.username.value = 'admin';"
            f"f.elements.password.value = {json.dumps(password)}; f.requestSubmit()")

    def navigate(fragment):
        browser_request(driver, path + "/url", {"url": url + "/" + fragment})

    def assert_access_check():
        assert run("""return !document.querySelector('.shell').checkVisibility({visibilityProperty: true}) &&
            document.querySelector('#session-check').checkVisibility() &&
            document.elementFromPoint(innerWidth / 2, innerHeight / 2).closest('#session-check') !== null
        """), "The dashboard is visible while the session check is pending"

    def while_session_pending(start):
        reads = Fixture.session_reads
        gate = Fixture.session_gate = threading.Event()
        try:
            start()
            eventually(lambda: Fixture.session_reads > reads)
            assert_access_check()
        finally:
            gate.set()
            Fixture.session_gate = None

    try:
        while_session_pending(lambda: navigate("#accounts"))
        # A redirect can commit the URL before the deferred login script runs.
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#accounts' && "
                               "document.readyState === 'complete' && document.querySelector('#login-fields')?.disabled === false"))
        assert run("return document.querySelector('#login-fields').checkVisibility() && "
                   "document.querySelector('#login-report').textContent === ''")
        login("wrong-password")
        eventually(lambda: run("return document.querySelector('#login-report').textContent.includes('Credenziali')"))
        assert run("return document.querySelector('#login-form').elements.password.value === ''")
        login("admin")
        eventually(lambda: run("return document.querySelector('#native-session-warning')?.hidden === false"))
        assert run("return document.querySelector('#native-session-user').textContent === 'admin'")

        original = browser_request(driver, path + "/window")
        fresh = browser_request(driver, path + "/window/new", {"type": "tab"})["handle"]
        browser_request(driver, path + "/window", {"handle": fresh})
        while_session_pending(lambda: navigate("#accounts"))
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#accounts'"))
        browser_request(driver, path + "/window", method="DELETE")
        browser_request(driver, path + "/window", {"handle": original})
        eventually(lambda: run("return document.querySelector('#native-session-user')?.textContent === 'admin'"))
        while_session_pending(lambda: browser_request(driver, path + "/refresh", {}))
        eventually(lambda: run("return !document.querySelector('#session-check').open && "
                               "document.querySelector('#native-session-user')?.textContent === 'admin'"))
        run("document.querySelector('#native-password-open').click()")
        assert run("return document.querySelector('#native-password-dialog').open")
        run("const f = document.querySelector('#native-password-form');"
            "f.elements.current_password.value = 'admin';"
            "f.elements.new_password.value = 'fixture-new-password';"
            "f.elements.confirm_password.value = 'fixture-mismatch';"
            "f.requestSubmit()")
        assert run("return document.querySelector('#native-password-report').textContent.includes('coincidono')")
        assert Fixture.actions == ["login", "login"]
        run("const f = document.querySelector('#native-password-form');"
            "f.elements.confirm_password.value = 'fixture-new-password'; f.requestSubmit()")
        login("fixture-new-password")
        eventually(lambda: run("return document.querySelector('#native-session-actions')?.hidden === false"))
        assert run("return document.querySelector('#native-session-warning').hidden")

        # An interrupted check keeps the console obscured and permits an explicit retry.
        Fixture.session_unavailable = True
        run("location.hash='#hardware'")
        eventually(lambda: run("return document.querySelector('#hardware').checkVisibility()"))
        while_session_pending(lambda: run("document.dispatchEvent(new Event('visibilitychange'))"))
        eventually(lambda: run("return !document.querySelector('#session-check-retry').hidden && "
                               "document.querySelector('#session-check-message').textContent.includes('non risponde')"))
        assert_access_check()
        assert run("return location.pathname === '/'")
        Fixture.session_unavailable = False
        while_session_pending(lambda: run("document.querySelector('#session-check-retry').click()"))
        eventually(lambda: run("return !document.querySelector('#session-check').open && "
                               "document.querySelector('#hardware').checkVisibility()"))

        # Restore a previously rendered page with the session assigned to another user.
        run("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))")
        assert_access_check()
        Fixture.session_user = "other-user"
        while_session_pending(
            lambda: run("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
        )
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#hardware'"))
        assert run("return document.querySelector('#login-report').textContent.includes('sessione è cambiata')")
        Fixture.session_user = "admin"
        login("fixture-new-password")
        eventually(lambda: run("return !document.querySelector('#native-session-actions')?.hidden && "
                               "document.querySelector('#hardware')?.checkVisibility()"))

        # A reload also requires confirmation when the username stayed the same and its role changed.
        Fixture.session_admin = False
        while_session_pending(lambda: browser_request(driver, path + "/refresh", {}))
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#hardware'"))
        assert run("return document.querySelector('#login-report').textContent.includes('sessione è cambiata')")
        Fixture.session_admin = True
        login("fixture-new-password")
        eventually(lambda: run("return document.querySelector('#hardware')?.checkVisibility() && "
                               "document.querySelector('#native-session-actions').hidden === false"))

        Fixture.session_valid = False
        while_session_pending(lambda: run("window.dispatchEvent(new Event('revival-session-check'))"))
        eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#hardware'"))
        assert run("return document.querySelector('#login-report').textContent.includes('sessione è terminata')")
        login("fixture-new-password")
        eventually(lambda: run("return location.pathname === '/' && location.hash === '#hardware'"))
        eventually(lambda: run("return document.querySelector('#native-session-actions')?.hidden === false"))
        run("document.querySelector('#native-logout').click()")
        eventually(lambda: run("return location.pathname === '/login.html'"))
        assert Fixture.actions == ["login", "login", "password", "login", "login", "login", "login", "logout"]
        assert run("return document.querySelector('#login-report').textContent === ''")

        for status, message in [(429, "Troppi tentativi"), (503, "servizio di accesso non risponde")]:
            Fixture.login_status = status
            login("fixture-new-password")
            eventually(lambda: run(f"return document.querySelector('#login-report').textContent.includes({json.dumps(message)})"))
            assert run("return document.querySelector('#login-form').elements.password.value === '' && "
                       "!document.querySelector('#login-fields').disabled")
    finally:
        browser_request(driver, path, method="DELETE")


with TemporaryDirectory(prefix="revival-login-fixture-") as directory:
    Fixture.public = Path(directory) / "public"
    build_public(Fixture.public)
    key, cert = (str(Path(directory) / name) for name in ("fixture.key", "fixture.crt"))
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj",
                    "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                   check=True, capture_output=True, timeout=10)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.create_server(("127.0.0.1", 0)) as endpoint:
            port = endpoint.getsockname()[1]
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
                exercise(driver, f"https://127.0.0.1:{server.server_port}")
            finally:
                process.terminate()
                server.shutdown()
print("PASS Firefox login rendering, delayed session checks, changed identity and role, expiry, retry, password change and logout")
