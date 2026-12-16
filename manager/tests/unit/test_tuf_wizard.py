"""Owner wizard tests with disposable fixture media and no real NAS access."""

import builtins
import importlib
import json
import os
from pathlib import Path

import pytest
from test_tuf_publication import new_keys, prepare, root_signed


@pytest.fixture
def wizard(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    w = importlib.import_module("tuf_wizard")
    monkeypatch.setattr(w.t, "password", lambda _: b"test-only disposable input")
    if os.name == "nt":
        # Synthetic POSIX offline station. ACL evaluation is outside this CLI.
        monkeypatch.setattr(w, "private", lambda _: True)
    return w


def run(w, *args):
    w.main(list(map(str, args)))


def test_resume_copies_and_recovery(wizard, tmp_path, monkeypatch, capsys):
    w = wizard
    paths = [tmp_path / name for name in ("owner", "a", "b", "public")]
    args = ["key", "targets", *paths]
    owner, _a, b, public = paths
    for p in paths[:-1]:
        p.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        run(w, *args)
    public.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        run(w, *args, "--create")
    monkeypatch.setattr(w, "device", paths.index)
    with pytest.raises(ValueError):
        run(w, *args)
    monkeypatch.setattr(builtins, "input", lambda _: "targets")
    real = w.t._copy_key

    def interrupt(path, *args):
        if path.parent == b:
            raise KeyboardInterrupt
        real(path, *args)

    monkeypatch.setattr(w.t, "_copy_key", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(w, *args, "--create")
    monkeypatch.setattr(w.t, "_copy_key", real)
    sealed = (owner / "targets.pem").read_bytes()
    with monkeypatch.context() as mp:
        mp.setattr(w.t, "password", lambda _: b"wrong")
        with pytest.raises(ValueError):
            run(w, *args)
        assert not (b / "targets.pem").exists()
    run(w, *args)
    run(w, *args, "--create")
    assert all((p / "targets.pem").read_bytes() == sealed for p in paths[:-1])
    assert [p.name for p in public.iterdir()] == ["targets.pub"]
    (b / "targets.pem").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        run(w, *args)
    assert (b / "targets.pem").read_bytes() == b"corrupt"
    assert "test-only" not in capsys.readouterr().out


def test_root_resume_and_renew(wizard, tmp_path, monkeypatch):
    w = wizard
    owner = new_keys(w.t, tmp_path, monkeypatch)
    public = tmp_path / "public"
    public.mkdir(mode=0o700)
    for p in owner.glob("*.pub"):
        w.t.write(public / p.name, p.read_bytes())
    first, second = [owner / f"root-{i}.pem" for i in [1, 2]]
    extra = []
    for version in (1, 2):

        def confirm(_, version=version):
            path = public / f"{version}.first.json"
            if not path.exists():
                path = public / f"{version}.proposal.json"
            return w.t.sha(path.read_bytes())

        monkeypatch.setattr(builtins, "input", confirm)
        run(w, "root", public, first, *extra)
        with pytest.raises(ValueError):
            run(w, "root", public, first, *extra)
        run(w, "root", public, second, *extra)
        final = public / f"{version}.root.json"
        raw = final.read_bytes()
        run(w, "root", public, first, *extra)
        assert final.read_bytes() == raw
        extra = ["--current", final, "--sha256", w.t.sha(raw)]


def test_targets_approval_binds_bytes(wizard, tmp_path, monkeypatch):
    w = wizard
    keys = new_keys(w.t, tmp_path, monkeypatch)
    raw = root_signed(w.t, keys, 1)
    root = tmp_path / "approved.json"
    root.write_bytes(raw)
    doc = tmp_path / "catalog.json"
    data = prepare(tmp_path, "v4.0")
    doc.write_text(json.dumps(data))
    args = [
        "targets",
        root,
        w.t.sha(raw),
        doc,
        tmp_path / "assets",
        tmp_path / "checkout",
        keys / "targets.pem",
    ]
    out = tmp_path / "signed"

    def change(_):
        digest = w.t.sha(doc.read_bytes())
        doc.write_bytes(doc.read_bytes() + b" ")
        return digest

    monkeypatch.setattr(builtins, "input", change)
    with pytest.raises(ValueError):
        run(w, *args, out, "--first")
    assert not out.exists()
    monkeypatch.setattr(builtins, "input", lambda _: w.t.sha(doc.read_bytes()))
    run(w, *args, out, "--first")
    renewed = tmp_path / "renewed"
    with pytest.raises(ValueError):
        run(w, *args, renewed, "--current", out)
    data["metadata_version"] += 1
    doc.write_text(json.dumps(data))
    run(w, *args, renewed, "--current", out)
    assert next(renewed.glob("*.catalog.json")).read_bytes() == doc.read_bytes()

    current = tmp_path / "periodic"
    args[3] = "-"
    data["metadata_version"] += 1
    digest = w.t.sha(json.dumps(data, sort_keys=True).encode())
    monkeypatch.setattr(builtins, "input", lambda _: digest)
    run(w, *args, current, "--current", renewed)
    assert json.loads(next(current.glob("*.catalog.json")).read_bytes()) == data


def test_reject_modified_root_proposal(wizard, tmp_path, monkeypatch):
    w = wizard
    owner = new_keys(w.t, tmp_path, monkeypatch)
    public = tmp_path / "public"
    public.mkdir(mode=0o700)
    for p in owner.glob("*.pub"):
        w.t.write(public / p.name, p.read_bytes())
    changed = w.t.Metadata.from_bytes(w.t.new_root(public, 1))
    changed.signed.roles["root"].threshold = 1
    w.t.write(public / "1.proposal.json", changed.to_bytes())
    monkeypatch.setattr(builtins, "input", lambda _: pytest.fail("unexpected approval"))
    with pytest.raises(ValueError):
        run(w, "root", public, owner / "root-1.pem")
    assert not (public / "1.first.json").exists()
