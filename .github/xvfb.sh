#!/bin/bash
# What Qt and Chromium need on GitHub's Ubuntu, and a display. The packages stay in .debs, which actions/tools caches.
set -e
if ls .debs/*.deb >/dev/null 2>&1 && sudo dpkg -i .debs/*.deb >/dev/null 2>"${RUNNER_TEMP:-/tmp}/dpkg.log"; then exit; fi
cat "${RUNNER_TEMP:-/tmp}/dpkg.log" 2>/dev/null || true # they don't fit this machine: the usual way
mkdir -p .debs/partial && sudo apt-get update -q
sudo apt-get install -yq --no-install-recommends -o Dir::Cache::archives="$PWD/.debs" xvfb xauth libegl1 libgl1 libopengl0 \
  libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
  libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libnss3 libxcomposite1 \
  libxdamage1 libxrandr2 libxtst6 libxkbfile1 libasound2t64 libgbm1 libdbus-1-3 libfontconfig1
sudo rm -rf .debs/partial .debs/lock && sudo chown -R "$USER" .debs
