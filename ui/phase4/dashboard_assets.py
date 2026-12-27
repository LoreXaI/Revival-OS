#!/usr/bin/env python3
"""Build the static dashboard shell and its route fragments."""

import argparse
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import sys


HERE = Path(__file__).resolve().parent
SECTIONS = (
    "access", "accounts", "apps", "configurations", "layout", "media",
    "remote", "settings", "sftp", "torrents",
)
NETWORK_PANES = ("address", "https")
FRAGMENTS = {**{("section", "id", name): name for name in SECTIONS},
             **{("div", "data-page", pane): "network-" + pane for pane in NETWORK_PANES},
             ("div", "data-page", "maintenance"): "storage-maintenance",
             ("dialog", "id", "power-dialog"): "power"}
MODULES = {"access", "apps", "config-request", "layout", "media", "network-address",
           "network-https", "power", "remote", "settings", "sftp", "torrents"}
STATIC = (
    "accounts.js", "dashboard-assets.js", "files.css", "files.html", "files.js",
    "login.css", "login.html", "login.js", "observer.js", "settings.css",
    "share-permissions.css", "share-permissions.html", "share-permissions.js",
    "storage.css", "view-storage-maintenance.js", "view-storage-recovery.js",
)


class DashboardMarkup(HTMLParser):
    """Keep authored HTML intact while moving complete elements into fragments."""

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.line_offsets = [0]
        self.line_offsets.extend(match.end() for match in re.finditer("\n", source))
        self.spans = {}
        self.fragment = None
        self.depth = 0
        self.feed(source)
        self.close()
        if self.spans.keys() != set(FRAGMENTS.values()):
            missing = set(FRAGMENTS.values()) - self.spans.keys()
            raise ValueError(f"Missing dashboard fragments: {', '.join(sorted(missing))}")

    def source_offset(self):
        line, column = self.getpos()
        return self.line_offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if self.fragment:
            if self.fragment[0] == tag:
                self.depth += 1
            return
        for attribute, value in attrs:
            name = FRAGMENTS.get((tag, attribute, value))
            if name:
                if name in self.spans:
                    raise ValueError(f"Duplicate dashboard fragment: {name}")
                self.fragment = (tag, name, self.source_offset())
                self.depth = 1
                return

    def handle_endtag(self, tag):
        if not self.fragment or self.fragment[0] != tag:
            return
        self.depth -= 1
        if self.depth == 0:
            _, name, start = self.fragment
            self.spans[name] = (start, self.source.index(">", self.source_offset()) + 1)
            self.fragment = None

    def render(self):
        shell = self.source
        fragments = {}
        for name, (start, end) in sorted(self.spans.items(), key=lambda span: span[1], reverse=True):
            fragments[f"view-{name}.html"] = self.source[start:end] + "\n"
            shell = shell[:start] + shell[end:]
        return shell, fragments


def markup(packages=False, media=False, listener="loopback"):
    source = (HERE / "observer.html").read_text(encoding="utf-8")
    shell, fragments = DashboardMarkup(source).render()
    shell = re.sub(r"<!-- Template sorgente Revival\..*? -->", "", shell)
    if listener == "lan":
        shell = shell.replace("Sola lettura · Loopback", "Sola lettura · LAN autenticata")
    else:
        shell = re.sub(r'^.*(?:src|href)="/login\.(?:js|css)".*\n', "", shell, flags=re.MULTILINE)
    if packages:
        shell = shell.replace('data-package-manager="no"', 'data-package-manager="yes"')
    if media:
        shell = shell.replace('data-media-runtime="no"', 'data-media-runtime="yes"')
    return shell.replace('data-dashboard-listener="loopback"', f'data-dashboard-listener="{listener}"'), fragments


def modules():
    source = (HERE / "settings.js").read_text(encoding="utf-8")
    parts = re.split(r"^// Dashboard module: ([a-z-]+)\s*\n", source, flags=re.MULTILINE)
    if parts[0].strip() != '"use strict";' or set(parts[1::2]) != MODULES:
        raise ValueError("Dashboard module markers do not match the packaged routes.")
    assets = {}
    for name, block in zip(parts[1::2], parts[2::2]):
        path = f"view-{name}.js"
        assets[path] = assets.get(path, "") + block.strip() + "\n"
    helper = "configurationRequest"
    assets["view-config-request.js"] += f"window.revivalAssets.{helper} = {helper};\n"
    for name in ("access", "settings"):
        path = f"view-{name}.js"
        assets[path] = f"const {{ {helper} }} = window.revivalAssets;\n\n" + assets[path]
    return assets


def static_asset(path):
    """Serve the same scripts from the loopback viewer and the packaged UI."""
    contents = path.read_bytes()
    if path.name == "observer.js":
        contents += b"\n" + (HERE / "diagnostic-report.js").read_bytes()
    if path.name == "view-storage-recovery.js":
        contents += b"\n{\n" + (HERE / "storage-smart.js").read_bytes() + b"}\n"
        contents += b"\n" + (HERE / "storage-identify.js").read_bytes()
    return contents


def build_public(destination, packages=False, media=False):
    destination.mkdir(parents=True, exist_ok=True)
    shell, fragments = markup(packages, media, "lan")
    assets = {"index.html": shell, **fragments, **modules()}
    if not media:
        del assets["view-media.html"], assets["view-media.js"]
    for name, contents in assets.items():
        (destination / name).write_text(contents, encoding="utf-8")
    for name in STATIC:
        (destination / name).write_bytes(static_asset(HERE / name))
    shutil.copyfile(HERE.parent / "static/style.css", destination / "style.css")
    for name in (*assets, *STATIC, "style.css"):
        (destination / name).chmod(0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", choices=("0", "1"))
    parser.add_argument("media", choices=("0", "1"))
    parser.add_argument("destination", type=Path, nargs="?")
    options = parser.parse_args()
    packages, media = options.packages == "1", options.media == "1"
    if options.destination:
        build_public(options.destination, packages, media)
    else:
        sys.stdout.buffer.write(markup(packages, media, "lan")[0].encode("utf-8"))


if __name__ == "__main__":
    main()
