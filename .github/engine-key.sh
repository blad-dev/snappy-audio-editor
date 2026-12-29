#!/bin/bash
# The cache key of an engine: all it is built and tested from. The same key means the same engine, already tested.
# engine-key.sh <target> <the files that build and test it>
set -e
from="$(git -c safe.directory='*' ls-tree HEAD engine LICENSE COPYING scripts/release.py .github/engine-key.sh "${@:2}")"
[ "$(wc -l <<<"$from")" -eq $(($# + 4)) ] || { echo "not all there: $from" >&2; exit 1; }
hash="$( (sha256sum 2>/dev/null || shasum -a 256) <<<"$from" | cut -c1-32)"
echo "key=engine-$1-$hash" | tee -a "$GITHUB_OUTPUT"
