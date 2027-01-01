#!/bin/bash
# In a container of the distribution $1, as root: Anki from PyPI with the distribution's own Python, Qt and mpv, which is
# how its packages of Anki are made; the built pages; a display; and the user `tester`.
set -eo pipefail
case "$1" in
  fedora)
    dnf install -yq --setopt=install_weak_deps=False git nodejs npm gcc python3-devel python3-pip python3-pyqt6 \
      python3-pyqt6-webengine qt6-qtmultimedia mpv xorg-x11-server-Xvfb xauth util-linux dejavu-sans-fonts procps-ng ;;
  arch)
    pacman -Syu --noconfirm --needed -q git nodejs npm gcc python python-pip python-pyqt6 python-pyqt6-webengine \
      qt6-multimedia mpv xorg-server-xvfb xorg-xauth ttf-dejavu procps-ng ;;
  opensuse)
    zypper -nq install --no-recommends git nodejs-default npm-default gcc python313 python313-devel python313-pip python313-PyQt6 \
      python313-PyQt6-WebEngine mpv xorg-x11-server-Xvfb xauth util-linux dejavu-fonts procps tar gzip ;;
  *) echo "unknown: $1"; exit 2 ;;
esac
python=python3; [ "$1" != opensuse ] || python=python3.13
useradd -m tester
git config --system --add safe.directory '*'
"$python" -m venv --system-site-packages .venv
# Without "[qt6]": that would bring PyPI's Qt. Everything else as the other systems have it.
sed 's/aqt\[qt6\]/aqt/; /parselmouth/d' requirements-dev.txt > /tmp/requirements.txt
.venv/bin/python -m pip install -q --no-cache-dir -r /tmp/requirements.txt
.venv/bin/python - <<'P'
import sqlite3, ssl, sys  # openSUSE has parts of Python in packages of their own
from importlib.metadata import version
from PyQt6 import QtCore, QtWebEngineCore
assert "/usr/" in QtCore.__file__, f"not the system's own Qt: {QtCore.__file__}"
print("Python", sys.version.split()[0], "| Qt", QtCore.qVersion(), "| Chromium", QtWebEngineCore.qWebEngineChromiumVersion(), "| Anki", version("aqt"))
P
mpv --version | head -1
npm ci --prefix ui --no-audit --no-fund && (cd ui && node build.mjs)
