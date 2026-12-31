#!/bin/bash
# Runs a command that reaches nothing but this machine itself, and that cannot become root to change that. For other
# people's add-ons (tests/other-add-ons.toml). It calls itself: as root in a network of its own, then as the user again.
set -e
here="$(realpath "$0")"
case "$SNAPPY_NETWORK" in
  "")
    [ "$(uname)" = Linux ] || { echo "only on Linux"; exit 1; }
    exec sudo -E env "PATH=$PATH" "HOME=$HOME" "LD_LIBRARY_PATH=$LD_LIBRARY_PATH" "USER=$USER" "LOGNAME=$USER" SNAPPY_NETWORK=cut \
      SNAPPY_USER="$(id -u)" SNAPPY_GROUP="$(id -g)" unshare --net bash "$here" "$@" ;;
  cut)
    ip link set lo up
    SNAPPY_NETWORK=none exec setpriv --reuid "$SNAPPY_USER" --regid "$SNAPPY_GROUP" --init-groups --no-new-privs \
      bash "$here" "$@" ;;
  none)
    ! curl -s -m 5 -o /dev/null https://github.com || { echo "there is a network"; exit 1; }
    [ "$(id -u)" != 0 ] || { echo "it is root"; exit 1; }
    ! sudo -n true 2>/dev/null || { echo "it could become root"; exit 1; }
    echo "no network, no root: $(id -un), $(grep NoNewPrivs /proc/self/status)"
    exec "$@" ;;
esac
