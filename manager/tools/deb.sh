#!/bin/sh
# Native Ubuntu package. Keep Qt, crypto, Python and their updates with the OS.
set -eu
# The staging tree is private. Installed package directories must be readable
# by ordinary users even when the caller uses a restrictive umask.
umask 022
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
d=$work/package
pkg="$d/usr/lib/revival-manager"
doc="$d/usr/share/doc/revival-manager"
mkdir -p "$d/DEBIAN" "$pkg" "$doc" "$d/usr/bin" "$d/usr/share/applications" dist
cp -R src/revival_manager "$pkg/"
cp ../LICENSE "$doc/copyright"
cp docs/kit-example.json "$doc/"
# The distro TUF lacks our root handling API. Include only pure Python sources.
python - "$pkg" <<'PY'
from importlib.metadata import distribution
from pathlib import Path
import shutil,sys
for name in ("tuf","jsonschema"):
    dist=distribution(name)
    for file in dist.files:
        if file.parts[0]!=name and not file.parts[0].endswith(".dist-info"):continue
        if "__pycache__" in file.parts or file.name in ("RECORD","INSTALLER","REQUESTED","direct_url.json"):continue
        destination=Path(sys.argv[1])/file
        destination.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(dist.locate_file(file),destination)
PY
find "$pkg" -type d -name __pycache__ -prune -exec rm -rf {} +
chmod -R u=rwX,go=rX "$pkg" "$doc"
cat > "$d/usr/bin/revival-manager" <<'EOF'
#!/usr/bin/python3 -I
import sys
sys.path.insert(0,"/usr/lib/revival-manager")
from revival_manager.cli import main
raise SystemExit(main())
EOF
chmod 755 "$d/usr/bin/revival-manager"
version=$(PYTHONPATH=src python -c "from revival_manager import __version__;print(__version__)")
cat > "$d/DEBIAN/control" <<EOF
Package: revival-manager
Architecture: amd64
Version: $version
Maintainer: Revival OS contributors
Depends: python3 (>= 3.12), python3-pyside6.qtquickcontrols2 (>= 6.8), python3-pyside6.qtquick, python3-pyside6.qtqml, python3-pyside6.qtsvg, qt6-svg-plugins, qt6-qpa-plugins, qml6-module-qtquick, qml6-module-qtquick-controls, qml6-module-qtquick-dialogs, qml6-module-qtquick-layouts, qml6-module-qtquick-templates, qml6-module-qtqml-workerscript, qml6-module-qtquick-window, python3-cryptography (>= 44), python3-bcrypt (>= 4), python3-zeroconf (>= 0.145), python3-httpx (>= 0.27), python3-filelock (>= 3.16), python3-platformdirs (>= 4), python3-securesystemslib (>= 1.3), python3-urllib3 (>= 2), python3-packaging (>= 24), python3-attr (>= 22.2), python3-jsonschema-specifications, python3-referencing (>= 0.28.4), python3-rpds-py (>= 0.25), util-linux
Recommends: device-tree-compiler, dropbear-bin, openssl, openssh-client, fdisk, e2fsprogs, kmod, cpio, build-essential
Description: Revival OS Manager desktop preview and CLI for QNAP TS-419P+
EOF
cat > "$d/usr/share/applications/revival-manager.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Revival OS Manager
Exec=/usr/bin/revival-manager
Icon=/usr/lib/revival-manager/revival_manager/ui/logo.svg
Terminal=false
Categories=System;
EOF
dpkg-deb --root-owner-group --build "$d" "dist/revival-manager_${version}_amd64.deb"
