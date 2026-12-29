#!/bin/bash
# The engine's own tests, beside the scenarios in Anki. Needs its libraries (engine/third_party/build) and Rust.
set -e
if [ "$RUNNER_OS" = Windows ]; then
  # The original's results depend on the platform: the reference is parselmouth's wheel for this one.
  python -m pip install -q praat-parselmouth==0.4.7
  python engine/crates/praat/tests/make_goldens.py --out "$RUNNER_TEMP/praat-goldens"
  export SNAPPY_PRAAT_GOLDENS="$RUNNER_TEMP/praat-goldens"
  build="$(cygpath "$GITHUB_WORKSPACE")/engine/third_party/build/x86_64-windows"
  export PATH="$build/litert/lib:$build/sherpa/lib:$PATH"
  cd engine && cargo test --locked --no-fail-fast
else
  cd engine && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked
fi
