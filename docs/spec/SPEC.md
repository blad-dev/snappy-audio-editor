# Snappy Audio Editor: v2 specification

Status: agreed with the owner on 2026-12-17. Branch: `main` (until 2026-12-23 `v2`). The reference implementation is the original add-on, tag `original-1.9` (Anki Audio Quick Editor 1.9.0rc3).

## Companion documents

| Document | Contents |
|---|---|
| [FEATURES.md](FEATURES.md) | Every feature of the original, with IDs. This is the parity checklist. |
| [ACCEPTANCE.md](ACCEPTANCE.md) | The 200 original e2e scenarios to port, by milestone. |
| [BASELINE.md](BASELINE.md) | Measurements of the original on Linux, and why it is slow. |

## 1. Goal

**Snappy Audio Editor** is a rewrite of the original add-on that:
- keeps **all of its functionality** (FEATURES.md), apart from the six agreed changes in §3;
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
| D4 | **Functionality:** the original's functionality is kept, except for the changes in §3. |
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
| D16 | **Order of work:** milestones M0–M9 of §9. The Linux prototype that measures every limit comes first. |

## 3. Agreed changes to functionality

Everything not listed here must behave as in FEATURES.md, and look as in the original (owner, 2026-12-21). Where the UI or UX could be better than the original's, propose the change to the owner first; what the owner agrees to is listed here.

| # | Change | Feature |
|---|---|---|
| C1 | The unused `enabled` config key is dropped. | config |
| C2 | Correct internal names: `chorusing-back` and `chorusing-forward`. In the original, `chorusing-next` means Back. **No visible change**: the original's labels and icons were already right. | F-CHO-03 |
| C3 | Pause-removal debug folders under `aqe_artifacts/` older than 30 days are deleted. Cleanup runs in the background at most once a day. | F-OPS-11 |
| C4 | The Batch "Target field" help text says what it does: "Where to put the graph image." Only graph uses it. | F-BAT-02 |
| C5 | `ffmpeg_path` is dropped, because FFmpeg is inside the engine. "Show ffmpeg commands" stays and shows an equivalent `ffmpeg` command line that reproduces the edit by hand. | F-SET-05, F-STA-01 |
| C6 | The links of D13. The managed runtime (F-RUN-01) becomes the engine pack of §7. The fallback analyzer and its warning disappear (D7). | F-RUN, F-GRA-01 |
| C7 | A Vorbis source in .oga or .webm keeps Vorbis (libvorbis, same sample rate and channels), as .ogg already did. The original asked libopus for the source's rate, which Opus can't encode at 44.1 kHz, so such files could not be edited. | F-OPS-04 |
| C8 | **Several audio files in one field.** A field with two or more supported files gets one toolbar with a file picker: a chip with the position and name (`1/2 sentence.mp3 ▾`) picks the file that the toolbar, graph and history act on. It starts on the first file; fields with one file look as before. Each file has its own edit state, undo/redo and persistent undo, and an edit replaces only that file's reference. Persistent undo keeps the original's schema: a file's history is the chain of `old_filename` → `new_filename` rows in its note and field. Batch, triggers, reviewer and export keep the first file until their milestones decide. | F-FLD-02, F-HIS |
| C9 | **Graph and playback (owner, 2026-12-21).** Play with a selection, from a stop, starts at the cursor (the original: at the selection's start). Zooming out stops at the clip's length, however long it is (the original: at 25 ms per pixel, about 15 s). The graph shows Hz labels, which the original's latest version leaves out. Graphs that draw themselves (`show_graph_by_default`) do not lock the toolbar, as the original did (owner, 2026-12-22). | F-PLY-04, F-GRA-04, F-GRA-01, F-GRA-09 |
| C10 | **Ogg and Opus (owner, 2026-12-23).** Denoise and Pitch Hum work on Ogg and Opus files: the result keeps the source's codec, at 128 kbit/s (a hum in Vorbis at 80, the most it takes at 22 kHz mono). The original asked the encoder for 768 or 353 kbit/s, which Vorbis and Opus refuse, so both failed on them. Pitch Hum also works on M4A, which Praat alone cannot read. | F-OPS-12, F-OPS-19, F-OPS-20 |
| C11 | **More clips can be edited (owner, 2026-12-23).** Clips the original failed on or shortened now work: MP3, AAC and Opus get the next sample rate they have, MP3 at most two channels (96 kHz or 5.1 sources could not be converted); a clip joined from parts with other channels or rates is brought into its first part's format; where a file says no length (raw AAC, MP3 without a header, recordings of a browser), its packets are counted instead of FFmpeg's guess, which cut off the end; a WAV whose header promises far more sound than it has (16 MB and up: a program's placeholder) is analyzed by FFmpeg, as long as it is. | F-OPS-04, F-GRA-10 |
| C12 | **Files at the same time (owner, 2026-12-23).** A new card at the end of Settings → General sets how many files Batch and Export work on at once (`batch_files_at_once`): Auto (half the cores, at most 4), 1, 2, 4 or 8, never more than the cores. The original worked on one after another. | F-BAT, F-EXP, F-SET-02 |
| C13 | **Straight and centred (owner, 2026-12-23).** Unlike the original, the text of buttons, fields and dropdowns is in the middle; fields and buttons in the windows are 30 px high; choices start under their name, in Batch in a row of their own; the advanced settings leave out the unit their name already has. The windows follow Anki's theme, not the desktop's. `tests/screenshots/straight.py` measures it in every pictured state. | F-UX, F-BAT, F-EXP, F-SET, F-TB |
| C14 | **Copy Region (owner, 2026-12-23).** A further button of the selection toolbar renders the selected region into a new file and puts its sound tag right after the file's own, behind those copied from it before. The file itself, its history, graph and selection stay as they are, so a word and its sentence are both on the card. Undo does not take the copy away: it is a file of its own, removed by deleting its tag. Settings taken over from the original get the button if they show one of the two delete buttons. | F-TB-18, F-OPS-21, F-SET-02 |
| C15 | **The add-on's language (owner, 2026-12-23).** The first setting of Settings → General (`language`): "Like Anki", as the original does, or one of the seven languages. "Like Anki" is read when Anki starts, as Anki's own is; a choice in Settings holds at once (owner, 2026-12-31): open editors load their scripts once more in that language, the note's text and the histories stay, and so does what is set in the toolbars and not saved: values of the menus, the picked file, the graph with its selection, markers and part in view. Settings come again after Apply. An editor where something runs waits for it, and one with attempts that are not saved keeps its language until the next note; Batch and Export keep theirs until they are closed. | F-UX-01, F-SET-02 |
| C16 | **Clearer to look at (owner, 2026-12-23).** Unlike the original: an error in the status line stands on a red ground with a red bar, its text as readable as any other; the marker strip is dark in the dark theme; the shift buttons stand at half height, off the Hz numbers; Undo and Redo wrap together; the dropdowns in Presets and Triggers show their arrow; a Settings card with nothing but Show and Icon is one line. | F-STA-01, F-CHO-01, F-GRA-07, F-TB-19, F-SET |
| C17 | **Same Loudness (owner, 2026-12-23).** A button, Batch operation, trigger and preset step that brings a clip to −16 LUFS (ITU-R BS.1770-4, a mono clip counted as heard from both speakers) with peaks of at most −1.5 dB. One gain for the whole clip; only a clip whose peaks would go over is limited. A clip that has the loudness already, or no sound, gets no new file. | F-TB, F-OPS, F-BAT, F-TRG, F-SET-02 |
| C18 | **Copies into other fields (owner, 2026-12-23).** Copy to field puts the current file's tag at the end of another field of the note, the arrow beside Copy Region does so with the selected region. A right-click on the selection opens Play selection, Copy Region, Copy to field, Delete Region and Delete the rest. A field without audio gets its toolbar at once. After every copy the status offers "Remove again": it takes the tag out. Its file stays in the media folder, also one made for the copy: Anki's own Undo can bring the tag back. Check Media finds it once no note uses it (owner, 2027-01-01). | F-TB-18, F-GRA-06, F-STA-01, F-SET-02 |
| C19 | **Slower and faster playback (owner, 2026-12-23 and 26).** A slider in the Play menu, 7 to 1600 %, what Chromium can play (it refuses less than 1/16 and more than 16), with stops close together around 100 %, at the same pitch and without a new file; "Save as default" keeps it (`playback_speed_percent`). | F-PLY, F-SPL-04 |
| C20 | **Keyboard shortcuts (owner, 2026-12-23).** Settings → Shortcuts gives any toolbar button a key combination or none (`keyboard_shortcuts` holds what differs from the defaults). Defaults: Play Ctrl+Shift+Space, Graph Ctrl+Shift+G, Record and Compare (C31), Undo Ctrl+Shift+B ("back"), Redo Ctrl+Shift+Y (owner, 2026-12-27; Undo had Ctrl+Shift+Z, which is the Redo of the page's text and of Anki, and stays theirs; Ctrl+Shift+U is the Unicode key of IBus on Linux); on a Mac Undo ⌘⇧J and Redo ⌘⇧K, as ⌘⇧Z is Redo there. They act on the field being typed in, else on the first one with audio, and work for hidden buttons; tooltips show them; most keys that Anki uses are refused. Those that only its browser's menus have (G, S, L with Ctrl+Shift) are the toolbar's while the focus is in the editor's page, and Anki's elsewhere in that window. After a click on the graph, Space plays and pauses, but not in a review, where it is Anki's. | F-TB, F-PLY-01, F-SET, F-STA-02 |
| C21 | **Text size (owner, 2026-12-23).** Settings → General sets the size of the toolbar, its menus and the add-on's windows, 80 to 200 % (`interface_size_percent`), with a slider in steps of 5 or a typed whole number; the preview of the toolbar shows it at once, the window itself after Apply or Save. Anki's own "User interface size" still enlarges everything, ours with it. | F-UX, F-SET-02 |
| C22 | **Toolbar preview (owner, 2026-12-23).** Settings → General draws the toolbar as Show and Icon will make it, above the buttons' cards, where it stays in sight. | F-SET-02 |
| C23 | **Your recording fits the clip (owner, 2026-12-23; the original's issues 27, 28 and 31).** A finished take is placed so that its voice starts where the clip's does, counted from the cursor; without a voice in one of them it starts at the cursor, as in the original. Its line can be dragged sideways, or moved 10 ms at a time with Alt and an arrow key on the graph. While it records, the graph shows how loud the microphone is, and the status says when it hears nothing for two seconds. On Apple silicon the level is read from the file that Anki's recorder writes. | F-REC-01, F-REC-02, F-GRA-02 |
| C24 | **Several attempts (owner, 2026-12-23; the original's issue 21).** A new recording does not take the last one away: up to ten attempts on a graph stay, the chosen one in full strength, the others faint. Their numbers stand under the graph. A number chooses the attempt that Play yours, Share yours, Show yours and dragging mean; while one plays, another number goes on with that one. The bin beside them takes the chosen attempt away and puts its file into Anki's media trash. A new graph takes all of them away, as it did the one; their files stay in the media folder, as in the original. | F-REC-01, F-REC-03, F-GRA-02, F-TB-22 to F-TB-24 |
| C25 | **Settings ask before changes are lost (owner, 2026-12-23).** Cancel, Esc, closing the window and quitting Anki or changing its profile ask "Save your changes to the settings?" with Save, Discard and Cancel, but only when something differs from what is saved. The original dropped the changes silently. | F-SET-01 |
| C26 | **Compare (owner, 2026-12-23).** A button beside the attempts' numbers plays the speaker once, whatever Repeat says, and then the chosen attempt; of both only the selected part, if one is selected. It is Stop meanwhile, and another number chosen during the speaker's turn is the one that follows. | F-REC-03, F-PLY-01, F-TB-22 |
| C27 | **A note's recordings can go to the trash (owner, 2026-12-23).** The recordings stay in the media folder and would be synced. After the user has left a note on which they recorded themself, by another note, the end of the review or closing the window, a line at the bottom of that window (Anki's own if it closed) offers to move them to the trash of Anki's media, where Tools → Check Media brings them back. Unanswered for 15 s it goes away and the files stay. A file that a note uses always stays. | F-REC-01 |
| C28 | **Plain names (owner, 2026-12-23).** The Denoise methods are Standard, Light, fast, Speech, strong and Voice without music, the pause detection is By volume or By voice; the method's own name (DeepFilterNet, RNNoise, DPDFNet, Spleeter, FFmpeg, Silero VAD) stands under it in small print. The status, the tooltips and the history use the plain names. | F-TB-13, F-TB-14, F-SET-02 |
| C29 | **The menus' main button is blue, and preset steps are dragged (owner, 2026-12-23).** Run, Draw and the like look as Save does in Settings. A preset's steps have a grip instead of Move up and Move down: it is dragged, or moved with the arrow keys. | F-SPL-01, F-SET-03 |
| C30 | **What becomes of the recordings without a question (owner, 2026-12-23).** The line of C27 has a third button, Always: these and all later recordings go to the trash of Anki's media when their note is left. Settings → General, Record holds the same choice (`recordings_after_note`): Ask, Move to trash, Keep. Files that a note uses stay in every case. | F-SET-02 |
| C31 | **More shortcuts (owner, 2026-12-23).** Record has Ctrl+Shift+S and Compare Ctrl+Shift+L; the same key ends what it began. Stop has Ctrl+Shift+O, the copy of a recording Ctrl+Shift+K (⌘⇧E on a Mac, where K is Redo). Compare, the copy of a recording (C33) and Stop (C32), which have no button in the toolbar, can have a key in Settings → Shortcuts too. A key that cannot do anything yet says why in the status line. Rule for later: a new feature that suits a shortcut gets one, and the owner is asked which. | F-TB-21 |
| C32 | **Stop (owner, 2026-12-23).** An edit, or a graph the user waits for, that runs longer than 0.8 s has a Stop beside its status. The engine ends the work, the note and its media stay as they were. An upload has none: it cannot be taken back. | F-STA-01, F-OPS-22 |
| C33 | **A recording can go into a field (owner, 2026-12-23).** A button beside the attempts lists the note's fields, also the one it was recorded for; the chosen attempt's file is added at that field's end. The status offers Remove again (C18). The file then belongs to the note: neither the bin nor C27 and C30 move it to the trash. An attempt stays, too, once a copy of it was edited: it is what Undo goes back to (2027-01-01). | F-REC-03 |
| C34 | **Compare by itself (owner, 2026-12-23).** A switch in Record's menu and in Settings (`compare_after_recording`, off) plays C26's Compare as soon as a recording is there. | F-TB-21 |
| C35 | **Closeness (owner, 2026-12-23).** Beside each attempt's number stands how close its melody is to the speaker's, 0 to 100 %. Only the ups and downs count: the two lines are laid over each other at their own height, one stretched along the other, and what still differs is measured against how much both voices move. A recording of only the start is compared with the start, up to the end of a word; with a part selected, with that part. Without enough voice there is no number. It is a measure for the user's own attempts: another native speaker's same word reaches about 45 to 75 %. | F-REC-03, F-GRA-02 |
| C36 | **Share asks once (owner, 2026-12-23).** Before the first upload to Litterbox and before the first to Catbox a question says where the file goes, that everyone with the link can hear it, and how long it stays there. After Share it does not come again for that service (`share_agreed`); after Cancel nothing is sent. | F-TB-09 |
| C37 | **A support report without the user's name (owner, 2026-12-23).** The home folder stands as `~`, the user's name in other paths as `<user>`, and the folder of the Anki profile as `<profile>`. Names of audio files stay: they are often the problem. | F-RUN-03 |
| C38 | **Readable grey, drawn symbols, credit (owner, 2026-12-23).** Secondary text is Anki's `--fg-subtle` with a quarter of `--fg`, so that it has a contrast of at least 4.5:1 in both themes. The two buttons beside each shortcut have drawn icons. About has the credit in the words that the original's license asks for, in every language. | F-SET-05 |
| C39 | **Anki's new editor (owner, 2026-12-23).** The toolbar also works in `aqt.editor.NewEditor`, the Svelte editor that Anki 26 opens with an experiment or with Shift, in Add, Browse and Edit Current. There the page has the note, and Python only its id: our `editor-svelte.js` looks every 250 ms and tells `new_editor.py` which note it shows and what changed, and puts edits in. Anki stores them. Anki's page reads the note anew whenever one was stored, also by itself 0.6 s after the last key, over what was typed meanwhile and with the caret at the field's end. So Python tells the page first what is stored, and it reads the note only when that is neither what it has nor what it stored itself in the last 5 s, nor before an Undo: a change by a trigger, another window or another add-on is read as ever. An edit goes in when the user pauses typing (0.4 s, and until an input method has finished and no tag is being typed) or goes on (Add, another note, closing), changes only its sound in what the field has by then, keys pressed during it take effect after it, in their order (a paste or a format such as bold between them is dropped), Anki's own save, as it goes on, waits for the edits and the keys, and the caret stays where it was. An edit that a late reading of the page takes back goes in again, but one that the user undoes in Anki stays undone. Neither the keys nor Anki wait for ever: only until nothing has come from Anki's server for 5 s, and 20 s in all, both counted in the page's own turns. By the clock the keys were let go after 3 s, and a slow computer's reading, still on its way, took them away (2027-01-01). A Mac gives the page of a hidden window hardly any time, and Anki hides a window before its page has stored the note: the page is told of it 30 s later. A toolbar also comes when audio is added to a field that had none. Triggers run as with the classic editor. Anki's page sends a save while the one before is still on its way; a busy computer can store them in the wrong order, and a typed tag was gone. Our script sends each once the one before is answered (at most 5 s). Anki's page says "saved" once its fields are stored, and the window closes then, with a tag still waiting: so our script lets "saved" through once nothing waits any more (at most 5 s; an Intel Mac, 2027-01-01). | F-FLD-05 |
| C40 | **A forgotten recording ends by itself (owner, 2026-12-24).** After 5 minutes a line in the window of the recording asks whether it is still used. Without an answer it ends after another 5 minutes, as with Stop: the take is drawn and stays, and the status says why. After "I am still using it" the question comes again 10 minutes later. "Stop recording" ends it at once. Settings → General, Record holds the three times (1 to 120 minutes) and a switch for the whole. | F-REC-01, F-SET-02 |
| C41 | **Everything open follows saved settings at once (owner, 2026-12-24).** Wherever Settings were opened or a default was saved: every open editor gets its new buttons and defaults, and keeps its graph, attempts, playback and undo steps; a graph is drawn again only if its own settings changed. The review screen shows or hides the editor for the answer on screen. A running edit or recording ends first. An open Settings window shows a default saved in an editor, unless it has unsaved changes, and new note types. The language still waits for Anki's next start (C15). | F-TB-20, F-REV-04 |
| C42 | **Recording is there from the start (owner, 2026-12-24).** The Record / Play yours panel is among the buttons shown by default. Record works without a graph: it draws it first, as Graph does, and records then. If that fails nothing is recorded. The button is red once the graph is there. Convert, Pitch Hum and Volume stay hidden by default. | F-TB-01, F-TB-21 |
| C43 | **Apply in Settings (owner, 2026-12-24).** Cancel, Apply, Save: Apply saves and leaves the window open on its tab; it can be pressed only when something changed. Cancel drops what was changed after the last Apply, and asks first (C25). | F-SET-01 |
| C44 | **A countdown can be called off (owner, 2026-12-24).** While the numbers count down, Record is Cancel; it, its key, the Stop key and Esc end the countdown, and nothing is recorded. Neither is anything after a Stop while the graph for the recording is still drawn. | F-TB-21 |
| C45 | **Redraw asks before it takes attempts away (owner, 2026-12-24).** With attempts on the graph, Redraw first says in the status line how many it removes, with "Keep them" and "Redraw" (C24). | F-TB-07 |
| C46 | **No minimum above its maximum (owner, 2026-12-24).** Settings do not save a minimum speed or volume above the maximum, and say so. The original saved it. | F-SET-01 |
| C47 | **What others did is left alone (audit, 2026-12-24).** A change by another add-on during a batch run is not merged into the run's undo entry; the run goes on with a new entry. Several rules on one field know each other's results, and a rule does not repeat what the user undid. | F-BAT-05, F-TRG-03 |
| C48 | **Batch writes a preset's audio back to the source field (owner, 2026-12-25).** "Audio target field" follows "Source field" until the user chooses another. The original starts on the first field, whose content, often the headword, is then lost under the audio. | F-BAT-02 |
| C49 | **Rules leave the toolbar's results alone (owner, 2026-12-25).** A rule that changes a sound does not work on what an edit, Undo or Redo in the toolbar has put into the field, neither then nor at later edits of the note. A graph that a rule draws still follows. Rules for new notes run once when the note is added, also on what the toolbar made in the Add window: they have not worked on it yet. In the original "Faster" was applied once more after each click, and Undo was empty. | F-TRG-02, F-TRG-03 |
| C50 | **Two copies (owner, 2026-12-25).** With this add-on installed and on twice, from AnkiWeb and from a file, one of them asks at the start which one to turn off. "Keep both" is not asked again. | new |
| C51 | **Import later (owner, 2026-12-25).** While the original is installed, Settings has "Import old settings…" beside Reset Defaults. It asks first, and works as at the first start (D14): the original's changed settings replace those here, presets and triggers made here stay, and no undo entry comes twice. It waits while there are unsaved changes. Presets and rules that use a function only the original has (De-reverb, since its 1.9.0rc4) stay there: one of them would hide all presets here, or keep Settings from being saved. A message names them after the import (owner, 2026-12-26). | F-SET-01 |
| C52 | **The Help is complete (owner, 2026-12-25).** It also has Preset, Markers, the record buttons and Settings, and two parts of their own: the user's voice, and what is good to know. | F-STA-03 |
| C53 | **Batch warns before it replaces a field's content (owner, 2026-12-25).** When the audio of a preset goes to another field than the source, and that field holds something in some of the notes, the run first says in how many and shows an example. "Replace and Start" goes on, "Cancel" leaves everything as it is. "Turn this warning off" does so at once, and Settings opens at its line in "Batch and Export" and points at it for some seconds; the question stays. | F-BAT-04 |
| C54 | **A rule says that its graph replaces the field (owner, 2026-12-25).** Under a rule's target field stands that the graph replaces everything in it, as in the original. The field of the sound cannot be chosen: the graph would take the sound out of the note. The original allowed it. | F-TRG-01 |
| C55 | **The toolbar writes a rule's format (owner, 2026-12-25).** When a rule converts a field's sound, alone or as a preset's step, the toolbar's edits of that sound write the rule's format at once: one file, encoded once, and Undo goes back as always. A format the user chooses in the toolbar, with Convert, Compress or a preset that converts, stays, also when the note is added, in later edits and after a restart (`user_files/chosen_formats.jsonl`), until the rule wants another one. While a note is added the rules for new notes count as well. The other rules and steps then keep the chosen format. The rule's form says so. | F-OPS-03, F-TRG-03 |
| C56 | **New defaults: the graph shows by itself, and Play plays once (owner, 2026-12-25 and 26).** `repeat_playback_by_default` is off (the original: on); Repeat is in the Play menu. `show_graph_by_default` is on for new users, so that a sound can be played from any point and cut without a click on Graph first; the original has it off. Settings imported from the original keep its values, at the first import also those its user never changed. While the engine is not there yet, the toolbar shows the download, Play works, and the graphs are drawn once it can. | F-GRA-09, F-PLY-02 |
| C57 | **A card's sounds play as it opens in the browser (owner, 2026-12-26), in the window that edits the card under review, and in Add when a note that has sounds is opened there (owner, 2026-12-31).** 50 ms after a card is selected, so that passing by plays nothing, every sound of it plays once, one after another in the order of the fields; Repeat does not count for them. The toolbar and the graph show the file that is heard, and the field's first file again at the end. Another card, several selected cards, an open menu, which is about the file shown, Anki's preview, or anything the user does with playback or an edit ends it; a missing file is passed over. While the review shows only the question, only the question's sounds of that card are heard, in the Edit window as in the browser: the others would tell the answer. In Add, a sound that the note before had too, as in a pinned field, is not heard again. In no other window; not again on the note's other card while there are recordings to compare, not while Anki's preview is open, which plays the card itself, and not during a recording. `play_on_open`, `play_on_open_in_review` and `play_on_open_in_add`, all on by default, turn it off for each window. | new |
| C58 | **Play from the beginning (owner, 2026-12-26).** A shortcut without a button, Ctrl+Shift+W (⌘⇧U on a Mac, where ⌘⇧W closes windows): the clip, or its selected part, plays from its start, also while it plays or is paused, wherever the cursor is. It is for the field that plays or is paused, else for the one the other shortcuts act on (C20). | F-PLY-01 |
| C59 | **What is heard of a selection is what the cut holds, to the sample (owner, 2026-12-27).** "Literally the same", in every format. The page plays a part of a clip from a WAV copy in memory that ends where the part does: its own seeks are up to 30 ms off in an MP3, and a stop by the clock comes some 10 ms late. The attempt in Compare too. The engine counts a cut's times in samples; a part up to the clip's end has its last samples; and a cut of an Ogg Vorbis file with all its sound on one Ogg page is no longer 128 samples early and short. So these files differ from the original's on purpose. What stays: an MP3, Ogg, Opus or M4A is encoded anew, which changes every sample a little; an M4A can end up to 21 ms of silence later, and a bare `.aac` has 21 ms of silence before its sound, for the format can't say otherwise; clips over 5 minutes have no copy; and a file whose sound changes on the way (an MP3 joined from mono and stereo, or from two sample rates) or is damaged in the middle: the page decodes and plays it only up to there, the whole clip too, while the cut holds all of it. With a cursor or selection in such a clip the status line says so (owner, 2026-12-27; a copy made by the engine is for a later version). | F-PLY-01, F-OPS-21, C14, C26 |
| C60 | **Redo goes on in the stored history (owner, 2026-12-27).** What was undone can be made again after the note was left, Anki was closed, or Undo went back into an earlier session. The original forgets it, and its Redo passes over a version after such an Undo. The way on from a file is the newest edit that was undone there; an edit made after an Undo takes the place of what was undone, as in the open editor. The same files are needed as for Undo, checked by their fingerprints. The schema stays as it is. A sound keeps its history when another one is taken out of the field, and an edit that fails or is stopped leaves the stored history as it was. | F-HIS-01, F-HIS-02 |
| C61 | **An MP3's graph lies on its sound (owner, 2026-12-27).** Praat's own MP3 reader drops 625 samples of every file, an estimate of its authors, whatever the file's header says of its lead-in. So the original's graph lies 34 to 66 ms after the sound in a file with a header (37 at 44.1 kHz) and 14 to 28 ms before it in one without, and a border set by eye sat that far off. FFmpeg decodes MP3s for Praat now, as the page does to play them, to the same sample; Pitch Hum of an MP3 moves with it. In every other format the graph already lay on the sound. | F-GRA-01, F-GRA-10, F-OPS-19, F-OPS-20 |
| C62 | **Our history follows Anki's Undo and Redo (owner, 2026-12-27).** Ctrl+Z in the browser is Anki's own Undo: it takes back a whole step of the note, often several edits and typed text at once. In the original, and here until now, our Undo and Redo were empty after it. Now the file in the field says where in the stored history it stands: the edits that led to it are made, those that lead on from it are undone. So after Ctrl+Z our Redo makes the same edits again, one by one, and after Anki's own Redo our Undo takes them back. Our buttons still change only the sound, never the text. A file that did not come from our edits still starts afresh. Only for notes in the collection, as the stored history itself. | F-HIS-01, F-HIS-02 |
| C63 | **One sound at a time (owner, 2026-12-26 and 28).** Of all windows with our toolbar, and Anki's own player beside them, only the newest sound is heard: what started earlier stops, as with two fields of one note. It holds for a click and for a sound that starts by itself, for a clip and for an attempt. The page says that it starts (`playing`); Python has the page that played before stop, and Anki's player. When that starts (`av_player_will_play`), the page stops. A recording goes on. | F-PLY-01 |
| C64 | **File names keep their letters (owner, 2026-12-27).** An edited file, a graph image and a recording are named after their sound with the letters and digits of every script, so `日本語.wav` becomes `日本語__aqe_….wav`; the original kept only a to z (`audio__aqe_….wav`). Spaces and signs still become one underscore. Anki allows a name 120 bytes, and longer names are cut there. The names in an export's zip and in the folders of Save tuning files stay as they were. | F-OPS-01, F-BAT-04, F-REC-01 |
| C65 | **Add waits for the new sound (owner, 2026-12-28).** Add, by its button or its keys, while an edit or an Undo still runs in the Add window, or still waits for the page to say what was typed (5 s at most): the note is added once that is done, with the new sound, and once however often Add was pressed. When the edit fails or is stopped (C32), nothing is added; its status says why, and Add adds the note at once with the sound it has. It waits neither for an upload nor for a recording. Both of Anki's Add windows; the original adds the note with the old sound. | F-OPS-22 |
| C66 | **The right button drags (owner, 2026-12-27).** In a zoomed graph a drag with the right button moves the view, with the sound under the pointer. With Shift it moves the selection at its length, and the cursor with it; the view goes along once the selection comes to its edge (owner, 2026-12-28). Both end at the clip's ends, and Escape takes them back. Without a movement (4 px) it is the right-click of C18, whose menu then opens at the release. Where nothing can move, the right button does what it did. The Help says it, and names Shift and the wheel, which move the view as before. | F-GRA-04, F-GRA-06 |
| C67 | **A selection can be cancelled (owner, 2026-12-27).** An X behind a thin line at the end of the selection's toolbar, Escape and the last entry of the right-click menu cancel the selection of a part: the graph is as if nothing had been selected, and the sound is not touched. It is one step for the toolbar's own Undo and Redo, before the edits, until the next edit or selection; Python is not asked. Escape does it only while our toolbar or graph was clicked last and nothing was typed elsewhere since: else it stays Anki's, whose Add window closes with it. An open menu, a drag and the countdown of a recording come first. | F-GRA-06, F-TB-18, F-HIS-01 |
| C68 | **An engine that hangs keeps nobody waiting (owner, 2026-12-28).** While jobs run, the engine says every 5 s that it is alive, but only when it has used processor time: a job that waits for ever says nothing. An engine that owes a reply and gives no sign of life for 30 s is replaced; the edit fails, the note stays, and the status line says "The audio engine did not respond and was started again. Please try once more." The original waited 20 minutes for its slowest tools; that stays the limit for an engine that lives but never gets done. Before it is ready it has 2 minutes, for a virus scanner. Requests go to the engine on a thread of their own, as its full pipe could stop Anki's main thread. The time a computer sleeps does not count. Stop (C32) also comes to an edit that a shortcut started. | F-OPS-22, F-STA-01 |
| C69 | **Mouth De-click (owner, 2026-12-28).** The original's function of version 2.0, after the inventory. Its three filters, Speech / Mouth Click, Airwindows DeCrackle and Paradigm E Declicker, give the original's samples, computed in the engine; iZotope RX is left out, as it is a program the user would have to buy. A split button after Denoise, shown from the start (also once to users whose list of buttons was saved before): the filter, for Speech the levels Gentle (30 %, 65 %, 2 ms), Dialogue (50 %, 100 %, 5 ms) and Strong (80 %, 100 %, 5 ms), and sensitivity, strength and the longest click. Also in Settings, Batch, presets and rules, and taken over from the original's settings. A sound in which nothing is found stays as it is and the status says so; the original writes it again. Mono and stereo at 8 to 192 kHz. | F-TB, F-OPS, F-BAT, F-PRE, F-SET |
| C70 | **Edits of the Add window can be undone in the added note (owner, 2026-12-28).** The original, and here until now, kept a history only for notes in the collection, so after Add the sound could not be taken back any more. Now the edits that led to a sound of the added note are written down with Add, from both of Anki's Add windows, and the browser's editor undoes them one by one. Those that were undone before Add are not kept. | F-HIS-02 |
| C71 | **A selection that has played starts again where the user works (owner, 2026-12-31).** Where a pass of a selection that is part of the clip begins once one has played, with Repeat and at the next Play: where the user clicked, if that is inside the selection and in view, else at the first part of the selection that is in view (`play_restarts_at` = `cursor`, the default). So the end of a long clip can be trimmed without selecting and zooming anew. Settings has three other ways: at the selection's start (`selection`, as the original), at the start of what is in view (`view`), 1.5 s before the end border if that was moved last (`border`). "In view" is what the user has zoomed to, not where the graph followed the sound; it comes back with the next pass. Play itself begins at a cursor the user sees (C9). A new selection or a moved start border takes the cursor to its start. After an edit, with Back and Forward and with Play from start, it is the selection's start as ever. Without a selection a repeat goes back to where Play began. | F-PLY-02, F-PLY-04 |
| C72 | **Check Media leaves what Undo needs (owner, 2026-12-31).** No edit changes the original, but once no note uses it any more, Anki's Tools, Check Media offers it for deletion. Now the original of each edited sound and its last versions are taken off that list before Anki shows it (`media_check_did_finish`), so Delete Unused leaves them, and the first line of the report says how many. "Last" are the ones before the file that the note shows; versions that were undone are not kept, nor anything of a note that is gone. Settings, Undo: on or off (`check_media_keeps_originals`, on) and how many versions (`check_media_keeps_versions`, 3; 0 to 100). Edits made before Anki's folder was moved or the profile renamed count, too. If the history cannot be read, the report says that originals can be deleted. Versions in between go, so Undo and Redo pass over files that are gone, to the next one that is there: one step then takes several edits, and its text says how many more ("(+2)"). In the original, and here until now, Undo ended at the first file that was gone. It does not help where a file is deleted on another device, for there Anki knows no history of ours. Off the list goes, too, whatever is said in Settings, what is in use by now (2026-12-31): Anki reads the notes at one moment, and its page stores an edit 0.6 s later. That is what open editors show, what the notes changed since the check began name, and files of ours that have come since. A note in an open Add window counts like the others (2027-01-01). | F-HIS-02 |
| C73 | **The history follows its sound (owner, 2026-12-31).** The stored history knows a sound by the number of its field and by the path of the media folder, as in the original. So Undo was empty once the fields of the note type had another order, or one was put in front, and once Anki's folder was moved or a profile renamed. Now, when an editor shows a sound, its edits that were made in another field of the note go with it, unless that field still shows a version of it. Edits of a folder that is none of the profiles beside this one count as this collection's, where note and file are the same; those of another profile never do. A copy of an earlier version takes no history along. | F-HIS-02 |
| C74 | **After a full disk the note is stored after all (owner, 2026-12-31).** Anki stores a change of the editor once. If the disk is full it says so and does not try again: the editor goes on showing the change, and it is gone with the next note. In the original, and here until now, an Undo or a typed text could be lost that way. Now the add-on holds the fields and tags that could not be stored and tries again every 2 s once 1 MB is free, also when the editor shows another note or is closed, and a last time when the profile closes. It is a change of the note as any other, so Anki's Undo takes it back. A note that was changed elsewhere since, or deleted, stays as it is. What is still not stored when Anki closes is lost: there is no room to write it down either. | F-FLD-04, F-HIS-02 |
| C75 | **A window after an unexpected error (owner, 2026-12-31).** An error of ours that nobody expected opens a window with the whole report: the error, the versions and the last events, without the user's name (C37). It sends nothing: “Report on GitHub” opens a filled-in issue in the browser, “Copy” copies the text. At most 3 windows until Anki is closed (or every new error, or none: `error_window`), always a minute apart, never two at once, and the same error once; the others are counted and listed in the next one, and “Show Errors” under Diagnostics shows them all. No window for a full or write-protected disk, or for an error that Anki itself shows. It takes no key that the user types, and waits while another window asks something. | F-RUN-02, F-SET-05 |
| C76 | **Settings has a search (owner, 2026-12-31).** A field beside the tabs, also reached with Ctrl+F. While something is typed, all tabs stand below each other with only what has the words, to be changed right there; a card's name finds the whole card, a tab's name the whole tab, and a list of presets or triggers is found as one. Every word must be found, in any order, also inside a word and without its accents. Only when nothing has them all, each word may have mistakes (a missing, extra or wrong letter, or two swapped neighbours): none up to 3 letters, one up to 7, two from 8, none in Chinese and Japanese. Escape or a tab ends it. | F-SET-01 |
| C77 | **Speaker's voice has Auto (owner, 2026-12-31), experimental; General stays the default.** One range for the whole clip: a first look from 60 to 700 Hz, with about 2,000 points at most, then from 0.75 times the lower quartile of the voice to 2.5 times the upper one (Hirst's method), within 50 to 1,000 Hz; General where there is hardly any voice. Two speakers are both in it. Pitch Hum uses the same range. Measured on 3 clips shifted to 9 heights each: 7.7 % of the frames wrong or missing, General 24.4 %, the best range chosen by hand 6.1 %; 20 ms more for a clip of a minute. | F-GRA-11 |
| C78 | **Three repairs (owner's harder tests, 2026-12-31).** Pause in the moment a selection's sound ends no longer makes the next Play begin at the clip's start: it plays the selection. Wrong answers of the audio engine (§5.1) end neither its reader nor touch a file of the user; the edit fails and the note stays. In Anki's new editor, Python tells the page what is stored right before an edit is written: a page that has not read a change from outside yet reads the note first. When something else, such as a trigger, stores the note while the user types into it, the page does not read it over that: it puts both together, and where both changed the same words the user's stay (2027-01-01). | F-PLY-04, F-OPS-22 |
| C79 | **Denoise has Dialogue (owner, 2026-12-31: only if at least 2 dB better than Voice without music; measured 3.6).** The original's function of version 2.0: Bandit v2 takes the speech of films and series out of music and noises. It was checked against the original's own result. Its model (81 MB, CC BY-SA 4.0) is not in the engine: `dialogue_model.py` downloads it at the first use to `user_files/models`, checks its sha256, and goes on with a broken download; the status says how far it is. Opening the menu fetches nothing. Stop ends the wait and not the download. Batch and triggers wait for it, too; after a failure they do not try again for a minute. With too little speech left, the edit ends with a message and the sound stays. So it does when less than 40 % of the speech that Silero hears before is speech afterwards (owner, 2027-01-01: a strong echo can take the voice away; measured 0 to 18 % where it was gone, 79 to 100 % elsewhere); the method's help says so. In the editor the message offers **Use it anyway**, which runs Dialogue again and takes its sound (owner, 2027-01-01); Batch, triggers and presets keep the old one. | F-TB-14 |
| C80 | **The editor folds to one line (owner, 2026-12-26, 27 and 31).** The same toolbar with two classes on the page (`sae-folded`, `sae-away`), so an edit, a recording or a playing sound goes on. One switch for all sounds and editors, kept in the settings; it starts open. Folded, no graph is drawn by itself, and what needs room opens the editor first. An error is there in full. Our editor goes away with a closed field of Anki, whose sound still plays by itself: both can be turned off. | F-TB-25, F-TB-26 |
| C81 | **De-reverb (owner, 2027-01-01, after hearing nine samples).** The original's function of version 2.0 with other methods: DeepFilterNet3 (preselected; Denoise's Standard without its after-filter), WPE (as in NARA-WPE: 10 taps, 3 frames, 3 rounds), or WPE and then DeepFilterNet3. The menu calls them Standard, Gentle and Strong, with the methods in small print. LocalVQE is not here: measured, it takes a voice in a strong echo for noise; nor is Cathar, a program of its own. The result is as loud as before (BS.1770, at most 15 dB more, peaks at most 0.97), since DeepFilterNet3 makes an echoing voice up to 13 dB quieter, and as long as before; the original's mix is not needed for that. WPE works in pieces of a minute, so that the memory does not grow with the clip. A split button after Denoise, shown from the start (also once to users whose list of buttons was saved before); also in Settings, Batch, presets and rules. Presets and rules of the original come over, NARA-WPE as WPE and its other two as DeepFilterNet3; its preselected method does not. Mono and stereo at 8 to 192 kHz. | F-TB, F-OPS, F-BAT, F-PRE, F-SET |

**Kept for compatibility with existing collections and files:**
- generated file names (`__aqe_` in F-OPS-01, `__aqe_voice_`, `__aqe_viz_`);
- the template filter name `{{aqe-audio-panel:Field}}`;
- the persistent undo schema;
- the error code names (`AQE-…`).

## 4. Speed limits

### The limits

| # | Limit | How it is measured |
|---|---|---|
| P1 | The add-on's own code runs **≤ 1 ms** per Browser card switch. The page freeze is no longer than with Anki alone, within measurement noise. Switching between notes with one and with several audio files, which shows or hides the file chip (C8), may add **≤ 2.5 ms** (owner, 2026-12-21). On cards whose sounds play and whose graph is drawn by themselves (C56, C57) it is **≤ 2 ms** of own code and **≤ 5 ms** of longer page freeze (owner, 2026-12-26). | `performance.now()` around the add-on's mount code; heartbeat gaps with and without the add-on, as in `baseline/measure_editor.py` |
| P2 | Controls are visible **≤ 16 ms** after Anki's fields exist; **≤ 30 ms** for the first editor of a session. | MutationObserver timestamps in the page |
| P3 | A simple edit (speed, volume, delete region, keep region, convert, compress) on a 3 s clip takes **≤ 40 ms** from click until the field holds the new file. | Click timestamp to the field-change event |
| P4 | A neural edit (denoise, voice only, Silero pauses) takes the model's own compute time **+ ≤ 20 ms**. Loading a model counts once per editing session. | Engine-reported compute time compared with end-to-end time |
| P5 | Graph: **≤ 20 ms** for 3 s (owner, 2026-12-24; it was 15, but the same code takes 12 to 20 by the processor's clock), **≤ 150 ms** for 60 s, from click to drawn. Once it is drawn (owner, 2026-12-20): a frame that moves the cursor, selection or progress costs **≤ 1 ms**; a redraw after a resize, from the cached series, **≤ 4 ms**; a zoom or pan frame **≤ 4 ms**. | Click to the first frame with the graph; `performance.now()` around each frame's drawing |
| P6 | Play: **≤ 20 ms** from click until the audio element reports `playing`. | DOM events |
| P7 | No piece of add-on work blocks Anki's main thread **> 4 ms**. Exception (owner, 2026-12-17): the page load and the off-screen first show of the dialog host's session window, each once per session in the idle build after startup (page load 10–15 ms on the reference desktop, inside Qt WebEngine; first show up to 17 ms under xvfb). One call per perf run may be over the limit; a second one fails (owner, 2026-12-22). | Instrumented `processEvents` and hook wrappers in test mode |
| P8 | Anki starts **≤ 5 ms** slower with the add-on. | Import plus `main_window_did_init` hook time |
| P9 | Memory stays flat: over 500 card switches, the webview and the engine grow by ≤ 5 MB. Over 200 edits, after 10 warm-up edits (the first played file starts Chromium's media stack once), the engine and the JS heap grow by ≤ 5 MB and the webview by **≤ 10 MB**: Chromium's own memory per field change varies with the page's history, even for Anki alone. The engine uses **≤ 30 MB** when idle. | Process RSS and JS heap |
| P10 | Settings, Batch and Export open in **≤ 16 ms** once the hidden window is ready, and **≤ 150 ms** before that. The hidden window costs ≤ 20 MB. | Click to the first painted frame |
| P11 | The engine is ready to answer **≤ 30 ms** after it starts. It starts in the background after Anki goes idle. | Start to `ready` event |
| P12 | Editor bundle sizes: core **≤ 40 KB** minified, run **≤ 5 ms** at first load. Lazy parts (graph, popovers, recording) **≤ 150 KB**, loaded on first use and cached. In every language; the build stops above it. | Build output and a load-time trace |

### Rules for measuring

- **Reference run.** `scripts/dev.py perf` runs on a Linux reference machine. Each value is the median of ≥ 20 repetitions; P7 uses the maximum but one. Strict limits apply there.
- **CI.** The Linux perf job uses **3× slack**, so it catches regressions without failing at random on shared runners. Windows and macOS jobs report their numbers and fail only on 3× regressions against their own last good run.
- **Coverage.** Every limit has a test from the milestone that first makes it measurable (§9).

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
- No program starts per operation; the 80 ms each in BASELINE.md disappear.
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

Each module hides a lot behind a small interface.

| Module | Responsibility |
|---|---|
| `engine_client` | Starting, the protocol, futures, cancel, restart, and halting while its files are replaced. |
| `engine_install`, `engine_setup` | F-RUN-01, §7. The first downloads, verifies and unpacks a pack; the second decides when, retries, and says what the user reads meanwhile. |
| `editor` | Hooks, bridge commands and field sessions for the editor. The reviewer reuses it through an editor-like adapter (F-REV-03). |
| `field_session` | Edit state, base file, history and stale checks; pure. |
| `operations` | Turns an operation, its parameters and the config into an engine job, with the original's validation and clamping; pure. |
| `media` | Naming, adding to media and replacing the first reference. |
| `persistent_undo` | SQLite with the original's schema (F-HIS-02), on its own worker thread: every query, write and media hash runs there. |
| `browser_batch`, `export`, `presets`, `triggers` | F-BAT, F-EXP, F-PRE, F-TRG. |
| `store_again` | Holds what Anki could not store on a full disk, and stores it once there is room (C74). |
| `reviewer` | F-REV: the editor-like adapter, the toggle, and when an answer gets controls. |
| `review_targets` | Which fields get them and where, and the template filter; pure. |
| `card_templates` | The Card Templates window's hint and button (F-ENT-07). |
| `dialog_host` | The pre-warmed hidden window (D12, P10). |
| `settings`, `settings_dialog` | F-SET: every setting checked, only what was changed saved; pure. The window over it. |
| `original_import`, `first_start`, `second_copy` | What comes over from the original (§6, D14); pure. The two questions about it. The question about a second copy (C50). |
| `recording` | Qt and macOS recorder (F-REC-02). |
| `share`, `reveal` | F-TB-09 and F-TB-08. |
| `error_reports`, `error_window` | C75. The first decides what the user is told of and writes the report, pure; the second is the window. |
| `diagnostics`, `support_report` | Logs, events, crash data and failed jobs, all from the package's loggers (F-RUN-02); pure. A thread of their own writes the files: a slow disk holds nobody who logs (P7). The report over them (F-RUN-03). A crash of the process is in Anki's own `crash.log`: Python can write to one file only, so the add-on does not take it over. |
| `l10n` | F-UX-01: `tr("…")` looks a text up by its English wording in `locales/<language>.json`. The pages mark theirs with ``t`…` ``, have catalogs of their own (`ui/locales/`) and get a build per language (`ui/l10n.mjs`), so they look nothing up. |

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

- **Config.** The keys and defaults of FEATURES.md § Config keys, without `enabled` and `ffmpeg_path`, stamped `_config_version: 3`. Validation follows the original schema. Migration deep-merges the defaults, as in the original.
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
| Anki versions (§8.4 #14) | 25.09 (the minimum), latest stable, latest beta; installed with pip as `aqt[qt6]` |

Pushes run Linux on all Anki versions, plus the other systems on latest stable. The full matrix runs at night (`nightly.yml`) and before a release, once the push's own runs are green (at night: once they have ended, so that one red part hides nothing), and only what of it that commit has not run yet.

- **One run for each system** (`linux.yml`, `windows.yml`, `mac-intel.yml`, `mac-apple.yml`), and one for each Mac job: none waits for another. The scenarios are shared out by their measured time (`--part`): three jobs on Linux, four on Windows, four on the Intel Mac (GitHub gives us five Macs and twenty machines at a time). After each run, `pipeline.yml` (`scripts/pipeline.py`) does what comes next: it starts a run again that got no machine from GitHub (never one that really failed), starts the full matrix, or the release. Once all have ended, its summary says which job ended last and why, and which part took much longer than its sisters (`scripts/balance.py`): no fault, but a hint to share out anew.
- **Windows tests with the Qt that Anki's own installer brings**, which most users have, the other systems with the newest that fits.
- **The engine is built once** for the same sources (`.github/engine-key.sh`) and kept only when its tests passed; `weekly.yml` builds each one anew. Its own tests run beside the scenarios, not before them. When it has to be built, the Rust libraries come from a cache that only main writes.
- **What a job installs is kept, too** (`.github/actions/tools`): Python with Anki, the pages' tools, and Linux's display packages, for a week at most, so that a new Anki is not missed.
- **A change of documentation only** starts nothing but `documentation.yml`.
- **`weekly.yml` lists the slow and the weak scenarios** of the last runs (`scripts/test_history.py`): each job writes down how long every scenario took and whether it failed.
- **A release tests nothing again:** `release.yml` publishes the engines that the green runs of the tagged commit have built.
- **Scenarios that are new or changed** run ten times on Linux and on the Intel Mac (`dev.py test-new`), in jobs of their own. One that fails runs ten times more in the same job, with a log of the page's events; the job stays red, but says whether it fails always, sometimes, or did so once.

**Experimental releases** (`experimental.yml`, by hand, only from main) are for developers and testers who want a change before the next beta. They wait only for the checks, the unit tests, a real installation, and every scenario that guards notes, cards and sound files (`tests/e2e/data-safety.txt`), on Linux and Windows. If both systems' own runs are green already for exactly that commit, their word and their engines are taken instead, for they run all of that and more. All other tests start afterwards. Each has a number of its own (`1.0.0b3.dev1`), an engine of its own, a warning at the top, and the list of all changes since the last version, with the new ones marked; without that list there is no release. Nobody is offered one by an update.

### 8.3 Differential testing against the original

**Corpus:**
- `tests/corpus/manifest.json` lists every clip with its source, license and sha256.
- A few real recordings live in the repo, including the original's `e2e/fixtures/audio/`. `tests/corpus/build.py` makes every other clip from them with our FFmpeg, by the manifest's recipes, so nothing large is stored.
- What the corpus covers:
  - every extension of F-FLD-01;
  - mono and stereo;
  - 8–48 kHz, 16- and 24-bit;
  - video containers with audio;
  - lengths from 0.1 s to 10 min;
  - silent, clipped, noisy, music under speech, tonal languages;
  - corrupt and truncated files;
  - names with Unicode, `]`, spaces and HTML entities.

**Goldens:**
- `scripts/dev.py diff` runs the original's own processing code, from its last commit, beside the engine on every corpus clip × every operation × every parameter preset, with the same FFmpeg version. So these goldens need no storage.
- The neural goldens are produced on macOS or Windows CI runners, because the original has no Linux tools.
- They are stored with the engine's tests, made by the `make_*_goldens` scripts there.

**Pass criteria:**

| Output | Must match |
|---|---|
| FFmpeg-only operations | Byte-identical files. If an embedded version tag differs, the decoded PCM must be identical instead. |
| Neural operations | Residual ≤ −80 dBFS against the golden after decoding. |
| Praat analyses | Pitch and intensity equal within 1e-9 relative to parselmouth 0.4.7 on the same platform (Praat's own results differ between platforms where the compiler fuses multiply-adds). |
| Pause intervals | Identical. |
| Upper bound, for every case (D8) | Duration ±10 ms; same format, bitrate, sample rate and channels; loudness ±0.5 dB; pause cuts ±20 ms. |

### 8.4 Extra suites

| # | Suite | Definition | Cadence |
|---|---|---|---|
| 1 | Corpus | §8.3 runs over the whole corpus | engine change, nightly |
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
- its FEATURES.md IDs are covered by tests;
- the limits hold;
- ACCEPTANCE.md is ticked.

## 9. Milestones

Every milestone ends with its acceptance scenarios passing on Linux, every limit it touches holding, and CI green.

### M0: Prototype that measures the limits

- Repository skeleton, contracts and `scripts/dev.py`.
- An engine with static FFmpeg on Linux: `probe` and `render(speed)`.
- `engine_client` with restart.
- Editor core: mounting, toolbar with Play and Faster, status.
- An empty dialog host.
- The perf harness, which measures P1, P2, P3 (Faster), P6, P7, P8, P9, P10 (empty dialog), P11 and P12.
- CI: static checks and unit tests on 3 OS, a Linux engine build, Linux e2e.
- Non-blocking jobs that try FFmpeg static builds on Windows and macOS early.

**Exit:** every measured limit holds on the reference machine, or the owner has decided about the ones that don't.

### M1: Editor edits and history

- Every simple edit, plus convert, compress, share and folder.
- Split buttons and quick settings.
- Undo, redo and persistent undo.
- Playback, repeat, play after edit and the busy rules.
- F-FLD, F-TB, F-SPL, F-PLY, F-OPS-01..09, F-OPS-17..18, F-OPS-22..23, F-HIS, F-STA.

### M2: Graph

- Praat in the engine.
- Graph, zoom, cursor and selection, region delete and keep, region loops, marker shift, graph by default, language contours.
- F-GRA, F-OPS-21, F-TB-07, F-TB-18. P5.

### M3: Neural operations

- DeepFilterNet, RNNoise, DPDFNet and Spleeter.
- Silencedetect and Silero pause removal with preprocessing and artifacts.
- Pitch hum (both modes).
- F-OPS-10..16, F-OPS-19..20. P4.

### M4: Recording and chorusing

- F-REC, F-CHO, F-TB-21..24, F-GRA-02.

### M5: Presets, triggers, Batch and Export

- F-PRE, F-TRG, F-BAT, F-EXP, F-ENT-05.

### M6: Reviewer

- F-REV, F-ENT-04, F-ENT-06, F-ENT-07.

### M7: Settings and Diagnostics

- Dialog host with all views.
- Health check, support report and logs.
- F-SET, F-RUN-02..06, F-ENT-03. P10.
- From M1, moved here because they need this milestone: the toolbar's Settings button (F-TB-20, opens F-SET). The popovers' "See video" link (F-SPL-05) is already built: Anki itself opens plain `https` links in the browser, so it needs no bridge command.

### M8: Migration, languages and packaging

- Import from the original (§6) and the 7 locales.
- Engine download, repair and install from file (§7).
- Release pipeline, and suites #9 and #10.

### M9: Windows and macOS

- Engine builds for all targets.
- Acceptance and every suite on all OS and Anki versions.
- Then the parity review against FEATURES.md, the owner's hands-on feedback and fixes, and the release.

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
scripts/dev.py         the one task runner: setup, build, check, test-e2e, perf, diff, fuzz, acceptance-status, pack-engine, pack-addon
docs/spec/             this specification
.github/workflows/     linux.yml, windows.yml, mac-*.yml (push), pipeline.yml (what comes next), nightly.yml, weekly.yml, release.yml, one.yml (one scenario, many times, by hand; the slow computer and the long working day at night)
```

- **Local Anki for e2e:** `.venv-tests/venv`, with Anki 26.11 and Qt 6.11. CI installs each Anki version with pip.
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
- changing anything a user can see beyond §3;
- dropping a test scenario;
- changing a decision in §2.
