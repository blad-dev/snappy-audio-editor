#!/bin/bash
# Runs a command on the display of the system; GitHub's Linux has none of its own.
if [ "$RUNNER_OS" != Linux ]; then exec "$@"; fi
screen="-screen 0 1920x1080x24"
if command -v xvfb-run >/dev/null; then exec xvfb-run -a -s "$screen" "$@"; fi
# openSUSE has no xvfb-run.
# shellcheck disable=SC2086 # several arguments
Xvfb :99 $screen -nolisten tcp &
trap 'kill %1' EXIT
for _ in $(seq 50); do [ ! -S /tmp/.X11-unix/X99 ] || break; sleep 0.1; done
DISPLAY=:99 "$@"
