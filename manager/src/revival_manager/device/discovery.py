"""User-initiated Bonjour/DNS-SD browsing. Advertisements never authorize access."""

import re
import threading
from . import inventory

SERVICES = (
    "_smb._tcp.local.",
    "_http._tcp.local.",
    "_https._tcp.local.",
    "_device-info._tcp.local.",
)


def candidate(kind, name, address):
    if kind not in SERVICES or not name.endswith("." + kind):
        return None
    label = re.sub(r"[^a-zA-Z0-9 ._()+-]", "", name[: -len(kind) - 1])[:54].strip()
    if not label:
        return None
    try:
        inventory("unknown", address, "?", "")
    except ValueError:
        return None
    hint = (
        "Revival"
        if "revival" in label.lower()
        else "QNAP"
        if "qnap" in label.lower()
        else ""
    )
    if not hint and kind not in (SERVICES[0], SERVICES[3]):
        return None
    return dict(
        name=label,
        address=address,
        hint=hint,
        service=kind.split(".")[0],
        verified=False,
    )


def discover():
    from zeroconf import Zeroconf, ServiceBrowser, IPVersion, ServiceListener

    results = {}
    lock = threading.Lock()

    class Listener(ServiceListener):
        def add_service(self, zc, kind, name):
            info = zc.get_service_info(kind, name, timeout=600)
            if info:
                with lock:
                    for address in info.parsed_addresses(IPVersion.V4Only):
                        entry = candidate(kind, name, address)
                        if entry and len(results) < 64:
                            results[(kind, name, address)] = entry

        update_service = add_service

        def remove_service(self, zc, kind, name):
            with lock:
                for key in list(results):
                    if key[:2] == (kind, name):
                        results.pop(key)

    with Zeroconf(ip_version=IPVersion.V4Only) as zc:
        browser = ServiceBrowser(zc, list(SERVICES), listener=Listener())
        try:
            threading.Event().wait(4)
        finally:
            browser.cancel()
    unique = {}
    for entry in sorted(results.values(), key=lambda d: bool(d["hint"])):
        unique[entry["address"]] = entry
    return list(unique.values())
