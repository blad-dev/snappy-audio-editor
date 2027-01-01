# History

How the add-on came to be what it is. Nothing here is a rule for today: that is in [SPEC.md](SPEC.md), [FEATURES.md](FEATURES.md) and [limits.toml](../limits.toml).

## Milestones of the rewrite (2026-12)

Every milestone ends with its acceptance scenarios passing on Linux, every limit it touches holding, and CI green.

#### M0: Prototype that measures the limits

- Repository skeleton, contracts and `scripts/dev.py`.
- An engine with static FFmpeg on Linux: `probe` and `render(speed)`.
- `engine_client` with restart.
- Editor core: mounting, toolbar with Play and Faster, status.
- An empty dialog host.
- The perf harness, which measures P1, P2, P3 (Faster), P6, P7, P8, P9, P10 (empty dialog), P11 and P12.
- CI: static checks and unit tests on 3 OS, a Linux engine build, Linux e2e.
- Non-blocking jobs that try FFmpeg static builds on Windows and macOS early.

**Exit:** every measured limit holds on the reference machine, or the owner has decided about the ones that don't.

#### M1: Editor edits and history

- Every simple edit, plus convert, compress, share and folder.
- Split buttons and quick settings.
- Undo, redo and persistent undo.
- Playback, repeat, play after edit and the busy rules.
- F-FLD, F-TB, F-SPL, F-PLY, F-OPS-01..09, F-OPS-17..18, F-OPS-22..23, F-HIS, F-STA.

#### M2: Graph

- Praat in the engine.
- Graph, zoom, cursor and selection, region delete and keep, region loops, marker shift, graph by default, language contours.
- F-GRA, F-OPS-21, F-TB-07, F-TB-18. P5.

#### M3: Neural operations

- DeepFilterNet, RNNoise, DPDFNet and Spleeter.
- Silencedetect and Silero pause removal with preprocessing and artifacts.
- Pitch hum (both modes).
- F-OPS-10..16, F-OPS-19..20. P4.

#### M4: Recording and chorusing

- F-REC, F-CHO, F-TB-21..24, F-GRA-02.

#### M5: Presets, triggers, Batch and Export

- F-PRE, F-TRG, F-BAT, F-EXP, F-ENT-05.

#### M6: Reviewer

- F-REV, F-ENT-04, F-ENT-06, F-ENT-07.

#### M7: Settings and Diagnostics

- Dialog host with all views.
- Health check, support report and logs.
- F-SET, F-RUN-02..06, F-ENT-03. P10.
- From M1, moved here because they need this milestone: the toolbar's Settings button (F-TB-20, opens F-SET). The popovers' "See video" link (F-SPL-05) is already built: Anki itself opens plain `https` links in the browser, so it needs no bridge command.

#### M8: Migration, languages and packaging

- Import from the original (SPEC §6) and the 7 locales.
- Engine download, repair and install from file (SPEC §7).
- Release pipeline, and suites #9 and #10.

#### M9: Windows and macOS

- Engine builds for all targets.
- Acceptance and every suite on all OS and Anki versions.
- Then the parity review against FEATURES.md, the owner's hands-on feedback and fixes, and the release.

## Baseline measurements (2026-12-17)

What the original add-on costs on Linux, measured before v2. The speed limits in [limits.toml](../limits.toml) are set against these numbers.

### Setup

| Item | Value |
|---|---|
| Machine | Debian 13, Linux 6.12, AMD Ryzen 7 5800H (16 threads), 14 GB RAM |
| Anki | 26.11, Qt 6.11, Python 3.13.18; the test venv is `.venv-tests/venv` |
| Qt platform | `QT_QPA_PLATFORM=offscreen` |
| Clips | 3 s mono MP3 (sine tone), notes with one audio field |
| ffmpeg | the system `ffmpeg` / `ffprobe` 7.1.6 from Debian |
| Versions measured | "original" = tag `original-1.9` (1.9.0rc3); "linux-support" = branch `linux-support` (9798ffe) |

The measurement scripts are in [baseline/](baseline/). Each one is copied into `e2e/` of a worktree of the version being measured. Run them like this:

```bash
cd .worktrees/main   # git worktree add --detach .worktrees/main original-1.9
AQE_MEASURE_OUT=/tmp/out.json QT_QPA_PLATFORM=offscreen PYTHONPATH=../../docs/spec/baseline \
  ../../.venv-tests/venv/bin/python -m pytest e2e/test_zz_profile.py -p nodialog -q --randomly-seed=1
```

### Results

| Action | Original | linux-support | Anki alone |
|---|---|---|---|
| Page frozen per Browser card switch (heartbeat gaps > 4 ms, median) | 203 ms | 72 ms | 17 ms |
| Longest page freeze while switching cards | 428 ms | 66 ms | |
| Card switch until the controls are visible | 230 ms | 218 ms (includes a 120 ms debounce) | |
| Opening an editor until Anki's fields exist | 700–880 ms | 510–760 ms | same; this is Anki's own cost |
| Opening an editor until the controls exist | 740–930 ms | 690–950 ms | |
| Graph: click until drawn | 210–320 ms | 220–265 ms | |
| "Faster": click until the field holds the new file | 411–418 ms | 395–433 ms | |
| Add-on import at startup | 11.5 ms | | |
| Empty AnkiWebView dialog until its DOM is ready | | | 230 ms first, then 95 ms |
| Qt widget dialog with 300 controls built from Python | | | 120 ms |

Earlier numbers on the `linux-support` branch, from its commit messages:
- Every card switch re-ran the 714 KB editor bundle (141 → 64 ms).
- WeakMap-heavy transpiled output caused garbage-collection pauses of up to 735 ms (fixed to 39 ms by targeting Chromium 90).
- About 20 tooltips were set up per card (64 → 54 ms).
- Memory grew to 147 MB over 54 card switches (fixed to 18 MB).

### Original and v2 on GitHub's computers (2026-12-31)

Median of three rounds in turn on the same computer, in ms, with Anki 26.11 and a real window: the original (`original-1.9`), then v2 (beta 3's state). Again with `baseline/all_systems.py`, which `one.yml` ran once for each system. GitHub's computers differ from hour to hour, so compare within a column pair only.

| Original → v2 | Linux | Windows | Apple Mac | Intel Mac |
|---|---:|---:|---:|---:|
| A card is shown: longest page freeze beyond Anki's own | 166 → 1.0 | 208 → 1.1 | 105 → 0.4 | 211 → 0 |
| Play: click until it plays | 29 → 7.0 | 50 → 5.9 | 123 → 5.5 | 143 → 4.8 |
| Graph of 3 s: click until drawn | 173 → 30 | 214 → 31 | 295 → 52 | 473 → 46 |
| Faster, 3 s: click until the field has the new file | 965 → 48 | 416 → 75 | 411 → 41 | 543 → 73 |

### Where the time goes

Traced subprocesses during one editor session. Times are in ms from opening the editor.

```
   0  open editor
 914  controls ready, Graph clicked
 979  ffprobe duration                          85 ms
1137  graph shown
2640  click Faster
2665  ffprobe duration                          85 ms
2751  ffprobe stream metadata                   83 ms
2834  ffmpeg atrim+atempo → libmp3lame          97 ms
2932  ffprobe duration of the result            82 ms
3036  field updated                             (396 ms after the click)
3301  ffprobe duration of the new file          88 ms   (graph and metadata refresh)
```

- **Program startup dominates.** Debian's `ffprobe -version` alone takes 80 ms, because it loads 214 shared libraries. The real work of an edit, atempo plus MP3 encoding of 3 s, is about 10–15 ms. One "Faster" runs four tools one after another, which accounts for about 350 of its 410 ms.
- **The editor page is heavy.** It runs a 714 KB Svelte + bits-ui bundle; the settings bundle is 3.85 MB and the batch bundle 442 KB. Most of the per-card page freeze is building the Svelte toolbar.
- **The Python side is small.** cProfile measured about 32 ms per card switch on the main thread, including Anki's own note loading.
- **Linux is missing features.** RNNoise, DPDFNet, Spleeter and Silero don't work on Linux, because no runtime pack exists for it. Pause removal skips its denoise step there.

### Original runtime pack, for reference

The packs exist for macOS arm64/x86_64 and Windows x86_64 only. Each is about 155 MB zipped.

| Tool | Size |
|---|---|
| ffmpeg + ffprobe 8.1.1 | 63–204 MB each |
| deep-filter 0.5.6 | 27–30 MB |
| dpdfnet | 40–49 MB |
| onnxruntime 1.24.4 | 16–30 MB |
| rnnoise-cli (RNNoise 0.2) | 1.5 MB |
| sherpa-spleeter (sherpa-onnx 1.13.2) | 0.3–0.5 MB |
| silero-vad | 0.3–0.5 MB |
| Spleeter fp16 models | 2 × 19.7 MB |
| Silero model | 0.6 MB |

Pinned sources: `original-1.9:release_assets.lock.json` and `original-1.9:runtime_release.lock.json`.
