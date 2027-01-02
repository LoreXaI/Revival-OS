#!/usr/bin/env python3
"""Exercise the Revival dashboard in headless Firefox with local API fixtures."""

import argparse
from base64 import b64decode
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from dashboard_assets import build_public, FRAGMENTS, MODULES, STATIC

HERE = Path(__file__).resolve().parent
MEDIA = HERE.parent.parent / "apps/media"
CONFIG_CONFLICT = "Configurazione cambiata. Ricaricare prima di modificare."
MIME = {".css": "text/css", ".html": "text/html", ".js": "text/javascript"}
ASSETS = {"/": ("index.html", MIME[".html"])}
for asset in (*STATIC, "style.css", *(f"view-{name}.html" for name in FRAGMENTS.values()),
              *(f"view-{name}.js" for name in MODULES)):
    ASSETS["/" + asset] = (asset, MIME[Path(asset).suffix])


def torrent_sample(infohash, name, **updates):
    return {"hash": infohash, "name": name, "directory": "/srv/revival/torrents/files",
            "download_bps": 32768, "upload_bps": 1024, "size_bytes": 2048, "done_bytes": 1024,
            "active": True, "complete": False, "checking": False, "priority": 2, "open": True,
            "peers_connected": 3, "peers_complete": 1, "ratio_milli": 1250,
            "downloaded_bytes": 65536, "uploaded_bytes": 2048, **updates}


class Fixture(BaseHTTPRequestHandler):
    public = None
    failed_asset = None
    asset_requests = []
    files_only = False
    energy_telemetry = False
    telemetry_override = {}
    telemetry_error = False
    session_username = "admin"
    config_reads = []
    system_settings = {
        **json.loads((HERE.parent.parent / "buildroot/full-system/config/domains/system.json").read_text()),
        "domain": "system", "revision": "6" * 64,
        "values": {"hostname": "revival-fixture", "ntp_server": "none", "rtc_on_boot": True},
    }
    lcd_settings = {
        **json.loads((HERE.parent.parent / "buildroot/thermal-autonomy/lcd/domain.json").read_text()),
        "domain": "lcd", "revision": "7" * 64,
        "values": {"backlight_seconds": 300}, "effective": {"backlight_seconds": 300},
    }
    thermal_settings = {
        **json.loads((HERE.parent.parent / "buildroot/full-system/config/domains/thermal.json").read_text()),
        "domain": "thermal", "revision": "5" * 64,
    }
    thermal_settings["values"] = {"profile": "fan-only", **{
        field["key"]: field["legacy_default"] for field in thermal_settings["fields"] if "legacy_default" in field
    }}
    state = {
        "domain": "samba", "title": "Samba", "revision": "a" * 64,
        "values": {"share_name": "dati", "cesa": True, "limit": 3, "cipher": "ccm", "encryption_policy": "if_required"},
        "fields": [
            {"key": "share_name", "label": "Condivisione", "type": "string"},
            {"key": "cesa", "label": "CESA", "type": "boolean"},
            {"key": "limit", "label": "Limite", "type": "integer", "min": 1, "max": 15},
            {"key": "cipher", "label": "Cifratura", "type": "string", "options": ["ccm", "gcm"]},
            *json.loads((HERE.parent.parent / "buildroot/full-system/config/domains/samba.json").read_text())["fields"][-1:],
        ],
        "dirty": False, "drift": False, "can_rollback": False,
    }
    torrent_state = {
        **json.loads((HERE.parent.parent / "buildroot/full-system/config/domains/rtorrent.json").read_text()),
        "domain": "rtorrent", "revision": "1" * 64,
        "values": {"upload_kib": 0, "download_kib": 0, "listen_port": 0, "listen_port_end": 0, "dht_port": 0,
                   "bind_interface": "auto", "max_connections": 0, "session_subdir": "", "download_subdir": "",
                   "upload_slots": 0, "download_slots": 0, "cesa": False, "autostart": False},
        "dirty": False, "drift": False, "can_rollback": False,
    }
    media_settings = {
        **json.loads((MEDIA / "domain.json").read_text()),
        "domain": "media", "revision": "9" * 64,
        "values": {"enabled": False, "autostart": False, "friendly_name": "Revival Media",
                   "library_root": "", "directory": "", "content_type": "all", "interface": "eth0",
                   "port": 8200, "profile": "minimal", "indexing": "adaptive", "interval_hours": 24,
                   "respect_standby": True},
        "dirty": False, "drift": False, "can_rollback": False,
    }
    media_state = {"installed": False}
    media_actions = []
    media_logs = 0
    media_catalog_reads = []
    actions = []
    calls = []
    access = {"revision": "a" * 64, "share": "dati", "writable": True, "users": []}
    access_restart_failure = False
    access_replies = []
    account_writes = 0
    accounts = {"schema": 1, "revision": "0" * 64, "initialized": True, "published": True,
                "users": [{"name": "admin", "uid": 3000, "gid": 65534, "password_configured": True}],
                "groups": [{"name": "revival-admin", "gid": 3100, "members": ["admin"]}]}
    accounts_authorized = True
    network = {"current": {"interface": "eth0", "address": "192.168.1.12", "mode": "dhcp"},
               "saved": None, "trial": None}
    telemetry_samples = 0
    storage_alert_acknowledged = False
    storage_events_cleared = False
    log_view_cleared = False
    power = {"boot": "01234567-89ab-cdef-0123-456789abcdef", "phase": "idle", "step": "",
             "capabilities": {"prepare": True, "reboot": True, "poweroff": False}}
    remote = {"revision": "e" * 64,
              "ssh": {"enabled": True, "active": True, "address": "192.168.1.12",
                      "port": 2222, "active_port": 2222, "recovery_port": 2222, "authentication": "key"},
              "sftp": {"supported": True, "enabled": True, "active": True, "address": "192.168.1.12",
                       "hostname": "revival-fixture", "port": 2222, "active_port": 2222,
                       "trial_active_port": 0, "authentication": "key", "shared_ssh_listener": True,
                       "isolated_accounts_supported": False},
              "telnet": {"supported": False, "enabled": False, "active": False, "address": "",
                         "port": 2323, "credential_configured": False},
              "trial": None}
    sftp_data = None
    sftp_saves = []
    storage_disk = {"port": "ata1", "model": "Fixture SATA", "size_bytes": 2 * 1024**3,
                    "logical_sector_bytes": 512, "physical_sector_bytes": 4096, "internal": True,
                    "protection": None, "partitions": [], "partitions_complete": True,
                    "layout_bytes": 2 * 1024**3 - 2 * 1024**2}
    layout = {"schema": 1, "revision": "d" * 64, "controller": "ready", "disks": [],
              "choices": [{"mode": mode, "disks": count, "available": False, "reason": "insufficient_candidates",
                           "target": "partition" if mode == "format-partition" else "disk", "candidates": []}
                          for mode, count in [("partition-only", 1), ("format-partition", 1),
                                              ("single-ext4", 1), ("raid1-pair", 2)]],
              "job": None}
    layout_unavailable_once = False
    layout_denied_once = False
    managed_layout_mode = ""
    first_setup_fixture = False
    first_setup_bad_activation = False
    rejoin_uuid = ""
    recovery_plan = None
    replacement_refusal = None
    management_actions = []
    torrent_hash = "0" * 40
    torrents = [torrent_sample(torrent_hash, "Album sintetico", payload_bytes=1536, padding_bytes=512),
                torrent_sample("2" * 40, "Seed archivio", complete=True, download_bps=0),
                torrent_sample("3" * 40, "Download sospeso", active=False, download_bps=0),
                torrent_sample("4" * 40, "Verifica immagine", checking=True, download_bps=0,
                               payload_bytes=1536, padding_bytes=123)]
    torrent_reads = []
    torrent_actions = []
    torrent_unavailable = False
    torrent_reuse_supported = False
    torrent_reuse_magnet_supported = False
    torrent_completion_policy_supported = False
    torrent_incremental_policy_supported = False
    torrent_automatic_import_supported = False
    torrent_stale_review = False
    torrent_review_changed = False
    staged_magnet_hash = "7" * 40
    shared_magnet_hash = "F" * 40
    listener = {"port": 8443, "bind": "auto", "trial": None}
    tls = {"mode": "device", "certificate": {"status": "valid", "not_before": 1731731217,
          "not_after": 1794803217, "sha256": "2" * 64}, "rollback_available": False, "trial": None}
    https_actions = []
    apps = []
    app_actions = []
    amule_summary = (200, {"installed": False})
    amule_after_start = None
    amule_actions = []
    native_session = True
    authenticated = True
    update = {"schema": 1, "capable": True, "phase": "empty", "bytes": 0, "total": 0, "token": "",
              "limit": 96 * 1024**2, "chunk": 4, "available_kib": 16384}
    update_chunks = []

    def write(self, status, value, media_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.end_headers()
        self.wfile.write(json.dumps(value).encode() if media_type == "application/json" else value)

    def do_GET(self):
        request = urlsplit(self.path)
        if request.path.startswith("/api/"):
            self.calls.append(request.path)
        if request.path in ASSETS:
            Fixture.asset_requests.append(request.path)
            name, media_type = ASSETS[request.path]
            asset = self.public / name
            if request.path == self.failed_asset:
                self.write(503, {"error": "temporarily_unavailable"})
            elif asset.is_file():
                self.write(200, asset.read_bytes(), media_type)
            else:
                self.write(404, {"error": "not_found"})
        elif request.path == "/api/config":
            domain = parse_qs(request.query).get("domain", [None])[0]
            Fixture.config_reads.append(domain)
            data = {
                "samba": self.state, "rtorrent": self.torrent_state, "media": self.media_settings,
                "system": self.system_settings, "lcd": self.lcd_settings, "thermal": self.thermal_settings,
            }.get(domain, {"domains": [{"domain": "samba", "title": "Samba"},
                                       {"domain": "rtorrent", "title": "rTorrent"},
                                       {"domain": "media", "title": "Revival Media"},
                                       {"domain": "system", "title": self.system_settings["title"]},
                                       {"domain": "lcd", "title": self.lcd_settings["title"]},
                                       {"domain": "thermal", "title": self.thermal_settings["title"]}]})
            self.write(200, data)
        elif request.path == "/api/admin":
            if self.native_session and (not self.authenticated or self.files_only):
                self.write(403, {"result": "denied"})
            else:
                self.write(200, {"result": "ok"})
        elif request.path == "/api/accounts":
            self.write(200 if self.accounts_authorized else 401, self.accounts if self.accounts_authorized else {})
        elif request.path == "/api/access":
            if self.access_replies:
                return self.write(*self.access_replies.pop(0))
            self.write(200, self.access)
        elif request.path == "/api/files":
            self.write(200, [])
        elif request.path == "/api/torrents":
            self.read_torrent(parse_qs(request.query))
        elif request.path == "/api/apps":
            self.write(200, {"schema": 1, "apps": self.apps})
        elif request.path == "/api/amule":
            assert request.query == "action=summary"
            self.write(*self.amule_summary)
        elif request.path == "/api/media":
            query = parse_qs(request.query)
            action, = query["action"]
            if action == "log":
                Fixture.media_logs += 1
                self.write(200, {"log": "Indice pronto\n"})
            elif action == "catalog":
                after = int(query.get("after", ["0"])[0])
                Fixture.media_catalog_reads.append(after)
                items = ([{"id": 34, "name": "Secondo.mp4", "mime": "video/mp4"}] if after else [
                    {"id": 22, "name": "Prova <HD>.mp4", "mime": "video/mp4"},
                    {"id": 23, "name": "Video per player esterno.mkv", "mime": "video/x-matroska"},
                ])
                self.write(200, {"address": "192.168.50.50", "port": 8200, "items": items,
                                 "next": None if after else 23})
            else:
                assert action == "status"
                self.write(200, self.media_state)
        elif request.path == "/api/system-update":
            if self.update["phase"] == "verifying":
                self.update.update(phase="ready", blocker="samba_state_incompatible",
                                   images={"kernel": "6.12.119", "candidate": "a" * 16,
                                           "rollback": "b" * 16, "current": "b" * 16})
            self.write(200, self.update)
        elif request.path == "/api/session":
            if self.native_session and self.authenticated:
                self.write(200, {"authenticated": True, "username": self.session_username,
                                 "administrator": not self.files_only})
            elif self.native_session:
                self.write(200, {"authenticated": False})
            else:
                self.write(404, {})
        elif request.path in {"/api/listener", "/api/tls"}:
            self.write(200, self.listener if request.path == "/api/listener" else self.tls)
        elif request.path == "/api/network":
            self.write(200, self.network)
        elif request.path == "/api/sftp-data":
            self.write(200 if Fixture.sftp_data else 404, Fixture.sftp_data or {})
        elif request.path in {"/api/power", "/api/remote", "/api/storage-layout"}:
            if request.path == "/api/storage-layout" and Fixture.layout_denied_once:
                Fixture.layout_denied_once = False
                self.write(403, {"message": "Fixture senza autorizzazione"})
            elif request.path == "/api/storage-layout" and Fixture.layout_unavailable_once:
                Fixture.layout_unavailable_once = False
                self.write(503, {"message": "Fixture temporaneamente indisponibile"})
            else:
                self.write(200, {"/api/power": self.power, "/api/remote": self.remote,
                                 "/api/storage-layout": self.layout}[request.path])
        elif request.path == "/api/logs":
            self.write(200, {
                "text": "revival: Arrived concurrently\n" if Fixture.log_view_cleared else
                        "kernel: RAID ready\nrevival: Samba started\n",
                "truncated": not Fixture.log_view_cleared,
                "cursor": "72:" + "5" * 64 if Fixture.log_view_cleared else "42:" + "4" * 64,
            })
        elif request.path == "/api/telemetry":
            Fixture.telemetry_samples += 1
            if Fixture.telemetry_error:
                return self.write(503, {"message": "Telemetria temporaneamente indisponibile"})
            index = Fixture.telemetry_samples
            self.write(200, {
                "schema": 1, "mode": "read-only", "runtime": "native", "release": "1.0-stable-rc3",
                "kernel": "6.12.119-revival-direct-services", "machine": "armv5tejl", "uptime_seconds": 415037 + index * 5,
                "memory": {"total_bytes": 506 * 1048576, "available_bytes": 236 * 1048576},
                "cpu": {"busy_ticks": 700 + index * 350, "total_ticks": 1000 + index * 500},
                "load": [0.19, 0.16, 0.12],
                "network": [{"name": "eth0", "state": "up", "rx_bytes": 26_000_000 + index ** 2 * 560_000,
                             "tx_bytes": 8_000_000 + index * 220_000},
                            {"name": "eth1", "state": "down", "rx_bytes": 0, "tx_bytes": 0}],
                "mounts": [{"name": "/", "source": "/dev/sda1", "type": "ext4",
                            "readonly": True, "journal_replay_disabled": True, "available_bytes": 15_000_000,
                            "total_bytes": 126_000_000},
                           {"name": "/srv/revival/data", "source": "/dev/md0", "type": "ext4",
                            "readonly": False, "journal_replay_disabled": False,
                            "available_bytes": 1_500_000_000_000, "total_bytes": 2_000_000_000_000}],
                "sensors": [{"label": "kirkwood_thermal", "name": "thermal_zone0",
                             "temperature_millicelsius": 34300, "fan_rpm": None}],
                "storage_health": {"schema": 1, "raid": {"state": "healthy"}, "uptime_seconds": 415007 + index * 5,
                                   "timer_policy": "30" if Fixture.energy_telemetry else "default",
                                   "system_device": "/dev/sda",
                                   "bays": [{"number": 3, "state": "empty"}], "disks": [
                                       {"name": "sdb", "state": "deferred", "last_smart_state": "healthy",
                                        "power_state": "spinning", "timer_state": "retry" if Fixture.energy_telemetry else "default",
                                        "bay": 1, "identity": "a" * 64, "raid_membership": "md0",
                                        "sampled_uptime_seconds": 415011 + index * 5, "temperature_c": 26,
                                        "reallocated_sectors": 0, "pending_sectors": 0, "uncorrectable_sectors": 0,
                                        "diagnostics": {"health": "good", "firmware": "passed"},
                                        "energy": {"mode": "unknown", "smart_refresh": "quiet", "quiet_seconds": 900,
                                                   "last_activity_uptime_seconds": 414107 + index * 5,
                                                   "observed_wakes": 2, "last_wake_cause": "block-io"}
                                        if Fixture.energy_telemetry else None},
                                       {"name": "sdc", "state": "standby", "last_smart_state": "healthy",
                                        "power_state": "standby", "timer_state": "applied" if Fixture.energy_telemetry else "default",
                                        "bay": 2, "identity": "b" * 64, "raid_membership": "md0",
                                        "sampled_uptime_seconds": 410011, "temperature_c": 22,
                                        "reallocated_sectors": 23, "pending_sectors": None, "uncorrectable_sectors": 0,
                                        "diagnostics": {"health": "attention", "firmware": "passed", "freshness": "stale",
                                                        "evidence": ["sata-crc", "self-test-history"],
                                                        "attributes": [{"id": 199, "raw": 8, "normalized": 100, "threshold": 0}],
                                                        "self_test": {"result": "passed"},
                                                        "trends": [{"id": 199, "initial": 2, "last": 8, "delta": 3,
                                                                    "delta_24h": 3, "delta_7d": 6, "delta_30d": None,
                                                                    "increments": 2, "last_change": 1731731200}]},
                                        "energy": {"mode": "ata-native", "smart_refresh": "standby", "quiet_seconds": 1920,
                                                   "last_activity_uptime_seconds": None, "observed_wakes": 0}
                                        if Fixture.energy_telemetry else None},
                                   ]},
                "storage_alert": {"id": "8" * 32, "severity": "warning", "code": "sata-errors", "bay": 2,
                                  "acknowledged": Fixture.storage_alert_acknowledged},
                "storage_protection": {
                    "schema": 1, "sample_uptime": 415036 + index * 5, "evaluated_generation": 1,
                    "mode": "limited", "reason": "sata-errors", "shutdown_armed": False,
                    "arrays": [{"name": "md0", "level": "raid1", "state": "clean", "missing": 0,
                                "tolerance_remaining": 1, "availability": "read-write"}],
                    "volumes": [{"mountpoint": "/srv/revival/data", "device": "md0", "availability": "read-write",
                                 "used_percent": 25, "services": ["smb", "nfs", "rtorrent", "media"]}],
                },
                "storage_maintenance": {"schema": 1, "status": "running", "job": "raid-check",
                                        "next": 1731816000, "next_job": "smart-long", "deadline": 1731733600,
                                        "missed": {"job": "smart-long", "time": 1731200003, "deadline": 1731200000},
                                        "last": {"job": "smart-short", "result": "passed", "time": 1731731217}},
                "smart_trends": {"schema": 1, "disks": [
                    {"name": "sdb", "serial": "PRIVATE-FIXTURE-SERIAL", "points": [
                        {"time": 1731558400, "temperature_c": 31, "reallocated_sectors": 1, "pending_sectors": 0,
                         "uncorrectable_sectors": 0},
                        {"time": 1731644800, "temperature_c": 35, "reallocated_sectors": 3, "pending_sectors": 0,
                         "uncorrectable_sectors": 0},
                        {"time": 1731731200, "temperature_c": 37, "reallocated_sectors": 4, "pending_sectors": None,
                         "uncorrectable_sectors": 0},
                    ]},
                ]},
                "storage_events": {"schema": 1, "revision": ("3" if Fixture.storage_events_cleared else "2") * 64,
                                   "events": [] if Fixture.storage_events_cleared else [
                    {"time": 1731731216, "severity": "warning", "code": "sata-errors", "message": "Errori SATA"},
                    {"time": 1731731217, "severity": "info", "code": "raid-recovered", "message": "RAID di nuovo integro"},
                ]},
                "disks": [{"name": "sda", "model": "Transcend", "capacity_bytes": 16_000_000_000},
                          {"name": "sdb", "model": "Virtual disk", "capacity_bytes": 2_000_000_000_000},
                          {"name": "sdc", "model": "Virtual disk", "capacity_bytes": 2_000_000_000_000}],
                "raid": [{"name": "md0", "level": "raid1", "state": "clean", "members": 2, "degraded": 0}],
                **Fixture.telemetry_override,
            })
        else:
            self.write(404, {})

    def do_POST(self):
        request = urlsplit(self.path)
        if self.headers.get("X-Revival-Admin") != "1":
            return self.write(403, {"message": "Accesso negato."})
        parts = parse_qs(request.query)
        action, = ["ack"] if request.path == "/api/storage-alert" else parts["action"]
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if request.path == "/api/session":
            assert action == "login" and self.native_session and not self.authenticated
            assert json.loads(raw) == {"username": "fixture", "password": "example"}
            Fixture.authenticated = True
            Fixture.session_username = "fixture"
            return self.write(200, {"authenticated": True, "username": "fixture",
                                    "administrator": not self.files_only})
        if request.path == "/api/system-update":
            return self.change_update(action, raw)
        if request.path == "/api/apps":
            return self.change_apps(action, raw)
        if request.path == "/api/amule":
            assert action == "start" and raw == b"{}" and self.amule_after_start is not None
            Fixture.amule_actions.append(action)
            Fixture.amule_summary = (200, self.amule_after_start)
            return self.write(202, {"accepted": True, "action": action})
        if request.path == "/api/tls" and action == "import":
            assert self.headers["Content-Type"] == "application/octet-stream"
            self.https_actions.append((action, raw))
            self.tls["trial"] = {"token": "5" * 32, "starts_in": 4, "seconds_left": 180, "can_confirm": False}
            return self.write(200, self.tls)
        if request.path == "/api/torrents" and action in {"add-file", "inspect-file"}:
            assert self.headers["Content-Type"] == "application/octet-stream"
            options = self.headers.get("X-Revival-Torrent-Options")
            if options is not None:
                assert options.isascii()
                options = json.loads(options)
                self.torrent_actions.append((action, raw, options))
                if options["mode"] == "auto":
                    infohash, name, plan = {
                        b"automatic-new": ("E" * 40, "Nuovo archivio", "new"),
                        b"automatic-reuse": ("8" * 40, "Archivio recuperato", "reuse"),
                        b"automatic-update": ("D" * 40, "Versione aggiornata", "update"),
                        b"automatic-ambiguous": ("5" * 40, "Raccolta condivisa", "ambiguous"),
                        b"automatic-reserved": ("9" * 40, "Raccolta in attesa", "reserved"),
                    }[raw]
                    return self.automatic_torrent(action, infohash, name, plan, options)
                if raw == b"new-drop-fixture":
                    assert action == "add-file" and options == {"mode": "new", "verify_only": False}
                    return self.add_torrent("E" * 40, "Nuovo torrent trascinato")
                assert raw == b"update-fixture"
                if action == "inspect-file":
                    independent = options["mode"] == "new"
                    return self.write(200, {
                        "name": "Versione aggiornata", "size_bytes": 2048, "file_count": 3,
                        "directory": "/srv/revival/torrents/files/" + ("Nuova" if independent else "Album"),
                        "existing_files": 0 if independent else 2,
                        "conflicts": [] if independent else [
                            {"hash": self.torrent_hash, "name": "Album sintetico", "shared_files": 2}],
                    })
                assert options["mode"] == "update" and options["previous"] == self.torrent_hash
                assert options["verify_only"]
                previous = next(torrent for torrent in self.torrents if torrent["hash"] == self.torrent_hash)
                previous.update(active=False, started=False, open=False, protected_by="D" * 40)
                return self.add_torrent("D" * 40, "Versione aggiornata",
                    open=True, done_bytes=1024, checking=True, check_phase="initial",
                    total_chunks=8, checked_chunks=6, downloaded_bytes=0, verify_only=True,
                    completion_policy=options.get("completion", "inherit"))
            assert action == "add-file"
            self.torrent_actions.append((action, raw))
            if raw == b"missing-hash":
                return self.write(200, {"accepted": True})
            infohash, name = {b"selected-file": ("A" * 40, "Torrent da file"),
                              b"dropped-file": ("B" * 40, "Torrent trascinato")}[raw]
            return self.add_torrent(infohash, name)
        body = json.loads(raw)
        if request.path == "/api/storage-alert":
            assert body == {"id": "8" * 32}
            Fixture.storage_alert_acknowledged = True
            return self.write(200, {"schema": 1, "acknowledged": True})
        if request.path == "/api/storage-events":
            assert action == "clear-history" and body == {"revision": "2" * 64}
            Fixture.storage_events_cleared = True
            return self.write(200, {"schema": 1, "cleared": True})
        if request.path == "/api/logs":
            assert action == "clear-view" and body == {"cursor": "42:" + "4" * 64}
            Fixture.log_view_cleared = True
            return self.write(200, {"schema": 1, "cleared": True})
        if request.path == "/api/media":
            assert body == {} and action in {"start", "stop", "restart", "index"}
            self.media_actions.append(action)
            if action == "index":
                self.media_state.update(index_state="deferred", defer_reason="standby")
            else:
                self.media_state.update(running=action != "stop")
            return self.write(200, {"accepted": True})
        if request.path == "/api/listener":
            self.https_actions.append((action, body))
            if action == "trial":
                self.listener["trial"] = {**body, "address": "192.168.1.12",
                                          "starts_in": 4, "seconds_left": 64, "token": "6" * 32}
            if action == "cancel":
                self.listener["trial"] = None
            return self.write(200, self.listener)
        if request.path == "/api/tls":
            self.https_actions.append((action, body))
            if action == "cancel":
                self.tls["trial"] = None
            return self.write(200, self.tls)
        if request.path == "/api/torrents":
            return self.write_torrent(action, body)
        if request.path in {"/api/power", "/api/remote", "/api/storage-layout"}:
            return self.management(request.path, action, body)
        if request.path == "/api/sftp-data":
            state = Fixture.sftp_data
            assert action == "save" and state
            Fixture.sftp_saves.append(body)
            if body["revision"] != state["revision"]:
                return self.write(409, {"error": "stale_revision"})
            fields = {"revision", "enabled", "accounts", "shares"}
            if "active_port" in state:
                fields.add("port")
                if body["port"] == 2222:
                    return self.write(409, {"error": "sftp_port_reserved"})
                if body["port"] == 2224:
                    return self.write(409, {"error": "sftp_port_in_use"})
                state.update(port=body["port"], active_port=body["port"] if body["enabled"] else None)
            assert set(body) == fields
            state.update(enabled=body["enabled"], active=body["enabled"], shares=body["shares"], revision="5" * 64)
            for account in state["accounts"]:
                account["enabled"] = account["uid"] in body["accounts"]
            return self.write(200, state)
        if request.path == "/api/accounts":
            Fixture.account_writes += 1
            return self.change_accounts(action, body)
        if request.path == "/api/access":
            return self.change_access(action, body)
        if request.path == "/api/network":
            if action == "trial":
                self.network["trial"] = {**body, "token": "b" * 32,
                                         "url": "https://192.168.1.22:8443/", "seconds_left": 120}
            else:
                assert action in {"confirm", "cancel"} and body["token"] == self.network["trial"]["token"]
                if action == "confirm":
                    self.network["saved"] = {key: self.network["trial"][key]
                                             for key in ("interface", "address", "prefix", "gateway", "dns")}
                    self.network["restart_required"] = True
                self.network["trial"] = None
            return self.write(200, self.network)
        if request.path != "/api/config":
            return self.write(404, {})
        domain, = parts["domain"]
        state = {"samba": self.state, "media": self.media_settings, "lcd": self.lcd_settings,
                 "thermal": self.thermal_settings}[domain]
        self.actions.append((action, body))
        if body["revision"] != state["revision"]:
            return self.write(409, {"message": CONFIG_CONFLICT})
        if action == "save":
            state.update(values=body["values"], revision="b" * 64, dirty=True, can_rollback=True)
        elif action == "apply":
            state.update(dirty=False)
            if domain == "lcd":
                state.update(effective=state["values"].copy())
            if domain == "samba" and self.access["share"] != state["values"]["share_name"]:
                self.access.update(share=state["values"]["share_name"], revision="8" * 64)
        return self.write(200, state)

    def change_update(self, action, raw):
        state = self.update
        if action == "begin":
            assert state["phase"] == "empty"
            state.update(phase="uploading", total=json.loads(raw)["size"], token="a" * 32)
        elif action == "chunk":
            assert self.headers["X-Revival-Update"] == f'{state["token"]}:{state["bytes"]}'
            assert self.headers["Content-Type"] == "application/octet-stream"
            self.update_chunks.append(raw)
            state["bytes"] += len(raw)
        elif action == "verify":
            assert json.loads(raw)["token"] == state["token"] and state["bytes"] == state["total"]
            state["phase"] = "verifying"
        else:
            assert action == "arm" and state["phase"] == "ready" and json.loads(raw)["token"] == state["token"]
            state["phase"] = "armed"
        self.write(200, state)

    def change_apps(self, action, raw):
        self.app_actions.append((action, raw))
        app = {"id": "test-app", "name": "Applicazione di prova", "version": "2",
               "previous_version": "1", "installed": bool(self.apps)}
        if action in {"inspect", "install"}:
            assert self.headers["Content-Type"] == "application/octet-stream"
            if action == "inspect" and raw in (b"signed-work", b"invalid-work"):
                app.update(profile="readymedia-v1", declared_work={
                    "default": "ordinary", "workloads": {"scanner": "background" if raw == b"signed-work" else "protected"},
                })
            elif action == "inspect" and raw in (b"new-profile", b"bad-key", b"elevation", b"bad-id", b"oversized"):
                jobs = {"preview": "ordinary", "index": "background"}
                if raw == b"bad-key":
                    jobs["../private"] = "background"
                if raw == b"oversized":
                    jobs = {f"worker-{i}": "background" for i in range(250)}
                app.update(id="invalid/path" if raw == b"bad-id" else "new-service", profile="new-profile-v1",
                           declared_work={"default": "background" if raw == b"elevation" else "ordinary",
                                          "workloads": jobs})
            elif raw != b"signed-fixture":
                return self.write(400, {"message": "Firma non valida."})
            if action == "install":
                app["installed"] = True
                self.apps[:] = [app]
        else:
            assert json.loads(raw) == {"id": app["id"]}
            if action == "rollback":
                app.update(version="1", previous_version=None)
                self.apps[:] = [app]
            else:
                assert action == "uninstall"
                app["installed"] = False
                self.apps.clear()
        return self.write(200, {"schema": 1, "app": app})

    def read_torrent(self, query):
        action, = query.get("action", ["list"])
        offset, = query.get("offset", ["0"])
        self.torrent_reads.append((action, int(offset)))
        if action == "crypto-status":
            return self.write(200, {"running": True, "requested": True, "driver_available": False})
        if action == "network-status":
            return self.write(200, {"schema": 1, "running": True,
                                    "peer_tcp": [{"address": "192.168.1.12", "port": 58990}],
                                    "dht": {"state": "listening", "address": "192.168.1.12", "port": 58991, "nodes": None},
                                    "scgi": {"state": "local-socket", "path": "/run/revival-rtorrent/control/scgi.sock"},
                                    "wan": {"tcp": "not-verified", "udp": "not-verified", "forward": "unknown"}})
        assert action == "list"
        if self.torrent_unavailable:
            return self.write(503, {"error": "rtorrent_unavailable"})
        second = torrent_sample("1" * 40, "Seconda pagina")
        all_torrents = [*self.torrents, second]
        summary = {key: sum(item[key] for item in all_torrents)
                   for key in ("download_bps", "upload_bps", "downloaded_bytes", "uploaded_bytes", "active")}
        summary.update(total=len(all_torrents), dht_nodes=14, destination="/srv/revival/torrents/files")
        if self.torrent_reuse_supported:
            summary["reuse_supported"] = True
        if self.torrent_reuse_magnet_supported:
            summary["reuse_magnet_supported"] = True
        if self.torrent_completion_policy_supported:
            summary["completion_policy_supported"] = True
        if self.torrent_incremental_policy_supported:
            summary["incremental_policy_supported"] = True
        if self.torrent_automatic_import_supported:
            summary["automatic_import_supported"] = True
            summary["cleanup_supported"] = True
        return self.write(200, {"torrents": self.torrents if offset == "0" else [second], "summary": summary,
                                "truncated": offset == "0", "next_offset": len(self.torrents) if offset == "0" else None})

    def add_torrent(self, infohash, name, **updates):
        if any(torrent["hash"] == infohash for torrent in self.torrents):
            return self.write(409, {"error": "torrent_duplicate", "hash": infohash,
                                    "message": "Il torrent è già presente nella coda."})
        torrent = torrent_sample(infohash, name, active=False, download_bps=0)
        torrent.update(updates)
        self.torrents.insert(0, torrent)
        return self.write(200, {"accepted": True, "hash": infohash})

    def automatic_torrent(self, action, infohash, name, plan, options):
        assert options["mode"] == "auto" and options["completion"] in {"standard", "full"}
        assert isinstance(options["verify_only"], bool)
        known = next((item for item in self.torrents if item["hash"] == infohash), None)
        if known and not known.get("metadata_only"):
            return self.write(200, {"accepted": True, "hash": infohash, "name": name, "plan": "existing",
                                    "metadata_pending": False})
        previous = None
        can_update = plan != "reserved"
        ambiguous = plan == "ambiguous"
        if not can_update:
            plan = "ambiguous"
        conflicts = []
        directory = "/srv/revival/torrents/files" + ("/" + options["directory"] if options.get("directory") else "")
        if options.get("separate"):
            assert options["separate"] is True and not options.get("previous") and not options["verify_only"]
            plan = "new"
            directory += "/Torrent-" + infohash
        else:
            if plan == "ambiguous" and options.get("previous"):
                assert options["previous"] == "2" * 40
                plan = "update"
                previous = options["previous"]
            elif plan == "update":
                previous = self.torrent_hash
            if previous or plan == "ambiguous":
                hashes = [self.torrent_hash, "2" * 40] if ambiguous or not previous else [previous]
                for item in self.torrents:
                    if item["hash"] in hashes:
                        conflicts.append({"hash": item["hash"], "name": item["name"], "shared_files": 2})
        confirmation = "A" * 40 if self.torrent_review_changed else infohash
        layout = {"payload_bytes": 1536, "padding_bytes": 512} if name == "Versione aggiornata" else {}
        review = action in {"add-file", "apply-magnet"} and plan != "new" and "confirmation" not in options
        if action.startswith("inspect-") or review:
            assert "confirmation" not in options
            reply = {"hash": infohash, "name": name, "plan": plan, "metadata_pending": False,
                     "directory": directory, "size_bytes": 2048, "file_count": 3,
                     "existing_files": 0 if plan == "new" else 2, "conflicts": conflicts, "can_update": can_update,
                     **layout}
            if plan in {"update", "reuse"}:
                reply["confirmation"] = confirmation
            if previous:
                reply["previous"] = previous
            if review:
                reply.update(review=True, accepted=False)
            return self.write(200, reply)
        assert plan != "ambiguous"
        if plan in {"update", "reuse"}:
            assert options.get("confirmation") == confirmation
            if self.torrent_stale_review:
                Fixture.torrent_stale_review = False
                Fixture.torrent_review_changed = True
                return self.write(409, {"error": "torrent_import_review"})
        if previous:
            assert options["previous"] == previous
            old = next(item for item in self.torrents if item["hash"] == previous)
            old.update(active=False, started=False, open=False, protected_by=infohash)
        verify = options["verify_only"]
        if known:
            self.torrents.remove(known)
        return self.add_torrent(infohash, name, directory=directory, open=True, done_bytes=1024 if verify else 0,
                                checking=verify, check_phase="initial", total_chunks=8, checked_chunks=6 if verify else 0,
                                downloaded_bytes=0, verify_only=verify, completion_policy=options["completion"], **layout)

    def write_torrent(self, action, body):
        self.torrent_actions.append((action, body))
        if action == "add":
            if body == {"magnet": "magnet:?xt=urn:btih:" + "C" * 40}:
                return self.add_torrent("C" * 40, "Torrent da magnet", metadata_pending=True,
                                        started=True, size_bytes=0, done_bytes=0)
            assert body == {"magnet": "magnet:?xt=urn:btih:" + "6" * 40, "completion": "standard"}
            return self.add_torrent("6" * 40, "Magnet rapido", completion_policy="standard",
                                    metadata_pending=True, started=True, size_bytes=0, done_bytes=0)
        if action in {"prepare-magnet", "inspect-magnet", "apply-magnet"}:
            if action == "apply-magnet" and body.get("start"):
                body = {"hash": body["hash"], "mode":"auto", "completion":"standard", "verify_only":False}
            assert body["mode"] == "auto"
            if action == "prepare-magnet":
                staged_hash = body["magnet"].removeprefix("magnet:?xt=urn:btih:")
                if staged_hash == self.torrent_hash:
                    return self.write(200, {"accepted": True, "hash": staged_hash, "existing": True})
            else:
                staged_hash = body["hash"]
            assert staged_hash in {self.staged_magnet_hash, self.shared_magnet_hash}
            staged = next((torrent for torrent in self.torrents if torrent["hash"] == staged_hash), None)
            if action == "prepare-magnet":
                if staged is None:
                    staged = torrent_sample(staged_hash, "Magnet da confermare", active=False, download_bps=0)
                    staged.update(metadata_only=True, metadata_pending=True, size_bytes=0, done_bytes=0, started=True, open=False)
                    self.torrents.insert(0, staged)
                assert staged["metadata_only"]
                return self.write(200, {"hash": staged_hash, "metadata_pending": staged["metadata_pending"]})
            assert staged and staged["metadata_only"]
            if staged["metadata_pending"]:
                assert action == "inspect-magnet"
                return self.write(200, {"hash": staged_hash, "metadata_pending": True})
            if staged_hash == self.shared_magnet_hash:
                return self.automatic_torrent(action, staged_hash, "Magnet con file esistenti", "reuse", body)
            return self.automatic_torrent(action, staged_hash, "Magnet da archivio", "new", body)
        detail = {"hash": body["hash"], "truncated": False, "next_offset": None}
        if action == "files":
            return self.write(200, {**detail, "files": [
                {"index": 0, "path": "clip-fixture.bin", "size_bytes": 1024,
                 "size_chunks": 5, "completed_chunks": 2, "priority": 1},
                {"index": 1, "path": ".pad/512", "size_bytes": 512, "padding": True},
                {"index": 2, "path": ".pad/documento.txt", "size_bytes": 512, "padding": False,
                 "size_chunks": 5, "completed_chunks": 5, "priority": 1},
            ]})
        if action == "peers":
            return self.write(200, {**detail, "peers": [{"address": "192.0.2.10", "port": 40400, "progress_percent": 80,
                                                           "download_bps": 1024, "upload_bps": 2048, "encrypted": True,
                                                           "incoming": True, "client": "Peer di prova"}]})
        if action == "trackers":
            return self.write(200, {**detail, "trackers": [{"index": 0, "endpoint": "https://tracker.example.test",
                                                              "enabled": True, "busy": False, "group": 0,
                                                              "last_success": 1782810000, "last_failure": 0,
                                                              "seeders": 11, "leechers": 5, "downloaded": 3}]})
        if action == "pieces":
            return self.write(200, {"hash": body["hash"], "total": 8, "completed": 6,
                                    "groups": [{"first": 0, "count": 4, "completed": 4},
                                               {"first": 4, "count": 4, "completed": 2}]})
        if action in {"pause", "stop", "resume", "remove"}:
            torrent = next(torrent for torrent in self.torrents if torrent["hash"] == body["hash"])
            if action == "remove":
                if body.get("cleanup"):
                    if "confirmation" not in body:
                        return self.write(200, {"hash": body["hash"], "files": 2, "kept": 1, "confirmation": "D"*40})
                    assert body["confirmation"] == "D"*40
                    self.torrents.remove(torrent)
                    return self.write(200, {"accepted": True, "removed": 2, "kept": 1})
                self.torrents.remove(torrent)
            else:
                if torrent.get("verify_only"):
                    assert action == "resume" and body["confirm_download"] is True
                    torrent["verify_only"] = False
                torrent.update(active=action == "resume", started=action == "resume", open=action != "stop")
        return self.write(200, {"accepted": True})

    def management(self, path, action, body):
        self.management_actions.append((path, action, body))
        if path == "/api/power":
            assert action in {"prepare", "reboot", "poweroff"} and self.power["capabilities"][action] and body == {"boot": self.power["boot"], "confirmation": action}
            return self.write(202, {"accepted": True, "boot": self.power["boot"], "action": action})
        if path == "/api/remote":
            if action == "trial":
                assert body["revision"] == self.remote["revision"]
                self.remote["trial"] = {"port": body["port"], "enabled": body["enabled"],
                                        "token": "f" * 32, "seconds_left": 99}
                self.remote["sftp"]["trial_active_port"] = body["port"] if body["enabled"] else 0
            elif action in {"cancel", "confirm"}:
                assert body == {"token": "f" * 32}
                if action == "confirm":
                    assert not self.remote["trial"]["enabled"]
                    self.remote["ssh"].update(enabled=False, active=False, active_port=0)
                    self.remote["sftp"].update(enabled=False, active=False, active_port=0)
                self.remote["trial"] = None
                self.remote["sftp"]["trial_active_port"] = 0
            return self.write(200, self.remote)
        if action == "inspect":
            assert body["revision"] == self.layout["revision"]
            disk = next(item for item in self.layout["disks"] if item["id"] == body["disk"])
            return self.write(200, {"schema": 1, "revision": self.layout["revision"], "disk": disk,
                                    "signatures": [{"partition": None, "kind": "partition-table", "type": "gpt"}]})
        if action == "plan":
            if body["mode"] in {"assemble-degraded", "prepare-replacement", "replace-member", "reconcile-replacement"}:
                mode = body["mode"]
                row = next(item for item in self.layout["recoveries"] if item["array_uuid"] == body["array_uuid"])
                expected = {"revision": self.layout["revision"], "mode": mode, "disks": [], "array_uuid": row["array_uuid"]}
                plan = {"schema": 1, "mode": mode, "plan_id": "f" * 32, "confirmation": "145d3bccfe29",
                        "expires_in": 120, "layout": [], "partition_table": "unchanged",
                        "filesystem": None, "array_uuid": row["array_uuid"]}
                if row["volume"]:
                    plan["volume"] = row["volume"]
                if mode == "assemble-degraded":
                    assert row["assemble"]
                    plan.update(available_members=1, expected_members=2)
                elif mode == "reconcile-replacement":
                    assert row["reconcile"] and row["replacement_pending"]
                else:
                    replacement, = row["candidates"]
                    partition, = replacement["partitions"]
                    assert row["replace"] and replacement["blank"] == (mode == "prepare-replacement")
                    expected.update(disks=[replacement["disk"]], partition=partition["number"])
                    plan["layout"] = [{**partition, "disk": replacement["disk"], "partition": partition["number"]}]
                    if mode == "prepare-replacement":
                        plan["partition_table"] = "gpt"
                    else:
                        disk = next(item for item in self.layout["disks"] if item["id"] == replacement["disk"])
                        plan.update(member=f'{disk["device"]}{partition["number"]}', slot=1)
                assert body == expected
                if self.replacement_refusal and mode == "prepare-replacement":
                    return self.write(503, self.replacement_refusal)
                Fixture.recovery_plan = expected
                return self.write(200, plan)
            if body["mode"] == "rejoin-member":
                assert body == {"revision": self.layout["revision"], "mode": "rejoin-member",
                                "disks": [], "array_uuid": body["array_uuid"]}
                array = next(row for row in self.layout["arrays"] if row["uuid"] == body["array_uuid"])
                assert array["rejoin"] and array["sync_action"] == "idle"
                Fixture.rejoin_uuid = array["uuid"]
                plan = {"schema": 1, "mode": "rejoin-member", "plan_id": "9" * 32,
                        "confirmation": "a5c709ab523e", "expires_in": 120, "layout": [],
                        "partition_table": "unchanged", "filesystem": None, "array_uuid": array["uuid"],
                        "member": "/dev/sde1" if array["rejoin_volume"] else "/dev/sdd3", "slot": 1}
                if array["rejoin_volume"]:
                    plan["volume"] = array["rejoin_volume"]
                return self.write(200, plan)
            if body["mode"] in {"unmount-volume", "format-volume", "recreate-volume"}:
                formatting = body["mode"] == "format-volume"
                recreating = body["mode"] == "recreate-volume"
                volume = self.layout["volumes"][1 if formatting or recreating else 0]
                expected = {"revision": self.layout["revision"], "mode": body["mode"], "disks": [], "volume": volume["id"]}
                if formatting:
                    expected.update(format_profile="thorough", check_media=True)
                if recreating:
                    expected.update(format_profile="quick")
                assert body == expected
                return self.write(200, {"schema": 1, "mode": body["mode"], "plan_id": "7" * 32,
                                        "confirmation": "8dc826370eab", "expires_in": 120,
                                        "layout": [], "volume": volume["id"], "name": volume["name"], "mountpoint": volume["mountpoint"],
                                        "devices": volume.get("devices"), "partition_table": "unchanged",
                                        "filesystem": "ext4" if formatting or recreating else None,
                                        "format_profile": body.get("format_profile"), "check_media": body.get("check_media", False),
                                        "array_uuid": volume["array_uuid"], "filesystem_uuid": volume["filesystem_uuid"]})
            if body["mode"] == "create-raid1-2":
                assert body == {"revision": self.layout["revision"], "mode": "create-raid1-2", "disks": ["d" * 64, "e" * 64],
                                "name": "Archivio-2", "format_profile": "thorough", "check_media": True}
                return self.write(200, {"schema": 1, "mode": body["mode"], "raid_level": "raid1", "plan_id": "8" * 32,
                                        "confirmation": "2a39918289cc", "expires_in": 120,
                                        "partition_table": "gpt", "filesystem": "ext4", "name": body["name"],
                                        "format_profile": "thorough", "check_media": True,
                                        "layout": [{"disk": disk, "partition": 1, "start_bytes": 1048576,
                                                    "size_bytes": 1048576000, "role": "raid-member"} for disk in body["disks"]]})
            if body["mode"] == "create-primary-raid1":
                assert self.first_setup_fixture and body == {
                    "revision": self.layout["revision"], "mode": "create-primary-raid1", "disks": ["c" * 64, "d" * 64],
                }
                return self.write(200, {
                    "schema": 1, "mode": body["mode"], "plan_id": "e" * 32,
                    "confirmation": "8dc826370eab", "expires_in": 120,
                    "partition_table": "gpt", "filesystem": "ext4",
                    "activation": "unexpected" if self.first_setup_bad_activation else "mount-managed",
                    "layout": [{"disk": disk, "partition": 3, "start_bytes": 1048576,
                                "size_bytes": 1048576000, "role": "raid1-member"} for disk in body["disks"]],
                })
            if self.layout.get("managed") and body["mode"].endswith("-managed"):
                mode = body["mode"]
                assert body["revision"] == self.layout["revision"]
                assert body["disks"] == (["d" * 64, "e" * 64] if mode == "recreate-managed" else [])
                members = body["disks"] or self.layout["managed"]["members"]
                Fixture.managed_layout_mode = mode
                return self.write(200, {"schema": 1, "mode": mode, "plan_id": "c" * 32,
                                        "confirmation": "8dc826370eab", "expires_in": 120,
                                        "partition_table": "gpt" if mode == "recreate-managed" else "unchanged",
                                        "filesystem": "ext4" if mode in {"format-managed", "recreate-managed"} else None,
                                        "array_uuid": self.layout["managed"]["array_uuid"],
                                        "filesystem_uuid": self.layout["managed"]["filesystem_uuid"],
                                        "replacement_members": mode == "recreate-managed",
                                        "format_profile": body.get("format_profile"), "check_media": body.get("check_media", False),
                                        "layout": [{"disk": disk, "partition": 3, "role": "raid1-member"} for disk in members]})
            if body["mode"] == "raid1-pair":
                assert body == {"revision": self.layout["revision"], "mode": "raid1-pair", "disks": ["c" * 64, "d" * 64]}
                return self.write(200, {"schema": 1, "mode": body["mode"], "plan_id": "b" * 32,
                                        "confirmation": "8dc826370eab", "expires_in": 120,
                                        "partition_table": "gpt", "filesystem": "ext4",
                                        "layout": [{"disk": disk, "partition": 3, "start_bytes": 1048576,
                                                    "size_bytes": 1048576000, "role": "raid1-member"} for disk in body["disks"]]})
            assert body == {"revision": self.layout["revision"], "mode": "format-partition", "disks": ["b" * 64], "partition": 1}
            return self.write(200, {"schema": 1, "mode": body["mode"], "plan_id": "a" * 32,
                                    "confirmation": "6b3133cfea22", "expires_in": 120,
                                    "partition_table": "unchanged", "filesystem": "ext4",
                                    "layout": [{"disk": "b" * 64, "partition": 1, "start_bytes": 1048576,
                                                "size_bytes": 1048576000, "role": "filesystem"}]})
        if body.get("plan_id") == "f" * 32:
            assert action == "commit" and body["confirmation"] == "145d3bccfe29"
            request = self.recovery_plan
            mode = request["mode"]
            array_uuid = request["array_uuid"]
            row = next(item for item in self.layout["recoveries"] if item["array_uuid"] == array_uuid)
            if mode == "assemble-degraded":
                row.update(assemble=False, replace=True)
                self.layout["arrays"].append({"uuid": array_uuid, "device": "/dev/md0", "level": row["level"],
                                              "member_count": 2, "state": "readonly", "mounted": False,
                                              "mountpoints": [], "degraded": 1, "sync_action": "idle", "members": []})
            elif mode == "prepare-replacement":
                replacement, = row["candidates"]
                replacement["blank"] = False
                partition, = replacement["partitions"]
                self.layout["disks"] = [
                    {**disk, "partitions": [{"number": partition["number"], "size_bytes": partition["size_bytes"],
                                            "start_bytes": 1048576}]} if disk["id"] == replacement["disk"] else disk
                    for disk in self.layout["disks"]
                ]
                self.layout["revision"] = "e" * 64
            elif mode == "reconcile-replacement":
                assert row["reconcile"] and row["replacement_pending"]
                row.update(reconcile=False, replacement_pending=False)
            else:
                row.update(replace=False, replacement_pending=True)
                array = next(item for item in self.layout["arrays"] if item["uuid"] == array_uuid)
                array.update(state="active", sync_action="recover")
            self.layout["job"] = {"id": "f" * 32, "phase": "prepared", "mode": mode, "array_uuid": array_uuid,
                                  "message": "Fixture completata."}
            return self.write(200, {"schema": 1, "job": self.layout["job"]})
        if body.get("plan_id") == "9" * 32:
            assert action == "commit" and body["confirmation"] == "a5c709ab523e"
            array = next(row for row in self.layout["arrays"] if row["uuid"] == self.rejoin_uuid)
            array.update(rejoin=False, sync_action="recover")
            self.layout["job"] = {"id": "9" * 32, "phase": "prepared", "mode": "rejoin-member",
                                  "array_uuid": array["uuid"], "message": "Segui la ricostruzione nello stato del RAID."}
            return self.write(200, {"schema": 1, "job": self.layout["job"]})
        if self.first_setup_fixture and body.get("plan_id") == "e" * 32:
            assert action == "commit" and body["confirmation"] == "8dc826370eab"
            self.layout.update(
                revision="f" * 64,
                managed={"state": "unmounted", "access": "unmounted", "array_uuid": "aaaaaaaa:bbbbbbbb:cccccccc:dddddddd",
                         "filesystem_uuid": "aaaaaaab-1234-4321-8765-000000000001", "members": ["c" * 64, "d" * 64]},
                choices=[{"mode": "mount-managed", "available": True, "target": "managed", "disks": 0, "candidates": []}],
                job={"id": "e" * 32, "phase": "prepared", "mode": "create-primary-raid1", "message": "Fixture completata."},
            )
            return self.write(200, {"schema": 1, "job": self.layout["job"]})
        if body.get("plan_id") == "c" * 32:
            assert action == "commit" and body["confirmation"] == "8dc826370eab"
            mode = self.managed_layout_mode
            if mode == "unmount-managed":
                self.layout["managed"]["state"] = "unmounted"
                for choice in self.layout["choices"]:
                    choice["available"] = choice["mode"] != "unmount-managed"
            if self.first_setup_fixture and mode == "mount-managed":
                self.layout["managed"].update(state="mounted", access="read-write")
                self.layout["choices"] = [{"mode": "unmount-managed", "available": True, "target": "managed",
                                           "disks": 0, "candidates": []}]
            self.layout["job"] = {"id": "c" * 32, "phase": "prepared", "mode": mode, "message": "Fixture completata."}
            return self.write(200, {"schema": 1, "job": self.layout["job"]})
        assert action == "commit" and body == {"plan_id": "a" * 32, "confirmation": "6b3133cfea22"}
        self.layout["job"] = {"id": "a" * 64, "phase": "prepared", "mode": "format-partition",
                              "message": "Fixture completata.", "filesystem_uuid": "fixture-id"}
        return self.write(200, {"schema": 1, "job": self.layout["job"]})

    def change_accounts(self, action, body):
        doc = self.accounts
        if not self.accounts_authorized:
            return self.write(401, {})
        if body["revision"] != doc["revision"]:
            return self.write(409, {"error": "revision_conflict"})
        name = body["name"]
        users = doc["users"]
        groups = doc["groups"]
        if action == "account-create":
            users.append({"name": name, "uid": 3001, "gid": 65534, "password_configured": False})
        elif action == "account-password":
            assert body["password"] == "synthetic-lab-password"
            users[1]["password_configured"] = True
        elif action == "account-lock":
            users[1]["password_configured"] = False
        elif action == "account-remove":
            users[:] = [user for user in users if user["name"] != name]
            for group in groups:
                group["members"] = [member for member in group["members"] if member != name]
        elif action == "group-create":
            groups.append({"name": name, "gid": 3101, "members": []})
        elif action == "group-members":
            next(group for group in groups if group["name"] == name)["members"] = body["members"]
        elif action == "group-remove":
            groups[:] = [group for group in groups if group["name"] != name]
        else:
            return self.write(400, {"error": "invalid_native_account_request"})
        doc["revision"] = f'{int(doc["revision"], 16) + 1:064x}'
        return self.write(200, doc)

    def change_access(self, action, body):
        if body["revision"] != self.access["revision"]:
            return self.write(409, {"message": "Revisione scaduta."})
        if action == "setup":
            assert self.first_setup_fixture and self.access["setup_available"] and set(body) == {"revision"}
            assert self.access["users"] == []
            self.access["setup_available"] = False
            return self.write(200, self.access)
        name = body["name"]
        if action == "create":
            row = {"name": name, "permission": body["permission"]}
            if body.get("identity") == "linux":
                assert body["password"] == "synthetic-linux-password"
                row.update(uid=3001, gid=65534, linked=True, syncing=False)
                self.access["linux_candidates"] = []
            else:
                assert body["password"] == "sample-lab-password"
            self.access["users"].append(row)
        elif action == "permission":
            self.access["users"][0]["permission"] = body["permission"]
        elif action == "revoke":
            self.access["users"] = []
        else:
            assert action == "password" and body["password"] == "new-sample-password"
        self.access["revision"] = str(int(self.access["revision"][0], 16) + 1)[-1] * 64
        if action == "permission" and self.access_restart_failure:
            return self.write(503, {"message": "Riavvio Samba non confermato."})
        return self.write(200, self.access)

    def log_message(self, *_args):
        pass


def browser_request(base, path, data=None, method=None):
    body = None if data is None else json.dumps(data).encode()
    request = Request(base + path, data=body, method=method, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)["value"]


def eventually(check, timeout=7):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.05)
    raise AssertionError("browser control timed out")


def exercise_primary_permission(run):
    """Linux users report the primary Samba grant, separately from saved rules and service state."""
    original = Fixture.access
    alice = Fixture.accounts["users"][-1]
    assert alice["name"] == "alice"
    assert run("""
        const panel = document.querySelector('#accounts');
        return panel.querySelector('a[href="#services"]') &&
          panel.querySelector('a[href="#share-permissions"]').getClientRects().length > 0 &&
          panel.textContent.includes('solo la condivisione principale');
    """)

    def check(expected, *, groups=True, writable=True, **updates):
        row = dict(original["users"][0], syncing=False, **updates)
        Fixture.access = dict(original, primary_by_group=groups, writable=writable, users=[row])
        run("document.querySelector('#accounts-reload').click()")
        eventually(lambda: run("return !document.querySelector('#accounts-reload').disabled"))
        actual = run("""
            const cell = document.querySelector('#accounts-user-alice').closest('tr')
              .querySelector('[data-label="Concessione Samba"]');
            return [cell.querySelector('a[href="#access"]').textContent, cell.querySelector('small').textContent,
              document.querySelector('#accounts-volume').hidden];
        """)
        assert actual == [expected, original["share"], writable], actual

    try:
        # Identical local memberships. Only the server knows the group's grant on this share.
        check("Lettura e scrittura", primary_permission="write")
        check("Sola lettura", primary_permission="read", permission="write")
        check("Nessun permesso", primary_permission="none", permission="read")
        check("Sola lettura", primary_permission="read", writable=False)
        temporary = "Permesso temporaneamente non disponibile"
        reads = Fixture.calls.count("/api/access")
        check(temporary, groups=False, primary_permission="unavailable", permission="write")
        assert Fixture.calls.count("/api/access") - reads == 3
        assert run("return document.querySelector('#accounts-users').textContent.includes("
                   "'Regola individuale salvata · Lettura e scrittura')")
        check("Permesso non disponibile", primary_permission="unexpected", permission="read")
        check("Non collegato", linked=False, primary_permission="write")
        check("Permesso non disponibile", uid=3002, primary_permission="write")
        alice["password_configured"] = False
        check("Password bloccata", primary_permission="unavailable")
        alice["password_configured"] = True
        # Legacy replies omit primary_permission.
        check("Ereditato dai gruppi", permission="write")
        check("Nessun permesso", groups=False, permission="groups")
        check("Lettura e scrittura", groups=False, permission="write")
        check("Sola lettura", groups=False, permission="write", writable=False)
        unavailable = Fixture.access
        unavailable["users"][0]["primary_permission"] = "unavailable"
        granted = dict(unavailable["users"][0], primary_permission="write")
        Fixture.access = dict(unavailable, writable=True, users=[granted])
        writes = Fixture.account_writes
        cell = "document.querySelector('#accounts-user-alice').closest('tr').cells[3]"
        Fixture.access_replies = [(503, {}), (200, unavailable)]
        run("document.querySelector('#accounts-reload').click()")
        assert run(f"return {cell}.textContent") == temporary
        eventually(lambda: run(f"return {cell}.querySelector('a')?.textContent") == temporary)
        eventually(lambda: run(f"return {cell}.querySelector('a')?.textContent") == "Lettura e scrittura")
        assert Fixture.account_writes == writes
        Fixture.access_replies = [(200, unavailable)]
        run("document.querySelector('#accounts-reload').click()")
        eventually(lambda: run(f"return {cell}.querySelector('a')?.textContent") == temporary)
        reads = Fixture.calls.count("/api/access")
        run("location.hash = 'services'")
        eventually(lambda: run("return document.querySelector('#accounts').hidden"))
        time.sleep(0.6)
        assert Fixture.calls.count("/api/access") == reads
        assert not run("return document.querySelector('#accounts-users').textContent")
    finally:
        alice["password_configured"] = True
        Fixture.access = original


def exercise_apps(run, screenshot, screenshots):
    run("location.hash = 'apps'; window.confirm = () => true")
    eventually(lambda: run("return document.querySelector('#apps-empty')?.hidden === false"))
    eventually(lambda: run("return document.querySelector('#apps-release').textContent.includes('1.0-stable-rc3') && "
                           "document.querySelector('#apps-root').textContent === 'Sola lettura · noload'"))

    def inspect(contents):
        run("const transfer = new DataTransfer();"
            f"transfer.items.add(new File([{json.dumps(contents)}], 'test.swu'));"
            "const input = document.querySelector('#apps-file'); input.files = transfer.files;"
            "input.dispatchEvent(new Event('change')); document.querySelector('#apps-upload').requestSubmit()")

    inspect("modified")
    eventually(lambda: "Firma non valida" in run("return document.querySelector('#apps-message').textContent"))
    assert run("return document.querySelector('#apps-install').disabled")
    invalid = ("invalid-work", "bad-key", "elevation", "bad-id", "oversized")
    for package in invalid:
        inspect(package)
        eventually(lambda: "priorità non compatibile" in run("return document.querySelector('#apps-message').textContent"))
        assert run("return document.querySelector('#apps-install').disabled && !document.querySelector('#apps-preview').textContent")
    inspect("new-profile")
    eventually(lambda: run("return !document.querySelector('#apps-install').disabled"))
    assert run("return document.querySelector('#apps-preview').textContent.includes("
               "'servizio ordinario · index in background · preview ordinario')")
    inspect("signed-work")
    eventually(lambda: run("return !document.querySelector('#apps-install').disabled"))
    assert run("const preview = document.querySelector('#apps-preview').textContent; "
               "return preview.includes('Richiesta di priorità firmata e ammessa dal NAS') && "
               "preview.includes('servizio ordinario · scanner in background') && "
               "preview.includes('Effetto sui processi non verificato')")
    inspect("signed-fixture")
    eventually(lambda: run("return !document.querySelector('#apps-install').disabled"))
    assert "Applicazione di prova" in run("return document.querySelector('#apps-preview').textContent")
    assert run("const preview = document.querySelector('#apps-preview').textContent; "
               "return preview.includes('eredita la priorità') && !preview.includes('scanner')")
    run("document.querySelector('#apps-install').click()")
    eventually(lambda: "Ripristina 1" in run("return document.querySelector('#apps-list').textContent"))
    if screenshots:
        run("if (document.body.dataset.theme === 'light') document.querySelector('#theme-toggle').click();"
            "document.activeElement.blur()")
        eventually(lambda: run("return getComputedStyle(document.querySelector('#apps-refresh')).color === "
                               "'rgb(246, 245, 238)'"))
        (screenshots / "revival-aggiornamenti-pacchetti.png").write_bytes(b64decode(screenshot()))
    run("document.querySelector('#apps-list button').click()")
    eventually(lambda: "Versione precedente ripristinata" in run("return document.querySelector('#apps-message').textContent"))
    run("document.querySelector('#apps-list button').click()")
    eventually(lambda: "I dati sono conservati" in run("return document.querySelector('#apps-message').textContent"))
    assert run("return document.querySelector('#apps-list').rows.length === 0")
    assert [action for action, _ in Fixture.app_actions] == ["inspect"] * (4 + len(invalid)) + ["install", "rollback", "uninstall"]
    assert Fixture.app_actions[-4][1] == Fixture.app_actions[-3][1]


def exercise_media(run, screenshot, screenshots):
    run("location.hash = 'services/media'")
    eventually(lambda: run("return document.querySelector('#media-uninstalled')?.hidden === false"))
    assert run("return document.querySelector('#media-service').hidden")
    Fixture.media_state.update(installed=True, enabled=True, running=False, version="1.0.0",
                               reason="media_volume_unavailable",
                               port=8200, directories=["/volume/Video HD", "/volume/Musica"],
                               indexed={"video": 3, "audio": 7, "photos": 0}, index_state="idle",
                               last_index=1731731217, active_streams=None, rss_kib=8192)
    run("document.querySelector('#media-reload').click()")
    start = "'[data-media-action=start]'"
    eventually(lambda: run(f"return document.querySelector({start}).disabled && "
                           "document.querySelector('#media-reason').textContent.includes('volume montato')"))
    Fixture.media_state.update(reason="stopped")
    eventually(lambda: run("return !document.querySelector('#media-reload').disabled"))
    run("document.querySelector('#media-reload').click()")
    eventually(lambda: run(f"return !document.querySelector({start}).disabled"))
    assert run("return document.querySelector('#media-directory-list').children.length === 2 && "
               "document.querySelector('#media-indexed').textContent === '10' && "
               "document.querySelector('#media-streams').textContent === 'n.d.'")
    assert Fixture.media_logs == 0
    run(f"document.querySelector({start}).click()")
    eventually(lambda: run("return document.querySelector('#media-status').textContent === 'Attivo'"))
    Fixture.media_state.update(indexed={"video": 0, "audio": 0, "photos": 0}, index_state="idle")
    eventually(lambda: run("return !document.querySelector('#media-reload').disabled"))
    run("document.querySelector('#media-reload').click()")
    eventually(lambda: run("return document.querySelector('#media-index-state').textContent === 'Completata' && "
                           "document.querySelector('#media-defer-reason').textContent.includes('possa leggere')"))
    Fixture.media_state.update(indexed={"video": 3, "audio": 7, "photos": 0})
    eventually(lambda: run("return !document.querySelector('#media-reload').disabled"))
    run("document.querySelector('#media-reload').click()")
    eventually(lambda: run("return document.querySelector('#media-indexed').textContent === '10' && "
                           "document.querySelector('#media-defer-reason').hidden"))
    assert not Fixture.media_catalog_reads
    run("""
        const canPlayType = HTMLMediaElement.prototype.canPlayType;
        HTMLMediaElement.prototype.canPlayType = function(mime) {
          return mime === 'video/x-matroska' ? '' : canPlayType.call(this, mime);
        };
        Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {
          writeText: async value => { window.copiedMediaLink = value; },
        }});
    """)
    run("document.querySelector('#media-playback summary').click()")
    eventually(lambda: run("return document.querySelectorAll('#media-videos .media-play').length === 1"))
    assert run("""
        const link = document.querySelector('#media-videos .media-play');
        return link.href === 'http://192.168.50.50:8200/MediaItems/22.mp4' &&
          link.target === '_blank' && link.relList.contains('noopener') &&
          document.querySelector('#media-videos span').textContent === 'Prova <HD>.mp4';
    """)
    assert run("return document.querySelectorAll('#media-videos li').length === 2")
    run("document.querySelector('#media-videos .media-copy').click()")
    eventually(lambda: run("return window.copiedMediaLink === 'http://192.168.50.50:8200/MediaItems/23' && "
                           "document.querySelector('#media-catalog-message').textContent.includes('copiato')"))
    run("navigator.clipboard.writeText = async () => { throw new Error('denied'); }; "
        "document.querySelector('#media-videos .media-copy').click()")
    eventually(lambda: run("return document.querySelector('#media-catalog-message').textContent"
                           ".includes('http://192.168.50.50:8200/MediaItems/23')"))
    run("document.querySelector('#media-catalog-next').click()")
    eventually(lambda: run("return document.querySelector('#media-videos span').textContent === 'Secondo.mp4'"))
    run("document.querySelector('#media-catalog-prev').click()")
    eventually(lambda: run("return document.querySelector('#media-videos span').textContent === 'Prova <HD>.mp4'"))
    assert Fixture.media_catalog_reads == [0, 23, 0]
    run("document.querySelector('[data-media-action=index]').click()")
    eventually(lambda: run("return document.querySelector('#media-defer-reason').textContent.includes('standby')"))
    run("document.querySelector('#media-diagnostics summary').click()")
    eventually(lambda: Fixture.media_logs == 1 and
               run("return document.querySelector('#media-log').textContent.includes('Indice pronto')"))
    if screenshots:
        (screenshots / "revival-media.png").write_bytes(b64decode(screenshot()))
    run("document.querySelector('[data-media-action=restart]').click()")
    eventually(lambda: Fixture.media_actions[-1] == "restart" and
               run("return !document.querySelector('[data-media-action=stop]').disabled"))
    run("document.querySelector('[data-media-action=stop]').click()")
    eventually(lambda: run("return document.querySelector('#media-status').textContent === 'Fermo'"))
    assert run("return document.querySelector('#media-playback').hidden")
    assert Fixture.media_actions == ["start", "index", "restart", "stop"]
    run("location.hash = document.querySelector('#media a[href=\"#settings/media\"]').hash")
    eventually(lambda: run("return document.querySelector('#settings-domain').value === 'media' && "
                           "document.querySelector('#settings-field-7')?.value === '8200'"))
    assert run("return document.querySelector('label[for=settings-field-4]').textContent.includes('pubblicate')")
    run("const port = document.querySelector('#settings-field-7'); port.value = '8201';"
        "port.dispatchEvent(new Event('input', {bubbles:true}));"
        "document.querySelector('[data-settings-action=save]').click()")
    eventually(lambda: Fixture.media_settings["values"]["port"] == 8201 and
               run("return !document.querySelector('[data-settings-action=apply]').disabled"))
    run("document.querySelector('[data-settings-action=apply]').click()")
    eventually(lambda: run("return document.querySelector('#settings-message').textContent === 'Modifiche applicate.'"))


def exercise_system_update(run):
    eventually(lambda: run("return !document.querySelector('#system-update-upload').hidden"))
    assert run("return document.querySelector('#system-update-arm').hidden")
    run("const transfer = new DataTransfer(); transfer.items.add(new File(['fixture'], 'system.swu'));"
        "document.querySelector('#system-update-file').files = transfer.files;"
        "document.querySelector('#system-update-upload').requestSubmit()")
    def text(selector):
        return run(f"return document.querySelector('#system-update-{selector}').textContent")

    eventually(lambda: "Spazio insufficiente" in text("status"))
    assert not Fixture.update_chunks and Fixture.update["phase"] == "empty"
    Fixture.update["available_kib"] = 230000
    run("document.querySelector('#system-update-recheck').click()")
    eventually(lambda: "Seleziona" in text("status"))
    run("document.querySelector('#system-update-upload').requestSubmit()")
    eventually(lambda: "Samba" in text("status"))
    assert run("return document.querySelector('#system-update-arm').hidden")
    assert "In uso " + "b" * 16 in text("images") and "Candidata " + "a" * 16 in text("images")
    Fixture.update["blocker"] = ""
    run("document.querySelector('#system-update-recheck').click()")
    eventually(lambda: run("return !document.querySelector('#system-update-arm').hidden"))
    assert Fixture.update_chunks == [b"fixt", b"ure"]
    run("document.querySelector('#system-update-arm').click()")
    eventually(lambda: "Richiesta salvata" in run("return document.querySelector('#system-update-status').textContent"))
    assert Fixture.update["phase"] == "armed"
    before = len(Fixture.calls)
    Fixture.update.update(phase="installed", confirmed_by="ssh", smb_autostart=False)
    Fixture.update["images"]["current"] = "a" * 16
    eventually(lambda: run("return !document.querySelector('#system-update-services').hidden"))
    assert "In uso " + "a" * 16 in text("images")
    assert not {"/api/remote", "/api/config", "/api/media", "/api/amule"}.intersection(Fixture.calls[before:])
    Fixture.telemetry_override = {"mounts": [{"name": "/"}]}
    try:
        run("document.querySelector('#system-update-services').click()")
        eventually(lambda: "Stato al momento" in text("results"))
        report = text("results")
        assert "Volume dati · non montato" in report and "avvio confermato via SSH" in report
        assert "Samba · avvio automatico disabilitato · attivo" in report
        assert "SFTP amministrativo" in report
    finally:
        Fixture.telemetry_override = {}
    run("document.querySelector('#system-update-services').click()")
    eventually(lambda: "Stato al momento" in text("results"))
    assert "Volume dati · lettura e scrittura" in text("results")
    assert Fixture.calls[before:].count("/api/remote") == 2


def exercise_torrents(run, screenshot, press, screenshots):
    def value(selector, expression="textContent"):
        return run(f"return document.querySelector({json.dumps(selector)}).{expression}")

    def click(selector):
        run(f"document.querySelector({json.dumps(selector)}).click()")

    def wait_text(selector, text):
        eventually(lambda: text in run(
            f"return document.querySelector({json.dumps(selector)})?.textContent ?? ''"))

    def rows():
        return run("return Array.from(document.querySelectorAll('#torrents-queue tr:not([hidden]) .torrent-name'), "
                   "name => name.textContent)")

    def torrent_detail():
        return run("return Object.fromEntries(Array.from(document.querySelectorAll('#torrents-detail dl > div:not([hidden])'), "
                   "row => [row.querySelector('dt').textContent, row.querySelector('dd').textContent]));")

    def timers():
        return run("return Array.from(torrentTimers.values(), timer => timer.delay)")

    def upload(contents, *, drop=False):
        run('const transfer = new DataTransfer();'
            f"transfer.items.add(new File([{json.dumps(contents)}], 'fixture.torrent'));" + (
                "const zone = document.querySelector('#torrents-dropzone');"
                "window.torrentDropPrevented = !zone.dispatchEvent(new DragEvent('dragover', {cancelable: true, dataTransfer: transfer}));"
                "window.torrentDropHighlight = zone.dataset.drop;"
                "zone.dispatchEvent(new DragEvent('drop', {cancelable: true, dataTransfer: transfer}));" if drop else
                "document.querySelector('#torrents-file').files = transfer.files;"
                "document.querySelector('#torrents-file-form').requestSubmit();"))

    assert not Fixture.torrent_reads and not Fixture.torrent_actions
    # Control the timers while keeping Firefox's actual requests and event processing.
    run("""
      const schedule = window.setTimeout;
      const cancel = window.clearTimeout;
      window.torrentTimers = new Map();
      window.magnetTimers = new Map();
      let id = 0;
      window.setTimeout = (callback, delay, ...args) => {
        const timers = delay === 5000 ? magnetTimers : delay === 15000 || delay === 30000 ? torrentTimers : null;
        if (!timers) return schedule(callback, delay, ...args);
        timers.set(--id, {delay, callback});
        return id;
      };
      window.clearTimeout = id => id < 0 ? torrentTimers.delete(id) || magnetTimers.delete(id) : cancel(id);
      window.tickTorrents = () => {
        const [id, timer] = torrentTimers.entries().next().value;
        torrentTimers.delete(id);
        timer.callback();
      };
      window.tickMagnet = () => {
        const [id, timer] = magnetTimers.entries().next().value;
        magnetTimers.delete(id);
        timer.callback();
      };
      window.restoreTorrentTimers = () => { window.setTimeout = schedule; window.clearTimeout = cancel; };
    """)
    run("location.hash = 'services/torrents'")
    wait_text("#torrents-crypto-status", "fallback software")
    eventually(lambda: timers() == [15000])
    assert Fixture.torrent_reads.count(("list", 0)) == 1 and len(Fixture.torrent_reads) == 2
    assert not Fixture.torrent_actions
    assert value("#torrents-web-port") == run("return location.port")
    assert value("#torrents-queue progress", "value") == .5 and not value("#torrents-sample", "hidden")
    assert value("#torrents-selection") == "Album sintetico"
    assert value("#torrents-selection-hash") == Fixture.torrent_hash[:8].upper()
    selected_row = '#torrents-queue tr[data-selected=true]'
    assert "1,5 KiB di contenuto" in value(selected_row)
    assert value(selected_row + " .torrent-logical-progress") == "1 KiB / 2 KiB logici validi"
    metrics = torrent_detail()
    assert (metrics["Dimensione dei file"], metrics["Dimensione logica"], metrics["Padding virtuale"]) == ("1,5 KiB", "2 KiB", "512 B")
    assert (metrics["Dati logici validi"], metrics["Dati logici rimanenti"]) == ("1 KiB", "1 KiB")
    assert metrics["Scaricato dalla rete"] == "64 KiB"
    if screenshots:
        run("document.querySelector('#torrents-inspector').scrollIntoView({block: 'center', behavior: 'instant'})")
        (screenshots / "revival-torrent-padding.png").write_bytes(b64decode(screenshot()))
    assert "Album sintetico" in value("#torrents-toolbar-target")
    assert run("return [...document.querySelectorAll('.torrent-command')].every(button => "
               "button.textContent.trim() && button.getAttribute('aria-describedby') === 'torrents-toolbar-target' && "
               "getComputedStyle(button.firstElementChild, '::before').content === '\"\"')")

    click('#torrents-queue [data-sort="name"]')
    assert rows() == ["Album sintetico", "Download sospeso", "Seed archivio", "Verifica immagine"]
    click('#torrents-queue [data-sort="name"]')
    assert rows() == ["Verifica immagine", "Seed archivio", "Download sospeso", "Album sintetico"]
    assert value('#torrents-queue [data-sort="name"]', "parentElement.getAttribute('aria-sort')") == "descending"
    click('#torrents-queue [data-sort="download"]')
    assert rows()[-1] == "Album sintetico"
    click('#torrents-queue [data-sort="download"]')
    assert rows()[0] == "Album sintetico"
    click('[data-torrent-filter="seed"]')
    assert rows() == ["Seed archivio"]
    assert not run("return Boolean(document.querySelector('#torrents-queue tr[hidden][data-selected=true]'))")
    metrics = torrent_detail()
    assert metrics["Dimensione"] == "2 KiB" and "Padding virtuale" not in metrics
    click('[data-torrent-filter="all"]')
    run("Array.from(document.querySelectorAll('.torrent-name')).find(n => n.textContent === 'Verifica immagine').click()")
    assert "Padding virtuale" not in torrent_detail()
    run("const field = document.querySelector('#torrents-search'); field.value = 'SiNtEtICo';"
        "field.dispatchEvent(new Event('input'))")
    assert rows() == ["Album sintetico"]
    run("const field = document.querySelector('#torrents-search'); field.value = 'nessun risultato';"
        "field.dispatchEvent(new Event('input'))")
    assert not rows() and not value("#torrents-no-results", "hidden")
    assert value('[data-torrent-command="remove"]', "disabled")
    run("const field = document.querySelector('#torrents-search'); field.value = '';"
        "field.dispatchEvent(new Event('input'))")
    run("Array.from(document.querySelectorAll('.torrent-name')).find(n => n.textContent === 'Album sintetico').click()")
    assert value("#torrents-selection") == "Album sintetico"
    assert not value('[data-torrent-command="pause"]', "disabled")
    assert value('[data-torrent-command="resume"]', "disabled")
    assert not Fixture.torrent_actions

    run("const tab = document.querySelector('#torrent-tab-general'); tab.focus();"
        "tab.dispatchEvent(new KeyboardEvent('keydown', {bubbles:true, key:'ArrowRight'}))")
    wait_text("#torrents-detail", "clip-fixture.bin")
    assert "40%" in value("#torrents-detail")
    assert run("""const files = document.querySelectorAll('#torrents-detail tbody tr');
                  return files[1].textContent.includes('Padding virtuale') && files[1].textContent.includes('512 B') &&
                         !files[1].querySelector('select') && !files[2].textContent.includes('Padding virtuale') &&
                         !!files[2].querySelector('select');""")
    assert run("return document.activeElement.id === 'torrent-tab-files' && "
               "document.querySelector('#torrents-detail').getAttribute('aria-labelledby') === 'torrent-tab-files'")
    assert run("const files = document.querySelector('#torrents-detail [role=region]'); files.focus(); "
               "return document.activeElement === files && files.getAttribute('aria-label') === 'File'")
    assert Fixture.torrent_actions == [("files", {"hash": Fixture.torrent_hash})]
    click('[data-torrent-tab="peers"]')
    wait_text("#torrents-detail", "192.0.2.10:40400")
    assert "Peer di prova" in value("#torrents-detail") and "Entrante" in value("#torrents-detail")
    click('[data-torrent-tab="trackers"]')
    wait_text("#torrents-detail", "https://tracker.example.test")
    click('[data-torrent-tab="pieces"]')
    wait_text("#torrents-detail", "6 / 8 pezzi completati")
    assert run("return document.querySelectorAll('.torrent-piece-map span').length") == 2
    click('[data-torrent-tab="stats"]')
    wait_text("#torrents-detail", "Sessione")
    assert torrent_detail()["Scaricato dal torrent"] == "64 KiB"
    assert Fixture.torrent_actions == [(action, {"hash": Fixture.torrent_hash})
                                      for action in ("files", "peers", "trackers", "pieces")]
    assert len(Fixture.torrent_reads) == 2

    click('[data-torrent-tab="general"]')
    run("window.torrentPriority = document.querySelector('#torrents-detail select'); torrentPriority.focus()")
    Fixture.torrents[0].update(done_bytes=1536, download_bps=65536)
    run("tickTorrents()")
    eventually(lambda: run("return document.querySelector('tr[data-selected=true] progress').value === .75"))
    assert run("return document.activeElement === torrentPriority")
    assert "64 KiB/s" in value("#torrents-queue")
    Fixture.torrent_unavailable = True
    eventually(lambda: timers() == [15000])
    run("tickTorrents()")
    wait_text("#torrents-state", "Coda non aggiornata")
    assert run("return document.querySelector('tr[data-selected=true] progress').value === .75 && torrentPriority.disabled")
    assert value('[data-torrent-command="pause"]', "disabled")
    assert timers() == [30000]
    Fixture.torrent_unavailable = False
    run("tickTorrents()")
    eventually(lambda: run("return !torrentPriority.disabled"))
    run("Object.defineProperty(document, 'hidden', {configurable: true, value: true});"
        "document.dispatchEvent(new Event('visibilitychange'))")
    assert not timers()
    run("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
    eventually(lambda: timers() == [15000])

    click('[data-torrent-command="pause"]')
    wait_text("#torrents-queue tr[data-selected=true]", "In pausa")
    assert Fixture.torrent_actions[-1] == ("pause", {"hash": Fixture.torrent_hash})
    eventually(lambda: not value('[data-torrent-command="stop"]', "disabled"))
    assert value('[data-torrent-command="resume"]') == "Riprendi"
    click('[data-torrent-command="stop"]')
    wait_text("#torrents-queue tr[data-selected=true]", "Arrestato")
    assert Fixture.torrent_actions[-1] == ("stop", {"hash": Fixture.torrent_hash})
    eventually(lambda: not value('[data-torrent-command="resume"]', "disabled"))
    assert value('[data-torrent-command="stop"]', "disabled")
    assert value('[data-torrent-command="resume"]') == "Avvia"
    click('[data-torrent-command="resume"]')
    wait_text("#torrents-queue tr[data-selected=true]", "In download")
    assert Fixture.torrent_actions[-1] == ("resume", {"hash": Fixture.torrent_hash})
    eventually(lambda: not value("#torrents-next", "disabled"))
    click("#torrents-next")
    wait_text("#torrents-queue", "Seconda pagina")
    assert Fixture.torrent_reads[-1] == ("list", 4)
    click("#torrents-previous")
    wait_text("#torrents-queue", "Album sintetico")

    click("#torrents-open-add")
    assert value("#torrents-add-panel", "open")
    assert value("#torrents-add-completion-row", "hidden")
    assert value("#torrents-add-context", "hidden")
    assert "/srv/revival/torrents/files" in value("#torrents-destination")
    uploads = len(Fixture.torrent_actions)
    run("const form = document.querySelector('#torrents-file-form'); const transfer = new DataTransfer();"
        "transfer.items.add(new File([new Uint8Array(1024 * 1024 + 1)], 'too-large.torrent'));"
        "form.elements.torrent.files = transfer.files; form.requestSubmit()")
    wait_text("#torrents-add-feedback", "1 MiB")
    assert len(Fixture.torrent_actions) == uploads
    upload("missing-hash")
    wait_text("#torrents-add-feedback", "non ha confermato")
    assert Fixture.torrent_actions[-1] == ("add-file", b"missing-hash")
    assert value("#torrents-file", "files.length") == 1 and value("#torrents-add-panel", "open")

    press("\ue00c")
    assert not value("#torrents-add-panel", "open")
    assert run("return document.activeElement.id === 'torrents-open-add'")
    click("#torrents-next")
    wait_text("#torrents-queue", "Seconda pagina")
    click("#torrents-open-add")
    upload("selected-file")
    wait_text("#torrents-state", "Torrent aggiunto")
    assert Fixture.torrent_actions[-1] == ("add-file", b"selected-file")
    assert Fixture.torrent_reads[-1] == ("list", 0)
    assert value("#torrents-selection") == "Torrent da file"
    assert value("#torrents-file", "files.length") == 0 and not value("#torrents-add-panel", "open")

    click("#torrents-open-add")
    upload("selected-file")
    wait_text("#torrents-add-feedback", "già presente")
    assert rows().count("Torrent da file") == 1 and value("#torrents-file", "files.length") == 1
    assert value("#torrents-add-panel", "open")
    magnet = "magnet:?xt=urn:btih:" + "C" * 40
    run('document.querySelector("#torrents-source-file").focus()')
    press("\ue014")
    assert value("#torrents-source-magnet", "checked")
    run("const form = document.querySelector('#torrents-magnet-form');"
        f"form.elements.magnet.value = {json.dumps(magnet)}; form.requestSubmit()")
    wait_text("#torrents-selection", "Torrent da magnet")
    assert Fixture.torrent_actions[-1] == ("add", {"magnet": magnet})
    assert value("#torrents-magnet", "value") == "" and not value("#torrents-add-panel", "open")
    assert "Ricerca metadati" in value("#torrents-queue tr[data-selected=true]")
    await_pause = '[data-torrent-command="pause"]'
    eventually(lambda: not value(await_pause, "disabled"))
    assert value('[data-torrent-command="resume"]', "disabled")
    click(await_pause)
    wait_text("#torrents-queue tr[data-selected=true]", "In pausa")
    assert Fixture.torrent_actions[-1] == ("pause", {"hash": "C" * 40})
    eventually(lambda: not value("#torrents-open-add", "disabled"))
    upload("dropped-file", drop=True)
    wait_text("#torrents-selection", "Torrent trascinato")
    assert run("return torrentDropPrevented && torrentDropHighlight === 'true' && "
               "document.querySelector('#torrents-dropzone').dataset.drop === undefined")
    assert Fixture.torrent_actions[-1] == ("add-file", b"dropped-file")
    cancel = '[data-torrent-command="cancel"]'
    assert value(cancel, "hidden")
    remove = '[data-torrent-command="remove"]'
    eventually(lambda: not value(remove, "disabled"))
    click(remove)
    assert value("#torrents-remove-dialog", "open")
    assert value("#torrents-remove-name") == "Torrent trascinato · BBBBBBBB"
    assert "restano sul volume, anche quelli vuoti o incompleti" in value("#torrents-remove-description")
    assert run("return document.activeElement.value === 'cancel'")
    click('#torrents-remove-dialog button[value="cancel"]')
    assert Fixture.torrent_actions[-1] == ("add-file", b"dropped-file")
    click(remove)
    click('#torrents-remove-dialog button[value="remove"]')
    wait_text("#torrents-state", "Sessione rimossa")
    assert Fixture.torrent_actions[-1] == ("remove", {"hash": "B" * 40})
    assert "Torrent trascinato" not in rows()

    assert ("network-status", 0) not in Fixture.torrent_reads
    click("#torrents-connectivity summary")
    wait_text("#torrents-network", "192.168.1.12:58990")
    network = value("#torrents-network")
    for label in ("192.168.1.12:58991", "Non verificata", "Socket Unix locale", "Non rilevabile dal NAS"):
        assert label in network
    assert Fixture.torrent_reads.count(("network-status", 0)) == 1
    assert run("const metrics = Array.from(document.querySelectorAll('#torrents-network dt'));"
               "return metrics.find(item => item.textContent === 'Nodi DHT').nextElementSibling.textContent") == "14"
    click("#torrents-network-refresh")
    eventually(lambda: Fixture.torrent_reads.count(("network-status", 0)) == 2 and
               not value("#torrents-network-refresh", "disabled"))
    if screenshots:
        (screenshots / "revival-torrents-light.png").write_bytes(b64decode(screenshot()))

    Fixture.torrent_reuse_supported = True
    Fixture.torrent_reuse_magnet_supported = True
    Fixture.torrent_completion_policy_supported = True
    Fixture.torrent_automatic_import_supported = True
    click("#torrents-reload")
    eventually(lambda: not value("#torrents-open-add", "disabled"))

    def open_add():
        eventually(lambda: not value("#torrents-open-add", "disabled"))
        click("#torrents-open-add")

    open_add()
    assert value("#torrents-add-context", "hidden") and not value("#torrents-add-advanced", "open")
    assert not value("#torrents-add-completion", "checked")
    assert value("#torrents-add-submit", "form.id") == "torrents-file-form"
    assert value("#torrents-upload-limit") == "fino a 8 MiB"
    assert run("return document.querySelectorAll('#torrents-add-panel footer button[type=submit]').length === 1")
    assert run("return !document.querySelector('#torrents-add-mode') && "
               "!document.querySelector('#torrents-add-panel option[value=incremental]')")
    if screenshots:
        eventually(lambda: run("return getComputedStyle(document.querySelector('#torrents-add-panel')).opacity === '1'"))
        (screenshots / "revival-torrent-stable-quick-add.png").write_bytes(b64decode(screenshot()))
    click("#torrents-add-advanced summary")
    click("#torrents-add-completion")
    run("document.querySelector('#torrents-add-directory').value = 'Serie/Caffè'")
    before = len(Fixture.torrent_actions)
    upload("automatic-new")
    wait_text("#torrents-selection", "Nuovo archivio")
    assert Fixture.torrent_actions[before:] == [("add-file", b"automatic-new", {
        "mode": "auto", "verify_only": False, "completion": "full", "directory": "Serie/Caffè"})]

    open_add()
    before = len(Fixture.torrent_actions)
    upload("automatic-new")
    wait_text("#torrents-state", "Nuovo archivio è già nella coda")
    assert Fixture.torrent_actions[before:] == [("add-file", b"automatic-new", {
        "mode": "auto", "verify_only": False, "completion": "standard"})]
    assert Fixture.torrents[0]["completion_policy"] == "full"

    eventually(lambda: not value(cancel, "disabled"))
    assert not value(cancel, "hidden")
    before = len(Fixture.torrent_actions)
    click(cancel)
    wait_text("#torrents-remove-heading", "Annulla download")
    assert run("return document.activeElement.value === 'cancel'")
    assert "definitivamente" in value("#torrents-remove-description")
    assert "2 file creati" in value("#torrents-remove-description") and "Un altro file" in value("#torrents-remove-description")
    if screenshots:
        eventually(lambda: run("return getComputedStyle(document.querySelector('#torrents-remove-dialog')).opacity === '1'"))
        (screenshots / "revival-torrent-cancel.png").write_bytes(b64decode(screenshot()))
    click('#torrents-remove-dialog button[value="cancel"]')
    eventually(lambda: not value("#torrents-remove-dialog", "open"))
    preview = {"hash": "E" * 40, "cleanup": True}
    assert Fixture.torrent_actions[before:] == [("remove", preview)]
    click(cancel)
    eventually(lambda: value("#torrents-remove-dialog", "open"))
    click("#torrents-remove-submit")
    wait_text("#torrents-state", "Download annullato")
    assert Fixture.torrent_actions[before:] == [
        ("remove", preview), ("remove", preview), ("remove", preview | {"confirmation": "D" * 40})]

    open_add()
    upload("automatic-reuse")
    wait_text("#torrents-add-preview", "Archivio recuperato")
    assert not value("#torrents-add-check-row", "hidden") and value("#torrents-add-replace-row", "hidden")
    assert value("#torrents-add-submit") == "Riutilizza i file"
    before = len(Fixture.torrent_actions)
    click("#torrents-add-check")
    assert value("#torrents-add-submit") == "Avvia verifica dei dati" and len(Fixture.torrent_actions) == before
    click("#torrents-add-submit")
    wait_text("#torrents-selection", "Archivio recuperato")
    assert Fixture.torrent_actions[before:] == [("add-file", b"automatic-reuse", {
        "mode": "auto", "verify_only": True, "completion": "standard", "confirmation": "8" * 40})]

    open_add()
    upload("automatic-ambiguous")
    wait_text("#torrents-add-preview", "Percorsi condivisi")
    assert not value("#torrents-add-replace-row", "hidden") and value("#torrents-add-submit", "disabled")
    assert value("#torrents-add-check-row", "hidden")
    assert value('#torrents-add-replace option[value="' + '2' * 40 + '"]') == "Seed archivio · 22222222"
    run("""const select = document.querySelector('#torrents-add-replace');
           select.value = '2'.repeat(40);
           select.dispatchEvent(new Event('change', {bubbles: true}));""")
    click("#torrents-add-submit")
    wait_text("#torrents-add-preview", "Il download modifica i file sul posto")
    assert Fixture.torrent_actions[-1] == ("inspect-file", b"automatic-ambiguous", {
        "mode": "auto", "verify_only": False, "completion": "standard", "previous": "2" * 40})
    assert value("#torrents-add-replace-row", "hidden") and not value("#torrents-add-check-row", "hidden")
    click("#torrents-add-check")
    click("#torrents-add-separate")
    assert value("#torrents-add-check-row", "hidden")
    before = len(Fixture.torrent_actions)
    click("#torrents-add-submit")
    wait_text("#torrents-selection", "Raccolta condivisa")
    separate = {"mode": "auto", "verify_only": False, "completion": "standard", "separate": True}
    assert Fixture.torrent_actions[before:] == [(action, b"automatic-ambiguous", separate)
                                               for action in ("inspect-file", "add-file")]
    assert next(item for item in Fixture.torrents if item["hash"] == "5" * 40)["directory"].endswith("Torrent-" + "5" * 40)

    open_add()
    upload("automatic-reserved")
    wait_text("#torrents-add-preview", "Per continuare, usa una cartella separata")
    assert value("#torrents-add-replace-row", "hidden") and not value("#torrents-add-separate-row", "hidden")
    assert value("#torrents-add-submit", "disabled")
    click("#torrents-close-add")

    frame = run("""const frame = document.createElement('iframe');
                   frame.src = '/#services/torrents';
                   frame.style.cssText = 'position:fixed;top:10px;left:10px;width:390px;height:700px;border:0;z-index:9999';
                   document.body.append(frame);
                   window.torrentMobileFrame = frame;
                   return frame;""")
    try:
        eventually(lambda: run("""return torrentMobileFrame.contentDocument
            .querySelector('#torrents-open-add')?.disabled === false;"""))
        assert run("""const doc = torrentMobileFrame.contentDocument;
                      const queue = doc.querySelector('#torrents-queue');
                      const target = doc.querySelector('#torrents-toolbar-target');
                      const row = queue.querySelector('[data-selected=true] .torrent-name');
                      queue.focus();
                      return doc.activeElement === queue && queue.getAttribute('role') === 'region' &&
                             row && target.textContent.includes(row.textContent) &&
                             doc.querySelector('#torrents-selection').textContent === row.textContent &&
                             doc.documentElement.scrollWidth <= torrentMobileFrame.contentWindow.innerWidth;""")
        if screenshots:
            run("""torrentMobileFrame.contentDocument.querySelector('#torrents-toolbar-target')
                .scrollIntoView({block: 'center', behavior: 'instant'});""")
            (screenshots / "revival-torrent-queue-mobile.png").write_bytes(b64decode(screenshot(frame)))
        run("""const doc = torrentMobileFrame.contentDocument;
               if (doc.body.dataset.theme !== 'dark') doc.querySelector('#theme-toggle').click();
               doc.querySelector('#torrents-open-add').click();
               const transfer = new torrentMobileFrame.contentWindow.DataTransfer();
               transfer.items.add(new torrentMobileFrame.contentWindow.File(['automatic-update'], 'fixture.torrent'));
               doc.querySelector('#torrents-file').files = transfer.files;
               doc.querySelector('#torrents-add-submit').click();""")
        eventually(lambda: run("""const doc = torrentMobileFrame.contentDocument;
            return !doc.querySelector('#torrents-add-context').hidden &&
                torrentMobileFrame.contentWindow.getComputedStyle(doc.querySelector('#torrents-add-panel')).opacity === '1';"""))
        assert run("""const win = torrentMobileFrame.contentWindow;
                      const panel = win.document.querySelector('#torrents-add-panel');
                      const body = panel.querySelector('.torrent-add-body');
                      const bounds = panel.querySelector('#torrents-add-submit').getBoundingClientRect();
                      const check = panel.querySelector('#torrents-add-check-row').getBoundingClientRect();
                      return win.innerWidth === 390 && body.scrollWidth <= body.clientWidth + 1 &&
                             panel.querySelector('#torrents-add-replace-row').hidden &&
                             !panel.querySelector('#torrents-add-check-row').hidden &&
                             !panel.querySelector('#torrents-add-advanced').open &&
                             check.bottom <= body.getBoundingClientRect().bottom + 1 &&
                             bounds.bottom <= panel.getBoundingClientRect().bottom &&
                             bounds.top >= panel.getBoundingClientRect().top;""")
        if screenshots:
            (screenshots / "revival-torrent-stable-mobile.png").write_bytes(b64decode(screenshot(frame)))
    finally:
        run("""const frame = torrentMobileFrame;
               if (frame.contentDocument.body.dataset.theme !== document.body.dataset.theme)
                 frame.contentDocument.querySelector('#theme-toggle').click();
               frame.remove();
               delete window.torrentMobileFrame;""")

    open_add()
    upload("automatic-update")
    wait_text("#torrents-add-preview", "La sessione precedente verrà sospesa")
    assert "1,5 KiB di contenuto · 3 file" in value("#torrents-add-preview")
    assert "2 KiB logici · 512 B di padding virtuale" in value("#torrents-add-preview")
    assert value("#torrents-add-replace-row", "hidden") and not value("#torrents-add-check-row", "hidden")
    assert value("#torrents-add-submit") == "Avvia aggiornamento"
    assert Fixture.torrent_actions[-1] == ("add-file", b"automatic-update", {
        "mode": "auto", "verify_only": False, "completion": "standard"})

    click("#torrents-add-check")
    click("#torrents-add-advanced summary")
    click("#torrents-add-completion")
    Fixture.torrent_stale_review = True
    update_options = {"mode": "auto", "verify_only": True, "completion": "full", "previous": Fixture.torrent_hash}
    before = len(Fixture.torrent_actions)
    form_state = run("""const submit = document.querySelector('#torrents-add-submit');
        return {disabled: submit.disabled, form: submit.form?.id,
                check: document.querySelector('#torrents-add-check').checked,
                complete: document.querySelector('#torrents-add-completion').checked,
                file: document.querySelector('#torrents-file').files.length,
                busy: document.querySelector('#torrents').getAttribute('aria-busy')};""")
    click("#torrents-add-submit")
    try:
        wait_text("#torrents-add-feedback", "Verifica la nuova anteprima")
    except AssertionError as error:
        raise AssertionError(f"Stale torrent review: {form_state}, requests {Fixture.torrent_actions[before:]}, "
                             f"feedback {value('#torrents-add-feedback')!r}") from error
    assert Fixture.torrent_actions[before:] == [("add-file", b"automatic-update", {
        **update_options, "confirmation": "D" * 40}), ("inspect-file", b"automatic-update", {
        "mode": "auto", "verify_only": True, "completion": "full"})]
    assert not any(item["hash"] == "D" * 40 for item in Fixture.torrents)
    if screenshots:
        eventually(lambda: run("return getComputedStyle(document.querySelector('#torrents-add-panel')).opacity === '1'"))
        (screenshots / "revival-torrent-stable-review.png").write_bytes(b64decode(screenshot()))
    click("#torrents-add-submit")
    wait_text("#torrents-selection", "Versione aggiornata")
    assert Fixture.torrent_actions[-1] == ("add-file", b"automatic-update", {
        **update_options, "confirmation": "A" * 40})
    assert value('#torrents-queue tr[data-selected=true] progress', "value") == .75
    assert "1,5 KiB di contenuto · Verifica iniziale" in value(selected_row)
    assert value(selected_row + " .torrent-logical-progress") == "1 KiB / 2 KiB logici validi"
    assert "Sospesa per aggiornamento" in value("#torrents-queue")
    assert value('[data-torrent-command="resume"]', "disabled")
    update = next(item for item in Fixture.torrents if item["hash"] == "D" * 40)
    update.update(checking=False, verification_ready=True)
    run("tickTorrents()")
    wait_text("#torrents-queue tr[data-selected=true]", "Verifica conclusa")
    click('[data-torrent-command="resume"]')
    wait_text("#torrents-state", "Avvio richiesto")
    assert Fixture.torrent_actions[-1] == ("resume", {"hash": "D" * 40, "confirm_download": True})
    update.update(checking=True, check_phase="final", checked_chunks=4, completion_mode="full", completion_bytes=2048)
    run("tickTorrents()")
    wait_text("#torrents-queue tr[data-selected=true]", "Verifica finale")
    assert value('#torrents-queue tr[data-selected=true] progress', "value") == .5
    assert run("return Array.from(document.querySelectorAll('#torrents-detail dt'))"
               ".find(item => item.textContent === 'Modalità effettiva').parentElement.hidden")

    def open_magnet(infohash):
        open_add()
        click("#torrents-source-magnet")
        assert value("#torrents-add-submit", "form.id") == "torrents-magnet-form"
        run(f"document.querySelector('#torrents-magnet').value = 'magnet:?xt=urn:btih:' + {json.dumps(infohash)}")

    stage_hash = Fixture.staged_magnet_hash
    staged_link = "magnet:?xt=urn:btih:" + stage_hash
    open_magnet(stage_hash)
    click("#torrents-add-submit")
    wait_text("#torrents-state", "Magnet in coda")
    resume = '[data-torrent-command="resume"]'
    assert not value("#torrents-add-panel","open") and not run("return magnetTimers.size")
    assert Fixture.torrent_actions[-1] == ("prepare-magnet", {"magnet": staged_link, "mode":"auto", "start":True, "completion":"standard"})
    wait_text("#torrents-queue tr[data-selected=true]", "Ricerca ferma")
    wait_text(resume, "Riprova ricerca")
    click(resume)
    wait_text("#torrents-state", "Riavvio della ricerca")
    assert Fixture.torrent_actions[-1] == ("resume", {"hash":stage_hash, "retry_metadata":True})
    assert value(resume, "disabled")
    open_magnet(stage_hash)
    click("#torrents-add-advanced summary")
    run("document.querySelector('#torrents-add-directory').value = 'Clip/Caffè'")
    click("#torrents-add-completion")
    click("#torrents-add-submit")
    wait_text("#torrents-state", "Magnet in coda")
    assert Fixture.torrent_actions[-1] == ("prepare-magnet", {"magnet": staged_link, "mode":"auto", "start":True,
                                                           "completion":"full", "directory":"Clip/Caffè"})
    magnet_options = {"hash":stage_hash, "start":True}
    assert sum(item["hash"] == stage_hash for item in Fixture.torrents) == 1
    staged = next(item for item in Fixture.torrents if item["hash"] == stage_hash)
    staged.update(metadata_pending=False, active=False, open=False, started=False)
    run("tickTorrents()")
    wait_text(resume,"Avvia download")
    click(resume)
    wait_text("#torrents-selection", "Magnet da archivio")
    assert Fixture.torrent_actions[-1] == ("apply-magnet", magnet_options)
    assert not value("#torrents-add-panel", "open") and not run("return magnetTimers.size")

    open_magnet(Fixture.torrent_hash)
    before = len(Fixture.torrent_actions)
    click("#torrents-add-submit")
    wait_text("#torrents-state", "Album sintetico è già nella coda")
    assert Fixture.torrent_actions[before:] == [("prepare-magnet", {"magnet": "magnet:?xt=urn:btih:" + Fixture.torrent_hash, "mode": "auto", "start": True, "completion": "standard"})]

    shared_hash = Fixture.shared_magnet_hash
    open_magnet(shared_hash)
    click("#torrents-add-submit")
    wait_text("#torrents-state", "Magnet in coda")
    shared = next(item for item in Fixture.torrents if item["hash"] == shared_hash)
    shared["metadata_pending"] = False
    before = len(Fixture.torrent_actions)
    run("tickTorrents()")
    wait_text(resume,"Avvia download")
    click(resume)
    wait_text("#torrents-add-preview", "Magnet con file esistenti")
    assert value("#torrents-add-panel", "open") and not value("#torrents-add-check-row", "hidden")
    assert shared["metadata_only"]
    assert value("#torrents-add-heading") == "File trovati sul NAS"
    preview = "#torrents-add-preview"
    assert "File sul NAS · 2 su 3" in value(preview) and "file vuoti o incompleti" in value(preview)
    assert "parti mancanti o diverse" in value(preview)
    click("#torrents-add-check")
    assert "senza modificare" in value(preview)
    click("#torrents-add-separate")
    assert "resteranno intatti" in value(preview) and "senza modificare" not in value(preview)
    assert value("#torrents-magnet-form", "hidden")
    assert Fixture.torrent_actions[before:] == [("apply-magnet", {
        "hash": shared_hash, "start": True})]
    run("location.hash = 'apps'")
    eventually(lambda: not value("#torrents-add-panel", "open"))
    assert shared["metadata_only"] and not run("return magnetTimers.size")



def exercise_amule(run):
    start = '[data-amule-action="start"]'
    blocked = {"installed": True, "enabled": True, "running": False, "transition": False,
               "reason": "storage_protection_active", "last_error": "raid_path_invalid"}

    def button_disabled():
        return run(f"return document.querySelector({json.dumps(start)})?.disabled")

    def wait_reason(text):
        eventually(lambda: text in (run("return document.querySelector('#amule-engine-reason')?.textContent") or ""))

    def refresh():
        run("document.querySelector('#torrents-reload').click()")

    Fixture.amule_summary = (200, {**blocked, "enabled": False, "reason": "disabled", "last_error": "service_disabled"})
    run("location.hash = 'services/torrents'")
    wait_reason("seleziona Abilita servizio, poi Salva e Applica")
    assert button_disabled()
    assert run("return Boolean(document.querySelector('#amule-download-engine a[href=\"#settings/amule\"]'))")

    Fixture.amule_summary = (200, blocked)
    refresh()
    wait_reason("La protezione del volume dati impedisce l’avvio")
    wait_reason("Ultimo errore di aMule. Le cartelle aMule sul RAID non sono disponibili.")
    assert button_disabled()
    run(f"document.querySelector({json.dumps(start)}).click()")
    assert not Fixture.amule_actions

    ready = {**blocked, "reason": "stopped", "last_error": "storage_protection_active"}
    Fixture.amule_summary = (200, ready)
    refresh()
    wait_reason("Ultimo errore di aMule. La protezione del volume dati impedisce l’avvio")
    eventually(lambda: button_disabled() is False)

    Fixture.amule_after_start = blocked
    run(f"const start = document.querySelector({json.dumps(start)}); start.click(); start.click()")
    wait_reason("Ultimo errore di aMule. Le cartelle aMule sul RAID non sono disponibili.")
    assert button_disabled() and Fixture.amule_actions == ["start"]

    Fixture.amule_summary = (200, ready)
    refresh()
    eventually(lambda: button_disabled() is False)
    Fixture.amule_after_start = {**ready, "running": True, "reason": "api_unavailable",
                                "api_ready": False, "last_error": None}
    run(f"document.querySelector({json.dumps(start)}).click()")
    eventually(lambda: run("return document.querySelector('#amule-engine-status').textContent") == "Attivo")
    assert button_disabled() and Fixture.amule_actions == ["start", "start"]
    wait_reason("Motore attivo. Interfaccia temporaneamente indisponibile.")
    assert "Ultimo errore" not in run("return document.querySelector('#amule-engine-reason').textContent")
    Fixture.amule_summary = (200, {"installed": False})


def exercise_samba(run):
    run("location.hash = 'settings'")
    eventually(lambda: run("return document.querySelector('#configurations')?.hidden === false && "
                           "document.querySelector('#settings')?.hidden === true && "
                           "document.querySelector('#settings-catalog a[href=\"#settings/system\"]') !== null"))
    assert all(domain is None for domain in Fixture.config_reads)
    run("document.querySelector('#settings-catalog a[href=\"#settings/system\"]').click()")
    eventually(lambda: run("return !document.querySelector('#settings-form').hidden && "
                           "document.querySelector('#settings-heading').textContent === 'Identità e orario'"))
    run("history.back()")
    eventually(lambda: run("return !document.querySelector('#configurations').hidden && "
                           "document.querySelector('#settings').hidden"))
    run("document.querySelector('#settings-catalog a[href=\"#settings/samba\"]').click()")
    eventually(lambda: run("return document.querySelectorAll('#settings-fields input').length === 3"))
    assert run("return !document.querySelector('.settings-nav').hidden && "
               "getComputedStyle(document.querySelector('[data-settings-action=rollback]')).display === 'none'")
    run("const form = document.querySelector('#settings-form');"
        "const [share, cesa, limit, cipher, encryption] = form.querySelectorAll('#settings-fields input,#settings-fields select');"
        "share.value = 'archivio'; cesa.checked = false; limit.value = '11'; cipher.selectedIndex = 1;"
        "encryption.selectedIndex = 1;"
        "share.dispatchEvent(new Event('input', {bubbles: true}));"
        "form.querySelector('[data-settings-action=save]').click();")
    eventually(lambda: "Modifiche salvate" in run("return document.querySelector('#settings-message').textContent"))
    assert Fixture.actions == [("save", {"revision": "a" * 64,
                                        "values": {"share_name": "archivio", "cesa": False, "limit": 11,
                                                   "cipher": "gcm", "encryption_policy": "required"}})]
    run("document.querySelector('[data-settings-action=apply]').click();")
    eventually(lambda: "Modifiche applicate" in run("return document.querySelector('#settings-message').textContent"))
    assert Fixture.actions[-1] == ("apply", {"revision": "b" * 64})

    Fixture.state.update(revision="c" * 64, values={**Fixture.state["values"], "share_name": "enterprise"})
    run("const share = document.querySelector('#settings-field-0'); share.value = 'offline';"
        "share.dispatchEvent(new Event('input', {bubbles:true}));"
        "document.querySelector('[data-settings-action=save]').click();")
    eventually(lambda: run("return document.querySelector('#settings-message').textContent") == CONFIG_CONFLICT)
    assert run("return document.querySelector('#settings-field-0').value") == "offline"
    run("window.confirm = () => true; document.querySelector('#settings-reload').click();")
    eventually(lambda: run("return document.querySelector('#settings-field-0').value") == "enterprise")
    data = {"schema": 1, "domain": "samba", "values": {**Fixture.state["values"], "share_name": "importato"}}
    del data["values"]["encryption_policy"]
    run("const input = document.querySelector('#settings-import-file'); const transfer = new DataTransfer();"
        f"transfer.items.add(new File([{json.dumps(json.dumps(data))}], 'revival-samba.json'));"
        "input.files = transfer.files; input.dispatchEvent(new Event('change'));" )
    eventually(lambda: run("return document.querySelector('#settings-field-0').value") == "importato")
    assert run("return document.querySelector('#settings-field-4').selectedOptions[0].textContent") == "Secondo la condivisione"
    assert Fixture.state["values"]["share_name"] == "enterprise"
    exported = run("const click = HTMLAnchorElement.prototype.click;"
                   "HTMLAnchorElement.prototype.click = function () {window.download = this.download};"
                   "URL.createObjectURL = blob => {window.exported = blob; return 'blob:test'};"
                   "document.querySelector('#settings-export').click();"
                   "HTMLAnchorElement.prototype.click = click; return window.exported.text();")
    assert json.loads(exported) == {"schema": 1, "domain": "samba", "values": Fixture.state["values"]}
    assert run("return window.download") == "revival-samba.json"


def exercise(driver, browser_url, screenshots=None, amule_only=False, samba_only=False):
    session = browser_request(driver, "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "firefox", "acceptInsecureCerts": True, "moz:firefoxOptions": {
            "args": ["-headless"], "prefs": {"network.proxy.type": 0},
        },
    }}})["sessionId"]
    path = f"/session/{session}"

    def run(script):
        return browser_request(driver, path + "/execute/sync", {"script": script, "args": []})

    try:
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        browser_request(driver, path + "/url", {"url": browser_url + "login.html"})
        run("sessionStorage.setItem('revival.native-session', 'admin:admin')")
        assert run("return document.body.dataset.theme === 'dark'")
        run("localStorage.setItem('revival-theme','light')")
        first_asset = len(Fixture.asset_requests)
        browser_request(driver, path + "/url", {"url": browser_url})
        eventually(lambda: run("return document.querySelector('#connection-state').dataset.state === 'online' && "
                               "!document.querySelector('.settings-nav').hidden"))
        if samba_only:
            exercise_samba(run)
            if screenshots:
                (screenshots / "samba.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
            return
        if amule_only:
            exercise_amule(run)
            return
        missing_navigation = run("""
            return ['#files', '#share-permissions', '#services/media', '#apps'].filter(route => {
              const link = document.querySelector(`nav a[href="${route}"]`);
              return !link || link.hidden;
            });
        """)
        assert not missing_navigation, f"Installed admin navigation routes hidden: {missing_navigation}"
        assert not {"/api/config", "/api/access", "/api/accounts", "/api/network", "/api/logs", "/api/power",
                    "/api/remote", "/api/sftp-data", "/api/storage-layout"}.intersection(Fixture.calls)
        assert not any(path.startswith("/view-") or path in ("/files.js", "/share-permissions.js", "/accounts.js")
                       for path in Fixture.asset_requests), Fixture.asset_requests
        initial_assets = Fixture.asset_requests[first_asset:]
        assert len(initial_assets) <= 7, initial_assets
        asset_bytes = sum((Fixture.public / ASSETS[asset][0]).stat().st_size for asset in initial_assets)
        assert asset_bytes <= 200 * 1024, (asset_bytes, initial_assets)
        markup = json.dumps((Fixture.public / "index.html").read_text())
        assert run(f"return new DOMParser().parseFromString({markup}, 'text/html').querySelectorAll('*').length") <= 300
        assert run("return performance.getEntriesByType('resource').every(e => new URL(e.name).origin === location.origin)")
        assert not run("return Boolean(document.querySelector('#files, #settings, #media, #torrents'))")
        assert run("return !document.querySelector('#overview').hidden && "
                   "document.title === 'Panoramica · Revival OS'")
        assert run(r"return /^\d{2}:\d{2}$/.test(document.querySelector('#sample-time').textContent)")
        assert run("return document.querySelector('#latest-storage-alert-label').textContent.includes('Errori SATA')")
        assert run("return document.querySelector('#overview-traffic').textContent === 'In attesa di un secondo campione'")
        for count in range(2, 7):
            run("document.querySelector('#telemetry-refresh').click()")
            eventually(lambda: Fixture.telemetry_samples >= count and
                       run("return document.querySelector('#telemetry-refresh').getAttribute('aria-disabled') !== 'true'"))
        assert run("return document.querySelector('#overview-traffic').textContent.includes('Ricezione') && "
                   "document.querySelector('#volume-overview progress').value === 500000000000")
        assert run("""            const alert = document.querySelector('#latest-storage-alert');
            return alert.textContent.includes('Baia 2') && alert.querySelector('a').hash === '#storage/disks/bay/2'
                && document.querySelector('#volume-overview').textContent.includes('Regolare')
                && !document.querySelector('#overview canvas');
        """)
        run("""
            const link = document.querySelector('#latest-storage-alert a');
            link.focus();
            link.click();
        """)
        eventually(lambda: run("return location.hash === '#storage/disks/bay/2' && "
                               "document.activeElement.textContent === 'Baia 2 · sdc' && "
                               "document.querySelector('#storage-smart [data-selected]').dataset.bay === '2' && "
                               "document.querySelector('#view-nav a[aria-current=page]').hash === '#storage' && "
                               "document.querySelector('.storage-menu a[aria-current=page]').hash === '#storage/disks'"))
        run("history.back()")
        eventually(lambda: run("return !location.hash && document.activeElement.closest('#latest-storage-alert') !== null"))
        run("history.forward()")
        eventually(lambda: run("return location.hash === '#storage/disks/bay/2' && document.activeElement.textContent === 'Baia 2 · sdc'"))
        run("location.hash = 'storage/disks/bay/4'")
        eventually(lambda: run("return !document.querySelector('#storage-bay-notice').hidden && "
                               "document.activeElement.id === 'storage-smart-heading'"))
        run("location.hash = 'storage';")
        eventually(lambda: run("return document.activeElement.id === 'storage-heading' && "
                               "document.querySelector('#raid [role=region]') !== null"))
        samples = Fixture.telemetry_samples
        run("document.querySelector('#storage-technical-toggle').click(); document.querySelector('#raid [role=region]').focus(); document.querySelector('#telemetry-refresh').click();")
        eventually(lambda: Fixture.telemetry_samples > samples and
                   run("return document.querySelector('#telemetry-refresh').getAttribute('aria-disabled') !== 'true'"))
        assert run("return document.activeElement === document.querySelector('#raid [role=region]')")
        run("location.hash = 'network-view'")
        eventually(lambda: run("return document.activeElement.id === 'network-view-heading' && "
                               "document.querySelector('#nav-storage').hidden && !document.querySelector('#nav-network').hidden"))
        run("document.querySelector('#network-traffic').open = true; document.querySelector('#traffic-data').open = true;")
        eventually(lambda: run("return !document.querySelector('#traffic-chart').parentElement.hidden && "
                               "document.querySelector('#traffic-ports').textContent.includes('eth0') && "
                               "document.querySelector('#traffic-table tbody tr') !== null"))
        def refresh_telemetry_with(http_error=False, **override):
            Fixture.telemetry_override = override
            Fixture.telemetry_error = http_error
            before = Fixture.telemetry_samples
            try:
                run("document.querySelector('#telemetry-refresh').click()")
                eventually(lambda: Fixture.telemetry_samples > before and
                           run("return document.querySelector('#telemetry-refresh').getAttribute('aria-disabled') !== 'true'"))
            finally:
                Fixture.telemetry_error = False

        ports = [{"name": "eth0", "state": "up", "rx_bytes": 8 * 1048576, "tx_bytes": 1048576},
                 {"name": "eth1", "state": "down", "rx_bytes": 0, "tx_bytes": 0}]
        try:
            refresh_telemetry_with(network=ports)
            assert run("return document.querySelector('#traffic-table tbody tr:last-child').textContent.includes('Lacuna')")
            assert run("return !document.querySelector('#traffic-empty').hidden && "
                       "document.querySelector('#traffic-empty').textContent === 'Velocità non disponibile' && "
                       "document.querySelector('#traffic-period').textContent.includes('Ultimo intervallo valido di 5 s') && "
                       "document.querySelector('#traffic-period').textContent.includes('5 s fa') && "
                       "document.querySelector('#traffic-ports').textContent.includes('eth0') && "
                       "document.querySelector('#network th:nth-child(5)').textContent === 'Ricevuti cumulati' && "
                       "document.querySelector('#network tbody tr:first-child td:nth-child(3)').textContent === 'Dato non disponibile' && "
                       "document.querySelector('#network tbody tr:first-child td:nth-child(5)').textContent === '8 MiB' && "
                       "document.querySelector('#network tbody tr:first-child td:nth-child(6)').textContent === '1 MiB'")
            refresh_telemetry_with(network=ports)
            assert run("return document.querySelector('#traffic-rx').textContent === '0 KiB/s' && "
                       "document.querySelector('#traffic-tx').textContent === '0 KiB/s'")
            run("location.hash = 'overview'")
            eventually(lambda: run("return !document.querySelector('#overview').hidden && "
                                   "document.querySelector('#overview-traffic').textContent === 'Ricezione 0 KiB/s · Invio 0 KiB/s'"))
            refresh_telemetry_with(network=ports[:1])
            assert run("return document.querySelector('#overview-traffic').textContent === 'Velocità non disponibile' && "
                       "document.querySelector('#connection-state').dataset.state === 'online'")
            refresh_telemetry_with(network=[{**ports[0], "rx_bytes": None}])
            assert run("return document.querySelector('#overview-traffic').textContent === 'Velocità non disponibile'")
            refresh_telemetry_with(network=ports)
            refresh_telemetry_with(network=ports)
            assert run("return document.querySelector('#overview-traffic').textContent === 'Ricezione 0 KiB/s · Invio 0 KiB/s'")
            refresh_telemetry_with(http_error=True)
            assert run("return document.querySelector('#overview-traffic').textContent === 'Velocità non disponibile' && "
                       "document.querySelector('#connection-state').dataset.state === 'stale'")
            refresh_telemetry_with(network=ports)
            assert run("return document.querySelector('#overview-traffic').textContent === 'Velocità non disponibile' && "
                       "document.querySelector('#connection-state').dataset.state === 'online'")
            refresh_telemetry_with(network=ports)
            assert run("return document.querySelector('#overview-traffic').textContent === 'Ricezione 0 KiB/s · Invio 0 KiB/s'")
        finally:
            Fixture.telemetry_override = {}
        run("location.hash = 'destinazione-sconosciuta'")
        eventually(lambda: run("return !document.querySelector('#route-notice').hidden && "
                               "document.querySelector('#route-notice').textContent.includes('Destinazione sconosciuta')"))
        run("document.querySelector('#route-notice a').click()")
        eventually(lambda: run("return location.hash === '#overview' && document.querySelector('#route-notice').hidden"))
        try:
            refresh_telemetry_with(mounts=[{"name": "/srv/revival/data", "source": "/dev/md0", "readonly": True}])
            assert run("const volume = document.querySelector('#volume-overview');"
                       "return volume.textContent.includes('Montato') && volume.textContent.includes('Sola lettura') && "
                       "volume.textContent.includes('Regolare') && volume.textContent.includes('Capacità non disponibile') && "
                       "volume.querySelector('progress') === null")
        finally:
            refresh_telemetry_with()
        overview_cpu = run("return document.querySelector('#summary').firstElementChild.textContent")
        assert "CPU" in overview_cpu and "70 % su 5 s" in overview_cpu
        samples = Fixture.telemetry_samples
        run("Object.defineProperty(document, 'hidden', {value:true, configurable:true});"
            "document.dispatchEvent(new Event('visibilitychange'));"
            "document.querySelector('#telemetry-refresh').click()")
        assert Fixture.telemetry_samples == samples
        run("delete document.hidden; document.dispatchEvent(new Event('visibilitychange'));")
        assert run("return document.body.dataset.theme === 'light'")
        run("document.querySelector('#theme-toggle').click()")
        assert run("return document.body.dataset.theme === 'dark' && "
                   "localStorage.getItem('revival-theme') === 'dark'")
        if screenshots:
            (screenshots / "revival-dashboard-dark.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("document.querySelector('#theme-toggle').click()")
        assert run("return document.body.dataset.theme === 'light' && "
                   "localStorage.getItem('revival-theme') === 'light'")
        run("""
            const frame = document.createElement('iframe');
            frame.id = 'mobile-overview-fixture';
            frame.src = '/#overview';
            frame.style.cssText = 'position:fixed;inset:0;width:390px;height:700px;border:0;z-index:10';
            document.body.append(frame);
        """)
        eventually(lambda: run("""
            const mobile = document.querySelector('#mobile-overview-fixture').contentWindow;
            const heading = mobile.document.querySelector('#overview-heading');
            const volume = mobile.document.querySelector('.volume-overview');
            const alert = mobile.document.querySelector('#latest-storage-alert');
            return mobile.innerWidth === 390 && mobile.innerHeight === 700 && volume && alert && heading &&
                heading.getBoundingClientRect().top >= mobile.document.querySelector('.bar').getBoundingClientRect().bottom &&
                !alert.hidden && alert.getBoundingClientRect().top >= 0 &&
                alert.getBoundingClientRect().bottom < volume.getBoundingClientRect().top &&
                volume.querySelector('progress') && volume.getBoundingClientRect().bottom < 700;
        """))
        if screenshots:
            frame = browser_request(driver, path + "/element", {"using": "css selector", "value": "#mobile-overview-fixture"})
            element_id = frame["element-6066-11e4-a52e-4f735466cecf"]
            (screenshots / "revival-dashboard-390x700.png").write_bytes(
                b64decode(browser_request(driver, path + f"/element/{element_id}/screenshot")))
        run("document.querySelector('#mobile-overview-fixture').style.width = '320px'")
        assert run("""
            const mobile = document.querySelector('#mobile-overview-fixture').contentWindow;
            mobile.document.querySelector('#resources').open = true;
            return mobile.document.documentElement.scrollWidth <= mobile.innerWidth;
        """)
        run("document.querySelector('#mobile-overview-fixture').contentWindow.location.hash = 'network-view'")
        eventually(lambda: run("""
            const mobile = document.querySelector('#mobile-overview-fixture').contentWindow;
            const region = mobile.document.querySelector('#network [role=region]');
            if (!region) return false;
            region.focus();
            return region === mobile.document.activeElement && region.tabIndex === 0 &&
                region.scrollWidth > region.clientWidth && region.querySelector('th[scope=row]').textContent === 'eth0' &&
                region.querySelectorAll('th[scope=col]').length === 6 &&
                mobile.document.documentElement.scrollWidth <= mobile.innerWidth;
        """))
        run("document.querySelector('#mobile-overview-fixture').remove()")
        browser_request(driver, path + "/window/rect", {"width": 480, "height": 760})
        assert run("return document.documentElement.scrollWidth <= window.innerWidth")
        if screenshots:
            (screenshots / "revival-dashboard-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("document.querySelector('#navigation-toggle').click(); document.querySelector('#view-nav a').focus();")
        assert run("return document.querySelector('#navigation-toggle').getAttribute('aria-expanded') === 'true'")
        run("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));")
        assert run("return document.activeElement.id === 'navigation-toggle' && "
                   "document.querySelector('#navigation-toggle').getAttribute('aria-expanded') === 'false'")
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        run("location.hash = 'storage/maintenance'")
        eventually(lambda: run("return !document.querySelector('#storage').hidden && "
                               "document.querySelector('#storage-maintenance')?.hidden === false"))
        assert run("return document.querySelector('#maintenance-status').textContent.includes('Verifica RAID') && "
                   "document.querySelector('#maintenance-last').textContent.includes('Test SMART breve') && "
                   "!document.querySelector('#maintenance-settings').hidden")
        assert run("return document.querySelector('#maintenance-next').textContent.includes('Test SMART esteso') && "
                   "document.querySelector('#maintenance-next').textContent.endsWith('UTC') && "
                   "document.querySelector('#maintenance-deadline').textContent.endsWith('UTC') && "
                   "document.querySelector('#maintenance-missed').textContent.includes('Ultima finestra saltata')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "running", "job": "raid-check", "jobs": [
                {"job": "smart-short", "state": "disabled"},
                {"job": "smart-long", "state": "retry_wait", "reason": "retry_cooldown",
                 "due": 1795993200, "overdue": True, "next_retry": 1796680800,
                 "last_attempt": {"result": "unverified", "time": 1796679000},
                 "last_verified": {"result": "passed", "time": 1793574000}, "last_success": 1793574000},
                {"job": "raid-check", "state": "running", "due": 1796679000,
                 "progress": {"completed": 100, "total": 400}, "next_appointment": 1799271000},
            ],
        })
        assert run("const [short, long, raid] = [...document.querySelectorAll('#maintenance-jobs tbody tr')]; "
                   "return !document.querySelector('#maintenance-jobs').hidden && "
                   "document.querySelector('#maintenance-last').hidden && short.textContent.includes('Disabilitato') && "
                   "long.textContent.includes('In ritardo') && long.textContent.includes('Riprova da') && "
                   "long.textContent.includes('Ultimo tentativo · Esito da verificare') && "
                   "long.textContent.includes('Ultimo esito verificato · Completato') && "
                   "raid.textContent.includes('Avanzamento · 25%') && raid.textContent.includes('Prossimo appuntamento')")
        refresh_telemetry_with(uptime_seconds=415400, storage_workload={
            "schema": 1, "uptime_s": 415200, "signal": "maintenance",
            "md_action": "check", "md_speed_kib_s": 19456,
        })
        assert run("const workload = document.querySelector('#maintenance-workload'); "
                   "return !workload.hidden && workload.textContent.includes('Attività RAID rilevata') && "
                   "workload.textContent.includes('19 MiB/s')")
        refresh_telemetry_with(uptime_seconds=415600, storage_workload={
            "schema": 1, "uptime_s": 415200, "signal": "maintenance",
            "md_action": "check", "md_speed_kib_s": 19456,
        })
        assert run("const workload = document.querySelector('#maintenance-workload').textContent; "
                   "return workload.includes('Campione scaduto') && workload.includes('6 min fa') && "
                   "!workload.includes('MiB/s') && !workload.includes('Attività RAID')")
        refresh_telemetry_with(uptime_seconds=415530, storage_workload={
            "schema": 1, "uptime_s": 415200, "signal": "maintenance",
            "md_action": "check", "md_speed_kib_s": 0,
        }, storage_maintenance={"schema": 1, "status": "running", "job": "raid-check", "jobs": [
            {"job": "smart-short", "state": "pending", "next_retry": 1796680800,
             "progress": {"completed": 1, "total": 2}, "reason": "recovered"},
            {"job": "raid-check", "state": "running", "progress": {"completed": 12, "total": 25}},
        ]})
        assert run("const workload = document.querySelector('#maintenance-workload').textContent; "
                   "const smart = document.querySelector('#maintenance-jobs tbody tr').textContent; "
                   "return workload.includes('5 min fa') && workload.includes('0 KiB/s') && "
                   "smart.includes('Verifica RAID in corso') && smart.includes('Rivalutazione da') && "
                   "smart.includes('Test superati nel turno · 1/2') && smart.includes('Turno recuperato') && "
                   "!smart.includes('Esito storico') && "
                   "document.querySelector('#maintenance-status').textContent.includes('Gestione automatica Linux')")
        browser_request(driver, path + "/window/rect", {"width": 480, "height": 760})
        assert run("const details = document.querySelector('#storage-maintenance summary'); details.click(); "
                   "return details.parentElement.open && document.documentElement.scrollWidth <= innerWidth && "
                   "document.querySelector('#maintenance-jobs').tabIndex === 0")
        if screenshots:
            (screenshots / "maintenance-mobile.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        for sample in (None, {}, {"schema": 1, "uptime_s": -1}, {"schema": 1, "uptime_s": 501}):
            refresh_telemetry_with(uptime_seconds=500, storage_workload=sample)
            assert run("return document.querySelector('#maintenance-workload').textContent.includes('non disponibile')")
        refresh_telemetry_with(uptime_seconds=500, storage_workload={
            "schema": 1, "uptime_s": 499, "signal": "unknown", "md_action": "recover", "md_speed_kib_s": 4096,
        })
        assert run("const workload = document.querySelector('#maintenance-workload').textContent; "
                   "return workload.includes('Ricostruzione') && !workload.includes('MiB/s') && workload.includes('1 s fa')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "idle", "jobs": [
                {"job": "smart-short", "state": "scheduled", "last_success": 1793574000,
                 "progress": {"completed": 2, "total": 2}, "current_coverage": [True, False]},
                {"job": "smart-long", "state": "disabled", "last_success": 1793574000},
                {"job": "raid-check", "state": "scheduled", "last_success": 1793574000, "current_coverage": False},
            ],
        })
        assert run("const [short, long, raid] = [...document.querySelectorAll('#maintenance-jobs tbody tr')]; "
                   "return short.textContent.includes('Esito storico · 2/2') && "
                   "short.textContent.includes('ultimo successo · 1/2 · Ruolo RAID 0') && "
                   "long.textContent.includes('Copertura da verificare') && "
                   "raid.textContent.includes('RAID o membri cambiati')")

        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "idle", "jobs": [
                {"job": "smart-long", "state": "retry_wait", "reason": "retry_cooldown",
                 "progress": {"completed": 1, "total": 2}},
                {"job": "raid-check", "state": "retry_wait", "reason": "retry_daily", "due": 1797303600,
                 "preferred_until": 1797307200, "next_retry": 1797392762, "next_appointment": 1799982000,
                 "last_attempt": {"result": "unverified", "time": 1797306362}},
            ],
        })
        assert run("const [, smart, raid] = [...document.querySelectorAll('#maintenance-jobs tbody tr')].map(r => r.textContent); "
                   "return smart.includes('Test superati nel turno · 1/2') && !smart.includes('Esito storico') && "
                   "raid.includes('Riprova giornaliera del turno RAID') && "
                   "raid.includes('Ultimo tentativo · Esito da verificare') && "
                   "raid.indexOf('Riprova da') >= 0 && "
                   "raid.indexOf('Riprova da') < raid.indexOf('Prossimo appuntamento di calendario')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "deferred", "job": "raid-check", "reason": "raid_unconfirmed", "jobs": [
                {"job": "raid-check", "state": "observing", "reason": "raid_unconfirmed", "due": 1797303600},
            ],
        })
        assert run("return document.querySelector('#maintenance-jobs tbody tr:last-child').textContent.includes("
                   "'Verifica Linux MD in corso · Esito da confermare')")
        for state, reason, message in (
            ("observing", "storage_lock", "In attesa di accesso allo storage"),
            ("running", "busy", "Storage occupato"),
        ):
            refresh_telemetry_with(storage_maintenance={
                "schema": 1, "status": "deferred", "job": "smart-short", "reason": reason, "jobs": [
                    {"job": "smart-short", "state": state, "reason": reason, "due": 1796679000,
                     "progress": {"completed": 0, "total": 2},
                     "last_attempt": {"result": "in_progress", "time": 1796679000}},
                ],
            })
            assert run("const short = document.querySelector('#maintenance-jobs tbody tr'); "
                       f"return document.querySelector('#maintenance-status').textContent.includes({json.dumps(message)}) && "
                       "short.textContent.includes('In attesa di verifica') && "
                       "short.textContent.includes('Test superati nel turno · 0/2') && "
                       "short.textContent.includes('Ultimo tentativo · Avviato') && "
                       "!short.textContent.includes('In corso')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "deferred", "job": "smart-short", "reason": "standby", "jobs": [
                {"job": "smart-short", "state": "observing", "reason": "standby",
                 "last_attempt": {"result": "intent", "time": 1796679000}},
            ],
        })
        assert run("const short = document.querySelector('#maintenance-jobs tbody tr'); "
                   "return short.textContent.includes('Ultimo tentativo · Avvio da confermare') && "
                   "!short.textContent.includes('Avviato')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "deferred", "job": "raid-check", "reason": "disk_stalled", "jobs": [
                {"job": "smart-short", "state": "pending", "reason": "settling", "admission": "ordinary"},
                {"job": "raid-check", "state": "pending", "reason": "disk_stalled", "admission": "overdue",
                 "overdue": True},
            ],
        })
        assert run("const [short, , raid] = [...document.querySelectorAll('#maintenance-jobs tbody tr')]; "
                   "return short.textContent.includes('Avvio possibile con attività ordinaria') && "
                   "raid.textContent.includes('Recupero del turno in ritardo') && "
                   "raid.textContent.includes('Richieste ai dischi senza avanzamento')")
        refresh_telemetry_with(storage_maintenance={
            "schema": 1, "status": "deferred", "reason": "clock", "jobs": [],
            "last": {"job": "raid-check", "result": "passed", "time": 1796679000, "mismatches": 0},
        })
        assert run("return document.querySelector('#maintenance-jobs').hidden && "
                   "!document.querySelector('#maintenance-last').hidden && "
                   "document.querySelector('#maintenance-last').textContent.includes('Verifica RAID') && "
                   "document.querySelector('#maintenance-status').textContent.includes('Orario da verificare')")
        refresh_telemetry_with(storage_maintenance=None)
        assert run("return document.querySelector('#maintenance-status').textContent.includes('non disponibile') && "
                   "!document.querySelector('#maintenance-settings').hidden && "
                   "['jobs', 'next', 'deadline', 'queued', 'last', 'missed'].every("
                   "id => document.querySelector('#maintenance-' + id).hidden)")
        refresh_telemetry_with()
        assert run("return !document.querySelector('#maintenance-last').hidden && "
                   "document.querySelector('#maintenance-status').textContent.includes('Verifica RAID')")
        archive = {
            "schema": 1, "volume": "03456789-1234-1234-1234-123456789012", "name": "Archive",
            "level": "raid5", "member_count": 3, "status": "running", "job": "raid-check", "jobs": [
                {"job": "smart-short", "state": "scheduled", "last_success": 1793574000,
                 "progress": {"completed": 3, "total": 3}, "current_coverage": [True, False, True]},
                {"job": "raid-check", "state": "running", "progress": {"completed": 12, "total": 25}},
            ],
        }
        scratch = {
            "schema": 1, "volume": "13456789-1234-1234-1234-123456789012", "name": "Scratch",
            "level": "raid0", "member_count": 2, "status": "idle", "jobs": [
                {"job": "smart-short", "state": "scheduled"}, {"job": "raid-check", "state": "scheduled"},
            ],
        }
        maintenance = {"schema": 1, "status": "idle", "volume": "primary", "level": "raid1", "member_count": 2,
                       "jobs": [{"job": "raid-check", "state": "scheduled"}]}
        refresh_telemetry_with(storage_maintenance={**maintenance, "volumes": [archive, scratch]})
        assert run("const rows = [...document.querySelectorAll('#maintenance-jobs tbody tr')].map(r => r.textContent); "
                   "return rows.length === 8 && rows.filter(row => row.includes('Volume primario')).length === 3 && "
                   "rows.some(row => row.includes('Archive') && row.includes('Avanzamento · 48%')) && "
                   "rows.some(row => row.includes('Archive') && row.includes('Esito storico · 3/3') && row.includes('2/3')) && "
                   "rows.filter(row => row.includes('Scratch')).length === 2 && "
                   "rows.every(row => !row.includes('Scratch') || !row.includes('Verifica RAID')) && "
                   "document.querySelector('#maintenance-status').textContent.includes('Archive · Verifica RAID in corso') && "
                   "!document.querySelector('#maintenance-raid-access').hidden")
        refresh_telemetry_with(storage_maintenance={**maintenance, "volumes": [archive, archive]})
        assert run("return document.querySelectorAll('#maintenance-jobs tbody tr').length === 3 && "
                   "!document.querySelector('#maintenance-jobs').textContent.includes('Archive')")
        unavailable = {**scratch, "name": None, "level": None, "status": "deferred", "reason": "identity",
                       "jobs": [{"job": "smart-short", "state": "attention", "reason": "identity"}]}
        refresh_telemetry_with(storage_maintenance={**maintenance, "volumes": [unavailable]})
        assert run("const rows = [...document.querySelectorAll('#maintenance-jobs tbody tr')].map(r => r.textContent); "
                   "return rows.length === 4 && rows[3].includes('Volume 13456789') && "
                   "rows[3].includes('Identità dei dischi da verificare') && !rows[3].includes('Verifica RAID')")
        run("location.hash = 'services'")
        eventually(lambda: run("return !document.querySelector('#services').hidden"))
        assert run("return document.querySelector('#administration').textContent.includes('non riporta la priorità effettiva') && "
                   "document.querySelector('#administration details a').hash === '#storage/maintenance'")
        run("location.hash = 'storage/disks'")
        eventually(lambda: run("return !document.querySelector('[data-page=disks]').hidden"))
        assert run("const rows = [...document.querySelectorAll('#storage-smart > article')]; "
                   "return document.querySelector('#storage-standby-policy').textContent.includes('intervallo non leggibile') && "
                   "rows.length === 2 && rows[0].dataset.health === 'good' && rows[1].dataset.health === 'attention' && "
                   "rows[0].textContent.includes('In rotazione') && rows[1].textContent.includes('In standby') && "
                   "rows[1].textContent.includes('Campione scaduto') && "
                   "rows[1].textContent.includes('collegamento e backplane') && "
                   "rows[1].querySelectorAll('.smart-key-metrics:not(.smart-disk-status) dd')[2].textContent === 'n.d.' && "
                   "rows[0].querySelectorAll('.smart-key-metrics:not(.smart-disk-status) dd')[2].textContent === '0';")
        assert run("return document.querySelector('#storage-alert').dataset.health === 'attention' && "
                   "document.querySelector('#storage-summary-disks').textContent === '1 / 2 regolari' && "
                   "document.querySelector('#storage-summary-temperatures').textContent === '26 °C' && "
                   "document.querySelector('#storage-system-device').textContent.includes('Transcend') && "
                   "document.querySelector('.smart-empty-bay').textContent.includes('Baia 3')")
        assert run("return [...document.querySelectorAll('.smart-energy-summary')].every(node => node.hidden)")
        Fixture.energy_telemetry = True
        run("document.querySelector('#telemetry-refresh').click()")
        eventually(lambda: run("return document.querySelector('#storage-standby-policy').textContent.includes('30 minuti richiesti')"))
        assert run("const [active, standby] = document.querySelectorAll('.smart-energy-summary'); "
                   "return !active.hidden && !standby.hidden && "
                   "active.textContent.includes('Nuovo tentativo previsto') && "
                   "active.textContent.includes('Ultima attività dati 15 min fa') && "
                   "active.textContent.includes('Rinnovo SMART rinviato durante la quiete') && "
                   "standby.textContent.includes('Timer ATA nativo') && "
                   "standby.textContent.includes('Quiete osservata da 32 min') && "
                   "standby.textContent.includes('Rinnovo SMART rinviato durante lo standby')")
        assert run("return document.querySelector('.smart-wake-summary').textContent.includes('Risvegli osservati · 2') && "
                   "document.querySelector('.smart-wake-summary').textContent.includes('Ultimo risveglio associato a I/O')")
        samples = Fixture.telemetry_samples
        run("document.querySelector('#smart-legend-open').click()")
        assert run("return document.querySelector('#smart-legend').open && "
                   "document.querySelectorAll('.smart-legend-levels dt').length === 5 && "
                   "document.activeElement.textContent === 'Chiudi'")
        if screenshots:
            (screenshots / "revival-smart-legend-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("document.querySelector('#smart-legend button').click()")
        assert run("return !document.querySelector('#smart-legend').open && document.activeElement.id === 'smart-legend-open'")
        run("const row = document.querySelector('#storage-smart [data-health=attention]'); "
            "row.querySelector('.smart-device-details > summary').click(); "
            "row.querySelector('.smart-window-changes > summary').click(); "
            "document.querySelector('#storage-protection > summary').click()")
        assert run("return document.querySelector('.smart-disk[data-health=attention]').textContent.includes('Ultimo self-test · Superato') && "
                   "document.querySelector('.smart-disk[data-health=attention]').textContent.includes('Una prova precedente ha registrato un errore') && "
                   "!document.querySelector('.smart-disk[data-health=attention]').textContent.includes('L’ultimo self-test registra un errore') && "
                   "document.querySelector('.smart-window-changes[open]').textContent.includes('30 giorni') && "
                   "document.querySelector('#storage-protection[open]').textContent.includes('Servizi dipendenti')")
        assert run("const input = document.querySelector('.smart-disk[data-health=attention] .smart-device-id input');"
                   "input.focus(); return input.readOnly && input.value === 'b'.repeat(64) && input.selectionEnd === 64;")
        assert Fixture.telemetry_samples == samples
        run("""
            const frame = document.createElement('iframe');
            frame.id = 'mobile-smart-fixture';
            frame.src = '/#overview';
            frame.style.cssText = 'position:fixed;inset:0;width:390px;height:700px;border:0;z-index:10';
            document.body.append(frame);
        """)
        try:
            eventually(lambda: run("""
                const doc = document.querySelector('#mobile-smart-fixture').contentDocument;
                return doc.querySelector('#latest-storage-alert a')?.hash === '#storage/disks/bay/2';
            """))
            run("document.querySelector('#mobile-smart-fixture').contentDocument.querySelector('#latest-storage-alert a').click()")
            eventually(lambda: run("""
                const doc = document.querySelector('#mobile-smart-fixture').contentDocument;
                return doc.activeElement.textContent === 'Baia 2 · sdc';
            """))
            assert run("""
                const win = document.querySelector('#mobile-smart-fixture').contentWindow;
                const doc = win.document;
                const row = doc.querySelector('#storage-smart [data-selected]');
                const status = row.querySelector('.smart-disk-status');
                const values = [...status.querySelectorAll('dd')].map(node => node.textContent);
                const details = row.querySelector('.smart-device-details > summary');
                return doc.documentElement.scrollWidth <= win.innerWidth &&
                    status.getBoundingClientRect().top >= doc.querySelector('.bar').getBoundingClientRect().bottom &&
                    status.getBoundingClientRect().bottom < win.innerHeight && !details.parentElement.open &&
                    details.getAttribute('aria-label') === 'Dettagli SMART · Baia 2 · sdc' &&
                    values[0] === 'Attenzione' && values[1] === 'Errori SATA/CRC' &&
                    values[2].startsWith('Campione scaduto') && values[3] === 'In standby';
            """)
            if screenshots:
                frame = browser_request(driver, path + "/element", {"using": "css selector", "value": "#mobile-smart-fixture"})
                element_id = frame["element-6066-11e4-a52e-4f735466cecf"]
                (screenshots / "revival-smart-mobile.png").write_bytes(
                    b64decode(browser_request(driver, path + f"/element/{element_id}/screenshot")))
        finally:
            run("document.querySelector('#mobile-smart-fixture').remove()")
        run("document.querySelector('#storage-hardware-ack').click()")
        eventually(lambda: Fixture.storage_alert_acknowledged and run("return document.querySelector('#storage-hardware-ack').hidden"))
        assert run("return !document.querySelector('#storage-hardware-alert').hidden && "
                   "document.querySelector('#storage-hardware-feedback').textContent === 'Presa visione registrata'")
        assert run("const section = document.querySelector('#smart-trends'); return !section.hidden && "
                   "section.querySelector('dd').textContent.includes('37 °C +2 °C') && "
                   "section.querySelectorAll('dd')[2].textContent === 'n.d.' && "
                   "!section.textContent.includes('PRIVATE-FIXTURE-SERIAL')")
        samples = Fixture.telemetry_samples
        run("document.querySelector('#storage-smart .smart-history-link:not([hidden])').click()")
        assert run("return document.activeElement.closest('details').dataset.disk === 'sdb' && "
                   "document.activeElement.getAttribute('aria-label') === 'Campioni datati · Baia 1 · sdb' && "
                   "document.querySelector('#smart-trends').textContent.includes('3 giorni rilevati') && "
                   "document.querySelector('#smart-trends').textContent.includes('Giorno UTC')")
        run("document.querySelector('.smart-history-back').click()")
        assert run("return document.activeElement.matches('#storage-smart .smart-history-link')")
        run("document.querySelector('#smart-trends summary').click()")
        assert run("return document.querySelector('#smart-trends details').open && "
                   "document.querySelectorAll('#smart-trends tbody tr').length === 3")
        assert Fixture.telemetry_samples == samples
        if screenshots:
            run("document.querySelector('#smart-trends').scrollIntoView()")
            (screenshots / "revival-smart-trends-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("location.hash = 'overview'")
        eventually(lambda: run("return !document.querySelector('#overview').hidden"))
        extra_volume = "/srv/revival/volumes/2e2f1e4e-9ef7-4240-aaf3-4fdb2ad359f8"
        refresh_telemetry_with(
            storage_alert={"id": "e" * 32, "severity": "warning", "code": "space-low", "bay": None},
            storage_protection={"schema": 1, "mode": "warning", "reason": "space-low", "reason_volume": extra_volume,
                                "evaluated_generation": 2, "sample_uptime": 415036 + Fixture.telemetry_samples * 5,
                                "volumes": [{"mountpoint": extra_volume, "space": "warning", "device": "md1",
                                             "availability": "read-write"}]},
            mounts=[{"name": mount, "source": "/dev/md1" if mount == extra_volume else "/dev/md0", "type": "ext4",
                     "available_bytes": 1024, "total_bytes": 8192, "readonly": False}
                    for mount in ("/srv/revival/data", extra_volume)],
        )
        assert run("const alert = document.querySelector('#latest-storage-alert'); "
                   "return alert.textContent.includes('Spazio in esaurimento') && alert.querySelector('a').hash === '#storage'")
        run("document.querySelector('#latest-storage-alert a').click()")
        eventually(lambda: run("const rows = document.querySelectorAll('#mounts tbody tr'); "
                               "return rows.length === 2 && !rows[0].textContent.includes('Spazio in esaurimento') && "
                               "rows[1].textContent.includes('Spazio in esaurimento')"))
        refresh_telemetry_with()
        run("location.hash = 'storage/events'")
        eventually(lambda: run("return !document.querySelector('[data-page=events]').hidden"))
        assert run("return document.querySelector('#storage-event-list li').textContent.includes('RAID di nuovo integro')")
        samples = Fixture.telemetry_samples
        run("const level = document.querySelector('#storage-event-level'); level.value = 'warning';"
            "level.dispatchEvent(new Event('change'));")
        assert run("return document.querySelector('#storage-event-list').textContent.includes('Errori SATA') && "
                   "document.querySelectorAll('#storage-event-list li').length === 1")
        run("const filter = document.querySelector('#storage-event-filter'); filter.value = 'irreperibile';"
            "filter.dispatchEvent(new Event('input'));")
        assert run("return !document.querySelector('#storage-event-empty').hidden && "
                   "document.querySelector('#storage-event-empty').textContent === 'Nessun evento corrisponde ai filtri' && "
                   "document.querySelectorAll('#storage-event-list li').length === 0")
        assert Fixture.telemetry_samples == samples
        refresh_telemetry_with(storage_events=None)
        run("const filter = document.querySelector('#storage-event-filter'); filter.value = 'raid'; "
            "filter.dispatchEvent(new Event('input'));")
        assert run("return document.querySelector('#storage-event-window').textContent === 'Registro non disponibile' && "
                   "document.querySelector('#storage-event-empty').hidden && "
                   "document.querySelector('#storage-event-clear').hidden")
        refresh_telemetry_with()
        assert run("return document.querySelector('#storage-event-filter').value === 'raid' && "
                   "document.querySelector('#storage-event-level').value === 'warning' && "
                   "document.querySelector('#storage-event-empty').textContent === 'Nessun evento corrisponde ai filtri'")
        run("document.querySelector('#storage-event-reset').click()")
        assert run("return document.activeElement.id === 'storage-event-filter' && "
                   "document.querySelectorAll('#storage-event-list li').length === 2")
        if screenshots:
            (screenshots / "revival-storage-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("window.confirm = () => false; document.querySelector('#storage-event-clear').click()")
        assert not Fixture.storage_events_cleared
        run("window.confirm = () => true; document.querySelector('#storage-event-clear').click()")
        eventually(lambda: Fixture.storage_events_cleared and
                   run("return document.querySelector('#storage-event-clear').disabled && "
                       "!document.querySelector('#storage-event-list').children.length && "
                       "!document.querySelector('#storage-event-empty').hidden && "
                       "document.querySelector('#storage-event-empty').textContent === 'Nessun evento registrato'"))
        run("location.hash = 'overview'")
        eventually(lambda: run("return !document.querySelector('#latest-storage-alert').hidden && "
                               "document.querySelector('#latest-storage-alert a').hash === '#storage/disks/bay/2' && "
                               "document.querySelector('#latest-storage-alert-label').textContent.includes('Presa visione registrata')"))
        run("location.hash = 'storage/disks'")
        eventually(lambda: run("return !document.querySelector('[data-page=disks]').hidden && "
                               "!document.querySelector('#storage-hardware-alert').hidden && "
                               "document.querySelector('#storage-hardware-feedback').textContent === 'Presa visione registrata'"))
        exercise_samba(run)
        Fixture.state.update(drift=True, dirty=True)
        run("document.querySelector('#settings-reload').click();")
        eventually(lambda: "diverge" in run("return document.querySelector('#settings-runtime').textContent"))
        assert run("return document.querySelector('[data-settings-action=apply]').disabled")
        run("location.hash = 'hardware'")
        eventually(lambda: run("return !document.querySelector('#hardware').hidden && "
                               "!document.querySelector('#hardware a[data-domain=lcd]').hidden"))
        assert run("return document.querySelector('#hardware-cpu').textContent") == "70 % su 5 s"
        run("document.querySelector('#hardware a[data-domain=lcd]').click()")
        eventually(lambda: run("return document.querySelector('#settings-heading').textContent === 'Display LCD' && "
                               "document.querySelector('#settings-field-0')?.selectedOptions?.[0]?.textContent === '5 minuti'"))
        run("const timer = document.querySelector('#settings-field-0'); timer.selectedIndex = 1; "
            "timer.dispatchEvent(new Event('input',{bubbles:true})); "
            "document.querySelector('[data-settings-action=save]').click();")
        eventually(lambda: run("return !document.querySelector('[data-settings-action=apply]').disabled"))
        run("document.querySelector('[data-settings-action=apply]').click()")
        eventually(lambda: Fixture.lcd_settings["effective"]["backlight_seconds"] == 30)
        run("location.hash = 'settings/thermal'")
        eventually(lambda: run("return document.querySelector('.fan-thresholds')?.hidden === true"))
        run("const profile = document.querySelector('#settings-field-0'); profile.selectedIndex = 3; "
            "profile.dispatchEvent(new Event('input',{bubbles:true}));")
        assert run("return !document.querySelector('.fan-thresholds').hidden && "
                   "document.querySelector('#settings-field-1').value === '35' && "
                   "document.querySelector('#settings-field-8').value === '40'")
        run("const medium = document.querySelector('#settings-field-3'); medium.value = '37'; "
            "medium.dispatchEvent(new Event('input',{bubbles:true})); "
            "document.querySelector('[data-settings-action=save]').click();")
        eventually(lambda: Fixture.thermal_settings["values"]["medium_soc"] == 37)

        def account_button(label):
            run(f"const button = document.querySelector({json.dumps('[aria-label=' + json.dumps(label, ensure_ascii=False) + ']')});"
                "button.closest('details').querySelector('summary').click(); button.click()")

        def account_saved():
            eventually(lambda: "Aggiornamento salvato" in run("return document.querySelector('#accounts-message').textContent"))

        def account_submit():
            run("document.querySelector('#accounts-editor').requestSubmit()")
            account_saved()

        run("location.hash = 'accounts'")
        eventually(lambda: run("return document.querySelector('#accounts-new-user')?.disabled === false"))
        assert run("return document.querySelector('#accounts-users').textContent.includes('Ultimo amministratore') && "
                   "document.querySelector('[aria-label=\"Rimuovi utente · admin\"]').disabled")
        run("document.querySelector('#accounts-new-user').click(); document.querySelector('#accounts-name').value='alice'")
        account_submit()
        assert run("return document.querySelector('#accounts-users').textContent.includes('UID 3001')")
        assert run("return !document.querySelector('#accounts-user-alice').parentElement.open")
        account_button("Imposta password · alice")
        assert run("return document.activeElement.id === 'accounts-password'")
        run("document.querySelector('#accounts-password').value='synthetic-lab-password'")
        account_submit()
        assert run("return document.querySelector('#accounts-password').value === ''")
        assert run("return document.activeElement.id === 'accounts-user-alice'")
        run("document.querySelector('#accounts-new-group').click(); document.querySelector('#accounts-name').value='media'")
        account_submit()
        account_button("Modifica membri · media")
        run("document.querySelector('#accounts-member-list input[value=alice]').click()")
        writes = Fixture.account_writes
        Fixture.access_replies = [(503, {})]
        assert run("document.querySelector('#accounts-editor').requestSubmit(); "
                   "return document.querySelector('#accounts-user-alice').closest('tr').cells[3].textContent") == (
            "Permesso temporaneamente non disponibile")
        account_saved()
        assert Fixture.account_writes == writes + 1
        assert Fixture.accounts["groups"][1]["members"] == ["alice"]
        account_button("Modifica membri · revival-admin")
        assert run("return document.querySelector('#accounts-member-list input[value=admin]').disabled")
        run("document.querySelector('#accounts-member-list input[value=alice]').click()")
        account_submit()
        assert Fixture.accounts["groups"][0]["members"] == ["admin", "alice"]
        account_button("Blocca password · alice")
        account_submit()
        assert Fixture.accounts["users"][1]["password_configured"] is False
        account_button("Rimuovi gruppo · media")
        assert run("return document.activeElement.id === 'accounts-cancel'")
        account_submit()
        account_button("Rimuovi utente · alice")
        account_submit()
        assert len(Fixture.accounts["users"]) == len(Fixture.accounts["groups"]) == 1
        run("document.querySelector('#accounts-new-user').click(); document.querySelector('#accounts-name').value='bob'")
        Fixture.accounts["revision"] = "e" * 64
        run("document.querySelector('#accounts-editor').requestSubmit()")
        eventually(lambda: run("return document.querySelector('#accounts-message').textContent.includes('sono cambiati') && "
                               "document.querySelector('#accounts-new-user').disabled"))
        Fixture.accounts_authorized = False
        run("document.querySelector('#accounts-reload').click()")
        eventually(lambda: run("return !document.querySelector('#accounts-login').hidden && "
                               "document.querySelector('#accounts-new-user').disabled"))
        Fixture.accounts_authorized = True

        Fixture.access.update(share="dati", revision="a" * 64)
        run("location.hash = 'access'")
        eventually(lambda: run("return document.querySelector('#access-create')?.hidden === false"))
        assert run("return document.querySelector('#access-share').textContent === 'dati' && "
                   "!document.querySelector('#access-create').open && "
                   "document.querySelector('.identity-share a[href=\"#settings/samba\"]') !== null")
        assert run("return document.querySelector('#access-file-identity').hidden")
        run("document.querySelector('#access-rename summary').click()")
        eventually(lambda: "Verifica le modifiche" in run("return document.querySelector('#access-rename-message').textContent"))
        assert run("return document.querySelector('#access-rename-name').disabled")
        Fixture.state.update(revision="e" * 64, dirty=False, drift=False,
                             values={**Fixture.state["values"], "share_name": "dati"})
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("const name = document.querySelector('#access-rename-name');"
                               "return !name.disabled && name.value === 'dati'"))
        commands = len(Fixture.actions)
        run("const input = document.querySelector('#access-rename-name'); input.value = 'media privata';"
            "input.dispatchEvent(new Event('input')); input.form.requestSubmit()")
        assert len(Fixture.actions) == commands
        assert run("return !document.querySelector('#access-rename-name').validity.valid")
        run("const input = document.querySelector('#access-rename-name'); input.value = 'media-privata';"
            "input.dispatchEvent(new Event('input')); input.form.requestSubmit()")
        eventually(lambda: run("return document.querySelector('#access-rename-message').textContent") ==
                   "Nome della condivisione aggiornato.")
        assert run("return document.querySelector('#access-share').textContent") == "media-privata"
        assert Fixture.actions[commands:] == [
            ("save", {"revision": "e" * 64,
                      "values": {"share_name": "media-privata", "cesa": False, "limit": 11, "cipher": "gcm",
                                 "encryption_policy": "required"}}),
            ("apply", {"revision": "b" * 64}),
        ]
        run("const form = document.querySelector('#access-create-form');"
            "form.elements.name.value = 'guest1'; form.elements.password.value = 'sample-lab-password';"
            "form.requestSubmit();")
        eventually(lambda: "Utente aggiunto" in run("return document.querySelector('#access-message').textContent"))
        assert run("return document.querySelector('#access-create-form [name=password]').value === ''")
        run("const select = document.querySelector('#access-list select');"
            "select.value = 'write'; select.dispatchEvent(new Event('change'));"
            "document.querySelector('#access-list [data-permission]').click();")
        eventually(lambda: "Permesso salvato" in run("return document.querySelector('#access-message').textContent"))
        Fixture.access_restart_failure = True
        run("const select = document.querySelector('#access-list select');"
            "select.value = 'read'; select.dispatchEvent(new Event('change'));"
            "document.querySelector('#access-list [data-permission]').click();")
        eventually(lambda: "Rileggi gli utenti" in run("return document.querySelector('#access-message').textContent"))
        assert run("return document.querySelector('#access-list select').disabled && "
                   "!document.querySelector('#access-reload').disabled")
        Fixture.access_restart_failure = False
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("const select = document.querySelector('#access-list select'); "
                               "return !select.disabled && select.value === 'read'"))
        assert run("return document.querySelector('#access-file-identity').hidden && "
                   "!document.querySelector('.access-linux-identity')")
        Fixture.access.update(file_identity="shared", filesystem_user="revival")
        Fixture.access["users"][0].update(uid=2001, gid=2000, groups=["media", "archivio"])
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("return document.querySelector('#access-file-identity').textContent.includes('revival') && "
                               "document.querySelector('.access-linux-identity').textContent.includes('UID 2001') && "
                               "document.querySelector('.access-linux-identity').textContent.includes('GID 2000') && "
                               "document.querySelector('.access-linux-identity').textContent.includes('media, archivio')"))
        run("document.querySelector('#access-list summary').click();"
            "document.querySelector('#access-list [data-password-user]').click();"
            "const form = document.querySelector('#access-password-form');"
            "form.elements.password.value = 'new-sample-password'; form.requestSubmit();")
        eventually(lambda: "Password aggiornata" in run("return document.querySelector('#access-message').textContent"))
        run("document.querySelector('[aria-label=\"Revoca accesso per guest1\"]').click()")
        eventually(lambda: "Accesso revocato" in run("return document.querySelector('#access-message').textContent"))
        Fixture.access["file_identity"] = "native"
        Fixture.access.pop("filesystem_user")
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("return document.querySelector('#access-file-identity').textContent.includes('utente autenticato')"))

        Fixture.access["linux_candidates"] = [{"name": "alice", "uid": 3001}]
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("return !document.querySelector('#access-link').hidden"))
        run("const form = document.querySelector('#access-link-form'); "
            "form.elements.name.value='alice'; form.elements.permission.value='write'; "
            "form.elements.password.value='synthetic-linux-password'; form.requestSubmit();")
        eventually(lambda: run("return document.querySelector('#access-message').textContent.includes('Accesso Samba abilitato')"))
        assert run("return document.querySelector('#access-link').hidden && "
                   "document.querySelector('#access-link-form [name=password]').value === '' && "
                   "document.querySelector('#access-list a[href$=accounts]') !== null && "
                   "!document.querySelector('#access-list [data-password-user]')")
        run("const select = document.querySelector('#access-list select'); select.value = 'groups'; "
            "select.dispatchEvent(new Event('change', {bubbles: true})); "
            "document.querySelector('#access-list [data-permission]').click();")
        eventually(lambda: Fixture.access["users"][0]["permission"] == "groups")
        eventually(lambda: run("return document.querySelector('#access-list [data-permission]').dataset.permission === 'groups'"))
        Fixture.access["primary_by_group"] = True
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("return document.querySelector('#access-list').textContent.includes('Ereditato dai gruppi') && "
                               "!document.querySelector('#access-list select')"))
        Fixture.access["primary_by_group"] = False
        Fixture.access["users"][0]["syncing"] = True
        run("document.querySelector('#access-reload').click()")
        eventually(lambda: run("return document.querySelector('#access-list').textContent.includes('Accesso sospeso') && "
                               "document.querySelector('#access-list select').disabled"))
        Fixture.accounts["users"].append({"name": "alice", "uid": 3001, "gid": 65534, "password_configured": True})
        run("location.hash = 'accounts'")
        eventually(lambda: run("return [...document.querySelectorAll('#accounts-users tr')].some(row => "
                               "row.textContent.includes('alice') && row.textContent.includes('Sospeso') && "
                               "row.textContent.includes('media-privata'))"))
        exercise_primary_permission(run)
        Fixture.accounts["users"].pop()
        run("location.hash = 'network-view/address'")
        eventually(lambda: run("return document.querySelector('#network-form')?.hidden === false"))
        run("const form = document.querySelector('#network-form'); form.elements.address.value = '192.168.1.22';"
            "form.elements.prefix.value = '24'; form.requestSubmit();")
        eventually(lambda: run("return !document.querySelector('#network-trial').hidden"))
        assert run("return document.querySelector('#network-confirm').hidden && "
                   "document.querySelector('#network-test-link').href === 'https://192.168.1.22:8443/#network-view/address'")
        run("document.querySelector('#network-cancel').click()")
        eventually(lambda: "Prova annullata" in run("return document.querySelector('#network-message').textContent"))
        assert run("return document.querySelector('#network-trial').hidden")

        run("location.hash = 'logs'")
        eventually(lambda: "Samba" in run("return document.querySelector('#logs-text').textContent"))
        run("const filter = document.querySelector('#log-filter'); filter.value = 'raid';"
            "filter.dispatchEvent(new Event('input'));")
        assert run("return document.querySelector('#logs-text').textContent") == "kernel: RAID ready"
        assert Fixture.calls.count("/api/logs") == 1
        exported_log = run("document.querySelector('#log-export').click(); return window.exported.text();")
        assert exported_log == "kernel: RAID ready\n"
        assert run("return document.querySelector('#log-clear').disabled")
        run("const filter = document.querySelector('#log-filter'); filter.value = '';"
            "filter.dispatchEvent(new Event('input')); window.confirm = () => false;"
            "document.querySelector('#log-clear').click()")
        assert not Fixture.log_view_cleared
        run("window.confirm = () => true; document.querySelector('#log-clear').click()")
        eventually(lambda: Fixture.log_view_cleared and
                   run("return document.querySelector('#logs-text').textContent === 'revival: Arrived concurrently' && "
                       "document.querySelector('#log-status').textContent === 'Righe già viste nascoste.'"))
        run("document.querySelector('#log-reload').click()")
        eventually(lambda: Fixture.calls.count("/api/logs") == 3 and
                   run("return document.querySelector('#logs-text').textContent === 'revival: Arrived concurrently'"))

        assert "/api/listener" not in Fixture.calls and "/api/tls" not in Fixture.calls
        Fixture.failed_asset = "/view-network-https.js"
        run("location.hash = 'network-view/https'")
        eventually(lambda: run("return document.querySelector('#view-loading button').hidden === false"))
        assert "/api/listener" not in Fixture.calls and "/api/tls" not in Fixture.calls
        Fixture.failed_asset = None
        run("document.querySelector('#view-loading button').click()")
        eventually(lambda: "8443" in run("return document.querySelector('#https-endpoint')?.textContent ?? ''") and
                   "Valido" in run("return document.querySelector('#tls-metadata').textContent"))
        assert Fixture.asset_requests.count("/view-network-https.html") == 1
        assert Fixture.asset_requests.count("/view-network-https.js") == 2
        assert Fixture.calls.count("/api/listener") == 1 and Fixture.calls.count("/api/tls") == 1
        run("const form = document.querySelector('#https-listener-form'); form.elements.port.value = '9443';"
            "form.elements.bind.value = 'eth0'; form.requestSubmit();")
        eventually(lambda: run("return !document.querySelector('#https-listener-trial').hidden"))
        assert Fixture.https_actions[-1] == ("trial", {"port": 9443, "bind": "eth0"})
        assert run("return document.querySelector('#https-listener-link').href.includes(':9443/') && "
                   "document.querySelector('#https-listener-confirm').hidden")
        run("document.querySelector('#https-listener-cancel').click();")
        eventually(lambda: run("return document.querySelector('#https-listener-trial').hidden"))
        assert Fixture.https_actions[-1] == ("cancel", {"token": "6" * 32})
        run("window.confirm = () => true; const form = document.querySelector('#tls-import');"
            "for (const name of ['certificate','key']) { const transfer = new DataTransfer(); "
            "transfer.items.add(new File([name], name + '.pem')); form.elements[name].files = transfer.files; }"
            "form.requestSubmit();")
        eventually(lambda: run("return !document.querySelector('#tls-trial').hidden"))
        assert Fixture.https_actions[-1] == ("import", b"certificate\nkey")
        assert run("return document.querySelector('#tls-confirm').hidden")
        run("document.querySelector('#tls-cancel').click()")
        eventually(lambda: run("return document.querySelector('#tls-trial').hidden"))
        assert Fixture.https_actions[-1] == ("cancel", {"token": "5" * 32})
        if screenshots:
            (screenshots / "revival-https-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))

        def torrent_snapshot(element=None):
            route = "/screenshot" if element is None else "/element/" + next(iter(element.values())) + "/screenshot"
            return browser_request(driver, path + route)

        def press_key(value):
            browser_request(driver, path + "/actions", {"actions": [
                {"type": "key", "id": "dashboard-keyboard", "actions": [
                    {"type": "keyDown", "value": value}, {"type": "keyUp", "value": value}]}
            ]})

        exercise_torrents(run, torrent_snapshot, press_key, screenshots)
        exercise_amule(run)
        exercise_apps(run, lambda: browser_request(driver, path + "/screenshot"), screenshots)
        exercise_system_update(run)
        exercise_media(run, lambda: browser_request(driver, path + "/screenshot"), screenshots)
        run("location.hash = 'settings/rtorrent'")
        eventually(lambda: "Prima porta peer BitTorrent" in run("return document.querySelector('#settings-fields').textContent"))
        assert run("return torrentTimers.size") == 0
        run("restoreTorrentTimers()")
        old_torrent = {"schema": 1, "domain": "rtorrent",
                       "values": {"upload_kib": 64, "download_kib": 128, "listen_port": 58990,
                                  "cesa": True, "autostart": False}}
        run("const input = document.querySelector('#settings-import-file'); const transfer = new DataTransfer();"
            f"transfer.items.add(new File([{json.dumps(json.dumps(old_torrent))}], 'revival-rtorrent.json'));"
            "input.files = transfer.files; input.dispatchEvent(new Event('change'));")
        eventually(lambda: "importate nella bozza" in run("return document.querySelector('#settings-message').textContent"))
        torrent_controls = run("return Array.from(document.querySelectorAll("
                               "'#settings-fields input:not([type=checkbox]), #settings-fields select'), el => el.value)")
        assert torrent_controls == [
            "64", "128", "58990", "0", "0", "0", "0", "", "0", "0", "",
        ], torrent_controls
        assert Fixture.torrent_state["values"]["upload_kib"] == 0

        browser_request(driver, path + "/window/rect", {"width": 480, "height": 760})
        run("document.querySelector('#navigation-toggle').click()")
        assert run("""
            const branch = document.querySelector('#view-nav [data-group=applications] > button');
            return document.activeElement === branch && branch.getAttribute('aria-expanded') === 'true' &&
                branch.getAttribute('aria-current') === 'location' &&
                document.querySelectorAll('#view-nav [aria-current]').length === 1;
        """)
        run("document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));")
        assert run("""
            const back = document.querySelector('#settings-return');
            return document.activeElement.id === 'navigation-toggle' && !back.hidden &&
                back.hash === '#services/torrents' && back.textContent === 'Torna a Download Station';
        """)
        run("document.querySelector('#settings-return').click()")
        eventually(lambda: run("return location.hash === '#services/torrents' && "
                               "document.querySelector('#torrents-queue .torrent-name')"))
        run("""
            document.querySelector('#torrents-queue .torrent-name').click();
            const link = document.querySelector('#torrents footer a[href="#settings/rtorrent"]');
            window.testTorrentSelection = document.querySelector('#torrents-selection').textContent;
            link.focus();
            link.click();
        """)
        eventually(lambda: run("return document.activeElement.id === 'settings-heading'"))
        run("document.querySelector('#settings-return').click()")
        eventually(lambda: run("""
            return location.hash === '#services/torrents' &&
                document.activeElement.matches('#torrents footer a[href="#settings/rtorrent"]') &&
                document.querySelector('#torrents-selection').textContent === testTorrentSelection;
        """))
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})

        run("document.querySelector('#console-menu').open = true; document.querySelector('#power-open').click()")
        eventually(lambda: run("return document.querySelector('#power-dialog')?.open && "
                               "!document.querySelector('#power-choices').hidden"))
        assert run("return document.querySelector('[data-power-action=poweroff]').hidden")
        run("document.querySelector('[data-power-action=prepare]').click()")
        assert run("return document.activeElement.id === 'power-cancel' && "
                   "document.querySelector('#power-consequence').textContent.includes('phase=safe-poweroff')")
        assert not Fixture.management_actions
        run("document.querySelector('#power-cancel').click(); document.querySelector('[data-power-action=reboot]').click(); "
            "document.querySelector('#power-confirm').click()")
        eventually(lambda: "Riavvio richiesto" in run("return document.querySelector('#power-state').textContent"))
        assert Fixture.management_actions[-1][1] == "reboot"
        run("document.querySelector('#power-refresh').click()")
        eventually(lambda: "Richiesta in attesa" in run("return document.querySelector('#power-state').textContent"))
        assert run("return document.querySelector('#power-choices').hidden")
        Fixture.power["boot"] = "11234567-89ab-cdef-0123-456789abcdef"
        run("document.querySelector('#power-refresh').click()")
        eventually(lambda: "Riavvio verificato" in run("return document.querySelector('#power-report').textContent"))
        Fixture.power["capabilities"]["poweroff"] = True
        run("document.querySelector('#power-refresh').click()")
        eventually(lambda: run("return !document.querySelector('[data-power-action=poweroff]').hidden"))
        run("document.querySelector('[data-power-action=poweroff]').click()")
        assert run("return document.activeElement.id === 'power-cancel' && "
                   "document.querySelector('#power-confirm-heading').textContent === 'Spegni NAS' && "
                   "document.querySelector('#power-consequence').textContent.includes('smonta i volumi')")
        assert Fixture.management_actions[-1][1] == "reboot"
        run("document.querySelector('#power-confirm').click()")
        eventually(lambda: "Spegnimento richiesto" in run("return document.querySelector('#power-state').textContent"))
        assert Fixture.management_actions[-1][1] == "poweroff"
        assert run("return document.querySelector('#power-report').hidden")
        run("document.querySelector('#power-close').click()")
        eventually(lambda: run("return document.activeElement.id === 'power-open'"))

        run("location.hash = 'services/sftp'")
        eventually(lambda: "sftp://192.168.1.12:2222" == run("return document.querySelector('#sftp-url')?.textContent"))
        assert run("return document.querySelector('#sftp-command').textContent === 'sftp -P 2222 root@192.168.1.12' && "
                   "document.querySelector('#sftp-hostname').textContent === 'revival-fixture' && "
                   "document.querySelector('#sftp-authentication').textContent === 'Chiave SSH' && "
                   "document.querySelector('#sftp-isolation').textContent === 'Non disponibili' && "
                   "document.querySelector('#sftp-sessions-row').hidden && "
                   "document.querySelector('#sftp-data').hidden && document.querySelector('#sftp-admin').open")
        if screenshots:
            (screenshots / "revival-sftp.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        Fixture.sftp_data = {
            "supported": True, "revision": "4" * 64, "enabled": False, "active": False, "available": True,
            "port": 2223, "address": "192.168.1.12", "authentication": "password",
            "accounts": [{"uid": 3000, "name": "lore", "locked": False, "enabled": True},
                         {"uid": 3001, "name": "ospite", "locked": True, "enabled": False}],
            "groups": [{"gid": 3104, "name": "archivio", "members": []},
                       {"gid": 3105, "name": "famiglia", "members": ["lore"]}],
            "shares": [],
        }
        run("document.querySelector('#sftp-reload').click()")
        eventually(lambda: run("return !document.querySelector('#sftp-data').hidden && "
                               "document.querySelector('#sftp-data-accounts input:not(:disabled)') !== null && "
                               "document.querySelector('#sftp-admin summary').textContent.includes('porta 2222')"))
        assert run("return !document.querySelector('#sftp-admin').open && "
                   "document.querySelector('#sftp-data-accounts li:nth-child(2) input').disabled && "
                   "document.querySelector('#sftp-data-port').value === '2223' && "
                   "document.querySelector('#sftp-data-port').disabled && "
                   "document.querySelector('#sftp-data-save').disabled && "
                   "document.querySelector('#sftp-admin summary').textContent.includes('porta 2222')")
        Fixture.sftp_data["active_port"] = None
        run("document.querySelector('#sftp-reload').click()")
        eventually(lambda: run("return !document.querySelector('#sftp-data-port').disabled && "
                               "document.querySelector('#sftp-data-port').value === '2223' && "
                               "document.querySelector('#sftp-data-state').textContent === 'Disattivato' && "
                               "document.querySelector('#sftp-data-connection').hidden && "
                               "document.querySelector('#sftp-data-prerequisite').textContent.includes('almeno una cartella')"))
        run("document.querySelector('#sftp-data-add').click(); document.querySelector('#sftp-data-name').value = 'dati'; "
            "document.querySelector('#sftp-data-root').click(); "
            "document.querySelector('#sftp-data-group-3104').value = 'read'; "
            "document.querySelector('#sftp-data-editor-form').requestSubmit()")
        assert run("return document.querySelector('#sftp-data-shares').textContent.includes('Intero volume dati') && "
                   "document.querySelector('#sftp-data-prerequisite').textContent.includes('fa parte un utente abilitato') && "
                   "!document.querySelector('#sftp-data-enable').checked")
        run("document.querySelector('#sftp-data-enable').click(); document.querySelector('#sftp-data-add').click()")
        assert run("return document.querySelector('#sftp-data-editor').open && "
                   "document.activeElement.id === 'sftp-data-name'")
        run("document.querySelector('#sftp-data-name').value = 'video'; "
            "document.querySelector('#sftp-data-directory').value = '../privata'; "
            "document.querySelector('#sftp-data-group-3105').value = 'write'; "
            "document.querySelector('#sftp-data-editor-form').requestSubmit()")
        assert run("return document.querySelector('#sftp-data-editor').open && "
                   "document.querySelector('#sftp-data-editor-message').textContent.includes('percorso relativo')")
        run("document.querySelector('#sftp-data-name').value = 'DATI'; "
            "document.querySelector('#sftp-data-directory').value = 'Multimedia/Città'; "
            "document.querySelector('#sftp-data-editor-form').requestSubmit()")
        assert run("return document.querySelector('#sftp-data-editor-message').textContent.includes('già')")
        run("document.querySelector('#sftp-data-name').value = 'video'; "
            "document.querySelector('#sftp-data-editor-form').requestSubmit()")
        assert run("return !document.querySelector('#sftp-data-editor').open && "
                   "document.querySelector('#sftp-data-shares').textContent.includes('famiglia · Lettura e scrittura') && "
                   "document.querySelector('#sftp-data-prerequisite').hidden && "
                   "!document.querySelector('#sftp-data-save').disabled")
        assert not Fixture.sftp_saves

        def set_data_port(value):
            run(f"const port = document.querySelector('#sftp-data-port'); port.value = '{value}'; "
                "port.dispatchEvent(new Event('input', {bubbles: true}))")

        set_data_port(1023)
        assert run("return document.querySelector('#sftp-data-save').disabled && "
                   "document.querySelector('#sftp-data-port-message').textContent.includes('1024 a 65535')")
        for conflict, feedback in ((2222, "Porta riservata"), (2224, "Un altro servizio")):
            set_data_port(conflict)
            run("document.querySelector('#sftp-data-save').click()")
            eventually(lambda: run("return document.querySelector('#sftp-data-port-message').textContent")
                       .startswith(feedback))
            assert run("return document.activeElement.id === 'sftp-data-port' && "
                       "document.querySelector('#sftp-data-port').getAttribute('aria-invalid') === 'true' && "
                       "document.querySelector('#sftp-data-connection').hidden && "
                       "document.querySelector('#sftp-data-shares').textContent.includes('Multimedia/Città') && "
                       "!document.querySelector('#sftp-data-save').disabled")
        set_data_port(4233)
        run("document.querySelector('#sftp-data-save').click()")
        eventually(lambda: run("return document.querySelector('#sftp-data-address').textContent === 'sftp://192.168.1.12:4233/' && "
                               "document.querySelector('#sftp-data-save').disabled"))
        assert [save["port"] for save in Fixture.sftp_saves] == [2222, 2224, 4233]
        assert Fixture.sftp_saves[-1] == {
            "revision": "4" * 64, "enabled": True, "port": 4233, "accounts": [3000],
            "shares": [{"name": "dati", "directory": "", "groups": [{"gid": 3104, "permission": "read"}]},
                       {"name": "video", "directory": "Multimedia/Città", "groups": [{"gid": 3105, "permission": "write"}]}],
        }
        Fixture.sftp_data["port"] = 4333
        run("document.querySelector('#sftp-reload').click()")
        eventually(lambda: run("return document.querySelector('#sftp-data-port').value === '4333' && "
                               "document.querySelector('#sftp-data-saved-port').textContent === '4333' && "
                               "document.querySelector('#sftp-data-active-port').textContent === '4233' && "
                               "document.querySelector('#sftp-data-address').textContent === 'sftp://192.168.1.12:4233/'"))
        if screenshots:
            (screenshots / "revival-sftp-data.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        browser_request(driver, path + "/window/rect", {"width": 390, "height": 790})
        assert run("return document.documentElement.scrollWidth <= window.innerWidth")
        run("document.querySelector('[aria-label=\"Modifica video\"]').click()")
        assert run("return document.querySelector('#sftp-data-editor').getBoundingClientRect().width < window.innerWidth")
        run("document.querySelector('#sftp-data-cancel').click()")
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        Fixture.sftp_data["revision"] = "6" * 64
        run("document.querySelector('[aria-label=\"Rimuovi video\"]').click(); document.querySelector('#sftp-data-save').click()")
        eventually(lambda: run("return document.querySelector('#sftp-data-message').textContent.includes('ricaricare')"))
        assert run("return document.querySelector('#sftp-data-save').disabled && "
                   "!document.querySelector('#sftp-data-reset').disabled && "
                   "document.querySelector('#sftp-data-state').textContent === 'Stato da rileggere' && "
                   "document.querySelector('#sftp-data-connection').hidden")
        run("document.querySelector('#sftp-data-reset').click()")
        eventually(lambda: run("return document.querySelector('#sftp-data-shares').textContent.includes('video') && "
                               "document.querySelector('#sftp-data-reset').disabled && "
                               "document.querySelector('#sftp-data-address').textContent === 'sftp://192.168.1.12:4233/'"))
        run("location.hash = 'services/remote'")
        eventually(lambda: "2222" in run("return document.querySelector('#remote-ssh-command')?.textContent ?? ''"))
        assert run("return document.querySelector('#remote-telnet-form').hidden && "
                   "document.querySelector('#remote-telnet-status').textContent.includes('non disponibile')")
        run("const form = document.querySelector('#remote-ssh-form'); "
            "form.elements.port.value = '4022'; form.requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#remote-trial').hidden"))
        assert run("return document.querySelector('#remote-confirm').hidden && "
                   "document.querySelector('#remote-trial-command').textContent.includes('ssh -p 4022') && "
                   "document.querySelector('#remote-trial-command').textContent.includes('revivalctl remote confirm')")
        run("location.hash = 'services/sftp'")
        eventually(lambda: "4022" == run("return document.querySelector('#sftp-trial-port').textContent"))
        assert run("return document.querySelector('#sftp-port').textContent === '2222'")
        run("location.hash = 'services/remote'")
        eventually(lambda: run("return !document.querySelector('#remote').hidden"))
        run("document.querySelector('#remote-cancel').click()")
        eventually(lambda: run("return document.querySelector('#remote-trial').hidden"))
        run("const form = document.querySelector('#remote-ssh-form'); form.elements.enabled.value = 'false'; form.requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#remote-confirm').hidden"))
        run("document.querySelector('#remote-confirm').click()")
        eventually(lambda: "disabilitato" in run("return document.querySelector('#remote-ssh-status').textContent"))
        run("location.hash = 'services/sftp'")
        eventually(lambda: "Disabilitato" in run("return document.querySelector('#sftp-status').textContent"))
        assert run("return document.querySelector('#sftp-connect').hidden && document.querySelector('#sftp-url').textContent === ''")

        run("location.hash = 'storage/layout'")
        eventually(lambda: "Nessun disco" in run("return document.querySelector('#layout-controller')?.textContent ?? ''"))
        assert run("return document.querySelector('#layout-options').hidden && document.querySelector('#layout-raid').hidden")
        Fixture.layout["arrays"] = []
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return !document.querySelector('#layout-raid').hidden && "
                               "document.querySelector('#layout-arrays').textContent.includes('Nessun volume RAID rilevato')"))
        expected_modes = [[], ["format-partition"], ["single-ext4", "format-partition", "partition-only"],
                          ["raid1-pair", "single-ext4", "format-partition", "partition-only"]]
        available_modes = "return [...document.querySelectorAll('#layout-choices input')].map(input => input.value)"
        for count in range(1, 5):
            Fixture.layout["disks"] = [
                {**Fixture.storage_disk, "id": chr(97 + i) * 64, "device": f"/dev/sd{chr(97 + i)}",
                 "port": f"ata{i + 1}", "protection": "system" if i == 0 else None,
                 "partitions": [{"number": 1, "start_bytes": 1048576, "size_bytes": 1048576000},
                                {"number": 2, "start_bytes": 1049634576, "size_bytes": 8388608}] if i == 1 else [],
                 "format_partitions": [[1, 1048576000]] if i == 1 else []}
                for i in range(count)
            ]
            for choice in Fixture.layout["choices"]:
                available = choice["mode"] in expected_modes[count - 1]
                candidates = ["b" * 64] if choice["mode"] == "format-partition" else [
                    disk["id"] for disk in Fixture.layout["disks"][2:]]
                choice.update(available=available, reason=None if available else "insufficient_candidates",
                              candidates=candidates if available else [])
                if choice["mode"] == "raid1-pair":
                    choice["raid"] = {"level": "raid1", "metadata": "1.0", "tolerated_failures": 1,
                                      "matching": "logical_sector_bytes"}
            run("document.querySelector('#layout-reload').click()")
            eventually(lambda: run("return document.querySelectorAll('.layout-disk').length") == count)
            assert run(available_modes) == expected_modes[count - 1]
            if count == 1:
                assert run("return document.querySelector('#layout-form').hidden && "
                           "document.querySelector('#layout-admission').textContent.includes('Nessun disco o partizione idonei')")
        Fixture.layout["arrays"] = [
            {"device": "/dev/md0", "uuid": "4c2564ef:7d2f8a18:bc30e9aa:18c951df", "level": "raid1",
             "member_count": 2, "state": "active", "mounted": True, "mountpoints": ["/srv/revival/data"],
             "degraded": 1, "sync_action": "recover", "members": [
                 {"device": "/dev/sdc3", "state": "in_sync,write_mostly", "slot": 0},
                 {"device": "/dev/sdd3", "state": "spare", "slot": None}]},
            {"device": "/dev/md127", "uuid": None, "level": "raid0", "member_count": None, "state": "inactive",
             "mounted": False, "mountpoints": [], "degraded": 0, "sync_action": "idle", "members": []},
        ]
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelectorAll('#layout-arrays details').length === 2"))
        assert run("return document.querySelector('#layout-arrays summary').textContent.includes('RAID1 · /dev/md0') && "
                   "document.querySelector('#layout-arrays summary').textContent.includes('Ricostruzione') && "
                   "document.querySelector('#layout-arrays summary').textContent.includes('Degradato') && "
                   "!document.querySelector('#layout-arrays details').open && "
                   "!document.querySelector('#layout-arrays [data-array] button')")
        run("document.querySelector('#layout-arrays summary').click(); document.querySelector('.layout-disk summary').click()")
        assert run("return document.querySelector('#layout-arrays details[open]').textContent.includes('/srv/revival/data') && "
                   "document.querySelector('#layout-arrays details[open]').textContent.includes('Slot 0 · Sincronizzato')")
        Fixture.layout["arrays"][0].update(degraded=0, sync_action="idle", state="readonly", members_truncated=True)
        Fixture.layout["arrays_truncated"] = True
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-arrays details[open]').textContent.includes('Elenco dei membri parziale') && "
                               "document.querySelector('#layout-arrays').textContent.includes('Elenco dei volumi RAID parziale')"))
        assert run("return document.querySelector('#layout-arrays summary').textContent.includes('Montato in sola lettura') && "
                   "!document.querySelector('#layout-arrays summary').textContent.includes('Degradato') && "
                   "document.querySelector('.layout-disk details').open")
        browser_request(driver, path + "/window/rect", {"width": 450, "height": 860})
        assert run("const row = document.querySelector('#layout-arrays summary'); return row.scrollWidth <= row.clientWidth")
        if screenshots:
            run("document.querySelector('#layout-raid-heading').scrollIntoView(); window.scrollBy(0, -70)")
            (screenshots / "revival-layout-inventory-mobile.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        primary = Fixture.layout["arrays"][0]
        primary.update(uuid="4c2564ef-7d2f-8a18-bc30-e9aa18c951df",
                       state="active", degraded=1, sync_action="idle", rejoin=True, rejoin_volume=None,
                       members=primary["members"][:1], members_truncated=False)
        additional = {**primary, "device": "/dev/md1", "uuid": "b4de010e-0223-421f-9f31-90d8ae945d44",
                      "level": "raid5", "member_count": 3, "rejoin_volume": "2e349190-4565-4efe-a1e8-c258fa6e0245",
                      "mountpoints": ["/srv/revival/volumes/2e349190-4565-4efe-a1e8-c258fa6e0245"],
                      "members": [{"device": "/dev/sdb1", "state": "in_sync", "slot": 0},
                                  {"device": "/dev/sdc1", "state": "in_sync", "slot": 2}]}
        Fixture.layout["arrays"].append(additional)
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelectorAll('button[data-rejoin-array]').length === 2"))
        run("const array = [...document.querySelectorAll('#layout-arrays details')].at(-1); array.open = true;"
            "array.querySelector('button').click();")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('/dev/md1') && "
                   "document.querySelector('#layout-plan').textContent.includes('/dev/sde1') && "
                   "document.querySelector('#layout-commit-button').textContent === 'Conferma reintegro'")
        run("document.querySelector('#layout-back').click()")
        assert run("return document.activeElement?.dataset.rejoinArray") == additional["uuid"]
        run("document.querySelector('#layout-arrays details button').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('/dev/md0') && "
                   "document.querySelector('#layout-plan').textContent.includes('/dev/sdd3') && "
                   "document.querySelector('#layout-plan').textContent.includes('Conservato') && "
                   "!document.querySelector('#layout-confirm-code').hidden && "
                   "document.querySelector('#layout-commit-button').disabled")
        action_count = len(Fixture.management_actions)
        run("const input = document.querySelector('#layout-confirmation'); input.value = 'a5c709ab0000';"
            "input.dispatchEvent(new Event('input')); document.querySelector('#layout-commit-button').click();")
        assert len(Fixture.management_actions) == action_count
        run("const input = document.querySelector('#layout-confirmation'); input.value = 'a5c709ab523e';"
            "input.dispatchEvent(new Event('input')); document.querySelector('#layout-commit-button').click();")
        eventually(lambda: run("return document.querySelector('#layout-job').textContent.includes('Richiesta di reintegro accettata') && "
                               "document.querySelector('#layout-arrays summary').textContent.includes('Ricostruzione') && "
                               "!document.querySelector('#layout-raid').hidden && "
                               "!document.querySelector('#layout-arrays details').querySelector('button')"))
        assert Fixture.management_actions[-1] == ("/api/storage-layout", "commit",
                                                {"plan_id": "9" * 32, "confirmation": "a5c709ab523e"})
        primary.update(degraded=0, sync_action="idle")
        eventually(lambda: run("return !document.querySelector('#layout-arrays summary').textContent.includes('Ricostruzione')"),
                   timeout=16)

        disks_before_recovery = Fixture.layout["disks"]
        revision_before_recovery = Fixture.layout["revision"]
        Fixture.layout["arrays"] = []
        Fixture.layout["arrays_truncated"] = False
        Fixture.layout["job"] = None
        raid6_volume = "32ab419f-ea0c-44d0-8492-77674137b839"
        Fixture.layout["boot_recovery"] = [
            {"volume": "primary", "array_uuid": primary["uuid"], "name": "Volume dati principale",
             "phase": "resync", "percent": 37, "eta_seconds": 6240, "active": True, "md_confirmed": True,
             "message": "Linux MD sta risincronizzando i membri. Il volume rimane smontato."},
            {"volume": raid6_volume, "name": "Archivio RAID6", "phase": "missing", "active": False,
             "message": "Membro assente o non identificato. Controlla i dischi."},
        ]
        boot_recovery_text = "document.querySelector('#layout-boot-recovery').textContent"
        count_before_recovery_poll = len(Fixture.management_actions)
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run(
            "return !document.querySelector('#layout-recovery').hidden && "
            "document.querySelector('#layout-boot-recovery progress[value=\"37\"]')?.max === 100 && "
            f"{boot_recovery_text}.includes('Risincronizzazione automatica') && "
            f"{boot_recovery_text}.includes('Tempo residuo stimato') && "
            f"{boot_recovery_text}.includes('Archivio RAID6 · Membro assente') && "
            "document.querySelector('#layout-replacement-help-open').hidden && "
            "!document.querySelector('#layout-recovery-actions [data-recovery-action]')"
        ))
        if screenshots:
            run("document.querySelector('#layout-recovery-heading').scrollIntoView(); window.scrollBy(0, -72)")
            (screenshots / "revival-recovery-layout.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        Fixture.layout["boot_recovery"][1].update(phase="services", active=True,
                                                 message="Volume disponibile. Attendo la riattivazione dei servizi.")
        Fixture.telemetry_override = {
            "mounts": [{"name": "/"}],
            "storage_protection": {"schema": 1, "evaluated_generation": 3,
                                   "sample_uptime": 415036 + Fixture.telemetry_samples * 5,
                                   "arrays": [{"name": "md1", "state": "active", "missing": 1,
                                               "sync_action": "idle"}],
                                   "volumes": [{"mountpoint": f"/srv/revival/volumes/{raid6_volume}",
                                                "device": "md1", "availability": "read-only"}]},
        }
        try:
            run("location.hash = 'storage'")
            eventually(lambda: run("return !document.querySelector('#raid-recovery').hidden && "
                                   "document.querySelector('#raid-recovery-list progress[value=\"37\"]')?.max === 100 && "
                                   "[...document.querySelectorAll('#raid-recovery-list .raid-recovery-row')].some(row => "
                                   "row.textContent.includes('Archivio RAID6') && row.textContent.includes('Sola lettura'))"))
            if screenshots:
                (screenshots / "revival-recovery-volumes.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
            run("const frame = document.createElement('iframe'); frame.id = 'mobile-recovery-fixture'; frame.src = '/#storage'; "
                "frame.style.cssText = 'position:fixed;inset:0;width:390px;height:700px;border:0;z-index:10'; document.body.append(frame)")
            try:
                eventually(lambda: run("const doc = document.querySelector('#mobile-recovery-fixture').contentDocument; "
                                       "return doc.querySelector('#raid-recovery-list progress[value=\"37\"]')?.max === 100"))
                assert run("const win = document.querySelector('#mobile-recovery-fixture').contentWindow; "
                           "const doc = win.document; const progress = doc.querySelector('#raid-recovery-list progress'); "
                           "return win.innerWidth === 390 && doc.documentElement.scrollWidth <= win.innerWidth && "
                           "progress.getBoundingClientRect().bottom < win.innerHeight && progress.getAttribute('aria-label')")
                if screenshots:
                    frame = browser_request(driver, path + "/element", {"using": "css selector", "value": "#mobile-recovery-fixture"})
                    element_id = frame["element-6066-11e4-a52e-4f735466cecf"]
                    (screenshots / "revival-recovery-mobile.png").write_bytes(
                        b64decode(browser_request(driver, path + f"/element/{element_id}/screenshot")))
            finally:
                run("document.querySelector('#mobile-recovery-fixture').remove()")
            run("location.hash = 'storage/disks'")
            eventually(lambda: run("return !document.querySelector('#smart-raid-recovery').hidden && "
                                   "document.querySelector('#smart-raid-recovery a').hash === '#storage'"))
        finally:
            Fixture.telemetry_override = {}
        run("location.hash = 'storage/layout'")
        eventually(lambda: run("return !document.querySelector('#layout').hidden && "
                               "document.querySelector('#layout-boot-recovery progress[value=\"37\"]')?.max === 100"))
        Fixture.layout["boot_recovery"][0].update(percent=38, eta_seconds=None)
        eventually(lambda: run("return "
                               "document.querySelector('#layout-boot-recovery progress[value=\"38\"]')?.max === 100 && "
                               f"{boot_recovery_text}.includes('Stima in attesa')"), timeout=16)
        Fixture.layout["boot_recovery"][0].update(md_confirmed=False, percent=None, eta_seconds=None)
        Fixture.layout["arrays"] = [{**primary, "sync_action": "resync", "sync_progress": {"percent": 43, "eta_seconds": 555}}]
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run(f"return {boot_recovery_text}.includes('Risincronizzazione da verificare') && "
                               "document.querySelector('#layout-md-recovery progress[value=\"43\"]')?.max === 100"))
        Fixture.layout["arrays"] = []
        Fixture.layout["boot_recovery"][0].update(phase="journal", message="Ripristino del solo journal ext4 in corso.")
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run(f"return {boot_recovery_text}.includes('Ripristino del journal ext4') && "
                               "!document.querySelector('#layout-boot-recovery progress:not([hidden])')"))
        Fixture.layout["boot_recovery"][0] = {
            "volume": "primary", "name": "Volume dati principale", "phase": "complete", "active": False,
            "message": "Ripristino completato. Volume rimontato.",
        }
        eventually(lambda: run(f"return {boot_recovery_text}.includes('Ripristino completato')"),
                   timeout=16)
        assert len(Fixture.management_actions) == count_before_recovery_poll
        Fixture.layout.pop("boot_recovery")
        Fixture.layout["recoveries"] = [
            {"array_uuid": primary["uuid"], "name": "Volume dati principale", "level": "raid1", "volume": None,
             "assemble": True, "replace": False, "candidates": [
                 {"disk": "d" * 64, "blank": True, "partitions": [{"number": 3, "size_bytes": 1073741824}]}]},
        ]
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return !document.querySelector('#layout-recovery').hidden && "
                               "document.querySelector('#layout-arrays').textContent.includes('Nessun volume RAID rilevato')"))
        assert run("return document.querySelector('#layout-replacement-help-open').hidden")
        run("document.querySelector('[data-recovery-action=assemble-degraded]').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('1 di 2') && "
                   "document.querySelector('#layout-plan').textContent.includes('Il volume rimane smontato') && "
                   "document.querySelector('#layout-commit-button').textContent === 'Conferma assemblaggio'")

        def confirm_recovery_plan():
            assert run("return document.querySelector('#layout-commit-button').disabled")
            run("const input = document.querySelector('#layout-confirmation'); input.value = '145d3bccfe29';"
                "input.dispatchEvent(new Event('input')); document.querySelector('#layout-commit-button').click();")

        confirm_recovery_plan()
        eventually(lambda: run("return document.querySelector('#layout-job').textContent.includes('RAID assemblato in sola lettura') && "
                               "document.querySelector('#layout-arrays summary')?.textContent.includes('Smontato') && "
                               "document.querySelector('#layout-recoveries select')?.options.length === 2"))
        assert run("return !document.querySelector('[data-recovery-action=assemble-degraded]') && "
                   "document.querySelector('[data-recovery-action=replace-member]').disabled")
        browser_request(driver, path + "/window/rect", {"width": 390, "height": 860})
        assert run("const section = document.querySelector('#layout-recovery'); return section.scrollWidth <= section.clientWidth")
        count_before_help = len(Fixture.management_actions)
        run("document.querySelector('#layout-replacement-help-open').focus()")
        press_key("\ue007")  # Enter
        assert run("const help = document.querySelector('#layout-replacement-help'); return help.open && "
                   "help.scrollWidth <= help.clientWidth && help.textContent.includes('settori logici') && "
                   "help.textContent.includes('GPT') && help.textContent.includes('senza scrivere')")
        assert run("return document.activeElement === document.querySelector('#layout-replacement-help button')")
        press_key("\ue00c")  # Escape
        assert run("return !document.querySelector('#layout-replacement-help').open && "
                   "document.activeElement.id === 'layout-replacement-help-open'")
        assert len(Fixture.management_actions) == count_before_help
        run("const select = document.querySelector('#layout-recoveries select'); select.selectedIndex = 1;"
            "select.dispatchEvent(new Event('change', {bubbles:true})); select.focus();")
        disk_selection = run("return document.querySelector('#layout-recoveries select').value")
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return !document.querySelector('#layout-reload').disabled"))
        assert run("return document.activeElement.matches('#layout-recoveries select') && document.activeElement.value") == disk_selection
        replacement_candidates = Fixture.layout["recoveries"][0]["candidates"]
        Fixture.layout["recoveries"][0]["candidates"] = []
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("const select = document.querySelector('#layout-recoveries select'); return !select?.value && "
                               "document.querySelector('[data-recovery-action=replace-member]')?.disabled !== false"))
        Fixture.layout["recoveries"][0]["candidates"] = replacement_candidates
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-recoveries select')?.options.length === 2"))
        run("const select = document.querySelector('#layout-recoveries select'); select.selectedIndex = 1;"
            "select.dispatchEvent(new Event('change', {bubbles:true}));")
        for refusal in (
            {"reason": "insufficient_capacity", "minimum_bytes": 1073742336, "available_bytes": 1073741824,
             "error": "Ricambio troppo piccolo. Servono almeno 1073742336 byte, ne sono disponibili 1073741824."},
            {"reason": "logical_sector_mismatch", "required_logical_bytes": 512, "candidate_logical_bytes": 4096,
             "error": "Settori logici diversi. Il RAID richiede 512 byte, il ricambio usa 4096 byte."},
        ):
            Fixture.replacement_refusal = refusal
            run("document.querySelector('[data-recovery-action=prepare-replacement]').click()")
            eventually(lambda: run("return document.querySelector('#layout-message').textContent") == refusal["error"])
            assert run("return document.querySelectorAll('#layout-compatibility dd').length") == 2
            assert run("return document.querySelector('#layout-preview').hidden")
        Fixture.replacement_refusal = None
        run("document.querySelector('[data-recovery-action=prepare-replacement]').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('GPT nuova') && "
                   "document.querySelector('#layout-plan').textContent.includes('/dev/sdd') && "
                   "document.querySelector('#layout-commit-button').textContent === 'Conferma preparazione ricambio'")
        confirm_recovery_plan()
        eventually(lambda: run("return document.querySelector('#layout-job').textContent.includes('Partizione di ricambio preparata') && "
                               "document.querySelector('#layout-recoveries select')?.options.length === 2 && "
                               "!document.querySelector('#layout-recoveries select').options[1].text.includes('da creare')"))
        assert run("return document.querySelector('[data-recovery-action=replace-member]').disabled && "
                   "!document.querySelector('#layout-arrays summary').textContent.includes('Ricostruzione')")
        assert Fixture.recovery_plan["mode"] == "prepare-replacement"
        run("const select = document.querySelector('#layout-recoveries select'); select.selectedIndex = 1;"
            "select.dispatchEvent(new Event('change', {bubbles:true})); "
            "document.querySelector('[data-recovery-action=replace-member]').click();")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('/dev/sdd3') && "
                   "document.querySelector('#layout-plan').textContent.includes('Conservato') && "
                   "document.querySelector('#layout-commit-button').textContent === 'Conferma sostituzione'")
        run("document.querySelector('#layout-back').click()")
        assert run("return document.activeElement?.dataset.recoveryAction") == "replace-member"
        run("document.querySelector('[data-recovery-action=replace-member]').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        confirm_recovery_plan()
        eventually(lambda: run("return document.querySelector('#layout-job').textContent.includes('Richiesta di sostituzione accettata') && "
                               "document.querySelector('#layout-arrays summary')?.textContent.includes('Ricostruzione') && "
                               "document.querySelector('#layout-recovery').textContent.includes('Sostituzione registrata') && "
                               "!document.querySelector('#layout-recovery-actions button')"))
        Fixture.layout["arrays"][0]["sync_progress"] = {"percent": 42, "eta_seconds": 3600}
        eventually(lambda: run("return document.querySelector('#layout-md-recovery progress[value=\"42\"]')?.max === 100 && "
                               "document.querySelector('#layout-md-recovery').textContent.includes('Tempo residuo stimato')"), timeout=16)
        assert Fixture.recovery_plan == {"revision": "e" * 64, "mode": "replace-member", "disks": ["d" * 64],
                                         "partition": 3, "array_uuid": primary["uuid"]}
        Fixture.layout["arrays"][0].update(state="clean", sync_action="idle", degraded=0)
        Fixture.layout["recoveries"][0]["reconcile"] = True
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return Boolean(document.querySelector('[data-recovery-action=reconcile-replacement]')) && "
                               "document.querySelector('#layout-arrays summary')?.textContent.includes('RAID1')"))
        Fixture.layout["arrays"] = []
        Fixture.layout["job"] = None
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return Boolean(document.querySelector('[data-recovery-action=reconcile-replacement]')) && "
                               "!document.querySelector('#layout-arrays summary')"))
        run("document.querySelector('[data-recovery-action=reconcile-replacement]').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('verifica la sostituzione registrata') && "
                   "!document.querySelector('#layout-plan li') && "
                   "document.querySelector('#layout-commit-button').textContent === 'Conferma verifica'")
        confirm_recovery_plan()
        eventually(lambda: run("return document.querySelector('#layout-job').textContent.includes('Verifica sostituzione completata') && "
                               "document.querySelector('#layout-recovery').hidden"))
        assert Fixture.recovery_plan == {"revision": "e" * 64, "mode": "reconcile-replacement", "disks": [],
                                         "array_uuid": primary["uuid"]}
        browser_request(driver, path + "/window/rect", {"width": 1270, "height": 890})
        Fixture.layout["job"] = None
        Fixture.layout["disks"] = disks_before_recovery
        Fixture.layout["revision"] = revision_before_recovery
        Fixture.layout.pop("recoveries")
        Fixture.layout.pop("arrays")
        Fixture.layout.pop("arrays_truncated")
        layout_choices = [dict(choice) for choice in Fixture.layout["choices"]]
        legacy_choices = [{key: value for key, value in choice.items() if key != "candidates"} for choice in layout_choices]
        Fixture.layout["choices"] = legacy_choices
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-admission').textContent.includes('versione aggiornata')"))
        assert run(available_modes) == []

        current_disks = Fixture.layout["disks"][:]
        raid = next(choice for choice in layout_choices if choice["mode"] == "raid1-pair")
        Fixture.layout["choices"] = [dict(choice) for choice in layout_choices]
        mixed = next(choice for choice in Fixture.layout["choices"] if choice["mode"] == "raid1-pair")
        Fixture.layout["disks"][3] = {**current_disks[3], "logical_sector_bytes": 4096}
        mixed.update(available=False, reason="incompatible_sector_sizes", candidates=[])
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run(available_modes) == expected_modes[2])

        Fixture.layout["disks"].extend(
            {**current_disks[3], "id": name * 64, "device": f"/dev/sd{name}", "logical_sector_bytes": sector,
             "size_bytes": 1536 * 1024**2, "layout_bytes": 1534 * 1024**2}
            for name, sector in [("e", 512), ("f", 4096)])
        mixed.update(raid, candidates=[name * 64 for name in "cdef"])
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run(available_modes) == expected_modes[3])
        run("document.querySelector('[name=mode][value=raid1-pair]').click();"
            "document.querySelector('#layout-selection input').click()")
        assert run("return [...document.querySelectorAll('#layout-selection input')].map(input => input.disabled)") == [False, True, False, True]
        run("document.querySelectorAll('#layout-selection input')[2].click()")
        assert run("return document.querySelector('#layout-selection-summary').textContent.includes('Capacità indicativa') && "
                   "document.querySelector('#layout-choices').textContent.includes('Tollera il guasto di un disco')")

        Fixture.layout["disks"] = current_disks
        for choice in Fixture.layout["choices"]:
            choice.update(available=False, reason="existing_data_policy", candidates=[])
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return !document.querySelector('#layout-existing').hidden"))
        assert run("return document.querySelector('#layout .storage-menu a').hash === '#storage' && "
                   "document.querySelector('#layout-existing-note').textContent.includes('volume smontato') && "
                   "document.querySelector('#layout-form button[type=submit]').disabled")
        assert run(available_modes) == []
        Fixture.layout["choices"] = layout_choices
        Fixture.layout["job"] = {"id": "b" * 64, "phase": "synchronizing", "mode": "raid1-pair", "message": ""}
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: "Sincronizzazione iniziale" in run("return document.querySelector('#layout-job').textContent"))
        assert run("return document.querySelector('#layout-options').hidden")
        Fixture.layout_unavailable_once = True
        eventually(lambda: "Nuova lettura in attesa" in run("return document.querySelector('#layout-message').textContent"), timeout=15)
        assert "Sincronizzazione iniziale" in run("return document.querySelector('#layout-job').textContent")
        Fixture.layout["job"]["phase"] = "prepared"
        eventually(lambda: "pronto per l’adozione" in run("return document.querySelector('#layout-job').textContent"))
        Fixture.layout["job"] = None
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-job').textContent === ''"))
        eventually(lambda: run("return document.querySelector('#layout-existing').hidden"))
        run("document.querySelector('[name=mode][value=raid1-pair]').click()")
        assert run("return [...document.querySelectorAll('#layout-selection input')].map(input => input.value)") == ["c" * 64, "d" * 64]
        run("document.querySelector('#layout-selection input').click()")
        assert run("return document.querySelector('#layout-form button[type=submit]').disabled")
        run("[...document.querySelectorAll('#layout-selection input')][1].click();"
            "document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('Capacità del RAID1') && "
                   "document.querySelector('#layout-plan').textContent.includes('fai una copia prima di confermare') && "
                   "document.querySelectorAll('#layout-plan li').length === 2 && "
                   "document.querySelector('#layout-commit-button').disabled")
        run("location.hash = 'storage'")
        eventually(lambda: run("return document.querySelector('#layout').hidden"))
        run("location.hash = 'storage/layout'")
        eventually(lambda: run("return !document.querySelector('#layout').hidden && "
                               "!document.querySelector('#layout-reload').disabled"))
        assert run("return document.querySelector('#layout-preview').hidden && "
                   "document.querySelector('#layout-commit-button').disabled && "
                   "document.querySelector('#layout-plan').childElementCount === 0 && "
                   "document.querySelector('#layout-confirm-label').textContent === 'Codice di conferma'")
        run("document.querySelector('.layout-disk:nth-child(2) summary').click()")
        assert run("return document.querySelector('.layout-disk:nth-child(2) details[open]').textContent.includes('Allineata')")
        run("document.querySelector('.layout-disk:nth-child(2) [data-inspect-disk]').click()")
        eventually(lambda: "gpt" in run("return document.querySelector('#layout-inspection').textContent"))
        run("document.querySelector('[name=mode][value=format-partition]').click();"
            "document.querySelector('#layout-selection input').click();")
        assert run("return document.querySelectorAll('#layout-selection input').length === 1 && "
                   "document.querySelector('#layout-selection input').value === " + json.dumps("b" * 64))
        assert run("return [...document.querySelector('#layout-partition').options].map(option => option.value)") == ["", "1"]
        run("const select = document.querySelector('#layout-partition'); select.value = '1';"
            "select.dispatchEvent(new Event('change', {bubbles:true})); document.querySelector('#layout-form').requestSubmit();")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        run("Object.defineProperty(document, 'hidden', {configurable:true, value:true});"
            "document.dispatchEvent(new Event('visibilitychange'));")
        assert run("return document.querySelector('#layout-preview').hidden && "
                   "document.querySelector('#layout-commit-button').disabled")
        Fixture.layout["revision"] = "e" * 64
        run("window.layoutChoiceBeforeResume = document.querySelector('[name=mode][value=format-partition]');"
            "delete document.hidden; document.dispatchEvent(new Event('visibilitychange'))")
        eventually(lambda: run("""
            const choice = document.querySelector('[name=mode][value=format-partition]');
            return choice && choice !== window.layoutChoiceBeforeResume &&
                !document.querySelector('#layout-reload').disabled;
        """))
        run("document.querySelector('[name=mode][value=format-partition]').click();"
            "document.querySelector('#layout-selection input').click();"
            "const select = document.querySelector('#layout-partition'); select.value = '1';"
            "select.dispatchEvent(new Event('change', {bubbles:true})); document.querySelector('#layout-form').requestSubmit();")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('Conservata') && "
                   "document.querySelector('#layout-plan').textContent.includes('/dev/sdb') && "
                   "document.querySelector('#layout-commit-button').disabled")
        if screenshots:
            run("document.querySelector('#layout-preview').scrollIntoView()")
            (screenshots / "revival-layout-light.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("const input = document.querySelector('#layout-confirmation'); input.value = '6B3133CFEA22'; "
            "input.dispatchEvent(new Event('input'));")
        assert run("return document.querySelector('#layout-commit-button').disabled")
        run("const input = document.querySelector('#layout-confirmation'); input.value = '6b3133cfea22'; "
            "input.dispatchEvent(new Event('input')); document.querySelector('#layout-commit-button').click();")
        eventually(lambda: "fixture-id" in run("return document.querySelector('#layout-job').textContent"))
        eventually(lambda: run("return !document.querySelector('#layout-options').hidden && "
                               "document.querySelector('#layout-preview').hidden"))
        assert Fixture.management_actions[-1] == ("/api/storage-layout", "commit",
                                                {"plan_id": "a" * 32, "confirmation": "6b3133cfea22"})

        Fixture.layout["managed"] = {"state": "mounted", "members": ["b" * 64, "c" * 64], "integrity_pending": False,
                                     "array_uuid": "01234567:89abcdef:01234567:89abcdef",
                                     "filesystem_uuid": "01234567-89ab-cdef-0123-456789abcdef"}
        current_members = Fixture.layout["managed"]["members"]
        spare_members = ["d" * 64, "e" * 64]
        Fixture.layout["disks"] = current_disks + [{**current_disks[3], "id": "e" * 64, "device": "/dev/sde"}]
        Fixture.layout["choices"] = [
            {"mode": mode, "target": "managed", "available": mode == "unmount-managed", "disks": 0, "candidates": []}
            for mode in ("unmount-managed", "mount-managed", "format-managed", "recreate-managed")
        ]
        Fixture.layout["choices"][2].update(format_profiles=["quick", "thorough"], check_media=True)
        Fixture.layout["choices"][3].update(disks=2, candidates=current_members + spare_members,
                                             candidate_groups=[current_members, spare_members], format_profiles=["quick", "thorough"])
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-mount-action').textContent === 'Smonta volume'"))
        assert run("return document.querySelector('#layout-options').hidden")
        before = Fixture.calls.count("/api/storage-layout")
        time.sleep(4.2)
        assert Fixture.calls.count("/api/storage-layout") == before
        run("document.querySelector('#layout-mount-action').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-confirm-code').hidden && "
                   "document.querySelector('#layout-plan').textContent.includes('ferma i servizi')")
        run("document.querySelector('#layout-commit-button').click()")
        eventually(lambda: run("return document.querySelector('#layout-mount-action').textContent === 'Monta volume' && "
                               "!document.querySelector('#layout-options').hidden"))
        run("document.querySelector('[name=mode][value=format-managed]').click()")
        assert run("return document.querySelector('#layout-selection').hidden && "
                   "!document.querySelector('#layout-format-options').hidden && !document.querySelector('#layout-media-field').hidden")
        run("document.querySelector('#layout-format-profile').value = 'thorough'; "
            "document.querySelector('#layout-media-check').click(); document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert Fixture.management_actions[-1][2] == {"revision": Fixture.layout["revision"], "mode": "format-managed",
                                                       "disks": [], "format_profile": "thorough", "check_media": True}
        assert run("return document.querySelector('#layout-plan').textContent.includes('Lettura di tutti i blocchi') && "
                   "document.querySelector('#layout-plan').textContent.includes('dati del volume') && "
                   "!document.querySelector('#layout-confirm-code').hidden && document.querySelector('#layout-commit-button').disabled")
        if screenshots:
            run("document.querySelector('#layout-preview').scrollIntoView()")
            (screenshots / "revival-layout-managed.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("document.querySelector('[name=mode][value=recreate-managed]').click(); document.querySelector('#layout-selection input').click()")
        assert run("return [...document.querySelectorAll('#layout-selection input')].map(input => input.disabled)") == [False, False, True, True]
        run("const disks = [...document.querySelectorAll('#layout-selection input')]; disks[0].click(); disks[2].click(); disks[3].click(); "
            "document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('conserva intatti i due membri precedenti') && "
                   "document.querySelector('#layout-plan').textContent.includes('GPT nuova') && document.querySelector('#layout-commit-button').disabled")
        Fixture.layout_denied_once = True
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-controller').textContent === 'Inventario non disponibile.'"))
        assert run("return document.querySelector('#layout-disks').childElementCount === 0 && "
                   "document.querySelector('#layout-arrays').childElementCount === 0 && "
                   "document.querySelector('#layout-plan').childElementCount === 0 && "
                   "document.querySelector('#layout-choices').childElementCount === 0")
        assert run("return !window.revivalDashboard.knownOtherDisks()")
        Fixture.layout["volumes_unavailable"] = True
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-registered').textContent.includes('Registro dei volumi non leggibile')"))
        Fixture.layout.pop("volumes_unavailable")
        legacy_choices = Fixture.layout["choices"][:]
        Fixture.layout["candidate_sets"] = {"2": spare_members}
        Fixture.layout["choices"].extend([
            {"mode": "create-raid1-2", "target": "disk", "disks": 2, "available": True,
             "candidate_set": "2", "raid": {"level": "raid1", "data_disks": 1, "matching": "logical_sector_bytes"},
             "format_profiles": ["quick", "thorough"], "check_media": True},
            {"mode": "create-raid5-3", "target": "disk", "disks": 3, "available": False, "candidates": []},
        ])
        Fixture.layout["volumes"] = [
            {"id": "archivio", "name": "Archivio", "mountpoint": "/srv/revival/volumes/archivio", "level": "raid1", "mounted": True,
             "array_uuid": "89abcdef:01234567:89abcdef:01234567", "filesystem_uuid": "89abcdef-0123-4567-89ab-cdef01234567",
             "choices": [{"mode": "unmount-volume", "available": True}]},
            {"id": "progetti", "name": "Progetti", "mountpoint": "/srv/revival/volumes/progetti", "level": "raid1",
             "array_uuid": "89abcdef:01234567:89abcdef:abcdef12", "filesystem_uuid": "89abcdef-0123-4567-89ab-cdef89abcdef",
             "mounted": False, "pending": True, "choices": [{"mode": "mount-volume", "available": False}]},
        ]
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelectorAll('.layout-volume').length === 2"))
        assert run("return document.querySelector('#layout-registered').textContent.includes('/srv/revival/volumes/archivio') && "
                   "document.querySelector('#layout-registered').textContent.includes('Intervento incompleto') && "
                   "!document.querySelector('[name=mode][value=create-raid5-3]') && "
                   "document.querySelectorAll('#layout-registered button').length === 1")
        run("document.querySelector('#layout-registered [data-volume=archivio]').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('Archivio') && "
                   "document.querySelector('#layout-plan').textContent.includes('/srv/revival/volumes/archivio') && "
                   "document.querySelector('#layout-confirm-code').hidden")
        run("document.querySelector('#layout-back').click()")
        assert run("return document.activeElement.dataset.volume === 'archivio'")
        Fixture.layout["volumes"][1].update(pending=False, choices=[
            {"mode": "format-volume", "available": True, "format_profiles": ["quick", "thorough"], "check_media": True},
            {"mode": "recreate-volume", "available": True, "format_profiles": ["quick", "thorough"], "check_media": False},
        ])
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return Boolean(document.querySelector('[data-volume=progetti][data-mode=format-volume]'))"))
        assert run("return !document.querySelector('[data-volume=progetti][data-mode=recreate-volume]')")
        run("document.querySelector('[data-volume=progetti][data-mode=format-volume]').click()")
        assert run("return document.querySelector('#layout-volume-format').open && "
                   "document.querySelector('#layout-volume-format-target').textContent.includes('Progetti')")
        if screenshots:
            (screenshots / "revival-volume-format.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("document.querySelector('#layout-volume-format-profile').value = 'thorough'; "
            "document.querySelector('#layout-volume-format-check').click(); "
            "document.querySelector('#layout-volume-format-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return !document.querySelector('#layout-volume-format').open && "
                   "document.querySelector('#layout-plan').textContent.includes('Progetti') && "
                   "!document.querySelector('#layout-confirm-code').hidden && document.querySelector('#layout-commit-button').disabled")
        Fixture.layout["volumes"][1]["devices"] = ["01234567-89ab-cdef-0123-456789abcdef", "01234567-89ab-cdef-0123-4567abcdefff"]
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return Boolean(document.querySelector('[data-volume=progetti][data-mode=recreate-volume]'))"))
        run("document.querySelector('[data-volume=progetti][data-mode=recreate-volume]').click()")
        assert run("return document.querySelector('#layout-volume-format-heading').textContent === 'Ricrea il RAID' && "
                   "document.querySelector('#layout-volume-format-media').hidden")
        run("document.querySelector('#layout-volume-format-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelectorAll('#layout-plan [aria-label=\"Partizioni del RAID\"] li').length === 2 && "
                   "document.querySelector('#layout-commit-button').disabled")
        run("document.querySelector('[name=mode][value=create-raid1-2]').click();"
            "for (const disk of document.querySelectorAll('#layout-selection input')) disk.click();"
            "const name = document.querySelector('#layout-volume-name'); name.value = 'Archivio 2'; "
            "name.dispatchEvent(new Event('input'))")
        assert run("return document.querySelector('#layout-form button[type=submit]').disabled")
        run("const name = document.querySelector('#layout-volume-name'); name.value = 'Archivio-2'; "
            "name.dispatchEvent(new Event('input')); "
            "document.querySelector('#layout-format-profile').value = 'thorough'; "
            "document.querySelector('#layout-media-check').click(); document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-plan').textContent.includes('Capacità indicativa') && "
                   "document.querySelector('#layout-plan').textContent.includes('Membro RAID') && document.querySelector('#layout-plan').textContent.includes('Archivio-2') && "
                   "document.querySelector('#layout-commit-button').disabled")
        Fixture.layout.pop("volumes")
        Fixture.layout.pop("candidate_sets")
        Fixture.layout["choices"] = legacy_choices
        Fixture.layout.pop("managed")
        Fixture.layout["disks"] = current_disks
        Fixture.layout["choices"] = layout_choices

        # A first-time administrator prepares a primary RAID, mounts it in a
        # separate operation and reaches the access-management entry points.
        original_layout = Fixture.layout
        Fixture.first_setup_fixture = True
        Fixture.layout = {
            "schema": 1, "revision": "a" * 64, "controller": "ready", "job": None, "arrays": [],
            "disks": [{**Fixture.storage_disk, "id": label * 64, "device": f"/dev/sd{label}", "port": f"ata{index}"}
                      for index, label in enumerate(("c", "d"), 1)],
            "choices": [{"mode": "create-primary-raid1", "target": "disk", "disks": 2, "available": True,
                         "raid": {"level": "raid1", "matching": "logical_sector_bytes"},
                         "candidates": ["c" * 64, "d" * 64]}],
        }
        run("document.querySelector('#layout-reload').click()")
        eventually(lambda: run("return document.querySelector('#layout-options-heading').textContent === 'Primo volume dati'"))
        if screenshots:
            run("document.querySelector('#layout-options-heading').scrollIntoView({block: 'center'})")
            (screenshots / "revival-primo-volume.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        start = len(Fixture.management_actions)
        assert run("return !revivalDashboard.inspectStorageDisk('" + "b" * 64 + "')")
        assert run("return revivalDashboard.inspectStorageDisk('" + "c" * 64 + "')")
        eventually(lambda: run("return !document.querySelector('#layout-inspection').hidden"))
        assert Fixture.management_actions[start:] == [("/api/storage-layout", "inspect",
                                                        {"revision": "a" * 64, "disk": "c" * 64})]
        run("document.querySelector('[name=mode][value=create-primary-raid1]').click()")
        assert run("""return document.querySelectorAll('#layout-selection input:checked').length === 0 &&
                      document.querySelector('#layout-form button[type=submit]').disabled""")
        run("for (const disk of document.querySelectorAll('#layout-selection input')) disk.click()")
        Fixture.first_setup_bad_activation = True
        run("document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return document.querySelector('#layout-message').textContent === 'Piano di preparazione non valido.'"))
        assert run("return document.querySelector('#layout-preview').hidden")
        Fixture.first_setup_bad_activation = False
        run("document.querySelector('#layout-form').requestSubmit()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("""return document.querySelector('#layout-plan').textContent.includes('Il montaggio sarà un passaggio separato') &&
                      !document.querySelector('#layout-confirm-code').hidden &&
                      document.querySelector('#layout-commit-button').disabled""")
        before_commit = len(Fixture.management_actions)
        run("document.querySelector('#layout-commit').requestSubmit()")
        assert len(Fixture.management_actions) == before_commit
        run("const code = document.querySelector('#layout-confirmation'); code.value = '8dc826370eab'; "
            "code.dispatchEvent(new Event('input')); document.querySelector('#layout-commit').requestSubmit()")
        eventually(lambda: run("return document.querySelector('#layout-mount-action').textContent === 'Monta volume'"))
        assert run("return document.querySelector('#layout-existing-note').textContent.includes('Smontato')")
        assert run("return document.querySelector('#layout-existing a[href=\"#access\"]').closest('.settings-toolbar').hidden")
        run("document.querySelector('#layout-mount-action').click()")
        eventually(lambda: run("return !document.querySelector('#layout-preview').hidden"))
        assert run("return document.querySelector('#layout-confirm-code').hidden")
        run("document.querySelector('#layout-commit').requestSubmit()")
        eventually(lambda: run("return document.querySelector('#layout-existing-note').textContent.includes('Montato in lettura e scrittura')"))
        assert run("return !document.querySelector('#layout-existing a[href=\"#access\"]').closest('.settings-toolbar').hidden")
        assert [action for path, action, _ in Fixture.management_actions[before_commit:]] == ["commit", "plan", "commit"]
        original_access = Fixture.access
        Fixture.access = {"revision": "a" * 64, "share": "data", "writable": True, "setup_available": True, "users": []}
        run("document.querySelector('#layout-existing a[href=\"#access\"]').click()")
        eventually(lambda: run("return [...document.querySelectorAll('#access form button')].some(button => "
                               "button.textContent === 'Configura SMB in lettura e scrittura' && button.getClientRects().length)"))
        assert run("return document.querySelector('#access-create').hidden")
        if screenshots:
            (screenshots / "revival-primo-accesso-samba.png").write_bytes(b64decode(browser_request(driver, path + "/screenshot")))
        run("[...document.querySelectorAll('#access form button')].find(button => "
            "button.textContent === 'Configura SMB in lettura e scrittura').click()")
        eventually(lambda: run("return document.querySelector('#access-message').textContent.startsWith('Samba configurata.')"))
        assert run("return !document.querySelector('#access-create').hidden && "
                   "Boolean(document.querySelector('#access a[href=\"#services\"]'))")
        assert Fixture.access["users"] == [] and not Fixture.access["setup_available"]
        Fixture.access = original_access
        Fixture.layout = original_layout
        Fixture.first_setup_fixture = False

        # Only the endpoint reached through the candidate HTTPS address allows confirmation.
        with confirmation_fixture() as candidate_url:
            browser_request(driver, path + "/url", {"url": candidate_url + "#network-view/address"})
            eventually(lambda: run("return document.querySelector('#network-confirm')?.hidden === false"))
            assert run("return document.querySelector('#network-cancel').hidden && "
                       "document.querySelector('#network-incumbent-link').href === "
                       "'https://127.0.0.1:8443/#network-view/address'")
            run("document.querySelector('#network-confirm').click()")
            eventually(lambda: "confermata" in run("return document.querySelector('#network-message').textContent"))
            assert run("return document.querySelector('#network-config-state').textContent.includes('prossimo avvio')")
        Fixture.native_session = False
        try:
            previous = Fixture.calls.count("/api/apps")
            fallback = urlsplit(browser_url)._replace(query="mtls=1", fragment="apps").geturl()
            browser_request(driver, path + "/url", {"url": fallback})
            eventually(lambda: run("return document.querySelector('#dashboard-content')?.hidden === false && "
                                   "document.querySelector('.settings-nav')?.hidden === false"))
            assert run("return document.querySelector('#view-nav a[href=\"#apps\"]').hidden && "
                       "!document.querySelector('#apps')")
            assert Fixture.calls.count("/api/apps") == previous
        finally:
            Fixture.native_session = True
        Fixture.authenticated = False
        try:
            previous = Fixture.calls.count("/api/apps")
            login_target = urlsplit(browser_url)._replace(query="login=1", fragment="apps").geturl()
            browser_request(driver, path + "/url", {"url": login_target})
            eventually(lambda: run("return location.pathname === '/login.html' && location.hash === '#apps' && "
                                   "document.querySelector('#login-fields')?.disabled === false"))
            assert Fixture.calls.count("/api/apps") == previous
            run("const form = document.querySelector('#login-form'); form.elements.username.value = 'fixture'; "
                "form.elements.password.value = 'example'; form.requestSubmit()")
            eventually(lambda: run("return location.pathname === '/' && location.hash === '#apps' && "
                                   "document.querySelector('#apps')?.hidden === false"))
            assert Fixture.authenticated
            eventually(lambda: Fixture.calls.count("/api/apps") > previous)
        finally:
            Fixture.authenticated = True
        Fixture.files_only = True
        Fixture.authenticated = False
        try:
            browser_request(driver, path + "/url", {"url": login_target})
            eventually(lambda: run("return location.pathname === '/login.html' && "
                                   "document.querySelector('#login-fields')?.disabled === false"))
            run("const form = document.querySelector('#login-form'); form.elements.username.value = 'fixture'; "
                "form.elements.password.value = 'example'; form.requestSubmit()")
            eventually(lambda: run("return location.hash === '#files' && document.body.classList.contains('files-only') && "
                                   "document.querySelector('#files')?.hidden === false"))
            assert run("return document.querySelector('#native-password-open').hidden && "
                       "!document.querySelector('#native-session-actions').hidden && "
                       "document.querySelector('#power-open').hidden")
            run("location.hash = 'storage/layout'")
            eventually(lambda: run("return location.hash === '#storage/layout' && !document.querySelector('#files').hidden && "
                                   "!document.querySelector('#layout')"))
            Fixture.session_username = "another-user"
            run("document.dispatchEvent(new Event('visibilitychange'))")
            eventually(lambda: run("return location.pathname === '/login.html'"))
        finally:
            Fixture.session_username = "admin"
            Fixture.files_only = False
            Fixture.authenticated = True
    finally:
        browser_request(driver, path, method="DELETE")


@contextmanager
def confirmation_fixture():
    class Candidate(Fixture):
        native_session = False
        network = {
            "current": {"interface": "eth0", "address": "127.0.0.1", "mode": "dhcp"},
            "saved": None,
            "trial": {"interface": "eth0", "address": "127.0.0.77", "prefix": 24, "gateway": "",
                      "dns": "", "token": "c" * 32, "url": "https://127.0.0.77:8443/", "seconds_left": 90},
        }

    with TemporaryDirectory(prefix="revival-browser-tls-") as directory:
        key = str(Path(directory) / "fixture.key")
        cert = str(Path(directory) / "fixture.crt")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=127.0.0.77", "-addext", "subjectAltName=IP:127.0.0.77",
                        "-keyout", key, "-out", cert],
                       check=True, capture_output=True, timeout=12)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        with ThreadingHTTPServer(("127.0.0.77", 8443), Candidate) as http:
            http.socket = context.wrap_socket(http.socket, server_side=True)
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                yield "https://127.0.0.77:8443/"
            finally:
                http.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="directory for browser screenshots using fixture data")
    parser.add_argument("--public", type=Path, help="web assets extracted from a release image")
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--samba-only", action="store_true", help="exercise Samba configuration and legacy imports")
    subset.add_argument("--amule-only", action="store_true", help="exercise only the aMule lifecycle card")
    args = parser.parse_args()
    if args.public:
        exercise_public(args.public, args.screenshots, args.amule_only, args.samba_only)
    else:
        with TemporaryDirectory(prefix="revival-dashboard-fixture-") as directory:
            public = Path(directory)
            build_public(public, packages=True, media=True)
            exercise_public(public, args.screenshots, args.amule_only, args.samba_only)
    print("PASS Firefox Samba settings" if args.samba_only else
          "PASS Firefox aMule lifecycle" if args.amule_only else
          "PASS Firefox navigation, telemetry, settings, users, HTTPS/TLS, IPv4, logs, storage, power, remote access, rTorrent, aMule, packages and Revival Media")


def exercise_public(public, screenshots, amule_only=False, samba_only=False):
    Fixture.public = public
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as fixture:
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
                exercise(driver, f"http://127.0.0.1:{fixture.server_port}/", screenshots, amule_only, samba_only)
            finally:
                process.terminate()
                fixture.shutdown()


if __name__ == "__main__":
    main()
