#!/bin/bash
# Before a release: the tag is the version that the code has, and an engine that is released already is the same one.
# Tells which engine it is, and whether it is released. Needs the whole history and GH_TOKEN.
set -e
if [ "$GITHUB_REF_TYPE" = tag ]; then
  python3 scripts/dev.py release-version | grep -qxF "$GITHUB_REF_NAME" || { echo "::error::the code has another version than the tag"; exit 1; }
fi
engine="$(python3 scripts/dev.py release-version --engine)"
echo "engine=$engine" >> "$GITHUB_OUTPUT"
if gh release view "$engine" >/dev/null 2>&1; then
  git diff --stat --exit-code "$engine" HEAD -- engine ":!engine/**/tests/**" ":!*.md" \
    || { echo "::error::the engine changed since $engine: raise its version"; exit 1; }
  echo "released=true" >> "$GITHUB_OUTPUT"
fi
