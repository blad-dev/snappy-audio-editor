# Knowledge for contributors

What you learn here is not obvious from the code. It is for people and their AI tools. State: January 2027.

Read [AGENTS.md](../../AGENTS.md) first. It has the layout, the commands and the working rules. [SPEC.md](SPEC.md) has the decisions and [BEHAVIOR.md](BEHAVIOR.md) what the add-on does ("C72"). This file does not repeat them.

Read only the section that you need:

| You are about to | Section |
|---|---|
| change anything a user sees, or a limit | 1 |
| touch notes, sound files, Undo or the new editor | 2.1, 2.2 |
| touch playback, windows or dialogs | 2.3, 2.4 |
| write or repair a test | 2.5, 4.1 |
| understand a red run | 4.2, 4.3 |
| propose another way to build something | 3 |
| measure or improve speed | 5 |
| look for something to do | 6, 7 |

## 1. Who decides what

- **The owner decides** what a user can see, the speed limits, dropping a test scenario, the decisions of SPEC §2, and what is published. The list is in AGENTS.md, "Ask the owner first".
- **The owner also reads every public text** before it is posted, such as a bug report to Anki or Qt in the project's name.
- **You decide** how to build it: code, internal structure, tests. Where the behaviour has a small open choice, take what is closest to the original add-on and say so in your pull request.
- **You are free to propose** a feature or an improvement. Ask before you build something large ([CONTRIBUTING.md](../../CONTRIBUTING.md)).

## 2. Traps in Anki, Qt and the browser

The Qt that an Anki brings its users (the scenarios run with the newest Qt that pip finds, which can be newer: Qt 6.12.1 with Anki 26.12b1; the Windows tests on GitHub take this one):

<!-- written by dev.py versions -->
| Anki | Python | Qt | Qt WebEngine |
|---|---|---|---|
| 25.9 | 3.13 | 6.9.1 | 6.8.2 |
| 26.11 | 3.13 | 6.11.2 | 6.11.2 |
| 26.12b1 | 3.13 | 6.11.2 | 6.11.2 |
<!-- until here -->

"Not reported" means: no report has been made upstream. Search again before you report, and show the fault **without** the add-on first. A first guess of "that is Anki's own fault" has been wrong before.

"New editor" means Anki's experimental Svelte editor, `aqt.editor.NewEditor`. The usual editor is called "classic" here.

### 2.1 Data loss

- **New editor writes one note's text into the next note** (26.11, 26.12b1). It happens when you switch notes within about 0.6 s on a busy computer. Cause: the page's 600 ms save timer writes to whatever note is current when it fires. We cannot fix it; README.md warns. Not reported.
- **New editor cannot store a note after one with more fields** (26.11, 26.12b1). The same timer leaves a field too many. The next note loses its text. No workaround. Not reported (an older relative is ankitects/anki 1959).
- **New editor stores two saves in the wrong order.** It sends a field's save and a tag's save side by side, and the server works on them in parallel. The tag is lost. We send saves one after another (`inTurn` in `ui/src/editor/svelte.ts`). Reported: <https://github.com/ankitects/anki/issues/6196>.
- **New editor reads the note anew after its own save** (26.11; 26.12b1 did not seem to after typing). Letters typed in that moment are lost and the caret jumps to the field's end. A pause of 0.7 s while typing is enough. Around our own saves, `holding()` in `svelte.ts` keeps the keys back. Anki's own saves stay as they are. Not reported.
- **An older reading of the note can land during a save** (seen with the add-on on a slow Mac; not shown without it). The field shows the change, the note lacks it. `settle()` in `svelte.ts` reads again, which ends older readings, and makes the change again.
- **Tags in the new editor** (26.11, gone in 26.12b1): a tag begun within 0.7 s after typing in a field is lost whole, and a click on a tag in that time does nothing. A tag ended while the page reads the note is stored, but the page does not have it; our save would remove it. So `retagged()` in `svelte.ts` reads once more. Not reported.
- **The page's old text can overwrite a change from outside** (sync, another window). Anki alone puts it right 0.6 s later. An edit of ours in that time would make it permanent. So Python tells the page what is stored right before it writes (`_stored_fields` in `new_editor.py`).
- **New editor, Add window** (26.11): any change in the collection removes what was typed in the last 0.6 s. No workaround. Not reported.
- **Classic editor, a new tag** (25.09, 26.12b1): 600 ms after a note is shown, the page stores the whole note although nobody typed. A tag that another operation added in that moment is overwritten. The same write can clear Anki's Redo after an Undo. Not reported.
- **Anki stores late.** The editor page saves up to 0.6 s after an edit. So Check Media can list the newest file as unused, and Delete Unused would then take it away. `media_check.py` takes such files off the list (C72).
- **A file is needed by more than one note.** Another note, an open Add window, or Undo can still need a file that this note has let go of. Whatever removes a sound asks `needed_files.py` (through `media_trash.move(..., used_stay=True)`), and so does Check Media. Four places had each asked half of it before.
- **A full disk:** Anki does not try a failed save again. We hold the change and store it later (C74). Not reported.
- **`col.media.trash_files` stops at the first missing name** and says nothing (25.09 to 26.12b1). `media_trash.py` moves one file at a time. Not reported.
- **Windows cannot move a file that Anki's media server still sends.** `media_trash.py` tries again.

### 2.2 Focus, caret and keys

- **`setFields` does not reach the field that has the caret.** The next key saves the old text back. So the file name is also changed in the focused input (`ui/src/editor/caret.ts`). This was the worst bug an early review found. Not reported; it is rather a limit to document.
- **`setFields` of the editor page changed its arguments in Anki 26.08.** The old form writes single letters into the fields, without any error. See `editor_fields.py`. Not reported.
- **Anki's progress window takes the focus** while a slow field is stored. See AGENTS.md, "Environment".
- **New editor, Edit Current** (26.11, 26.12b1): after each reading of the note the focus jumps to the first field (26.11 reads after each save: 14 of 14 rounds without any add-on; 26.12b1 only after our edits). For up to 90 ms no field has it, and a letter typed then is lost (1 of 50 runs beside an edit of ours on 26.12b1). No workaround. Not reported.
- **New editor works differently** (C39). The page owns the note. Python has no `editor.note`. `editor_will_load_note` never fires, and `editor_did_load_note` not in Add. `gui_hooks.webview_will_set_content` does not come either. So `new_editor.py` puts our script in when the editor has started. Not reported.
- **New editor may keep the old note type** after it was changed in another window (read in the page's code, not shown without the add-on). We compare the type ourselves.
- **Anki's add-on list is application-modal** (25.09 to 26.12b1). A window opened from its Config button is frozen. `dialog_host.py` chooses the modality itself. Not reported.
- **Cyrillic keyboard layout on Windows:** `latin_key` in `shortcuts.py` maps the keys. Its unit tests run everywhere; check it on a real Windows if you can.

### 2.3 Playback

- **Chromium can forget to say that a sound ended** (seen on busy Intel Macs with a plain `<audio>`). It can also pause by itself 10 to 75 ms after `play()`, or skip blocks of 128 samples. About 1 pass in 11,500 had no `ended`. We look at `audio.ended` after a `pause` (`onPaused` in `playback.ts` and `recording.ts`). Not reported.
- **The media element's own seek is not exact:** up to 30 ms off in an MP3. A stop by the clock comes about 10 ms late. So a part is played from a WAV copy that ends where the part does (C59, `seekable.ts`).
- **Some Ogg files fail to seek** ("PTS is not defined") in Qt WebEngine 6.8.2 and 6.11.2. It is fixed in 6.140.1, so nothing to report. The WAV copy is needed while Anki 26.11 and older are supported.
- **Qt 6.12 loses the last 128 samples** of an Ogg Vorbis file that has all its sound on one Ogg page. FFmpeg 8 does the same. Users do not hear the last 3 ms; our cuts keep them (C59). Not reported.
- **Praat's MP3 reader** drops 625 samples (C61).
- **Praat believes a placeholder length in a WAV header** (written by programs that stream to a pipe) and asks for gigabytes of memory. `analysis.rs` checks it (`overstates_its_length`). Seen in Praat 6.1.38; a newer one was not tried. Not reported.
- **Linux with PipeWire:** the sound system can remember that a program named "Anki" is muted. Then the add-on is silent, while card sounds (played by mpv) are heard. Check the stored stream settings first when a user hears nothing.

### 2.4 Windows and web views

- **Qt gives every 256th page a broken script** when an add-on makes a new `QWebEngineScript` for each page (Qt 6.4.2 to 6.12.1). The new script gets the number of a shared one and replaces it. In Anki, that page has no bridge. The add-on must not make a script per page. The test code reuses one (`tests/e2e/page_scripts.py`, guarded by `tests/unit/test_page_scripts.py`). Reported: <https://qt-project.atlassian.net/browse/QTBUG-154224>.
- **A hidden window can stay the current OpenGL context** (Linux, Qt 6.11). When a page of Anki's is deleted, Qt aborts Anki. `dialog_host.py` `_stop_drawing` prevents it.
- **Two windows with pages closed at the same moment abort Qt 6.11.2** on X11. Fixed in Qt 6.12.1. This is Qt alone.
- **Closing all Anki windows at once** can show "wrapped C/C++ object of type QWidget has been deleted" (25.09 to 26.12b1). It happens without any add-on. No text is lost. Not reported.
- **PyQt keeps Python's lock** while Qt looks for microphones the first time (about 300 ms; the window stands still even from a worker thread). `recording.py` `warm_up` calls Qt through ctypes. Not reported.
- **CSS `zoom` changes what `getBoundingClientRect` means** between Chromium 122 and newer (`ui/src/editor/size.ts`; in tests `PAGE_BOX` in `tests/e2e/helpers.py`).

### 2.5 Testing

- **Offscreen Qt treats every window as active.** GitHub's Linux has a bare X server with no window manager. Focus and OpenGL faults show only there. Reproduce them under xvfb or a bare Xwayland. Such a run found a real crash that offscreen never showed.
- **A test that needs the caret calls `activate(editor)`** first (`editor_helpers.py`). Qt aborts on a `QTest` key event when no widget has the focus.
- **Offscreen Qt with real `<audio>` crashes now and then.** See AGENTS.md (`--disable-gpu`).
- **macOS:** tests do not run Qt's event loop, so nothing frees drawing memory, and after about 100 tests the process died. `tests/e2e/conftest.py` gives each test its own autorelease pool.
- **macOS asks "find devices on local networks?"** when a test server looks up the computer's name. The box covers the window and pointer tests fail. Use `QuietServer` in `tests/fake_server.py`.
- **Windows** can lose the first mouse move into a window that has just opened.
- **`processEvents()` does not run `deleteLater`.** Closed windows and pages pile up (each page is a process of about 100 MB). Send the deferred-delete events yourself in loops.
- **Modal dialogs fail a test** instead of blocking it (`conftest.py`). To answer one, replace its `exec` with a stand-in that clicks its real button.

## 3. Ways we tried and gave up

Please do not bring these back without new facts.

- **Playing a selection by seeking and stopping on the clock.** Off by up to 30 ms. A learner must hear exactly what will be cut (C59).
- **Letting the old sound play on while a new selection is dragged.** A real drag pauses the sound on purpose.
- **Catching Ctrl+Z ourselves.** It would hide Anki's Undo. Our history follows Anki's instead (C62).
- **Repairing a late reading by saving the page over the note.** Our triggers write to the note right after an edit; that write would be lost.
- **Waiting for the page's `loading` before a save, against the lost tag.** Anki's own reading does not go through it, and another test broke.
- **A first pitch pass from 75 Hz for "Auto".** It failed badly for deep voices. It now starts at 60 Hz. Wrong or missing frames: General 24.4 %, Auto 7.7 %, best range by hand 6.1 % (C77).
- **Check Media: only a warning, or copies outside the media folder.** A warning protects nothing. Copies double the space and are not synced (C72).
- **One program start per operation** (D1). A system `ffmpeg` can need 80 ms just to start.
- **Making the graph faster by leaving parts out.** Without almost everything, a frame still cost 2.8 ms, and most of the saving came back as waiting for the frame. CSS `contain` did not help either.
- **All Anki versions in one Mac job.** The full set would have taken 76 minutes instead of 50.
- **Faster but weaker testing:** green by repeating, only the "affected" tests, longer limits, fewer systems, two Ankis at once on one GitHub machine (it disturbs timing). Each makes the tests find less.

## 4. How the tests are built, and why

### 4.1 Lessons

- **Test what the user does at the same time.** About 1,500 tests missed 17 bugs, because edits were simulated and nobody typed meanwhile. Reading for "typing, another window, another profile, deleted files" found them. Read again with fresh eyes before a release: one such review found three ways to lose a sound on an evening when all tests were green. So there are random users, real keys and `test_typing.py`.
- **Use real recordings,** not tones. Decoder, seek and pitch faults showed only with real speech (`tests/e2e/fixtures/audio/`).
- **A test window must look like Anki's.** A bare window has no layout; beside one other add-on the page was 0 × 0 pixels.
- **A test can be green for nothing.** Some add-ons switch themselves off under pytest. So a test beside another add-on proves that it runs (`module` in `tests/other-add-ons.toml`).
- **See a new test fail without the repair, and pass with it.** One that passes both ways does not look at the fault; one that fails both ways has its own order of events wrong.
- **`wait_for_condition` looks only when Qt's queue is empty.** On a slow computer the "user" then acts far too late; a long export was finished before the test closed the window. Do not make the work longer. Hold it at a fixed point until the user has acted (see `held` in `test_browser_batch_workflow.py`).
- **Anki's page tells every field's text once by itself** 0.6 s after loading it. A test that sets `editor.note.fields` in Python must first let the page tell its old text (`_change_unseen` in `test_editor_multi_file_workflow.py`).
- **Do not fake events the browser sends itself.** A test sent its own `ended`; one Qt then sent a second one later. Play the last milliseconds instead.
- **Do not wait a fixed time.** See AGENTS.md (`--slow`).
- **A simulated slow computer must be slow beside the user.** Stalling the page and the main thread stalls the simulated user too. The engine and the disk stall on their own, then run freely again (`tests/e2e/slow.py`).
- **One leftover window or box makes many later tests red.** The failure report names the test that left it ("LEFT OPEN by").
- **Sound goes to the silent output `snappy_tests`.** It vanishes at each login, and a missing one falls back to the default output. `conftest.py` makes it for offscreen runs. If you start Anki another way, check it first.
- **A repair in the new editor runs on every Anki version before the push.** The beta behaves differently, and 25.09 has no new editor (skip there). After a change in `editor*.py` or playback, run all scenarios.
- **pyright checks only your system by default.** `check` covers all three, so run it.
- **A new long test needs one trial longer than all existing time guards.** pytest ended tests after 10 minutes.

### 4.2 The stages (details: SPEC §8.2, `scripts/pipeline.py`)

| Stage | What runs |
|---|---|
| Before a push | `check`, `test-new`, `preflight` (AGENTS.md) |
| Push to `main` | Linux (all three Ankis), Windows (stable), Intel Macs (stable; also new or changed scenarios ten times). Documentation only: nearly nothing. |
| Full set | Also Windows and Intel Macs on 25.9 and beta, and Apple-chip Macs. Only what the commit has not run yet. Before a release and at night. |
| Night (`nightly.yml`) | Full set (runs on even when a part is red), random users, slow computer, little memory, one Anki for three hours, other add-ons, speed against the last release, fuzzing |
| Release (tag `v…`) | Tests nothing again; publishes what the green runs built |

Rules:

- **A failure of a scenario that guards notes, cards or sound files blocks a release until it is explained,** also if 0 of 10 repeats fail. A lost tag behaved like that and was real data loss.
- **These scenarios run before every release,** also an experimental one (`tests/e2e/data-safety.txt`).
- **An unexplained failure is not rerun away.** Only serious faults stop a release; small ones are named as known issues.
- **A red night is explained the next day.**
- **Collect repairs and push once.** A push cancels the tests of the commit before it.

### 4.3 How to read a red run

1. Run `dev.py runs COMMIT`. Failures listed in `tests/known-failures.toml` take one line. They stay red.
2. Look whether the repetition says always, sometimes or once. Then look **which** repetition failed. Failures exactly 256 apart led to the Qt script bug.
3. The same random seed failing on two systems is a real bug.
4. Compare the time with the limits first. A time limit closes Anki in good order, and what follows looks like a fault of ours (`NoneType has no attribute ...`, engine exit code -15).
5. Exit code 250 is Qt's or Anki's own abort: read `order.txt` in the run's artifacts for the last test. Exit code 137 on your computer is the memory limit of `scripts/limits.py`.
6. Before you call it "Anki's own", show it without the add-on.
7. Known timing case: "replacing selection during repeat" on Intel Macs measures a silence that depends on the machine (loading a new copy there takes 40 to 100 ms, sometimes much more). If only that silence is too long, restart. Anything else: look.
8. A memory finding made offscreen may not exist on a real display. Confirm it under xvfb.

## 5. Measuring speed

The limits are in [limits.toml](../limits.toml). A limit is relaxed only by the owner.

- **Offscreen Qt underestimates windows and web views.** A first page load cost 3 to 5 ms offscreen, 7.5 to 15 ms on a desktop, 20 to 41 ms under xvfb. Check window limits with real windows.
- **The `first-paint` entry comes 100 to 580 ms late offscreen.** Use `requestAnimationFrame` and then the next task.
- **Run nothing beside a speed run.** One type check beside it made a false failure of 10.9 ms (P7). A power-saving mode makes everything about 1.3 times slower.
- **High wall time with low CPU time** can be another program, but also our own waiting for a disk or a lock. `/proc/thread-self/schedstat` tells them apart. A disk wait does not show where `/tmp` is memory.
- **A single hit can be noise. The same one failing twice is real,** also a memory figure that repeats exactly. Run the whole suite again, not one test.
- **Choose tests with `-k`.** `dev.py perf <path>` still runs all of `tests/perf`. In a short selection the first editor is about 10 ms slower (imports). P9 cannot run alone.
- **Memory:** the page's figure moves by ±50 MB with garbage collection. Force `gc()` before a sample. Memory grows 2 to 28 KB per edit even with Anki alone, so judge leaks by DOM counts and heap after a full collection.
- **A tight message loop in a page grows memory by about 100 MB a second** (Qt 6.11.2). Do not measure with one.
- **Measuring changes the result.** Asking the page for the graph forces a layout: let it settle first. A helper that sleeps 10 ms delays every bridge message.
- **Any change in the toolbar dirties the whole toolbar** (2 to 4.5 ms). Make all changes in the final draw.
- **Reading a pipe unbuffered in Python reads lines byte by byte:** 60 ms for a 52 KB reply.
- **Byte limits (P12) are decided by the largest language,** not English. At times only a few dozen bytes were left. Plan for it before adding to the core bundle.
- To compare with an old commit, measure old and new in turn on the same machine. `dev.py speed` does this against the last release.

## 6. Open ideas and their state

Nothing here is a promise. Ask before you start one.

**Agreed, not finished**

- Voice similarity as "bad, okay, good" instead of percentages (percentages stay in Settings). The borders are open: they need practice recordings with a judgement for each. The owner wants to decide them with other developers.
- Fold the editor to one slim line, and hide our part under a closed field, both switchable. A mock-up was chosen. Playing a hidden field's sound is a separate setting.
- De-reverb, one method first, after a listening comparison. "Dialogue" (as in the original): only measure it first.
- Harder tests: nonsense from the engine, playback at many speeds, more Undo cases. Partly built (C78).
- An independent review of the code that guards notes, files and Undo.
- Speed targets for Windows and macOS, once there are some nights of numbers.
- A playable copy, made by the engine, for files the page decodes only in part (C59).
- 1.0.0 is final after a week of the fourth beta without a new report of lost data or wrong sound.

**To be decided**

- Moving a selection's borders as its own Undo steps (cancelling one is a step already, C67).
- A second way to report errors, for people without a GitHub account (C75).

**Research only**

- Text on the pitch graph, word by word, with a karaoke mode. Use the note's text only if it matches the sound; else speech recognition. Open: languages, room for text on a small graph.
- Newer libraries in place of old ones: a report first. The sound must not change unnoticed (`dev.py diff`).
- Whether the speed and size limits have harmed code or usability: a report first.

## 7. Known open questions

Unexplained or unrepaired. Help is welcome. The first two are in `tests/known-failures.toml`.

- `test_it_is_silent_when`: once, no toolbar for 10 s in the new editor's browser on an Intel Mac. It did not come back in 120 repeats. Cause unknown.
- A Windows run heard 1195 ms of 1555 ms of a WAV. 0 of 10 repeats.
- Typing around edits in the new editor on very slow machines once put letters in the wrong place or lost some. Part is Anki's own (§2.1). Repairs since then; not proven gone.
- New editor, Add window: an edit can be dropped (the old sound stays, visibly) if something else changes the collection right after it and the user typed just before.
- A graph that fails may unlock the toolbar too early (`applyStatus` in `core.ts`). A second click is then refused with "Still processing".
- Script error `saveNow is not defined`: Anki's `call_after_note_saved` does not wait until the new editor's page is ready. Whether a change of the selected row is lost by this is not shown.
- Script error about `offsetHeight` while the Add window opened (Intel Mac). Ours or Anki's?
- Once each, on GitHub's Macs: the main thread waited 0.94 s; on macOS 26 the Tab key did not move the focus. Probably the machine paused; not proven.
- Settings may keep about 5 MB per opening when offscreen. Not seen under xvfb.
- Replacing a selection during Repeat: once 50 ms of silence on GitHub's Linux, where the test allows 40. The limit is the owner's to change.
- A new editor sometimes drops a note load on a slow Mac and stays at the note before. No example on demand.
- Anki can crash at quit just after a note was added in the new editor (seen offscreen only; nothing is lost).
