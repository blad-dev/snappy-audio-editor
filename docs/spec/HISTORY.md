# History

How the add-on came to be what it is. Nothing here is a rule for today: that is in [SPEC.md](SPEC.md), [BEHAVIOR.md](BEHAVIOR.md) and [limits.toml](../limits.toml).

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
- Then the parity review against the inventory of the original (now in BEHAVIOR.md), the owner's hands-on feedback and fixes, and the release.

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

## What was otherwise before

Sentences about the original, and about our own earlier state, that stood beside today's behavior until 2027-01-01, when the inventory of the original and the list of agreed changes became [BEHAVIOR.md](BEHAVIOR.md). By number; what holds now stands there.

- **C1:** The unused `enabled` config key is dropped.
- **C2:** Correct internal names: `chorusing-back` and `chorusing-forward`. In the original, `chorusing-next` means Back. No visible change: the original's labels and icons were already right.
- **C5:** `ffmpeg_path` is dropped, because FFmpeg is inside the engine. "Show ffmpeg commands" stays and shows
- **C6:** The links of D13. The managed runtime (F-RUN-01) becomes the engine pack of §7. The fallback analyzer and its warning disappear (D7).
- **C7:** as .ogg already did. The original asked libopus for the source's rate, which Opus can't encode at 44.1 kHz, so such files could not be edited.
- **C8:** Persistent undo keeps the original's schema: a … Batch, triggers, reviewer and export keep the first file until their milestones decide. … fields with one file look as before
- **C9:** (the original: at the selection's start) … (the original: at 25 ms per pixel, about 15 s) … which the original's latest version leaves out … as the original did (owner, 2026-12-22)
- **C10:** The original asked the encoder for 768 or 353 kbit/s, which Vorbis and Opus refuse, so both failed on them.
- **C11:** Clips the original failed on or shortened now work: MP3 … (96 kHz or 5.1 sources could not be converted)
- **C12:** A new card at the end of Settings → General … The original worked on one after another.
- **C13:** Unlike the original, the text of
- **C14:** A further button … Settings taken over from the original get the button if they show one of the two delete buttons.
- **C15:** "Like Anki", as the original does, or
- **C16:** Unlike the original: an error
- **C23:** as in the original. Its line
- **C24:** as it did the one; their files stay in the media folder, as in the original.
- **C25:** The original dropped the changes silently.
- **C41:** The language still waits for Anki's next start (C15).
- **C46:** The original saved it.
- **C48:** The original starts on the first field, whose content, often the headword, is then lost under the audio.
- **C49:** In the original "Faster" was applied once more after each click, and Undo was empty.
- **C51:** Presets and rules that use a function only the original has (De-reverb, since its 1.9.0rc4) stay there
- **C54:** everything in it, as in the original. … The original allowed it.
- **C56:** New defaults: the graph … is off (the original: on) … the original has it off.
- **C59:** and a cut of an Ogg Vorbis file with all its sound on one Ogg page is no longer 128 samples early and short. So these files differ from the original's on purpose.
- **C60:** The original forgets it, and its Redo passes over a version after such an Undo.
- **C61:** Praat's own MP3 reader drops 625 samples of every file, an estimate of its authors, whatever the file's header says of its lead-in. So the original's graph lies 34 to 66 ms after the sound in a file with a header (37 at 44.1 kHz) and 14 to 28 ms before it in one without, and a border set by eye sat that far off. FFmpeg decodes MP3s for Praat now … In every other format the graph already lay on the sound.
- **C62:** In the original, and here until now, our Undo and Redo were empty after it. Now the file
- **C64:** the original kept only a to z (`audio__aqe_….wav`) … stay as they were
- **C65:** the original adds the note with the old sound
- **C68:** The original waited 20 minutes for its slowest tools; that stays the limit for
- **C69:** The original's function of version 2.0, after the inventory. Its three filters … the original writes it again
- **C70:** The original, and here until now, kept a history only for notes in the collection, so after Add the sound could not be taken back any more. Now the edits
- **C71:** (`selection`, as the original)
- **C72:** Now the original of each … In the original, and here until now, Undo ended at the first file that was gone.
- **C73:** as in the original. So Undo was empty once the fields of the note type had another order, or one was put in front, and once Anki's folder was moved or a profile renamed. Now, when
- **C74:** In the original, and here until now, an Undo or a typed text could be lost that way. Now the add-on
- **C79:** The original's function of version 2.0: Bandit v2 … It was checked against the original's own result.
- **C81:** The original's function of version 2.0 with other methods: DeepFilterNet3 … LocalVQE is not here: measured, it takes a voice in a strong echo for noise; nor is Cathar, a program of its own. … the original's mix is not needed for that
- **F-ENT-01:** Startup order. On `main_window_did_init`, the add-on runs these steps in order: 1. Config migration: deep-merge the defaults and stamp `_config_version`. 2. File logging. 3. Diagnostics. 4. Log level. 5. Engine/runtime check. 6. Editor integration. 7. Browser integration. 8. Reviewer integration. 9. Trigger integration. 10. Tools menu. Each step is wrapped so that a crash is recorded in diagnostics and the remaining steps still run (`__init__.py`).
- **F-ENT-05:** - Both first wait for the Browser editor's `saveNow`: retry every 50 ms, up to 100 times.
- **F-ENT-08:** No global shortcuts. Keyboard handling exists only inside the graph (F-GRA).
- **F-FLD-02:** Only the first reference counts. Only the first supported reference is edited and replaced; unsupported references before it are skipped. If no reference has a supported extension, the field gets no controls. v2 lets the user pick any supported file instead (SPEC C8).
- **F-TB-01:** play, analyze (Graph), chorusing back/forward, show-file (Folder), share, preset, reduce-size, remove-pauses, denoise, slower, faster, delete-selection, delete-rest, undo, redo, settings.
- **F-TB-02:** convert, pitch-hum, volume-down, volume-up, and the Record / Play yours panel.
- **F-TB-14:** A split button with algorithm Standard / RNNoise / DPDFNet / Spleeter and the DPDFNet aggressiveness (with plain names: SPEC C28). It dispatches denoise-standard, rnnoise, dpdfnet or voice-only.
- **F-TB-18:** v2 has a third, Copy Region: the selection as a further file (SPEC C14), with an arrow beside it for another field (SPEC C18).
- **v2's own buttons.:** - v2's own buttons. Same Loudness (SPEC C17) and Copy to field (SPEC C18).
- **F-TB-20:** The editor controls refresh after Save (v2: in everything that is open, see C41).
- **F-TB-21:** It needs a drawn graph.
- **F-TB-25:** v2's own (owner, 2026-12-26 and 27).
- **F-TB-26:** v2's own. Our editor
- **F-SPL:** These rules are in `original-1.9:EDITOR_MODIFICATION_BUTTON_BEHAVIOR_RULES.md`. Port that document's per-command rules as tests.
- **F-GRA-01:** - an analyzer warning
- **F-GRA-02:** In v2 its voice starts where the clip's does, and it can be dragged sideways or moved with Alt and an arrow key (SPEC C23). Earlier attempts stay, drawn faintly (SPEC C24).
- **F-GRA-04:** (C9; the original stops at 25 ms per pixel)
- **F-CHO-03:** - In the original, the internal command `chorusing-next` means Back and `chorusing-previous` means Forward. The visible labels and icons are correct.
- **F-CHO-04:** (`chorusing_pause_seconds` is read but never used.)
- **F-REC-01:** - Recording needs a drawn graph. - It stops target playback, clears the old overlay, shows the countdown overlay, then records.
- **F-OPS-01:** `<ascii-safe-stem>__aqe_<YYYYmmdd_HHMMSS_ffffff>_<8hex><ext>`, at most 120 characters.
- **F-OPS-04:** opus/webm: libopus (also oga; v2 keeps libvorbis for a Vorbis source in oga/webm, SPEC C7).
- **F-OPS-10:** - Files: `audio_pause_*.py`, `audio_pipeline.py`.
- **F-OPS-11:** See change C3.
- **F-OPS-15:** The original's click at both ends of the result, and the up to 23 ms missing at its end, are not taken over.
- **F-OPS-15a:** (Bandit v2; the original's 2.0). 48 kHz mono → the speech stem → encode. SPEC C79.
- **F-OPS-18:** - File: `audio_size_reduction.py`.
- **F-OPS-23:** - MEDIA-001/002 - RUNTIME-001–003 - AUDIO-001 - FILE-001 - SHARE-001 - PLAYBACK-001/002 - GRAPH-001 - RECORDING-001 - UNDO-001 - BATCH-001 - SETTINGS-001 - FRONTEND-001/002/999
- **F-HIS-01:** The history resets when the source file or its mtime changes.
- **F-HIS-02:** v2 passes over files that are gone, and Check Media leaves the original and the last versions (C72). v2's history follows a sound into another field and out of a moved folder (C73).
- **F-BAT-01:** graph, convert, reduce_size, denoise, remove_pauses, slower, faster, volume_down, volume_up, preset.
- **F-BAT-03:** denoise algorithm plus DPDFNet aggressiveness, size-reduction level and caps.
- **F-EXP-05:** (owner, 2026-12-22; the original stopped)
- **F-PRE-01:** convert, denoise, remove_pauses, slower, faster, volume_down, volume_up. reduce_size is not a step.
- **F-SET-01:** Tabs General, Presets, Triggers, Diagnostics & About. Footer: Reset Defaults (with confirmation), Cancel, Save. Save validates
- **F-SET-02:** The per-button fields are listed in [§ Config keys](#config-keys). - Animated GIF demos for
- **F-SET-03:** add, move up/down, remove
- **F-SET-05:** show ffmpeg commands, ffmpeg path (see C5). … - Install/Repair Runtime
- **F-RUN-01:** Managed runtime. A checksum-verified download per platform, with an installer dialog that shows progress and has Cancel, plus Repair. v2 replaces this with the engine pack ([SPEC.md §7](SPEC.md#7-distribution-and-engine-install)).
- **F-RUN-02:** - A faulthandler crash log. - A session marker that detects a dirty exit. - Process exception hooks.
- **F-RUN-03:** - the latest denoise, RNNoise, Spleeter and pause incidents with the commands they tried
- **F-RUN-04:** Checks every audio tool and model.
- **F-UX-01:** (SPEC C15)
- **F-UX-04:** This comes from fix 6e15a85 and the e2e test `test_editor_closed_during_work_workflow`, both only on the `linux-support` branch.
- **Config keys:** (the table of the original's keys: `git show original-1.9:addon/anki_audio_quick_editor/config.json`)
