#!/usr/bin/env python3
"""Exercise the shared configuration engine with an isolated native adapter."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main(jansson):
    with tempfile.TemporaryDirectory(prefix="revivalctl-") as temporary:
        fixture = Path(temporary)
        state = fixture / "state"
        state.mkdir(mode=0o700)
        (fixture / "domains").mkdir()
        (fixture / "adapters").mkdir()
        (fixture / "domains/test-service.json").write_text(json.dumps({
            "title": "Test service",
            "fields": [
                {"key": "enabled", "label": "Enabled", "type": "boolean"},
                {"key": "port", "label": "Port", "type": "integer", "min": 1000, "max": 2000},
            ],
        }))
        native, fail, logs, check = (fixture / name for name in ("native", "fail", "apply-log", "state-check"))
        native.write_text("enabled\tfalse\nport\t1100\n")
        check.write_text(f'#!/bin/sh\ntest "$1" = require && test -d "{state}"\n')
        check.chmod(0o700)
        alert_ack = fixture / "storage-alert-ack"
        alert_id = "0ea2d44ab5a74147b67377c2da7b5ace"
        alert_ack.write_text(f'#!/bin/sh\n[ "$#" -eq 1 ] && [ "$1" = "{alert_id}" ] || exit 3\n')
        alert_ack.chmod(0o700)
        event = fixture / "storage-event"
        event_revision = "e" * 64
        event.write_text(f'#!/bin/sh\n[ "$#" -eq 1 ] && [ "$1" = clear-history ] || exit 1\n'
                         f'read -r revision && [ "$revision" = "{event_revision}" ] || exit 3\n')
        event.chmod(0o700)
        system_log = fixture / "system-log"
        system_log.mkdir(mode=0o700)
        adapter = fixture / "adapters/test-service"
        adapter.write_text(f"""#!/bin/sh
set -eu
case "$1" in
    read)
        printf '@native\t%s\n' "$(sha256sum '{native}' | cut -d' ' -f1)"
        cat '{native}'
        ;;
    validate)
        data=$(cat)
        if printf '%s\n' "$data" | grep -q '1499'; then exit 2; fi
        ;;
    apply)
        test "$REVIVAL_CONFIG_EXPECTED_NATIVE" = "$(sha256sum '{native}' | cut -d' ' -f1)"
        printf 'attempt\n' >>'{logs}'
        if test -e '{fail}'; then exit 1; fi
        temporary='{native}.new'
        cat >"$temporary"
        mv "$temporary" '{native}'
        ;;
    *) exit 2 ;;
esac
""")
        adapter.chmod(0o700)
        binary = fixture / "revivalctl"
        subprocess.run([
            "cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{HERE.parents[1] / 'package/revival-lan-observer'}",
            f"-I{jansson / 'include'}",
            f'-DCONFIG_LIB="{fixture}"', f'-DCONFIG_STATE="{state}"', f'-DSTATE_CHECK="{check}"',
            f'-DSTORAGE_ALERT_ACK="{alert_ack}"',
            f'-DSTORAGE_EVENT="{event}"', f'-DSYSTEM_LOG="{system_log}"',
            str(HERE / "revivalctl.c"), str(jansson / "lib/libjansson.a"), "-lcrypto", "-o", str(binary),
        ], check=True)

        prefix = [] if os.geteuid() == 0 else ["fakeroot", "--"]

        def run(action, body=None, expected=1, domain="test-service"):
            result = subprocess.run(prefix + [str(binary), "--rpc", action] + ([domain] if domain else []),
                                    input=json.dumps(body) if isinstance(body, dict) else body,
                                    text=True, capture_output=True, timeout=8)
            assert result.returncode == expected, result
            return json.loads(result.stdout)

        assert run("catalog", domain="")["domains"] == [{"domain": "test-service", "title": "Test service"}]
        assert run("storage-acknowledge", {"id": alert_id}, domain="") == {"schema": 1, "acknowledged": True}
        run("storage-acknowledge", {"id": "a" * 32}, expected=3, domain="")
        run("storage-acknowledge", {"id": "A" * 32}, expected=2, domain="")
        run("storage-acknowledge", {"id": alert_id, "extra": False}, expected=2, domain="")
        run("storage-acknowledge", f'{{"id":"{alert_id}","id":"{alert_id}"}}', expected=2, domain="")
        cli_ack = subprocess.run(prefix + [str(binary), "storage", "acknowledge", alert_id],
                                 check=True, text=True, capture_output=True, timeout=8)
        assert json.loads(cli_ack.stdout) == {"schema": 1, "acknowledged": True}
        assert run("storage-clear-history", {"revision": event_revision}, domain="") == {"schema": 1, "cleared": True}
        run("storage-clear-history", {"revision": "a" * 64}, expected=3, domain="")
        run("storage-clear-history", {"revision": event_revision, "path": "/tmp"}, expected=2, domain="")
        cli_clear = subprocess.run(prefix + [str(binary), "storage", "clear-history", event_revision],
                                   check=True, text=True, capture_output=True, timeout=8)
        assert json.loads(cli_clear.stdout) == {"schema": 1, "cleared": True}

        messages = system_log / "messages"
        messages.write_text("Old status\nOld error\nPartial")
        messages.chmod(0o600)
        previous = system_log / "messages.0"
        previous.write_text("Previous generation\n")
        diagnostic = state / "log/latest"
        diagnostic.parent.mkdir()
        diagnostic.write_text("Saved independently\n")
        first = run("logs-view", domain="")
        assert first["text"] == "Old status\nOld error\n" and first["cursor"]
        with messages.open("a") as stream:
            stream.write(" warning\nNew error\n")
        run("logs-clear-view", {"cursor": first["cursor"], "extra": False}, expected=2, domain="")
        assert run("logs-clear-view", {"cursor": first["cursor"]}, domain="") == {"schema": 1, "cleared": True}
        next_view = run("logs-view", domain="")
        assert next_view["text"] == "Partial warning\nNew error\n"
        assert messages.read_text() == "Old status\nOld error\nPartial warning\nNew error\n"
        assert previous.read_text() == "Previous generation\n" and diagnostic.read_text() == "Saved independently\n"
        raw_log = subprocess.check_output(prefix + [str(binary), "logs"], text=True, timeout=8)
        assert json.loads(raw_log)["text"] == messages.read_text()
        run("logs-clear-view", {"cursor": next_view["cursor"]}, domain="")
        run("logs-clear-view", {"cursor": first["cursor"]}, domain="")
        assert run("logs-view", domain="") == {"text": "", "truncated": False, "cursor": None}
        messages.replace(previous)
        messages.write_text("New generation event\n" * 6)
        messages.chmod(0o600)
        assert run("logs-view", domain="")["text"] == messages.read_text()
        run("logs-clear-view", {"cursor": next_view["cursor"]}, expected=3, domain="")
        rotated = run("logs-view", domain="")
        messages.write_text("Rewritten on the same inode\n" * 6)
        run("logs-clear-view", {"cursor": rotated["cursor"]}, expected=3, domain="")
        assert run("logs-view", domain="")["text"] == messages.read_text()
        messages.write_text("Recent entry " + "x" * 100 + "\n" + ("Newest entry " + "y" * 99 + "\n") * 32)
        capped = run("logs-view", domain="")
        assert capped["truncated"] and len(capped["text"]) <= 3072 and "Recent entry " not in capped["text"]
        with messages.open("a") as stream:
            stream.write("After capped excerpt\n")
        run("logs-clear-view", {"cursor": capped["cursor"]}, domain="")
        after = run("logs-view", domain="")
        assert after["text"] == "After capped excerpt\n" and not after["truncated"] and after["cursor"]
        original = run("get")
        assert not (state / "config").exists()
        assert not original["dirty"] and not original["drift"]
        changed = {"enabled": True, "port": 1250}
        run("save", {"revision": original["revision"], "values": changed | {"port": 1499}}, 2)
        run("save", '{"revision":"x","revision":"y","values":{}}', 2)
        run("apply", {"revision": original["revision"], "values": changed}, 2)
        run("get", expected=2, domain="../bad")
        draft = run("save", {"revision": original["revision"], "values": changed})
        assert draft["dirty"] and draft["can_rollback"] and draft["effective"] == original["values"]
        assert run("get") == draft
        run("apply", {"revision": original["revision"]}, 3)
        fail.touch()
        run("apply", {"revision": draft["revision"]}, 4)
        recovery = run("get")
        assert recovery["dirty"] and not recovery["pending"] and not recovery["drift"]
        fail.unlink()
        applied = run("apply", {"revision": recovery["revision"]})
        assert not applied["dirty"] and applied["effective"] == changed
        undone = run("rollback", {"revision": applied["revision"]})
        assert undone["effective"] == original["values"]
        assert logs.read_text().splitlines() == ["attempt"] * 3
        native.write_text("enabled\ttrue\nport\t1400\n")
        divergent = run("get")
        assert divergent["drift"] and divergent["effective"]["port"] == 1400
        run("rollback", {"revision": divergent["revision"]}, 3)
        adopted = subprocess.run(prefix + [str(binary), "config", "adopt", "test-service", divergent["revision"]],
                                 text=True, capture_output=True, timeout=8, check=True)
        assert json.loads(adopted.stdout)["values"] == divergent["effective"]
        payload = subprocess.check_output(prefix + [str(binary), "config", "export", "test-service"],
                                          text=True, timeout=8)
        current = run("get")
        subprocess.run(prefix + [str(binary), "config", "import", "test-service", current["revision"]],
                       input=payload, text=True, capture_output=True, timeout=8, check=True)
        assert run("get") == current

        shutil.copyfile(HERE / "domains/rtorrent.json", fixture / "domains/rtorrent.json")
        legacy = {"upload_kib": 8, "download_kib": 16, "listen_port": 59887, "cesa": False, "autostart": True}
        former_defaults = {"download_subdir": "", "upload_slots": 0, "download_slots": 0}
        advanced_defaults = former_defaults | {"listen_port_end": 0, "bind_interface": "auto",
                                               "max_connections": 0, "session_subdir": ""}
        defaults = advanced_defaults | {"dht_port": 0}
        native_torrent = fixture / "native-torrent"
        native_torrent.write_text("".join(f"{key}\t{json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value}\n"
                                          for key, value in (legacy | defaults).items()))
        torrent_adapter = fixture / "adapters/rtorrent"
        torrent_adapter.write_text(adapter.read_text().replace(str(native), str(native_torrent)))
        torrent_adapter.chmod(0o700)
        baseline = run("get", domain="rtorrent")
        fingerprint = subprocess.check_output(["sha256sum", native_torrent], text=True).split()[0]
        torrent_record = state / "config/rtorrent.json"
        old_record = {"generation": 4, "native": fingerprint, "desired": legacy, "applied": legacy,
                      "previous": legacy | {"download_kib": 20}, "pending": None}
        torrent_record.write_text(json.dumps(old_record))
        torrent_record.chmod(0o600)
        migrated = run("get", domain="rtorrent")
        assert not migrated["drift"] and not migrated["dirty"] and migrated["can_rollback"]
        assert migrated["values"] == migrated["effective"] == legacy | defaults
        assert migrated["revision"] != baseline["revision"] and json.loads(torrent_record.read_text()) == old_record
        legacy_export = {"schema": 1, "domain": "rtorrent", "values": legacy | {"upload_kib": 24}}
        imported = subprocess.run(prefix + [str(binary), "config", "import", "rtorrent", migrated["revision"]],
                                  input=json.dumps(legacy_export), text=True, capture_output=True, timeout=8)
        assert imported.returncode == 0, imported
        imported_view = json.loads(imported.stdout)
        assert imported_view["values"] == legacy_export["values"] | defaults
        run("save", {"revision": migrated["revision"], "values": legacy}, 3, "rtorrent")
        run("save", {"revision": imported_view["revision"], "values": legacy}, 2, "rtorrent")
        intermediate = legacy | former_defaults | {"upload_slots": 4}
        native_torrent.write_text(native_torrent.read_text().replace("upload_slots\t0\n", "upload_slots\t4\n"))
        fingerprint = subprocess.check_output(["sha256sum", native_torrent], text=True).split()[0]
        intermediate_record = old_record | {"desired": intermediate, "applied": intermediate,
                                            "previous": intermediate, "pending": None, "native": fingerprint}
        torrent_record.write_text(json.dumps(intermediate_record))
        current = run("get", domain="rtorrent")
        assert current["values"] == intermediate | {key: value for key, value in defaults.items()
                                                     if key not in former_defaults}
        export = {"schema": 1, "domain": "rtorrent", "values": intermediate | {"upload_slots": 8}}
        accepted = subprocess.run(prefix + [str(binary), "config", "import", "rtorrent", current["revision"]],
                                  input=json.dumps(export), text=True, capture_output=True, timeout=8, check=True)
        assert json.loads(accepted.stdout)["values"]["upload_slots"] == 8
        advanced = legacy | advanced_defaults | {"listen_port_end": 59889, "upload_slots": 4}
        native_torrent.write_text(native_torrent.read_text().replace("listen_port_end\t0\n", "listen_port_end\t59889\n"))
        fingerprint = subprocess.check_output(["sha256sum", native_torrent], text=True).split()[0]
        advanced_record = old_record | {"desired": advanced, "applied": advanced,
                                        "previous": advanced, "pending": None, "native": fingerprint}
        torrent_record.write_text(json.dumps(advanced_record))
        advanced_view = run("get", domain="rtorrent")
        assert advanced_view["values"] == advanced_view["effective"] == advanced | {"dht_port": 0}
        assert not advanced_view["drift"] and not advanced_view["dirty"]
        prior_export = {"schema": 1, "domain": "rtorrent", "values": advanced}
        accepted = subprocess.run(prefix + [str(binary), "config", "import", "rtorrent", advanced_view["revision"]],
                                  input=json.dumps(prior_export), text=True, capture_output=True, timeout=8, check=True)
        accepted_view = json.loads(accepted.stdout)
        assert accepted_view["values"] == advanced | {"dht_port": 0}
        mixed = {"schema": 1, "domain": "rtorrent", "values": legacy | {"dht_port": 59890}}
        rejected = subprocess.run(prefix + [str(binary), "config", "import", "rtorrent", accepted_view["revision"]],
                                  input=json.dumps(mixed), text=True, capture_output=True, timeout=8)
        assert rejected.returncode == 1 and json.loads(rejected.stdout)["error"] == "invalid", rejected
        old_record["desired"] = legacy | {"upload_slots": 24}
        torrent_record.write_text(json.dumps(old_record))
        run("get", expected=4, domain="rtorrent")

        existing = advanced | {"dht_port": 0}
        pre_upgrade = advanced_record | {"desired": existing, "applied": existing}
        torrent_record.write_text(json.dumps(pre_upgrade))
        driver_default = torrent_adapter.read_text().replace(
            f'''"$(sha256sum '{native_torrent}' | cut -d' ' -f1)"''', f"'{fingerprint}'")
        torrent_adapter.write_text(driver_default)
        native_torrent.write_text(native_torrent.read_text().replace("cesa\tfalse\n", "cesa\ttrue\n"))
        new_default = run("get", domain="rtorrent")
        assert new_default["values"] == new_default["effective"] == existing | {"cesa": True}
        assert not new_default["drift"] and not new_default["dirty"]
        assert json.loads(torrent_record.read_text()) == pre_upgrade
        native_torrent.write_text(native_torrent.read_text().replace("download_kib\t16\n", "download_kib\t17\n"))
        assert run("get", domain="rtorrent")["drift"]

        thermal_schema = HERE / "domains/thermal.json"
        shutil.copyfile(thermal_schema, fixture / "domains/thermal.json")
        thermal_defaults = {field["key"]: field["legacy_default"]
                            for field in json.loads(thermal_schema.read_text())["fields"][1:]}
        native_thermal = fixture / "native-thermal"
        native_thermal.write_text("profile\tadaptive\n" + "".join(
            f"{key}\t{value}\n" for key, value in thermal_defaults.items()))
        native.write_text("profile\tadaptive\n")
        thermal_fingerprint = subprocess.check_output(["sha256sum", native], text=True).split()[0]
        thermal_adapter = fixture / "adapters/thermal"
        thermal_adapter.write_text(f"""#!/bin/sh
set -eu
[ "$1" = read ]
printf '@native\t%s\n' '{thermal_fingerprint}'
cat '{native_thermal}'
""")
        thermal_adapter.chmod(0o700)
        thermal_record = state / "config/thermal.json"
        old_thermal = {"generation": 4, "native": thermal_fingerprint, "desired": {"profile": "adaptive"},
                       "applied": {"profile": "adaptive"}, "previous": {"profile": "fan-only"}, "pending": None}
        thermal_record.write_text(json.dumps(old_thermal))
        thermal_record.chmod(0o600)
        migrated_thermal = run("get", domain="thermal")
        assert migrated_thermal["values"] == migrated_thermal["effective"] == old_thermal["desired"] | thermal_defaults
        assert not migrated_thermal["drift"] and not migrated_thermal["dirty"] and migrated_thermal["can_rollback"]
        assert json.loads(thermal_record.read_text()) == old_thermal

        shutil.copyfile(HERE / "domains/samba.json", fixture / "domains/samba.json")
        samba_native = fixture / "native-samba"
        legacy_samba = {"share_name": "dati", "share_directory": ".", "cipher_preference": "ccm", "cesa": False}
        samba_values = legacy_samba | {"encryption_policy": "if_required", "signing_policy": "mandatory"}
        samba_native.write_text("".join(f"{key}\t{json.dumps(value) if isinstance(value, bool) else value}\n"
                                        for key, value in samba_values.items()))
        samba_adapter = fixture / "adapters/samba"
        samba_adapter.write_text(adapter.read_text().replace(str(native), str(samba_native)))
        samba_adapter.chmod(0o700)
        samba_fingerprint = subprocess.check_output(["sha256sum", samba_native], text=True).split()[0]
        samba_record = state / "config/samba.json"
        old_samba = {"generation": 4, "native": samba_fingerprint, "desired": legacy_samba,
                     "applied": legacy_samba, "previous": legacy_samba | {"cipher_preference": "gcm"}, "pending": None}
        samba_record.write_text(json.dumps(old_samba))
        samba_record.chmod(0o600)
        migrated_samba = run("get", domain="samba")
        assert migrated_samba["values"] == migrated_samba["effective"] == samba_values
        assert not migrated_samba["drift"] and not migrated_samba["dirty"] and migrated_samba["can_rollback"]
        assert json.loads(samba_record.read_text()) == old_samba

        (state / "config/test-service.json").unlink()
        (state / "config/test-service.json").symlink_to(native)
        run("get", expected=4)
        state_fd = os.open(state, os.O_RDONLY)
        try:
            fcntl.flock(state_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run("get", expected=4)
        finally:
            os.close(state_fd)
    print("PASS shared engine catalog, draft, persistence, validation, conflict, failed apply, rollback, native drift and adoption")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jansson", type=lambda value: Path(value).resolve(), help="host Jansson build directory")
    main(parser.parse_args().jansson)
