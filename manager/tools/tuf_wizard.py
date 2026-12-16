"""Guided local steps. Resume from verified files, never from a saved password."""

import argparse
import json
import shutil
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import tuf_catalog as t
from securesystemslib.exceptions import UnverifiedSignatureError


def require(condition, message):
    if not condition:
        print(message)
        raise ValueError("Offline check failed")


def device(folder):
    return folder.stat().st_dev


def private(path):
    return not path.stat().st_mode & 0o077


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "File non indipendente.")
    return path.read_bytes()


def folders(*paths):
    checkout = Path(__file__).resolve().parents[2]
    for path in paths:
        require(
            path.is_dir() and path.absolute() == path.resolve(),
            "Collega i supporti. Usa cartelle esistenti senza link.",
        )
        require(
            not path.resolve().is_relative_to(checkout)
            and private(path)
            and shutil.disk_usage(path).free >= 65536,
            "Servono cartelle riservate fuori dal checkout con spazio libero.",
        )
    for path in paths:
        for other in paths:
            if other is not path:
                require(
                    not path.absolute().is_relative_to(other.absolute())
                    and not path.samefile(other),
                    "Separa le cartelle.",
                )


def key(a):
    stores = [a.owner, a.backup1, a.backup2]
    folders(*stores, a.public)
    require(
        len({device(p) for p in stores}) == 3,
        "Usa tre filesystem distinti. Verifica anche la separazione fisica.",
    )
    role = a.role
    primary, *copies = [folder / f"{role}.pem" for folder in stores]
    pub = a.owner / f"{role}.pub"
    collected = a.public / pub.name
    print(f"{role} · originale e due copie cifrate. Solo {pub.name} è pubblico.")
    print("Verifica l'indipendenza fisica dei supporti e usa passphrase diverse.")
    for p in (primary, *copies, pub, collected):
        require(not p.is_symlink(), "Collegamento non ammesso.")
        if p.exists():
            regular(p)
            require(private(p), "Controlla i permessi.")
    if not primary.exists():
        require(
            a.create and not any(p.exists() for p in [pub, collected, *copies]),
            "Originale assente. Controlla supporti e recupero. Solo per un ruolo nuovo usa --create.",
        )
        t.keygen(role, *stores)
    require(pub.is_file(), "Manca la chiave pubblica da confrontare.")
    canonical = t.pem.load_pem_public_key(pub.read_bytes()).public_bytes(
        t.pem.Encoding.PEM, t.pem.PublicFormat.SubjectPublicKeyInfo
    )
    require(
        canonical == pub.read_bytes()
        and (not collected.exists() or regular(collected) == canonical),
        "Chiave pubblica diversa. Controlla la custodia.",
    )
    sealed = regular(primary)
    require(
        sealed.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----")
        and all(not p.exists() or regular(p) == sealed for p in copies),
        "Copia diversa o non cifrata. Non sovrascrivere.",
    )
    # Validate the sealed original before filling a missing backup on resume.
    if any(not p.exists() for p in copies):
        require(
            t.signer(primary).public_key.keyid == t.public(pub).keyid,
            "Originale non corrispondente.",
        )
        for p in copies:
            if not p.exists():
                t.write(p, sealed)
    with TemporaryDirectory(dir=a.owner) as work:
        for i, p in enumerate(copies, 1):
            print(f"Prova di recupero {i}/2")
            restored = Path(work) / f"{i}.pem"
            t.recover(p, pub, restored)
            require(regular(restored) == sealed, "Ripristino incoerente.")
    if not collected.exists():
        t.write(collected, canonical)
    print(role, t.public(collected).keyid, "· due ripristini riusciti")


def approve(raw):
    digest = t.sha(raw)
    print("SHA-256", digest)
    require(
        input("Per autorizzare la firma inserisci il digest verificato: ") == digest,
        "Firma annullata.",
    )
    return digest


def root(a):
    folders(a.public)
    require(
        bool(a.current) == bool(a.sha256), "Indica Root corrente e impronta insieme."
    )
    previous = regular(a.current) if a.current else None
    old = (
        t.validate_root(previous, a.sha256, regular(a.previous) if a.previous else None)
        if a.current
        else None
    )
    version = old.version + 1 if old else 1
    proposal = a.public / f"{version}.proposal.json"
    first = a.public / f"{version}.first.json"
    final = a.public / f"{version}.root.json"
    days = t.DEFAULT_DAYS["root"]
    for role in t.ROLES:
        p = a.public / f"{role}.pub"
        regular(p)
        print(role, t.public(p).keyid)
    template = t.Metadata.from_bytes(t.new_root(a.public, version, days=days))
    if old:
        old.version = version
        old.expires = template.signed.expires
        require(
            old.to_dict() == template.signed.to_dict(),
            "Chiavi o soglie cambiate. Usa la procedura di rotazione.",
        )
    if not proposal.exists() and not first.exists() and not final.exists():
        t.write(proposal, template.to_bytes())
    current = final if final.exists() else first if first.exists() else proposal
    raw = regular(current)
    doc = t.Metadata.from_bytes(raw)
    expiry = doc.signed.expires
    template.signed.expires = expiry
    require(
        template.signed_bytes == doc.signed_bytes
        and datetime.now(UTC) < expiry <= datetime.now(UTC) + timedelta(days=days)
        and len(doc.signatures) == (2 if current == final else int(current == first)),
        "Proposta incoerente o scaduta. Controlla i file.",
    )
    allowed = doc.signed.roles["root"].keyids
    for kid, signature in doc.signatures.items():
        require(kid in allowed, "Firma inattesa.")
        try:
            doc.signed.keys[kid].verify_signature(signature, doc.signed_bytes)
        except UnverifiedSignatureError:
            raise ValueError("Invalid Root signature") from None
    print(f"Root {version} · soglia 2/3 · scadenza {expiry}")
    if current != final:
        approve(raw)
        result = t.sign_root(raw, a.key)
        signatures = t.Metadata.from_bytes(result).signatures
        require(
            set(signatures) < set(allowed)
            and len(signatures) == len(doc.signatures) + 1,
            "Usa una chiave Root distinta e autorizzata.",
        )
        if current == proposal:
            t.write(first, result)
            print("Prima firma raccolta. Ripeti con la seconda chiave Root.")
            return
        raw = result
    t.validate_root(raw, t.sha(raw), previous)
    if current != final:
        t.write(final, raw)
    print(
        final.name, t.sha(raw), "· verifica l’impronta tramite un canale indipendente."
    )


def targets(a):
    root = t.validate_root(
        regular(a.root), a.sha256, regular(a.previous) if a.previous else None
    )
    old = {}
    if a.current:
        _, _, prior = t.validated_targets(a.current, root)
        old = t.parse_catalog(prior)
        print(
            "Targets precedenti",
            old["metadata_version"],
            "· catalogo SHA-256",
            t.sha(prior),
        )
    renewal = a.catalog == Path("-")
    if renewal:
        require(old, "Per il rinnovo occorrono i Targets correnti.")
        raw = json.dumps(
            dict(old, metadata_version=old["metadata_version"] + 1), sort_keys=True
        ).encode()
        print("Rinnovo senza modifiche alle release.")
    else:
        raw = regular(a.catalog)
    new = t.preflight_targets(raw, a.assets, a.repository)
    if old:
        require(
            new["metadata_version"] > old["metadata_version"],
            "Revisione non crescente.",
        )
    require(
        not a.output.exists() and not a.output.is_symlink(),
        "Usa una nuova cartella di uscita.",
    )
    print("Targets", new["metadata_version"], "· giorni", t.DEFAULT_DAYS["targets"])
    print(
        "Legacy",
        json.dumps(old.get("legacy_tags", [])),
        "→",
        json.dumps(new.get("legacy_tags", [])),
    )
    before = {r["release_id"]: r for r in old.get("releases", [])}
    for release in new["releases"]:
        tag = release["release_id"]
        previous = before.pop(tag, {})
        changes = {k: v for k, v in release.items() if previous.get(k) != v}
        if changes:
            print(tag, json.dumps(changes, indent=2))
    print("Rimossi", json.dumps(sorted(before)))
    approve(raw)
    require(
        renewal or regular(a.catalog) == raw, "Catalogo cambiato. Ripeti la revisione."
    )
    t.stage_targets(
        root,
        raw,
        a.assets,
        a.repository,
        a.key,
        a.output,
        days=t.DEFAULT_DAYS["targets"],
    )
    role, proof, approved = t.validated_targets(a.output, root)
    require(approved == raw, "Catalogo diverso.")
    print("Targets SHA-256", t.sha(proof))
    print(
        "Targets verificati. Scadenza",
        role.expires,
        "· trasferisci solo lo staging pubblico.",
    )


def main(argv):
    parser = argparse.ArgumentParser(prog="tuf_catalog.py wizard", description=__doc__)
    commands = parser.add_subparsers(required=True)
    for action, paths in [
        (key, "role owner backup1 backup2 public"),
        (root, "public key"),
        (targets, "root sha256 catalog assets repository key output"),
    ]:
        sub = commands.add_parser(action.__name__)
        sub.set_defaults(run=action)
        for arg in paths.split():
            if arg == "role":
                sub.add_argument(arg, choices=t.ROLES)
            elif arg == "catalog":
                sub.add_argument(
                    arg,
                    type=Path,
                    help="File candidato oppure - per rinnovare il catalogo corrente",
                )
            else:
                sub.add_argument(arg, type=str if arg == "sha256" else Path)
        if action == key:
            sub.add_argument("--create", action="store_true")
        else:
            sub.add_argument("--previous", type=Path)
            if action == root:
                sub.add_argument("--current", type=Path)
                sub.add_argument("--sha256")
            else:
                mode = sub.add_mutually_exclusive_group(required=True)
                mode.add_argument("--current", type=Path)
                mode.add_argument("--first", action="store_true")
    args = parser.parse_args(argv)
    args.run(args)
