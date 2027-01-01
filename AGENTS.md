# AGENTS.md

These are the repository instructions; CLAUDE.md points here.

## Project

**Snappy Audio Editor** is a rewrite of the Anki add-on "Anki Audio Quick Editor". The original's last state is the tag `original-1.9`. Work happens on `main`, in a short-lived branch when a change is large or risky. The goals:
- the same functionality as the original;
- Anki's own speed;
- the same features on Linux, Windows and macOS.

Linux comes first.

The specification is the source of truth. Read the part you are working on before you change code:
- [docs/spec/SPEC.md](docs/spec/SPEC.md): decisions D1–D16, architecture, distribution, tests. The speed limits P1–P12: [docs/limits.toml](docs/limits.toml).
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): every module, what it is for and who uses whom, written from the code. Its rules are in [docs/architecture.toml](docs/architecture.toml); a module added, merged or removed needs a reason there, and the owner is told.
- [docs/spec/BEHAVIOR.md](docs/spec/BEHAVIOR.md): what the add-on does today, with the numbers that code and tests name (F-…, C1 and up), and all settings. A change of it goes in with the code.
- [docs/spec/ACCEPTANCE.md](docs/spec/ACCEPTANCE.md): all scenarios in real Anki, written from the tests. Those in `tests/e2e/promised.txt` are never removed or weakened without the owner's yes.
- [docs/spec/HISTORY.md](docs/spec/HISTORY.md): how it came to be: the milestones of the rewrite, what was otherwise before, and measurements of the original. No rules.
- [docs/spec/KNOWLEDGE.md](docs/spec/KNOWLEDGE.md): traps in Anki, Qt and the browser, ways that were given up, how to read a red run, open ideas and questions.

**Status:** M0 to M8 (HISTORY.md) are built; M9 (Windows, macOS, polishing, the first release) is in progress.

## Ask the owner first

Never do these on your own:
- relax a speed limit;
- change anything a user can see beyond BEHAVIOR.md: the UI looks like the original's, and an improvement on it is proposed to the owner first;
- drop a test scenario;
- change a decision in SPEC §2.

## Layout

The layout (SPEC §10):

| Path | Contents |
|---|---|
| `engine/` | Rust workspace. The `snappy-engine` process does all audio work: FFmpeg 8.1.4, Praat and neural models, linked in. Praat's goldens come from parselmouth 0.4.7 (`crates/praat/tests/make_goldens.py`); the graph postprocessing's from the original's code on branch main (`crates/ops/tests/make_graph_goldens.py`), and so do Pitch Hum's (`crates/engine/tests/make_hum_goldens.py`). The neural models, and what the original's tools did around each: `crates/neural/NOTES.md`; their goldens come from those tools. |
| `addon/snappy_audio_editor/` | The thin Python package Anki loads. The toolbar: `editor.py` (what is shown, messages), beside it `editor_session.py` (state), `editor_fields.py` (note fields, history, copies), `editor_edits.py` (new files), `editor_graph.py` (graph, recordings), `editor_files.py` (folder, share), `media_trash.py` (files on their way out, tried again while Windows holds them); `add_waits.py` (Add waits for an edit); `new_editor.py` is for Anki's Svelte editor. |
| `ui/` | TypeScript, no framework: the editor runtime (`editor/core.ts` on top of `editor/playback.ts`; menus and popovers (tables in `editor/menu-specs.ts`) and the graph (`editor/graph.ts`, with `graph-model.ts` (calculations), `graph-options.ts`, `graph-settings.ts`, its zoom model `editor/viewport.ts`, and `editor/seekable.ts`, the WAV copy a part of a clip plays from, `editor/recording.ts`, the user's voice over the graph, and `editor/commands.ts`, what Denoise, Share and the like ask of Python) in `editor/lazy.ts`, loaded on first use, and Help (`editor/help.ts`), loaded when it is opened; `editor/shared.ts` between them) and the dialogs (`dialogs/`: Batch, Export, Settings; pictures in `ui/assets/`). |
| `contracts/` | JSON Schemas for the engine protocol and the bridge; what both use lives once in `common.schema.json` (with tables such as Compress's `x-levels`). Types and constants are generated from them. |
| `tests/` | unit, e2e (real Anki), perf, corpus, diff, upgrade, screenshots (approved pictures of the UI, with a font of their own); `audible/`: the acoustic oracle the audible e2e scenarios run on captured PCM (its tests run with vitest in `ui/`) |
| `scripts/dev.py` | The only task runner. |
| `docs/spec/` | The specification. |

## The original as reference

- Read a file: `git show original-1.9:<path>`.
- Run the original:
  1. `git worktree add --detach .worktrees/main original-1.9`.
  2. Then follow `.worktrees/main/AGENTS.md`.

  That worktree already holds the original's node_modules and vendored wheels. `.worktrees/` is ignored.
- **Nothing breaks silently** (owner, 2027-01-01). What a version does differently from the last release (sounds, looks, texts, settings, stored data, speed) is found by a comparison and told to the owner: either intended and approved, or a bug.

## Commands

**Work is done when `.venv/bin/python scripts/dev.py preflight` ends with "ready to push"** (code 0), after the last commit. Nothing else counts as proof, and "NOT ready" is explained, not repeated away.

`scripts/dev.py` is the only task runner; run it with `.venv/bin/python` (made by `setup`).
- `setup`: `.venv` with the pinned tools of `requirements-dev.txt` (aqt from PyPI, for pyright), and `ui/node_modules`.
- `build`: static FFmpeg, Praat and LiteRT (and RNNoise's sources, sherpa-onnx's released library, DPDFNet's and Silero's models) from pinned sources (`engine/third_party/`, first run ~5 + ~2 + ~10 min; needs cmake and git), the release engine, the UI bundles. `build-ffmpeg`, `build-praat`, `build-litert` and `build-sherpa` build one of them.
- `check`, `test`: static checks; Python, Rust and UI unit tests. `--no-rust-build` where FFmpeg is not built yet.
- `test-e2e`, `perf [--slack 3]`: real Anki from `.venv-tests/venv` (or `SNAPPY_ANKI_PYTHON`); pytest args pass through. `perf` says each result in percent of its limit, the numbers only for what is over 80 % or red; all of them: `e2e-artifacts/perf.json`. `--desktop` opens real windows (only with the owner's OK). They use the release engine and the built UI bundle: run `build` first after Rust or UI changes. The sound goes to a silent output (`snappy_tests`), not to the speakers.
- `speed [--rounds 3]`: speed and memory of the last release and of this commit, measured in turn with `tests/perf` (`scripts/speed.py`; ~45 min on GitHub, where every system does it each night: `one.yml -f what=speed`). Red: clearly worse in every round.
- `preflight`: before each push, after the commit: static checks, unit tests, `changed`, the engine's release rule, the packed add-on in a new Anki whose engine arrives while a note is opened, the update from every published version with every setting changed (`update_install.py`), and every scenario that the changes reach, on all three Ankis (`.venv-tests/venv`, `2509`, `beta`). ~2 min; ~15 after a change to what all scenarios share. It packs the engine and UI bundle as they were last built. **`.githooks/pre-push` refuses a push to `main` or `next`, and a release tag, whose files it has not found good** (`setup` turns the hook on).
- `test-new COMMIT`: the scenarios changed since then, ten times each (`--part 1/2` for half of them); do it before a push.
- `test-one TEST [--times N]`: one scenario many times here; on another system `gh workflow run one.yml -R blad-dev/snappy-audio-editor --ref BRANCH -f system=mac-intel -f test=... -f times=20`.
- `test-e2e --slow SEED`, `test-one TEST --slow SEED`: on a slow computer (`tests/e2e/slow.py`), as every night. A failure names its seed; it brings the failure back often, not always. First ask whether the scenario waits a fixed time. One that measures time has the marker `own_speed`.
- `runs [COMMIT] [--wait MINUTES]`: how a commit's runs on GitHub stand, each cause once; what `tests/known-failures.toml` knows takes one line, the rest comes with what the page and the engine were like (`tests/e2e/evidence.py`; all of it and pictures in `e2e-artifacts/runs/`). Use it instead of reading logs.
- `try [--fresh] [--packed FOLDER]`: a real Anki of its own in `dist/try` with the add-on as it is now, or as GitHub packed it, for the owner's hands-on tests; it opens a window.
- `test-e2e --data-safety`: only the scenarios that guard notes, cards and sound files (`tests/e2e/data-safety.txt`). A new test file that does belongs in that list; they run before EVERY release, also an experimental one.
- Every heavy command runs in a memory limit of its own on Linux (`scripts/limits.py`: 2 GB for one Anki, 6 GB for builds and checks) and with a small processor share; `SNAPPY_AWAY=1` lifts the share, only while the owner is away. It ends with the memory it needed, kept in `e2e-artifacts/memory.txt`, and says when that is far more than before. At most four Ankis side by side. Anything heavy outside `dev.py`: `systemd-run --user --scope -p MemoryMax=2G -p MemorySwapMax=0 -p CPUWeight=20 …`. `SNAPPY_MEMORY_MB=1500 … test-e2e --data-safety` is the nightly run with little memory (`one.yml`, `little`).
- `test-full-disk`: Anki's whole profile on a small full disk of its own (Linux; your real disk is not touched).
- `readme-pictures`: takes the pictures of README.md again, into `docs/images/` (~25 s; needs ImageMagick). Run it when what they show has changed.
- `screenshots [--approve]`: every settled state of the UI, light and dark, beside its picture in `tests/screenshots/approved/` (~30 s; Linux only; run `node build.mjs` in `ui/` first after UI changes). `--approve` takes the pictures as they are now: look at them in the diff before you commit. `conftest.py` there explains the method.
- `diff [--against v1.0.0] [--clips noisy*] [--cases denoise_*]`: every edit, hum and graph of the last release beside this one, on every recording of `tests/corpus/manifest.json` (~6 min; fetches the release once into `dist/published`). A difference fails until the owner heard it and it is in `tests/diff/changes.toml`; the files are in `e2e-artifacts/differences`. A new operation or setting also goes into `scripts/requests_of.py`. `fuzz [--seconds N]`: cargo-fuzz on the protocol and on damaged media.
- `mutants [python|ui|rust] [--jobs 2] [--package snappy-ops]`: suite #13, mutation tests (tools and results in `.mutation/`). A change no unit test notices fails it: write the test, or give the reason in `tests/mutation/explained.toml`.
- `pack-engine`, `pack-addon`: the release's files in `dist/`. A tag `v<VERSION of runtime.py>` publishes them once all runs of its commit are green (`scripts/pipeline.py`, SPEC §8.2); engine changes need a new `ENGINE_VERSION` (runtime.py, `engine/Cargo.toml`, `engine.lock.json`) once that engine is released. A new library or model needs its license: `scripts/release.py`.
- An experimental release (SPEC §8.2): GitHub → Actions → experimental → Run workflow, on main. `runtime.py` must have the next, unreleased version, and CHANGELOG.md its section: `scripts/experimental.py`. `-f trial=true` publishes nothing.
- `scripts/test_history.py`: the slow and the weak scenarios of the last runs on GitHub; `weekly.yml` prints them.
- `changed`: settings, texts, stored data, libraries and pictures that differ from the last release; each needs its reason in `tests/diff/other_changes.toml`. `diff` (below) does the same for sounds and graphs, `speed` each night for time and memory. GitHub runs both before every release, and the release waits for them.
- `settings-table`: the settings in BEHAVIOR.md, from `config.json` and the contracts.
- `versions`: Anki, Python, Qt and Chromium: writes the table in `docs/spec/KNOWLEDGE.md` from the installed Ankis, and tells where another version stands than in its one source.
- `outdated`: newer fix releases of the C libraries in `engine/third_party/sources.lock`; `weekly.yml` runs it. An update: new version and sha256 there (check the signature), rebuild, then `diff` and the cargo tests must stay as they are. GitHub's Dependabot alerts watch Rust, npm and Python.
- `codegen`: regenerate after a schema change: Python and TS types and constants, and Rust constants from `common.schema.json` (`engine/crates/protocol/src/contracts.rs`). `architecture` and `acceptance`: write docs/ARCHITECTURE.md and docs/spec/ACCEPTANCE.md from the code; run them after adding a module or a scenario. ported tests.

## Environment

- Anki for tests is in `.venv-tests/venv`: Anki 26.11, Python 3.13.
- Run e2e with `QT_QPA_PLATFORM=offscreen` locally, so no windows open on the owner's desktop. CI uses `xvfb-run`. Offscreen, `dev.py test-e2e` and `dev.py perf` add `--disable-gpu`: real `<audio>` crashes Chromium's GPU thread there now and then.
- Anki's classic editor stores a field with a progress window. If that takes longer than 0.6 s (slow machine), the window takes the focus, and keys go nowhere ("no window has the focus"). It is Anki's, not ours: wait until `mw.progress.busy()` is false, then `activate(editor)`.
- On this Debian machine, the system `ffmpeg` and `ffprobe` (7.1) take ~80 ms just to start. v2 must never start a program per operation.

## Working rules

- **Test first.** Use `/tdd`. Port the acceptance scenario or write the unit test, watch it fail, then implement. A feature is done only as defined in SPEC §8.5.
- **Speed is a requirement.** Changes on hot paths come with the perf test for their limit. Pay particular attention to:
  - note load, mounting and edits;
  - work on Anki's main thread (≤ 4 ms);
  - bundle size.
- **After a red run**, look for its cause at once (`dev.py runs --wait MINUTES` ends with the first red job), let the other parts end (`--all`) and look at all of it with `dev.py runs`. Repair everything together, run each repaired scenario 10 to 50 times on the system where it failed (`one.yml`), then push once: a push cancels the tests of the one before.
- **A fault found is a search for its kind:** after the repair, look once for the same pattern elsewhere, and say in the commit what you found.
- **Python pure logic stays import-safe**, with no Anki imports. Engine I/O runs only on the client's reader thread; persistent undo's SQLite and hashing only on its worker thread.
- **Contracts are the source of truth** for messages between the engine, Python and the UI. Regenerate the types; never edit generated files.
- **Every text a user sees is translated.** Mark it `` t`…` `` in TypeScript and `tr("… {0}", value)` in Python, and add it to each file in `ui/locales/` or `addon/snappy_audio_editor/locales/` under its English wording; a word that needs two translations gets a hint after `¦`. `ui/test/l10n.test.mjs` finds what is missing or left over. The UI build makes one set of scripts per language (`ui/l10n.mjs`). The support report, logs and exceptions' details stay English.
- What a user notices gets a line in `CHANGELOG.md`, in the user's words.
- **Commits:** one logical change each. The message says what changed for users and why, with measured numbers where speed is involved.
- **Keep this file lean.** When commands or the structure change, replace the outdated lines here.
