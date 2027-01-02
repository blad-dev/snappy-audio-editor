# TinyASR, a fixed copy

Source: https://github.com/dkaraush/tinyasr, commit 82df8aaa266baacd80f54f80459028dd24e55b31 (2027-01-01), Apache-2.0.
Only `src/`, `Cargo.toml`, `LICENSE` and `models/silero_vad.onnx.gz` (Silero VAD, MIT). A git dependency would fetch
1.3 GB of models, and the package on crates.io (0.1.0) lacks the repairs of lost words.

`rustfmt.toml` is ours: their lines stay as they came. Changed here, marked `Snappy` in the code:
- `src/model.rs`: Japanese is timed character by character, as Chinese is. Its model names no units, so a whole sentence
  would have one time.

To update: copy the same files of a newer commit, do the change again, run `cargo test -p snappy-neural --release` with
`SNAPPY_TINYASR_MODELS` set.
