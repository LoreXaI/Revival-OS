import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from revival_manager import platform
from revival_manager.kit import run_config
from revival_manager.kit.archive import digest, unpack
from revival_manager.secrets import FILES, import_identity, unlock

EXAMPLE = Path(__file__).parents[1] / "docs/kit-example.json"
PASSWORD = "ephemeral test only"


def identity(folder):
    folder.mkdir(mode=0o700)
    for name, private in (
        ("release", ed25519.Ed25519PrivateKey.generate()),
        ("swupdate", rsa.generate_private_key(65537, 2048)),
    ):
        (folder / (name + ".key")).write_bytes(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        (folder / (name + ".pub")).write_bytes(
            private.public_key().public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
    (folder / "administrator.pub").write_bytes(
        ed25519.Ed25519PrivateKey.generate()
        .public_key()
        .public_bytes(
            serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH
        )
        + b"\n"
    )


@pytest.mark.skipif(
    os.name != "posix" or getattr(os, "geteuid", lambda: 0)() == 0,
    reason="Temporary private material only on non-root Linux",
)
def test_vault_owner_tamper_no_overwrite_and_cleanup(tmp_path):
    owner = tmp_path / "synthetic"
    identity(owner)
    (owner / "host-key").write_bytes(b"synthetic host key")
    vault = tmp_path / "backup"
    import_identity(owner, vault, "one", PASSWORD)
    assert b"PRIVATE KEY" not in vault.read_bytes()
    assert b"synthetic host key" not in vault.read_bytes()
    with pytest.raises(FileExistsError):
        import_identity(owner, vault, "one", PASSWORD)
    with unlock(vault, "one", PASSWORD, tmp_path) as private:
        for name in FILES:
            assert (private / name).read_bytes() == (owner / name).read_bytes()
            assert (private / name).stat().st_mode & 0o777 == 0o600
    assert not private.exists()
    for device, password in (("two", PASSWORD), ("one", PASSWORD + "!")):
        with (
            pytest.raises(ValueError, match="VAULT_UNLOCK_FAILED"),
            unlock(vault, device, password, tmp_path),
        ):
            pytest.fail()
    vault.write_bytes(vault.read_bytes()[:-1] + bytes([vault.read_bytes()[-1] ^ 1]))
    with (
        pytest.raises(ValueError, match="VAULT_UNLOCK_FAILED"),
        unlock(vault, "one", PASSWORD, tmp_path),
    ):
        pytest.fail()


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "dir/../../escape", "C:\\escape"]
)
def test_extract_limits(tmp_path, name):
    source = tmp_path / "archive"
    with tarfile.open(source, "w") as archive:
        entry = tarfile.TarInfo(name)
        entry.size = 3
        archive.addfile(entry, io.BytesIO(b"abc"))
    for expected, folder, code in (
        (digest(source), "inputs", "UNSAFE"),
        ("bad", "kit", "DIGEST"),
    ):
        with pytest.raises(ValueError, match=code):
            unpack(source, expected, tmp_path / folder, 100000)
    assert not (tmp_path / "escape").exists()


def test_commit_binding_and_local_consent(tmp_path):
    source = tmp_path / "archive"
    with tarfile.open(source, "w", pax_headers={"comment": "1" * 40}) as archive:
        archive.addfile(tarfile.TarInfo("kit"))
    with pytest.raises(ValueError, match="COMMIT"):
        unpack(source, digest(source), tmp_path / "source", 100000, "2" * 40)
    with pytest.raises(ValueError, match="LOCAL_CODE_CONSENT"):
        run_config(EXAMPLE, "ignored")
    config = tmp_path / "dev.json"
    config.write_text('{"mode":"developer","contract":1}')
    with pytest.raises(ValueError, match="BUILD_CONSENT"):
        run_config(config, "", trust_local_code=True)


def test_wsl_probe_is_read_only_and_blocks_unqualified_runtime(tmp_path, monkeypatch):
    from revival_manager.platform import wsl

    monkeypatch.setattr(wsl, "_owned", lambda: False)
    monkeypatch.setattr(platform.platform, "system", lambda: "Windows")
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    assert "WSL_MISSING" in platform.inspect_host(tmp_path)["blockers"]
    (tmp_path / "System32").mkdir()
    (tmp_path / "System32/wsl.exe").touch()

    def run(argv, **kwargs):
        assert argv[1:] == ["--list", "--verbose"]
        return subprocess.CompletedProcess(
            argv, 0, " Revival-Manager  Stopped   2\r\n".encode("utf-16-le")
        )

    monkeypatch.setattr(platform.subprocess, "run", run)
    state = platform.inspect_host(tmp_path, required_bytes=2**60)
    assert not state["ready"]
    assert {"WSL2_UNQUALIFIED", "SPACE_INSUFFICIENT"} <= set(state["blockers"])


@pytest.mark.skipif(
    "REVIVAL_TEST_PREVIEW_2" not in os.environ,
    reason="Requires local source.tar and kit archive per docs/kit.md",
)
def test_offline_assembly_and_signing(tmp_path):
    config = json.loads(EXAMPLE.read_text())
    folder = Path(os.environ["REVIVAL_TEST_PREVIEW_2"]).absolute()
    for key in ("source", "kit"):
        config[key] = str(folder / config[key])
    owner = tmp_path / "owner"
    identity(owner)
    subprocess.run(
        ["dropbearkey", "-t", "ed25519", "-f", owner / "host-key"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    import_identity(owner, tmp_path / config["vault"], config["device"], PASSWORD)
    (tmp_path / config["inventory"]).write_text(
        "[eth0]\naddress=02:10:11:12:13:14\nPHYAD: 0\n[eth1]\naddress=02:10:11:12:13:15\nPHYAD: 1\n"
    )
    path = tmp_path / "job.json"
    path.write_text(json.dumps(config))
    first = run_config(path, PASSWORD, trust_local_code=True)
    assert first["scope"] == "offline-assembly"
    assert first["outputs"]["rescue/revival-direct.uImage"] == (
        "ffd3207d487386e91d24222a84cfca6ea0242b43e3b211456e69a2744deaffbc"
    )
    config.update(
        mode="update",
        before="assembly/usb/usb.img",
        rollback="assembly/root.ext4",
        output="signed",
    )
    path.write_text(json.dumps(config))
    signed = run_config(path, PASSWORD, trust_local_code=True)
    assert signed["inputs"]["rollback"] == first["outputs"]["root.ext4"]
    direct = tmp_path / "direct"
    source = tmp_path / "source"
    unpack(
        Path(config["source"]),
        config["source_sha256"],
        source,
        512 << 20,
        config["commit"],
    )
    subprocess.run(
        [
            "python3",
            source / "kit/sign-update.py",
            "--before",
            tmp_path / config["before"],
            "--candidate",
            tmp_path / "signed/root.ext4",
            "--rollback",
            tmp_path / config["rollback"],
            "--kernel-release",
            config["kernel_release"],
            "--output",
            direct,
            "--ed25519-key",
            owner / "release.key",
            "--ed25519-public-key",
            owner / "release.pub",
            "--rsa-key",
            owner / "swupdate.key",
            "--rsa-public-key",
            owner / "swupdate.pub",
        ],
        check=True,
    )
    for name in ("release.json", "release.sig", "system-update.swu", "SHA256SUMS"):
        assert digest(direct / name) == signed["outputs"]["signed/" + name]


def test_gui_selection_and_offline_override_config(tmp_path):
    with pytest.raises(ValueError, match="MODE_MISMATCH"):
        run_config(EXAMPLE, "", expected_mode="update", trust_local_code=True)
    job = tmp_path / "build"
    job.write_text('{"mode":"developer","contract":1,"offline":false}')
    with pytest.raises(ValueError, match="NETWORK_BUILD_BLOCKED"):
        run_config(job, "", allow_build=True, force_offline=True)
