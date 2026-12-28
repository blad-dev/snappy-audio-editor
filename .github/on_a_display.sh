#!/bin/bash
# Runs a command on the display of the system; GitHub's Linux has none of its own.
if [ "$RUNNER_OS" = Linux ]; then exec xvfb-run -a -s "-screen 0 1920x1080x24" "$@"; fi
exec "$@"
