#!/usr/bin/env python3
"""Exercise native service policy adapters against a relocated state and service fixture."""

import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def write(path, text, mode=0o600):
    path.write_text(text)
    path.chmod(mode)


with TemporaryDirectory(prefix="revival-config-test-") as temporary:
    root = Path(temporary)
    state = root / "state"
    run = root / "run"
    commands = root / "commands"
    for path in (state, state / "samba", run, commands):
        path.mkdir(mode=0o700)
    write(state / "samba/passdb-sentinel", "credential data\n")
    write(state / "rtorrent-raid", "protected array selection\n")
    write(root / "testparm", '#!/bin/sh\ncp -- "$2" "${0%/*}/samba-rendered"\n', 0o700)
    write(root / "smbd", "#!/bin/sh\nexit 0\n", 0o700)
    write(root / "Samba-SHA256SUMS", "")
    write(root / "rtorrent-cesa-driver", "mv-sha1\n")
    write(root / "network-native", '#!/bin/sh\n[ "$1" = current ] && read -r iface ip mode <"${0%/*}/interface" && '
          'printf "%s %s %s 24\\n" "$iface" "$ip" "$mode"\n', 0o700)
    write(commands / "revival-state", '#!/bin/sh\ntest "$1" = require\n', 0o700)
    write(commands / "fixture-ls", "#!/bin/sh\nls \"$@\" | awk '{$3=0; $4=0; print}'\n", 0o700)
    service = r'''
command=${0##*/}
case "$command" in
    revival-smb-*) kind=samba ;;
    revival-nfs-*) kind=nfs ;;
    S53revival-rtorrent) kind=rtorrent ;;
esac
mode=${command#revival-smb-}
if [ "$mode" = "$command" ]; then mode=${command#revival-nfs-}; fi
if [ "$mode" = "$command" ]; then mode=managed; fi
active="${0%/*}"/"$kind-active"
log="${0%/*}"/"$kind-log"
case "$1" in
    config-active) if [ -e "$active" ]; then cat "$active"; else exit 3; fi ;;
    config-owns-peer-socket) [ "$kind" = rtorrent ] && [ -e "$active" ] && [ "$2" = 777 ] ;;
    stop|config-stop) printf 'stop\n' >> "$log"; rm "$active" ;;
    start)
        printf 'start %s\n' "$mode" >> "$log"
        if [ -e "${0%/*}/fail-next" ]; then
            rm "${0%/*}/fail-next"
            exit 1
        fi
        printf '%s\n' "$mode" > "$active"
        ;;
esac
'''
    for name in ("revival-smb-read-only", "revival-smb-read-write", "revival-nfs-read-only",
                 "revival-nfs-read-write", "S53revival-rtorrent"):
        write(commands / name, "#!/bin/sh\nset -eu\n" + service, 0o700)
    write(commands / "revival-raid-read-write",
          '#!/bin/sh\n[ "$1" = status ] && [ ! -e "${0%/*}/restart-blocked" ]\n', 0o700)

    helper = root / "data-policy.sh"
    write(root / "uptime", "100.00 0.00\n")
    write(helper, (HERE / helper.name).read_text()
          .replace("/var/lib/revival-state", str(state))
          .replace("/run/revival-config-data.", str(run / "revival-config-data."))
          .replace("/usr/sbin/revival-state", str(commands / "revival-state"))
          .replace("/usr/bin/testparm", str(root / "testparm"))
          .replace("/usr/lib/revival/web-access-policy.sh", str(root / "web-access-policy.sh"))
          .replace("/run/revival-observer-service/listener-trial", str(root / "listener-trial"))
          .replace("/proc/uptime", str(root / "uptime"))
          .replace("/usr/libexec/revival/network-native", str(root / "network-native"))
          .replace("/run/interface", str(root / "interface"))
          .replace("/proc/net/tcp", str(root / "proc-net-tcp"))
          .replace("/proc/net/udp", str(root / "proc-net-udp"))
          .replace("/etc/revival/rtorrent-cesa-driver", str(root / "rtorrent-cesa-driver"))
          .replace("/etc/revival/network-common",
                   str(HERE.parents[2] / "recovery/firstboot-qualification/network-common"))
          .replace("ls -ldn", f"{commands}/fixture-ls -ldn")
          .replace("    sync\n", "    :\n"))
    for domain in ("samba", "nfs", "rtorrent"):
        source = (HERE / "adapters" / domain).read_text()
        source = source.replace("/usr/lib/revival/config-data-policy.sh", str(helper))
        source = source.replace("/usr/sbin/revival-", str(commands / "revival-"))
        source = source.replace("/etc/init.d/S53revival-rtorrent", str(commands / "S53revival-rtorrent"))
        source = source.replace("/etc/revival/smb-read-only.conf", str(HERE.parent / "smb-read-only.conf"))
        source = source.replace("/usr/libexec/revival/samba-cesa/smbd", str(root / "smbd"))
        source = source.replace("/usr/share/revival/samba-cesa/SHA256SUMS", str(root / "Samba-SHA256SUMS"))
        source = source.replace("/run/interface", str(root / "interface"))
        write(root / domain, source, 0o700)

    def call(domain, action, document=b"", succeed=True, expected=None, exit_code=None):
        env = os.environ.copy()
        if isinstance(document, str):
            document = document.encode()
        if expected is not None:
            env["REVIVAL_CONFIG_EXPECTED_NATIVE"] = expected
        result = subprocess.run([root / domain, action], input=document, capture_output=True, env=env, timeout=5)
        assert (result.returncode == 0) == succeed, (domain, action, result)
        if exit_code is not None:
            assert result.returncode == exit_code, result
        assert not list(run.iterdir()), list(run.iterdir())
        return result.stdout.decode()

    def read(domain):
        return dict(line.split("\t", 1) for line in call(domain, "read").splitlines())

    samba_original = read("samba")
    assert samba_original["share_name"] == "data"
    assert samba_original["cesa"] == "false"
    assert samba_original["encryption_policy"] == "if_required"
    assert samba_original["signing_policy"] == "mandatory"
    samba = ("share_name\tmedia\nshare_directory\tVideo Archive\ncipher_preference\tgcm\ncesa\ttrue\n"
             "encryption_policy\tif_required\nsigning_policy\tdefault\n")
    call("samba", "validate", samba)
    assert not (state / "samba/settings").exists()
    for invalid in (samba.replace("media", "global"), samba.replace("Video Archive", "../data"),
                    samba.replace("Video Archive", "A\\B"), samba + "cesa\tfalse\n",
                    samba.encode().replace(b"Video Archive", b"Video\0Archive"), samba[:-1],
                    samba.replace("gcm", "gcm\tunsafe"), samba.replace("if_required", "off"),
                    samba.replace("signing_policy\tdefault", "signing_policy\toff"), samba + "#" * 4097):
        call("samba", "apply", invalid, succeed=False, exit_code=2)
    call("samba", "apply", samba, expected=samba_original["@native"])
    samba_new = read("samba")
    assert samba_new["cipher_preference"] == "gcm" and samba_new["cesa"] == "true"
    assert samba_new["encryption_policy"] == "if_required"
    assert samba_new["signing_policy"] == "default"
    assert "encryption_policy" not in (state / "samba/settings").read_text()
    assert "signing_policy\tdefault\n" in (state / "samba/settings").read_text()
    assert samba_new["@native"] != samba_original["@native"]
    assert (state / "samba/passdb-sentinel").read_text() == "credential data\n"
    samba_rendered = (root / "samba-rendered").read_text()
    assert "    path = /srv/revival/data/Video Archive\n" in samba_rendered
    assert "    server smb encrypt = if_required\n" in samba_rendered.split("[media]", 1)[0]
    assert "    server signing = default\n" in samba_rendered.split("[media]", 1)[0]
    assert "    server smb encrypt = required\n" in samba_rendered
    assert "    server smb3 encryption algorithms = AES-128-GCM, AES-128-CCM," in samba_rendered
    assert "    server smb3 signing algorithms = AES-128-CMAC, AES-128-GMAC, HMAC-SHA256\n" in samba_rendered
    call("samba", "apply", samba, succeed=False, expected=samba_original["@native"])
    write(commands / "samba-active", "read-only\n")
    write(commands / "fail-next", "")
    required = samba.replace("if_required", "required").replace("signing_policy\tdefault", "signing_policy\tmandatory")
    call("samba", "apply", required, succeed=False, expected=samba_new["@native"])
    assert read("samba") == samba_new
    assert (commands / "samba-log").read_text() == "stop\nstart read-only\nstart read-only\n"
    assert (commands / "samba-active").read_text() == "read-only\n"
    call("samba", "apply", required, expected=samba_new["@native"])
    encrypted = read("samba")
    assert encrypted["encryption_policy"] == "required" and encrypted["signing_policy"] == "mandatory"
    assert encrypted["@native"] != samba_new["@native"]
    assert "encryption_policy\trequired\n" in (state / "samba/settings").read_text()
    assert "signing_policy" not in (state / "samba/settings").read_text()
    global_config, share_config = (root / "samba-rendered").read_text().split("[media]", 1)
    assert "    server smb encrypt = required\n" in global_config
    assert "    server signing = mandatory\n" in global_config
    assert "    server smb encrypt = required\n" in share_config
    call("samba", "apply", samba, expected=encrypted["@native"])
    assert read("samba") == samba_new
    (state / "samba/settings").unlink()
    (state / "samba/settings").symlink_to(state / "samba/passdb-sentinel")
    call("samba", "read", succeed=False)

    nfs = "read_client\t192.168.1.32\nwrite_client\t\nautostart\ttrue\n"
    assert read("nfs")["read_client"] == ""
    for bad in ("192.168.1.32/24", "192.168.01.32", "1.2.3.4"):
        call("nfs", "apply", nfs.replace("192.168.1.32", bad), succeed=False, exit_code=2)
    call("nfs", "apply", nfs)
    assert (state / "nfs-client").read_text() == "192.168.1.32\n"
    assert (state / "nfs-autostart").read_text() == "enable\n"
    nfs_both = nfs.replace("write_client\t\n", "write_client\t192.168.1.34\n")
    call("nfs", "apply", nfs_both)
    nfs_active = commands / "nfs-active"
    for mode in (None, "read-only", "read-write"):
        if mode:
            write(nfs_active, mode + "\n")
        for enabled in (False, True):
            old = read("nfs")
            target = nfs_both if enabled else nfs_both.replace("autostart\ttrue", "autostart\tfalse")
            call("nfs", "apply", target, expected=old["@native"])
            current = read("nfs")
            assert current["autostart"] == str(enabled).lower()
            assert current["read_client"] == old["read_client"] and current["write_client"] == old["write_client"]
            call("nfs", "apply", target, succeed=False, expected=old["@native"])
            assert not (commands / "nfs-log").exists()
            assert (nfs_active.read_text() if nfs_active.exists() else None) == (mode + "\n" if mode else None)
    write(nfs_active, "read-write\n")
    restart_blocked = commands / "restart-blocked"
    write(restart_blocked, "check\n")
    nfs_before = read("nfs")
    nfs_live_change = nfs_both.replace("192.168.1.34", "192.168.1.35")
    call("nfs", "apply", nfs_live_change, succeed=False)
    assert read("nfs") == nfs_before and nfs_active.read_text() == "read-write\n"
    assert not (commands / "nfs-log").exists()
    call("nfs", "apply", nfs_both)
    restart_blocked.unlink()
    call("nfs", "apply", nfs_live_change)
    assert (commands / "nfs-log").read_text() == "stop\nstart read-write\n"
    (commands / "nfs-log").unlink()
    write(restart_blocked, "check\n")
    call("nfs", "apply", nfs)
    assert not nfs_active.exists() and not (state / "nfs-write-client").exists()
    assert (commands / "nfs-log").read_text() == "stop\n"
    (commands / "nfs-log").unlink()
    restart_blocked.unlink()
    write(commands / "nfs-active", "read-only\n")
    call("nfs", "apply", nfs.replace("192.168.1.32", "192.168.1.33"))
    assert (commands / "nfs-log").read_text() == "stop\nstart read-only\n"
    call("nfs", "apply", "read_client\t\nwrite_client\t\nautostart\tfalse\n")
    assert not (commands / "nfs-active").exists() and not (state / "nfs-client").exists()
    write(state / "nfs-client", "192.168.1.32 # local note\n")
    call("nfs", "apply", nfs, succeed=False)
    assert (state / "nfs-client").read_text().endswith("# local note\n")
    write(state / "nfs-client", " 192.168.1.0 \n")
    assert read("nfs")["read_client"] == "192.168.1.0"
    call("nfs", "apply", nfs.replace("192.168.1.32", "192.168.1.0"))
    assert (state / "nfs-client").read_text() == " 192.168.1.0 \n"

    old_torrent = "upload_kib\t32\ndownload_kib\t321\nlisten_port\t58990\n"
    write(state / "rtorrent-settings", old_torrent)
    defaults = "listen_port_end\t0\nbind_interface\tauto\nmax_connections\t0\nsession_subdir\t\ndht_port\t0\n"
    torrent = (old_torrent + "download_subdir\tcomplete\nupload_slots\t8\ndownload_slots\t12\n" + defaults
               + "cesa\ttrue\nautostart\ttrue\n")
    (state / "observer").mkdir(mode=0o700)
    write(state / "observer/web-access", "192.168.1.0/24 9443 9444\n")
    deployed_web_policy = HERE.parents[1] / "package/revival-lan-observer/web-access-policy.sh"
    write(root / "web-access-policy.sh", deployed_web_policy.read_text()
          .replace("ls -ldn", f"{commands}/fixture-ls -ldn"))
    for reserved in (9443, 9444):
        call("rtorrent", "validate", torrent.replace("58990", str(reserved)), succeed=False, exit_code=2)
    mixed_ports = torrent.replace("58990", "9442").replace("listen_port_end\t0", "listen_port_end\t9446")
    call("rtorrent", "validate", mixed_ports, succeed=False, exit_code=2)
    (state / "observer/web-access").unlink()
    write(state / "observer/auto-port", "9445 eth0\n")
    call("rtorrent", "validate", mixed_ports, succeed=False, exit_code=2)
    write(state / "observer/auto-port", "6890 auto\n")
    call("rtorrent", "validate", torrent.replace("58990", "0"), succeed=False, exit_code=2)
    (state / "observer/auto-port").unlink()
    call("rtorrent", "validate", torrent.replace("58990", "9443"))
    migrated = state / "observer/native"
    migrated.mkdir(mode=0o700)
    write(migrated / "auto-port", "9445 eth0\n")
    write(migrated / "mtls-port", "9447\n")
    call("rtorrent", "validate", mixed_ports, succeed=False, exit_code=2)
    call("rtorrent", "validate", torrent.replace("58990", "9447"), succeed=False, exit_code=2)
    call("rtorrent", "validate", torrent.replace("58990", "9448"))
    write(migrated / "mtls-port", "0\n")
    call("rtorrent", "validate", torrent.replace("58990", "9447"))
    write(migrated / "mtls-port", "9447\n")
    trial = root / "listener-trial"
    future = "a" * 32 + " 9448 auto eth0 192.168.1.20 104 164\n"
    write(trial, future)
    for action in ("validate", "apply"):
        call("rtorrent", action, torrent.replace("58990", "9448"), succeed=False, exit_code=2)
    call("rtorrent", "validate", torrent.replace("58990", "9449"))
    write(root / "uptime", "164.00 0.00\n")
    call("rtorrent", "validate", torrent.replace("58990", "9448"))
    write(root / "uptime", "100.00 0.00\n")
    write(trial, future.replace(" 104 ", " 1:04 "))
    call("rtorrent", "validate", torrent.replace("58990", "9448"))
    trial.unlink()
    original = read("rtorrent")
    old_fingerprint = f"rtorrent-settings {hashlib.sha256(old_torrent.encode()).hexdigest()}\n"
    old_fingerprint += "rtorrent-cesa absent\nrtorrent-autostart absent\n"
    assert original["@native"] == hashlib.sha256(old_fingerprint.encode()).hexdigest()
    assert original["listen_port"] == "58990" and original["download_subdir"] == ""
    assert original["upload_slots"] == original["download_slots"] == "0"
    assert original["bind_interface"] == "auto" and original["session_subdir"] == ""
    assert original["dht_port"] == "0"
    for reserved in (2222, 8443):
        write(state / "rtorrent-settings", old_torrent.replace("58990", str(reserved)))
        assert read("rtorrent")["listen_port"] == str(reserved)
        for action in ("validate", "apply"):
            call("rtorrent", action, torrent.replace("58990", str(reserved)), succeed=False, exit_code=2)
        assert read("rtorrent")["listen_port"] == str(reserved)
    write(state / "rtorrent-settings", old_torrent)
    for invalid in (torrent.replace("58990", "443"), torrent.replace("58990", "65536"),
                    torrent.replace("321", "99999999999"), torrent.replace("321", "1 # 2"),
                    torrent.replace("321", "0001"), torrent.replace("complete", "../escape"),
                    torrent.replace("complete", "/tmp"), torrent.replace("complete", "a/b"),
                    torrent.replace("complete", "line\nbreak"), torrent.replace("complete", "a b"),
                    torrent.replace("slots\t12", "slots\t1025"),
                    torrent.replace("listen_port_end\t0", "listen_port_end\t58989"),
                    torrent.replace("58990", "0").replace("listen_port_end\t0", "listen_port_end\t58991"),
                    torrent.replace("bind_interface\tauto", "bind_interface\teth1"),
                    torrent.replace("max_connections\t0", "max_connections\t4097"),
                    torrent.replace("dht_port\t0", "dht_port\t65536"),
                    torrent.replace("dht_port\t0", "dht_port\t1023"),
                    torrent.replace("session_subdir\t", "session_subdir\t../legacy")):
        call("rtorrent", "apply", invalid, succeed=False, exit_code=2)
    call("rtorrent", "validate", torrent.replace("dht_port\t0", "dht_port\t58990"))
    call("rtorrent", "validate", torrent.replace("58990", "0").replace("dht_port\t0", "dht_port\t6881"))
    call("rtorrent", "apply", torrent, expected=original["@native"])
    assert (state / "rtorrent-cesa").read_text() == "enable\n"
    assert (state / "rtorrent-settings").read_text() == old_torrent
    assert (state / "rtorrent-preferences").read_text() == "download_subdir\tcomplete\nupload_slots\t8\ndownload_slots\t12\n"
    observed = read("rtorrent")
    assert observed["download_kib"] == "321"
    assert (observed["download_subdir"], observed["upload_slots"], observed["download_slots"]) == ("complete", "8", "12")
    write(root / "interface", "eth0 192.0.2.15 dhcp\n")
    def socket(port, address, inode):
        return f"1: {address}:{port:04X} 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 {inode}\n"
    write(root / "proc-net-tcp", socket(58990, "0F0200C0", 777))
    call("rtorrent", "validate", torrent, succeed=False, exit_code=2)
    write(commands / "rtorrent-active", "managed\n")
    call("rtorrent", "validate", torrent)
    write(root / "proc-net-tcp", socket(58990, "0F0200C0", 777) + socket(58990, "00000000", 999))
    call("rtorrent", "validate", torrent, succeed=False, exit_code=2)
    write(root / "proc-net-tcp", socket(58990, "0100007F", 999))
    call("rtorrent", "validate", torrent)
    write(root / "proc-net-tcp6", socket(58990, "0000000000000000FFFF00000F0200C0", 999))
    call("rtorrent", "validate", torrent, succeed=False, exit_code=2)
    write(root / "proc-net-tcp6", socket(58990, "0000000000000000FFFF00000F0200C0", 777))
    call("rtorrent", "validate", torrent)
    write(root / "proc-net-tcp6", "")
    advanced = (torrent.replace("listen_port_end\t0", "listen_port_end\t58994")
                .replace("bind_interface\tauto", "bind_interface\teth0")
                .replace("max_connections\t0", "max_connections\t256")
                .replace("session_subdir\t", "session_subdir\tmedia"))
    write(root / "proc-net-tcp", socket(58993, "00000000", 999))
    call("rtorrent", "validate", advanced, succeed=False, exit_code=2)
    write(root / "proc-net-tcp", "")
    dht = advanced.replace("dht_port\t0", "dht_port\t58995")
    matching = advanced.replace("dht_port\t0", "dht_port\t58990")
    write(root / "proc-net-udp", "")
    call("rtorrent", "validate", matching)
    write(root / "proc-net-udp", socket(58990, "00000000", 999).replace(" 0A ", " 07 "))
    call("rtorrent", "validate", matching, succeed=False, exit_code=2)
    call("rtorrent", "validate", advanced)
    write(root / "proc-net-udp", "")
    write(root / "proc-net-tcp", socket(58995, "00000000", 999))
    call("rtorrent", "validate", dht)
    write(root / "proc-net-tcp", "")
    write(root / "proc-net-udp", socket(58995, "00000000", 999).replace(" 0A ", " 07 "))
    call("rtorrent", "validate", dht, succeed=False, exit_code=2)
    write(root / "proc-net-udp", socket(58995, "0100007F", 999).replace(" 0A ", " 01 "))
    call("rtorrent", "validate", dht)
    write(root / "proc-net-udp6", socket(58995, "0000000000000000FFFF00000F0200C0", 999).replace(" 0A ", " 07 "))
    call("rtorrent", "validate", dht, succeed=False, exit_code=2)
    write(root / "proc-net-udp6", socket(58995, "0000000000000000FFFF00000F0200C0", 777).replace(" 0A ", " 07 "))
    call("rtorrent", "validate", dht)
    write(root / "proc-net-udp6", "")
    (state / "rtorrent").mkdir(mode=0o700)
    (state / "rtorrent/sessions").mkdir(mode=0o700)
    named = state / "rtorrent/sessions/media"
    named.symlink_to(state / "samba")
    call("rtorrent", "validate", advanced, succeed=False, exit_code=2)
    named.unlink()
    call("rtorrent", "validate", advanced)
    assert not named.exists()
    write(restart_blocked, "check\n")
    torrent_before = read("rtorrent")
    call("rtorrent", "apply", torrent.replace("58990", "0"), succeed=False)
    assert read("rtorrent") == torrent_before
    assert (commands / "rtorrent-active").read_text() == "managed\n"
    assert not (commands / "rtorrent-log").exists()
    call("rtorrent", "apply", torrent)
    restart_blocked.unlink()
    call("rtorrent", "apply", torrent.replace("58990", "0"))
    assert (commands / "rtorrent-log").read_text() == "stop\nstart managed\n"
    write(restart_blocked, "check\n")
    call("rtorrent", "apply", torrent.replace("autostart\ttrue", "autostart\tfalse"))
    assert not (commands / "rtorrent-active").exists()
    assert (commands / "rtorrent-log").read_text() == "stop\nstart managed\nstop\n"
    restart_blocked.unlink()
    call("rtorrent", "apply", advanced)
    updated = read("rtorrent")
    assert updated["listen_port_end"] == "58994" and updated["bind_interface"] == "eth0"
    assert updated["max_connections"] == "256" and updated["session_subdir"] == "media"
    assert updated["dht_port"] == "0" and "dht_port" not in (state / "rtorrent-preferences").read_text()
    call("rtorrent", "apply", dht, expected=updated["@native"])
    assert read("rtorrent")["dht_port"] == "58995"
    assert (state / "rtorrent-preferences").read_text().endswith("dht_port\t58995\n")
    call("rtorrent", "apply", matching)
    assert read("rtorrent")["listen_port"] == read("rtorrent")["dht_port"] == "58990"
    call("rtorrent", "apply", torrent.replace("complete", "").replace("slots\t8", "slots\t0").replace("slots\t12", "slots\t0"))
    assert not (state / "rtorrent-preferences").exists()
    assert (state / "rtorrent-raid").read_text() == "protected array selection\n"
    (root / "rtorrent-cesa-driver").unlink()
    software = read("rtorrent")
    assert software["cesa"] == "false"
    call("rtorrent", "validate", torrent, succeed=False, exit_code=1)
    call("rtorrent", "apply", torrent.replace("cesa\ttrue", "cesa\tfalse").replace("321", "432"),
         expected=software["@native"])
    assert read("rtorrent")["download_kib"] == "432"
    assert read("rtorrent")["cesa"] == "false"
    assert (state / "rtorrent-cesa").read_text() == "enable\n"

    (state / "rtorrent-cesa").unlink()
    write(root / "rtorrent-cesa-driver", "mv-sha1-default\n")
    default_cesa = read("rtorrent")
    assert default_cesa["cesa"] == "true"
    call("rtorrent", "apply", torrent.replace("cesa\ttrue", "cesa\tfalse"), expected=default_cesa["@native"])
    assert not (state / "rtorrent-cesa").exists()
    assert (state / "rtorrent-cesa-software").read_text() == "disable\n"
    assert read("rtorrent")["cesa"] == "false"
    (root / "rtorrent-cesa-driver").unlink()
    call("rtorrent", "apply", torrent.replace("cesa\ttrue", "cesa\tfalse"))
    assert (state / "rtorrent-cesa-software").read_text() == "disable\n"
    write(root / "rtorrent-cesa-driver", "mv-sha1-default\n")
    assert read("rtorrent")["cesa"] == "false"
    call("rtorrent", "apply", torrent)
    assert read("rtorrent")["cesa"] == "true"
    assert (state / "rtorrent-cesa").read_text() == "enable\n"
    assert not (state / "rtorrent-cesa-software").exists()

print("PASS data adapters validate native policies, retain external content and roll back failed startup")
