#!/bin/bash
# Before engine/target is cached: only the dependencies stay. Our own crates are built anew each time, and what is
# linked with the C libraries is far too large. The engine itself is put back: the job still needs it.
set -e
cd engine
kept="$(mktemp -d)"
for name in snappy-engine snappy-engine.exe; do [ ! -f "target/release/$name" ] || cp -p "target/release/$name" "$kept/"; done
own=(); for folder in crates/*/; do own+=(-p "$(sed -n 's/^name = "\(.*\)"/\1/p' "$folder/Cargo.toml" | head -n 1)"); done
for profile in release dev; do cargo clean -q --locked --profile "$profile" "${own[@]}" || true; done
rm -rf target/*/incremental target/tmp
mkdir -p target/release && cp -p "$kept"/* target/release/ 2>/dev/null || true
du -sh target
