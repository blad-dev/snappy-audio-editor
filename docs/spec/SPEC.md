# Snappy Audio Editor: v2 specification

Status: agreed with the owner on 2026-12-17. Branch: `main` (until 2026-12-23 `v2`). The reference implementation is the original add-on, tag `original-1.9` (Anki Audio Quick Editor 1.9.0rc3).

## Companion documents

| Document | Contents |
|---|---|
| [BEHAVIOR.md](BEHAVIOR.md) | What the add-on does today: the F and C numbers, and all settings. |
| [ACCEPTANCE.md](ACCEPTANCE.md) | All scenarios in real Anki, written from the tests; the promised ones are marked. |
| [limits.toml](../limits.toml) | The speed limits P1 to P12. |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | Every module and who uses whom, written from the code. |
| [HISTORY.md](HISTORY.md) | The milestones of the rewrite, what was otherwise before, and what the original cost on Linux. No rules. |

## 1. Goal

**Snappy Audio Editor** is a rewrite of the original add-on that:
- keeps **all of its functionality**, apart from what was agreed with the owner (BEHAVIOR.md);
- feels **as fast as Anki itself** on Linux, measured against the limits in §4;
- offers **exactly the same features on Linux, Windows and macOS**, including the neural denoisers and Silero, which the original lacks on Linux.

**Done when:**
- every scenario in ACCEPTANCE.md and every suite in §8 passes on all target platforms;
- every limit in §4 holds;
- the owner has used it hands-on and given feedback.

v2 then is released. It replaced the original on `main` before that, on 2026-12-23 (owner).

Priorities, in order:
1. Linux, at native speed.
2. Full functional parity.
3. Windows and macOS.

## 2. Decisions

These were settled in the design interview on 2026-12-17. Changing any of them needs the owner's agreement.

| # | Decision |
|---|---|
| D1 | **Architecture:** a long-running **Rust engine process** (`snappy-engine`) does all audio work. A **thin Python layer** does only what Anki requires. A **lean TypeScript UI** with no framework is loaded once per webview. |
| D2 | **Speed:** the hard limits P1–P12 in §4 replace "1000×". If one proves physically impossible, the owner is asked before it is relaxed. |
| D3 | **Platforms:** Anki 25.09 and newer on Linux x86_64 (first priority), Windows x86_64, macOS arm64 and macOS x86_64. Linux arm64 only if cheap. |
| D4 | **Functionality:** the original's functionality is kept, except for what was agreed since (the C numbers of BEHAVIOR.md). |
| D5 | **Audio core:** FFmpeg's own libraries, pinned to 8.1.1 (the original's runtime pack version), are **linked statically into the engine**. The same filters and encoders produce identical audio, with no program start per operation. |
| D6 | **Neural models:** each model runs on the same inference code the original's tools use, linked into the engine: DeepFilterNet 0.5.6 (Rust), RNNoise 0.2 (C), sherpa-onnx 1.13.2 with onnxruntime 1.24.4 (Silero VAD, Spleeter), and DPDFNet's own runtime. |
| D7 | **Praat:** compiled into the engine from the same sources parselmouth 0.4.7 uses. Graphs and pitch hums stay identical. The slow fallback analyzer goes away. |
| D8 | **Output equality:** FFmpeg-only operations must produce identical files. Neural operations must match within float rounding. The tolerances in §8.3 are the upper bound. |
| D9 | **Repository:** `main` of blad-dev/snappy-audio-editor, with the new layout of §10 (on branch `v2` until 2026-12-23). The tag `original-1.9` is the reference. CI runs on GitHub Actions for Linux, Windows and macOS. |
| D10 | **Tests:** the 200 e2e scenarios are ported, plus old-vs-new audio comparisons and the 14 extra suites of §8.4. Development is test-first (`/tdd`). The owner's hands-on feedback comes last. |
| D11 | **Engine install:** small add-on. The engine pack for the user's platform downloads in the background, checksum-verified, from this repo's GitHub Releases. There is no startup dialog. Diagnostics offers "Repair engine" and "Install engine from file…". |
| D12 | **Settings, Batch and Export:** one hidden window is prepared while Anki is idle and reused by all three. It opens in ≤ 16 ms when ready, and ≤ 150 ms before that. |
| D13 | **Name and links:** "Snappy Audio Editor".<br>• Support and community links go to the owner's GitHub (Issues and Discussions).<br>• Error help pages go to the owner's GitHub Pages.<br>• The original's demo videos stay linked until the owner records new ones.<br>• About credits the original author. |
| D14 | **Coexistence:** on first start, if the original add-on is installed, v2 offers to import its settings, presets, triggers and persistent undo history, and to turn it off. |
| D15 | **Releases:** CI builds the `.ankiaddon` and engine packs and publishes them to GitHub Releases. Uploading to AnkiWeb is a manual step the owner does. |
| D16 | **Order of work:** milestones M0–M9 (HISTORY.md). The Linux prototype that measures every limit comes first. |

## 3. What the add-on does

It stands in [BEHAVIOR.md](BEHAVIOR.md), with every F number and the numbers C1 and up that this section had. Anything a user can see is changed only with the owner's yes.

## 4. Speed limits

[limits.toml](../limits.toml) is the only place with the numbers, P1 to P12: what each means, how much is allowed, and why. The tests and the build read them there. Only the owner relaxes one.

### Rules for measuring

- **Reference run.** `scripts/dev.py perf` runs on a Linux reference machine. Each value is the median of ≥ 20 repetitions; P7 uses the maximum but one. Strict limits apply there.
- **CI.** The Linux perf job uses **3× slack**, so it catches regressions without failing at random on shared runners. Windows and macOS jobs report their numbers and fail only on 3× regressions against their own last good run.
- **Coverage.** Every limit has a test.

## 5. Architecture

```
 Anki process (Python + Qt)                                  snappy-engine (Rust, one process)
┌────────────────────────────────────────────────┐ stdin   ┌──────────────────────────────────────┐
│ snappy_audio_editor (Python, thin)             │ JSON    │ scheduler: interactive + background  │
│  hooks · editor/reviewer/browser glue          │ lines   │ lanes, cancellation, caches          │
│  engine_client (one reader thread) ────────────┼────────►│ media: FFmpeg 8.1.4 libs (static)    │
│  media + notes (Anki APIs) · config · undo DB  │◄────────┤ praat: Praat (static, C ABI shim)    │
│  recording (Qt) · share · diagnostics          │ stdout  │ neural: DeepFilterNet, RNNoise,      │
│  dialog host (pre-warmed hidden webview)       │         │   sherpa-onnx + onnxruntime, DPDFNet │
└──────────────┬─────────────────────────────────┘         │ ops: every operation of F-OPS        │
               │ pycmd / eval (JSON)                       └──────────────────────────────────────┘
┌──────────────▼─────────────────────────────────┐
│ Web UI (TypeScript, no framework)              │
│  editor runtime: loaded once per webview from  │
│  /_addons/, template clone + event delegation, │
│  Canvas graph, HTML <audio> playback           │
│  dialogs app: Settings · Batch · Export        │
└────────────────────────────────────────────────┘
```

**Why it is fast:**
- No program starts per operation; the 80 ms each of the original disappear.
- No framework or per-note bundle evaluation in the page.
- Audio work never runs Python code that holds the GIL.
- Only one field is updated in the page, instead of reloading the note.

### 5.1 Engine

#### Process

- Python starts one engine per Anki process, after Anki goes idle following startup. It starts earlier if something needs it first.
- The engine exits when its stdin closes. In addition:
  - On Linux it uses `PR_SET_PDEATHSIG`.
  - On Windows it runs in a Job object, so it never outlives Anki.
- **Crash restart:**
  - Python restarts a crashed engine with backoff: 0.5, 1, 2 and 4 s, at most 5 restarts in 60 s.
  - After that, it shows AQE-RUNTIME-00x with Repair.
  - Requests that were in flight fail with a coded status, and the field stays unchanged.
- **An answer without sense** (C78). A line that is no JSON object, or has no number of a request, is logged and passed over; a reply without `ok` or a coded error is an error. The file that a job's reply names has to be the one the job was to make (its folder, its name, not empty): it is added to the collection and then deleted, so another one could be the user's own.
- The engine is stopped before Anki installs or deletes the add-on, so Windows file locks can't block it (F-ENT-02).

#### Protocol

Defined in `contracts/engine.schema.json`, version `protocol: 1`.

- **Messages.** Newline-delimited UTF-8 JSON on stdin and stdout. stderr carries log lines only.
- **Startup.** The engine sends `{"event":"ready","protocol":1,"engine":"<ver>","capabilities":[…]}`. On a version mismatch, Python shows "Repair engine".
- **Request.** `{"id":n,"method":m,"params":{…},"lane":"interactive"|"background","key":"<field key>"}`.
- **Response.** `{"id":n,"ok":{…}}` or `{"id":n,"error":{"code":"AQE-AUDIO-001","message":…,"detail":{…}}}`.
- **Progress.** `{"id":n,"progress":{…}}`.
- **Sign of life.** `{"event":"alive"}` while jobs run and work is done (C68).
- **Control.** `cancel {id}`, `shutdown`.
- **Audio data never crosses the pipe.** Requests carry file paths. The engine writes results into a directory Python provides; Python then adds them to the collection through Anki's media API (F-OPS-01, F-OPS-02).

#### Methods

| Method | What it does |
|---|---|
| `probe` | Duration, codec, sample rate, channels, bitrate, bit depth. Feeds the source metadata in F-TB-12 and the output policy. |
| `render` | Runs a job: source file, ordered steps, output spec. Sends `ffmpeg_equivalent` in a progress message before rendering (the status line shows it, F-STA-01), and returns the output file, its duration and `ffmpeg_equivalent` command lines (C5). |
| `analyze` | Pitch and intensity series for the graph and the learner overlay (F-GRA-11). |
| `pauses` | Detected intervals plus debug artifacts (F-OPS-10, F-OPS-11). |
| `svg` | Batch graph image (F-BAT-04). |
| `export` | Zip or combined MP3 (F-EXP). |
| `health` | Self-test of every codec, filter and model (F-RUN-04). |
| `stats` | Memory use, caches and loaded models. |
| `warm` | Preloads a model. |

**Render steps** match the original operations one to one: `trim`, `delete_region`, `keep_region`, `volume`, `speed`, `remove_pauses{detector,params,preprocess}`, `denoise{algorithm,params}`, `declick{algorithm,sensitivity,strength,max_click_ms}` (C69), `dereverb{method}` (C81), `voice_only`, `convert{format}`, `compress{caps}`, `pitch_hum{mode}`, `loudnorm`, `concat`.

The output codec rules of F-OPS-03 and F-OPS-04 live in the engine, so the editor, Batch, triggers and presets share them, as `audio_operations.py` did in the original.

#### Scheduling

- **Interactive lane.** One job per field key. A newer job for the same key cancels the queued or running older one, so only the latest result arrives (F-OPS-22, F-PLY-03).
- **Background lane.** Batch, triggers, export and the graph analysis ahead of the click, on lower-priority threads: as many jobs at once as half the cores, at most 4 (owner, 2026-12-22, after measuring 1, 4 and 8), or as many as Settings says (C12); a `workers` control changes it while the engine runs.
- **Analysis** jobs never wait behind a background job.

#### Caches and memory

- `probe` and `analyze` results are kept in an LRU of 32 entries, keyed by path, size, mtime_ns and parameters (F-GRA-10).
- A clip of ≤ 10 s is analyzed on the background lane once its note has been shown for 300 ms, so that a Graph click finds the result in this cache (P5; owner, 2026-12-20). A note switch, an edit or a newer request cancels it.
- Decoded PCM of the active clip is cached if the clip is ≤ 60 s long.
- Models load on first use, or on `warm`; the UI sends `warm` when a denoise or pause menu opens. They stay loaded while an editor, reviewer or batch window with audio is open, and are freed 120 s after the last one closes. What was read of the engine's own file, which holds the models, then goes back to Linux as well (the other systems do not count it as the engine's), and already after a model has loaded. This is how the engine stays ≤ 30 MB when idle (P9), also after use.

#### Building the engine

The Rust workspace is in `engine/`. The C and C++ libraries are built from **pinned source archives with sha256 checksums** by scripts in `engine/third_party/`. CI caches the results.

- **FFmpeg 8.1.4.** Static, `--disable-everything`. Exactly these are enabled:
  - the decoders, demuxers and parsers for F-FLD-01, including video containers (audio only, as the original's `-vn`);
  - the encoders libmp3lame (LAME 3.100), native aac, flac, pcm_s16le, pcm_s24le, libvorbis and libopus;
  - the muxers mp3, adts, ipod/mp4, wav, flac, ogg, oga, opus and webm;
  - the filters atrim, asetpts, volume, atempo, concat, asplit, silencedetect, loudnorm, anullsrc, aresample and aformat, plus abuffer/abuffersink.

  **Rule:** a script enumerates every command line the original's output policy can produce (from `original-1.9:addon/anki_audio_quick_editor/audio_output_policy.py` and its callers), and the engine build must support all of them.
- **Praat.** Praat 6.1.38 from parselmouth 0.4.7's source release, built as a static library with parselmouth's CMake setup (no GUI, no Python; `third_party/build_praat.sh`). A small C ABI shim exposes Sound from a file, Sound from samples, `To Pitch (ac)`, `To Intensity` and Manipulation/PitchTier resynthesis. Files Praat reads itself (WAV, AIFF, FLAC) go through its own readers, as `parselmouth.Sound(path)` did, so their analyses match the original (owner, 2026-12-20). The engine decodes MP3 (C61) and everything else (Ogg, MP4/m4a, WebM…) with FFmpeg and hands Praat the samples; the original sent those formats to its fallback analyzer, which D7 removes. Two build changes keep Praat inside the engine's limits without touching its analyses: Praat's bundled Ogg/Vorbis/Opus copies are left out (their symbols clash with FFmpeg's libvorbis and libopus), and its GUI object list shrinks from 10000 to 100 entries (its static initializer otherwise costs 42 MB of RSS at start, against P9 and P11).
- **Neural.**
  - The `deep_filter` crate 0.5.6, with the same default model and flags as `deep-filter -D [--pf]`.
  - RNNoise 0.2, plus any pre- and post-processing `rnnoise-cli` did.
  - sherpa-onnx 1.13.2 through its C API (Silero VAD), with onnxruntime 1.24.4 (Spleeter runs on it directly, so that it can be cancelled) linked statically where its build allows. Otherwise its shared library ships in the pack.
  - DPDFNet with the same model files and pre- and post-processing as the `dpdfnet` tool.

  M3 starts by reading each original tool's source, pinned in `original-1.9:release_assets.lock.json`, and records its exact processing in `engine/crates/neural/NOTES.md`.
- **Targets.**
  - x86_64-unknown-linux-gnu, built in a manylinux_2_28 container (glibc ≥ 2.28).
  - aarch64-unknown-linux-gnu, optional.
  - x86_64-pc-windows-msvc.
  - aarch64-apple-darwin and x86_64-apple-darwin, ad-hoc signed.

### 5.2 Python layer (`addon/snappy_audio_editor/`)

#### Rules

1. **Small startup.** `__init__.py` only registers hooks and imports nothing heavy (P8). Everything else is imported when first used.
2. **Pure logic is import-safe.** Edit state, history, operation validation and clamping, sound-reference parsing, config migration and trigger matching don't import Anki. They are unit tested without Anki.
3. **The main thread stays free.**
   - Engine I/O runs on one reader thread. Results reach the main thread through `mw.taskman.run_on_main`.
   - A callback on the main thread does at most 4 ms of work (P7). Note and collection writes that can take longer go through Anki's background operations, with the same undo entries as the original (F-BAT-05, F-TRG-03).
   - In the editor, a finished edit changes only `editor.note.fields[ord]` and that one field in the page, never the whole note. It is saved as the original saved it.
4. **Closed editors are ignored.** Every result is checked against the field key (note id, field ord, source file, generation) before it is applied. A closed editor or a stale key drops the result silently (F-UX-04, F-OPS-22).

#### Modules

[ARCHITECTURE.md](../ARCHITECTURE.md) lists every module with what it is for and what it uses, in Python, the pages and the engine, and draws them. `scripts/dev.py architecture` writes it from the code. Each module hides a lot behind a small interface.

[architecture.toml](../architecture.toml) holds the rules, and `scripts/dev.py check` fails when the code breaks one:

- A module uses its own layer and the layers below it, never one above, and never in a circle.
- `debt` lists the uses that break this since before the rules. It only gets shorter.
- Only the modules named under `only` may use Anki, the network, SQLite, other programs.
- A module that is added, merged or removed is entered under `changed` with its reason, and the owner is told.

What the code does not say itself:

- **Logs.** A thread of their own writes the files: a slow disk holds nobody who logs (P7). A crash of the process is in Anki's own `crash.log`: Python can write to one file only, so the add-on does not take it over.
- **Texts.** `tr("…")` looks a text up by its English wording in `locales/<language>.json`. The pages mark theirs with ``t`…` ``, have catalogs of their own (`ui/locales/`) and get a build per language (`ui/l10n.mjs`), so they look nothing up.

### 5.3 Web UI (`ui/`)

#### Build

- **Tooling.** TypeScript compiled with esbuild for Chromium 90, the engine of Qt 6.2, the oldest Qt that Anki accepts. `?.` stays as it is in the bundles (1.7 KB less in the core, P12), so the linter forbids it in a call with spread arguments, which Chromium 90 gets wrong. No framework.
- **Bundles:**
  - `editor-core.js`: mounting, toolbar, status and playback.
  - `editor-lazy.js`: graph, popovers, tooltips, recording and chorusing.
  - `editor-help.js`: the Help panel, fetched when it is first opened.
  - `editor-rating.js`: how close a recording is to the clip (C35), fetched when the first recording begins.
  - `editor-review.js`: only in the reviewer, before the others. It gives our styles more weight than any card's own CSS and opens the template filter's button.
  - `editor-handover.js`: only when another language was chosen (C15). It carries what the user has set in the toolbars over to the scripts of that language.
  - `editor-left.js`: with each edit's new text, in the same message. It shows the sound's new name in the input that has the caret, which Anki leaves as it is, and puts the caret of a field that the user has left back to the same place beside that name.
  - `editor-test.js`: `window.__snappyTest` for the test suites; sent to the page only in test mode.
  - `dialogs.js`: the Settings, Batch and Export views.

  All are served from `/_addons/<package>/web/`, which Anki's content security policy allows.

#### Mounting

- `editor_will_load_note` injects a bootstrap of ≤ 1 KB. It carries this note's audio fields and the config hash; the full config and the locale strings are sent only when they change.
- The first note of a page loads `editor-core.js` once. Later notes reuse it (P1, P2).
- The toolbar is cloned from a pre-parsed `<template>`. Events are handled by one delegated listener per document. Tooltips and popovers are created when first opened; `editor-lazy.js` loads as soon as the pointer or the focus reaches a toolbar, so the first tooltip is instant.
- Mounting is synchronous and ≤ 1 ms. There is no debounce. A newer note disposes the older controls and cancels their engine jobs.

#### Graph

- Drawn on a Canvas, sharp on high-DPI screens.
- The static layer (intensity, pitch, axes) is drawn into an offscreen canvas.
- Cursor, selection and progress are drawn per frame, but only while something moves.
- The ResizeObserver redraw (F-GRA-08) reuses the cached series.

#### Other UI rules

- **Playback.** HTML `<audio>` as in the original (F-PLY-01). The element and its source are prepared when the pointer enters the toolbar or the Play button gets focus, so the click only calls `play()` (P6). Chromium's Ogg demuxer fails on seeks in real recordings, so an Ogg or Opus clip whose graph is shown plays from a WAV copy the page decodes into memory (clips up to 5 minutes). So does a part of any other clip (C59): the copy is made when a cursor or selection is placed, and cut off where the part ends.
- **Styling.** Class prefix `sae-`, Anki's CSS variables for light and dark mode, and an inline SVG icon sprite.
- **Keyboard.** Every control can be reached with the keyboard, and popovers trap focus and close on Escape (§8.4 #12).
- **Test API.** `window.__snappyTest` exists only when the e2e harness turns on test mode, and replaces the original's private `__aqe…ForTest` hooks.
- **Dialog host.** One hidden `QDialog` with an `AnkiWebView` loads `dialogs.js` 3 s after Anki goes idle. Opening Settings, Batch or Export sends the view and its data and shows the window. If the window is already in use, a second one is built cold (≤ 150 ms), and a new hidden one is prepared in the next idle time.

### 5.4 Contracts

- **The schemas.** JSON Schemas in `contracts/` are the source of truth for three things: the engine protocol, the webview bridge messages and the config.
- **Generated code.** TypeScript and Python types are generated from them. Rust uses serde types, and a test checks them against the schema.
- **Keeping them in sync.** CI fails when generated files are stale, or when a bridge command exists on only one side.

### 5.5 Main flows

**Note load:**
1. Python scans the field strings for the first supported `[sound:]` reference. This is pure, and takes microseconds per field.
2. It injects the bootstrap.
3. The page mounts the controls.

No engine call and no disk I/O happen at this point. Probing and analysis start only when needed: on graph, on opening a menu that shows metadata, on an edit, or with `show_graph_by_default`. The one exception runs off the main thread: for a note already in the collection, the persistent undo worker reads what each audio field can undo and redo (three indexed queries; media hashes only for notes with history) and sends it to the page, which enables Undo as the original did at load (F-HIS-02), and Redo (C60).

**Edit:**
1. Click; the UI disables the controls (F-OPS-22).
2. The bridge sends the command; Python validates it and builds the job.
3. The engine runs `render` into a temp directory.
4. Python adds the file to media and updates the one field and the history, all on the main thread, ≤ 4 ms.
5. The UI plays the new file after the edit (F-PLY-03) and redraws the graph if one is shown.

**Batch, triggers, export:** the same jobs on the background lane, with progress events, Cancel, conflict checks and one merged undo entry.

## 6. Configuration, data and migration

- **Config.** The keys, defaults and ranges are in BEHAVIOR.md § Config keys. `_config_version` says which form a saved one has; an older one gets the defaults it lacks and the steps of `settings.py`.
- **Importing from the original (D14).**
  - At first start, v2 looks for an installed original: any folder in `addons21/` whose package is `anki_audio_quick_editor`.
  - If it finds one, a one-time prompt offers to import:
    - its `meta.json` config;
    - its `user_files/persistent_undo.sqlite3`, copied (the schema is the same);
    - its trigger state.

    The import keeps all of v2's defaults where the original has no value.
  - Then it offers to turn the original off through Anki's add-on manager.
  - Nothing is deleted.
- **Storage under `<addon>/user_files/`**, which Anki keeps across updates: the persistent undo database, the engine, the support reports, and the record of what the triggers have done (the original lost it with every update, and its rules then worked on all files again). Logs and pause artifacts stay where the original put them. Artifacts are cleaned up per C3.

## 7. Distribution and engine install

**`.ankiaddon` (≤ 2 MB):**
- the Python package;
- the web bundles;
- the locales;
- `engine.lock.json`: the engine version and, per target, the URL, size and sha256.

**Engine pack, one per target:** `snappy-engine-<ver>-<target>.zip`, containing:
- the binary;
- any shared libraries;
- the models;
- `manifest.json` with a sha256 per file;
- `LICENSES/` with every third-party license, plus the exact source versions and build scripts. This meets the GPL and LGPL source obligations of FFmpeg, LAME and Praat.

The packs are published on GitHub Releases as `engine-v<ver>`.

**Installing (F-RUN-01 replacement):**
1. After Anki goes idle, a background thread downloads the pack: system proxy honored, resumable with HTTP Range, retries with backoff.
2. It checks the sha256 of the zip and of every file.
3. It extracts into a temporary folder and renames that to `user_files/engine/<ver>-<target>/`.
4. It sets the executable bit. macOS's quarantine attribute needs no removing: only browsers and the like set it, Python does not.
5. It starts the engine, which says its version and protocol.

While the engine is missing:
- Open editors show "Downloading audio engine… NN%".
- Playback works.
- Edit and graph buttons are disabled, with that reason in their tooltip.

Older engine versions are deleted after the new one has started and said so: the add-on uses no engine but its own version's, so an older one is of no use to it either way.

**Diagnostics:**
- "Repair engine" checks the installed files again and downloads again if needed.
- "Install engine from file…" accepts a pack the user downloaded in a browser, verified against `engine.lock.json`.

**Release pipeline:**
- Tag `v*`: CI builds and tests everything, then publishes the `.ankiaddon`, plus engine packs if the engine version changed, with the source archives of the linked LGPL and GPL libraries beside them.
- Release notes list the checksums.
- AnkiWeb upload is manual (D15).

## 8. Testing

### 8.1 Layers

| Layer | Tooling | Runs on |
|---|---|---|
| Engine units: plans, intervals, codec policy, protocol | `cargo test` | every push, 3 OS |
| Engine over stdio: each method on the corpus | `cargo test --test stdio` | every push, 3 OS (Linux only before M9) |
| Python pure logic | `pytest` without Anki | every push, 3 OS |
| UI logic and DOM | `vitest` + jsdom | every push, 3 OS |
| Acceptance: the 200 ported scenarios in real Anki | `pytest` + Anki, `xvfb-run` on Linux CI | every push; Linux from M0, all OS from M9 |
| Differential old vs new (§8.3) | `scripts/dev.py diff` | when engine or operations change; nightly |
| Speed (§4) | `scripts/dev.py perf` | every push on Linux, 3× slack; strict on the reference machine |
| Speed and memory against the last release (§8.4, suite 19) | `scripts/dev.py speed` | nightly, every system |
| Extra suites (§8.4) | see the table | see the table |

**Static checks:** ruff, pyright, tsc, eslint, clippy, rustfmt, and a schema/codegen freshness check, on every push.

### 8.2 CI matrix

| Dimension | Values |
|---|---|
| Systems | ubuntu-24.04, windows-latest, macos-15 (arm64; GitHub no longer has macos-14), macos-15-intel (x86_64) |
| Before a release also | windows-2022, close to Windows 10 (`windows.yml`); the engine in Fedora, Arch, openSUSE, Gentoo and an older Debian, and on a simulated processor of 2008 (`systems.yml`, `scripts/elsewhere.py`) |
| Each week also | Anki with the Python and Qt of Fedora, Arch and openSUSE, and all that guards notes and files (`systems.yml`); it holds up no release, but has to have run before 1.0.0 |
| Anki versions (§8.4 #14) | 25.09 (the minimum), latest stable, latest beta; installed with pip as `aqt[qt6]` |

Pushes run Linux on all Anki versions, plus the other systems on latest stable. The full matrix runs at night (`nightly.yml`) and before a release, once the push's own runs are green (at night: once they have ended, so that one red part hides nothing), and only what of it that commit has not run yet. What only the full matrix has keeps its green result from an older commit when nothing but test files has changed since, for it is the same add-on then (owner, 2027-01-02); a changed helper of the tests is no such file. After a change to what saves notes, the scenarios that guard them run first on a slow Linux and a slow Windows (`one.yml`, `slow`), in five parts each, and the full matrix once those are green.

- **One run for each system** (`linux.yml`, `windows.yml`, `mac-intel.yml`, `mac-apple.yml`), and one for each Mac job: none waits for another. The scenarios are shared out by their measured time (`--part`): three jobs on Linux, four on Windows, four on the Intel Mac (GitHub gives us five Macs and twenty machines at a time). After each run, `pipeline.yml` (`scripts/pipeline.py`) does what comes next: it starts a run again that got no machine from GitHub (never one that really failed), starts the full matrix, or the release. Once all have ended, its summary says which job ended last and why, and which part took much longer than its sisters (`scripts/balance.py`): no fault, but a hint to share out anew.
- **Windows tests with the Qt that Anki's own installer brings**, which most users have, the other systems with the newest that fits.
- **The engine is built once** for the same sources (`.github/engine-key.sh`) and kept only when its tests passed; `weekly.yml` builds each one anew. Its own tests run beside the scenarios, not before them. When it has to be built, the Rust libraries come from a cache that only main writes.
- **What a job installs is kept, too** (`.github/actions/tools`): Python with Anki, the pages' tools, and Linux's display packages, for a week at most, so that a new Anki is not missed.
- **A change of documentation only** starts nothing but `documentation.yml`.
- **`away.yml` is for weeks in which nobody works on the add-on** (on only while the repository's variable `NIGHTS_AWAY` is `on`): each night the next beta's branch too, 80 more random users per system and branch, half of them on a slow computer, and the scenarios that failed only now and then, 40 times each. `scripts/nights.py` sums up what failed in the last days, where and with which seeds.
- **`weekly.yml` lists the slow and the weak scenarios** of the last runs (`scripts/test_history.py`): each job writes down how long every scenario took and whether it failed.
- **A release tests nothing again:** `release.yml` publishes the engines that the green runs of the tagged commit have built.
- **Scenarios that are new or changed** run ten times on Linux and on the Intel Mac (`dev.py test-new`), in jobs of their own. One that fails runs ten times more in the same job, with a log of the page's events; the job stays red, but says whether it fails always, sometimes, or did so once.

**Experimental releases** (`experimental.yml`, by hand, only from main, or from `recognition` for the version after the next) are for developers and testers who want a change before the next beta. They wait only for the checks, the unit tests, a real installation, and every scenario that guards notes, cards and sound files (`tests/e2e/data-safety.txt`), on each system they are for: Linux, and a Mac and Windows if asked for (`systems`); no other system gets an engine. If Linux' and Windows' own runs are green already for exactly that commit, their word and their engines are taken instead, for they run all of that and more. All other tests start afterwards. Each has a number of its own (`1.0.0b3.dev1`), an engine of its own, a warning at the top, and the list of all changes since the last version, with the new ones marked; without that list there is no release. Nobody is offered one by an update.

### 8.3 Differential testing against our last release

Nothing changes silently (owner, 2027-01-01). `scripts/dev.py diff` runs the last release, its add-on and its engine as users have them, beside this version: every operation with its settings, hums and graphs, on every recording. Files must be the same byte by byte, and so must the numbers and errors that the engine answers. Each difference stops a release until the owner has heard or seen it and said yes: it is then in `tests/diff/changes.toml`.

**Two points to compare with.** The last release finds a sudden change. Many small ones, each approved, can still add up: `--against` compares with a fixed version and goes through all approvals since. That version is the first finished one, and only the owner moves it on. Older ones stay usable.

**Corpus:** `tests/corpus/manifest.json` lists every clip with its source, license and sha256. A few real recordings live in the repo; `tests/corpus/build.py` makes every other clip from them with our FFmpeg, so nothing large is stored. It covers:
- every extension of F-FLD-01, and video containers with audio;
- mono and stereo, 8–48 kHz, 16- and 24-bit, 0.1 s to 10 min;
- silent, clipped, noisy, music under speech, tonal languages;
- corrupt and truncated files; names with Unicode, `]`, spaces and HTML entities.

**Stored results.** The engine's own tests hold what the models, Praat and the filters must give, made by the `make_*_goldens` scripts beside them, some with the original add-on's programs. They change only with the owner's yes.

| Output | Must match |
|---|---|
| Neural operations | Residual ≤ −80 dBFS against the stored sound. |
| Praat analyses | Pitch and intensity equal within 1e-9 relative to parselmouth 0.4.7 on the same platform (Praat's own results differ between platforms where the compiler fuses multiply-adds). |

### 8.4 Extra suites

| # | Suite | Definition | Cadence |
|---|---|---|---|
| 1 | Differences | §8.3: every sound and graph beside the last release | every push, before a release |
| 2 | Speed | One test per limit P1–P12 | every push |
| 3 | Memory leaks | 500 card switches and 200 edits; RSS and JS heap growth ≤ 5 MB | nightly |
| 4 | Races | Fast card switching (held arrow key), clicks during processing, two quick edits, closing the editor mid-edit, editing during batch | every push |
| 5 | Engine failures | Crash mid-job (kill -9), hang (timeout), missing or corrupt binary or model, protocol version mismatch, full disk | every push |
| 6 | Fuzzing | `cargo-fuzz` on the protocol parser and on decoding corrupt media | nightly, 10 min per target |
| 7 | Screenshots | Every UI state in light and dark mode, compared with approved images (per OS, small pixel tolerance) | every push |
| 8 | Languages | All 7 locales: no missing keys, no clipped or overflowing text at the default width, RTL detection | every push |
| 9 | Upgrade | Import from the original: config of every past version, presets, triggers, undo DB, trigger state | every push |
| 10 | Install lifecycle | Fresh install, update over an older version, uninstall (Windows file locks), engine download, resume, bad checksum, install from file | nightly |
| 11 | Network failures | Share and download against a local fake server: timeout, 500, slow, cut off, proxy | every push |
| 12 | Keyboard only | Every command reachable and usable without a mouse | every push |
| 13 | Mutation | `cargo-mutants` (engine ops and plans), `mutmut` (Python pure modules), `stryker` (UI state logic); surviving mutants block a release | weekly |
| 14 | Anki matrix | Acceptance on 25.09, latest stable and latest beta | nightly |
| 15 | Slow computer | What guards notes, cards and files, and random users, while pages, Anki, the engine, sounds and the disk stall at random (`tests/e2e/slow.py`, repeatable by a seed); a red one is looked into, but holds up no release | nightly |
| 16 | Long working day | One Anki for three hours: random users in window after window (`tests/e2e/test_long_day.py`). At the end no more memory, open files, threads, processes, objects of the add-on or files left over than in the morning, and opening a note and an edit take no longer; holds up no release | nightly |
| 17 | Other add-ons | What guards notes, cards and files, while another popular add-on that changes the editor runs in the same Anki (`tests/other-add-ons.toml`: checked packages, on GitHub only, without network or keys); holds up no release | nightly, once for each commit |
| 18 | Typing beside edits | Real keys in the new editor, at random speeds, while sounds are edited: every letter is stored, in its place (`tests/e2e/test_typing.py`, repeatable by a seed) | every push; nightly on a slow computer with other keys |
| 19 | Speed and memory since the last release | The last release and this commit measured in turn on the same computer, on every system (`scripts/speed.py`). Red is what took clearly longer, or clearly more memory, in every round; no fixed limit, as GitHub's computers differ from hour to hour. It holds up no release | nightly, once for each commit |
| 20 | Full disk | Anki's whole profile on a small disk that is really full: note, files and history stay as they were, the user reads why, and what Anki could not store is stored once there is room, but never over a change made elsewhere (`tests/e2e/test_full_disk.py`, Linux only) | nightly |

### 8.5 How a feature is built

Test first, with `/tdd`:
1. Port the acceptance scenario, or write the unit test, and watch it fail.
2. Implement until it passes.
3. Refactor.
4. Add the differential and speed checks the feature touches.

A feature is done when:
- its scenarios pass on Linux;
- its numbers in BEHAVIOR.md are covered by tests;
- the limits hold;
- ACCEPTANCE.md lists its scenarios (`scripts/dev.py acceptance`).

## 10. Repository layout and tooling

```
engine/                Rust workspace
  crates/protocol      serde types for contracts/engine.schema.json
  crates/media         FFmpeg bindings: probe, decode, filter graphs, encode
  crates/praat         Praat static library and shim
  crates/neural        DeepFilterNet, RNNoise, sherpa-onnx, DPDFNet
  crates/ops           operations, codec policy, pause pipeline, pitch hum, export, svg
  crates/engine        the binary: stdio server, scheduler, caches
  third_party/         pinned source archives (sha256) and their build scripts
addon/snappy_audio_editor/   the Python package Anki loads
ui/                    TypeScript: src/editor, src/dialogs, src/shared
contracts/             JSON Schemas and code generators
tests/                 unit/, e2e/ (real Anki), perf/, corpus/, diff/, upgrade/
scripts/dev.py         the one task runner: setup, build, check, test-e2e, perf, diff, fuzz, acceptance, architecture, pack-engine, pack-addon
docs/spec/             this specification
.github/workflows/     linux.yml, windows.yml, mac-*.yml (push), pipeline.yml (what comes next), nightly.yml, weekly.yml, release.yml, one.yml (one scenario, many times, by hand; the slow computer and the long working day at night)
```

- **Local Anki for e2e:** `.venv-tests/venv`, with Anki 26.11; its Qt is in [KNOWLEDGE.md](KNOWLEDGE.md). CI installs each Anki version with pip.
- **Reference worktree of the original:** `git worktree add --detach .worktrees/main original-1.9`. `.worktrees/` is ignored.

## 11. Risks, and when to ask the owner

| # | Risk | Plan |
|---|---|---|
| R1 | Building static FFmpeg, Praat and sherpa-onnx for Windows and macOS is the hardest build work. | Canary jobs from M0. Fallback: ship the shared libraries inside the engine pack. This changes nothing for users. |
| R2 | P3 (≤ 40 ms edit) depends on how quickly Anki saves the note and updates one field. | Measured in M0. If Anki itself is the bottleneck, report the numbers and ask. |
| R3 | P6 (≤ 20 ms Play) depends on how fast Chromium's `<audio>` element starts. | Prepare the element in advance (§5.3); measured in M0. |
| R4 | A neural tool did more than run its model (resampling, chunking, gain). | Read each tool's source at the start of M3 and match it exactly. The goldens prove it. |
| R5 | The original tools' licenses (DPDFNet model license, onnxruntime static linking). | Checked at the start of M3. If any can't be redistributed in a pack, ask the owner. |
| R6 | The engine pack is ~100 MB per platform. | Same scale as the original's 155 MB. Downloaded once and kept across add-on updates in `user_files/`. |
| R7 | The webview lacks codecs for some formats (no AAC in some Qt builds). | The original's recovery (F-PLY-05) is kept and tested. |

**Always ask the owner before:**
- relaxing a limit in §4;
- changing anything a user can see beyond BEHAVIOR.md;
- dropping a test scenario;
- changing a decision in §2.
