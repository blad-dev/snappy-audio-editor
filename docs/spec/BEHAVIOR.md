# What the add-on does today

The one document of what users get. It has no past: what the original did otherwise, and why, is in [HISTORY.md](HISTORY.md).

- **F-…** numbers come from the inventory of the original, **C…** numbers from what was agreed with the owner since. Both stay for ever: code, tests and commits name them ("SPEC C72" is C72 here). A new behavior gets the next C number in its area, with the owner's date.
- What is not written here looks and behaves as in the original (`git show original-1.9:<path>`; its texts: `addon/anki_audio_quick_editor/locales/en.json`). **Anything a user can see is changed only with the owner's yes**, and then here in the same commit.
- The speed limits are in [limits.toml](../limits.toml), the design in [SPEC.md](SPEC.md), the scenarios that prove it in [ACCEPTANCE.md](ACCEPTANCE.md).

## F-ENT: Entry points

- **F-ENT-01: Start.** The add-on begins at `main_window_did_init`: it brings the settings up to date, begins its log, checks the engine, and connects itself to the editor, the browser, the review, the rules and the Tools menu. Each of its hooks is guarded: an error in one is logged, and the others and Anki go on.
- **F-ENT-02: Install and delete hooks.** `addon_manager_will_install_addon` and `addons_dialog_will_delete_addons` release every file handle the add-on holds, so Windows can replace or delete the files. `addon_manager_did_install_addon` reopens them.
- **F-ENT-03: Config button.** `setConfigAction` makes the Add-ons → Config button open the add-on's own Settings dialog instead of Anki's JSON editor.
- **F-ENT-04: Tools menu.** Tools → *add-on name* submenu with:
  - "Show/Hide audio editor": the reviewer toggle. Its label and enabled state refresh on `aboutToShow`.
  - A separator.
  - "Settings".
- **F-ENT-05: Browser menu.** The Cards menu gets "Run Audio Batch Operation…" and "Export Audio…".
  - Both first wait until the browser's editor has stored what was typed.
  - Warnings: "No cards are selected." and "The selected cards do not expose any note fields."
- **F-ENT-06: Reviewer context menu.** A separator, then "Show/Hide audio editor".
- **F-ENT-07: Card Templates window.**
  - A rich-text hint about `{{aqe-audio-panel:FieldName}}`, with a "Watch the setup video" link.
  - An "Add audio Editor" button next to Add Field. It opens Anki's field picker and inserts the filter tag, and it is hidden on the Styling tab.
- **F-ENT-08: Keys.** The shortcuts of C20 hold in editors and in the review, the keys of the graph (F-GRA) inside it.
- **C50: Two copies (owner, 2026-12-25).** With this add-on installed and on twice, from AnkiWeb and from a file, one of them asks at the start which one to turn off. "Keep both" is not asked again.

## F-FLD: Which fields get controls

- **F-FLD-01: Supported extensions.** A field gets controls when its HTML contains a `[sound:…]` reference with one of these extensions: aac, flac, m4a, mp3, oga, ogg, opus, wav, webm.
- **F-FLD-02: Which reference.** The toolbar begins with the first supported one, and the user can pick another (C8). If no reference has a supported extension, the field gets no controls.
- **F-FLD-03: Parsing.** The parser tolerates `]` inside filenames and HTML entities.
- **F-FLD-04: Per-field state.** State is kept separately for each field ord:
  - quick settings
  - playback
  - graph
  - selection
  - history
  - busy flag
  - status
- **F-FLD-05: Where controls appear.** Controls appear in these places:
  - the Add, Browse and Edit Current editors
  - Edit Current from a filtered deck, including fields that render late
  - the Reviewer (F-REV)
- **C8: Several audio files in one field.** A field with two or more supported files gets one toolbar with a file picker: a chip with the position and name (`1/2 sentence.mp3 ▾`) picks the file that the toolbar, graph and history act on. It starts on the first file; fields with one file have no chip. Each file has its own edit state, undo/redo and persistent undo, and an edit replaces only that file's reference. In the stored history a file's history is the chain of `old_filename` → `new_filename` rows in its note and field. Batch, presets and rules work on the first file, Export on all. (F-FLD-02, F-HIS)
- **C39: Anki's new editor (owner, 2026-12-23).** The toolbar also works in `aqt.editor.NewEditor`, the Svelte editor that Anki 26 opens with an experiment or with Shift, in Add, Browse and Edit Current. There the page has the note, and Python only its id: our `editor-svelte.js` looks every 250 ms and tells `new_editor.py` which note it shows and what changed, and puts edits in. Anki stores them. Anki's page reads the note anew whenever one was stored, also by itself 0.6 s after the last key, over what was typed meanwhile and with the caret at the field's end. So Python tells the page first what is stored, and it reads the note only when that is neither what it has nor what it stored itself in the last 5 s, nor before an Undo: a change by a trigger, another window or another add-on is read as ever. An edit goes in when the user pauses typing (0.4 s, and until an input method has finished and no tag is being typed) or goes on (Add, another note, closing), changes only its sound in what the field has by then, keys pressed during it take effect after it, in their order (a paste or a format such as bold between them is dropped), Anki's own save, as it goes on, waits for the edits and the keys, and the caret stays where it was. An edit that a late reading of the page takes back goes in again, but one that the user undoes in Anki stays undone. Neither the keys nor Anki wait for ever: only until nothing has come from Anki's server for 5 s, and 20 s in all, both counted in the page's own turns. By the clock the keys were let go after 3 s, and a slow computer's reading, still on its way, took them away (2027-01-01). A Mac gives the page of a hidden window hardly any time, and Anki hides a window before its page has stored the note: the page is told of it 30 s later. A toolbar also comes when audio is added to a field that had none. Triggers run as with the classic editor. Anki's page sends a save while the one before is still on its way; a busy computer can store them in the wrong order, and a typed tag was gone. Our script sends each once the one before is answered (at most 5 s). Anki's page says "saved" once its fields are stored, and the window closes then, with a tag still waiting: so our script lets "saved" through once nothing waits any more (at most 5 s; an Intel Mac, 2027-01-01). (F-FLD-05)
- **C74: After a full disk the note is stored after all (owner, 2026-12-31).** Anki stores a change of the editor once. If the disk is full it says so and does not try again: the editor goes on showing the change, and it is gone with the next note. So the add-on holds the fields and tags that could not be stored and tries again every 2 s once 1 MB is free, also when the editor shows another note or is closed, and a last time when the profile closes. It is a change of the note as any other, so Anki's Undo takes it back. A note that was changed elsewhere since, or deleted, stays as it is. What is still not stored when Anki closes is lost: there is no room to write it down either. (F-FLD-04, F-HIS-02)

## F-TB: Editor toolbar

- **F-TB-01: Visible by default.** every button but those of F-TB-02.
- **F-TB-02: Hidden by default.** Convert, Pitch Hum, Volume − and Volume +.
- **F-TB-03: Per-button settings.** Each button has a display mode, `text` or `icon` (`editor_button_modes`), and a visible/hidden setting (`visible_editor_buttons`). An empty list hides every configurable button, including Settings.
- **F-TB-04: Preset button.** It appears only when at least one preset exists.
- **F-TB-05: Panels.**
  - The chorusing panel holds Back and Forward.
  - The record-play-yours panel shows or hides as one unit: record-voice, play-recording, share-recording, show-recording-file.
- **F-TB-06: Play.** A split button. Play/pause plays the selected region if there is one, otherwise the whole clip. Repeat is a checkbox in the split menu.
- **F-TB-07: Graph.** A split button that draws the inline graph. The label becomes "Redraw" once a graph is shown.
- **F-TB-08: Folder.** Reveals the current media file:
  - macOS: `open -R`.
  - Windows: `explorer /select,`.
  - Linux: `xdg-open` on the parent folder, falling back to QDesktopServices.
- **F-TB-09: Share.** A split button that uploads to Catbox (permanent) or Litterbox (`time=72h`) and copies the URL to the clipboard. The note is unchanged. It uploads the file that the page showed, or none.
  - Timeout 60 s, User-Agent `<addon>/1`.
  - Status: "Copied Catbox link…".
- **F-TB-10: Preset.** A split button whose menu lists the saved presets; the primary segment runs the selected one. Status texts: "Running {preset}…" and "Preset made no changes."
- **F-TB-11: Convert.** A split button with a format picker. Converting to the format the file already has is a no-op with the status "Already in X format."
- **F-TB-12: Compress Audio.** A split button with level gentle / normal / aggressive and advanced caps (bitrate, sample rate, channels). The menu shows the source's current metadata.
- **F-TB-13: Shorten Pauses.** A split button with aggressiveness, detector and advanced parameters.
- **F-TB-14: Denoise.** A split button with the method (names: C28; Dialogue: C79) and, for Speech, strong, its aggressiveness.
- **F-TB-15: Pitch Hum.** A split button with mode Pitch-to-hum or PitchTier and a "Hum it now" button.
- **F-TB-16: Slower / Faster.** The grouped split "Speed": a shared speed-step menu with "Make slower" and "Make faster".
- **F-TB-17: Volume − / +.** The grouped split "Volume": a shared dB-step menu with "Make quieter" and "Make louder".
- **F-TB-18: Delete Region / Delete the rest.** Plain buttons, also shown in the selection toolbar. Both need a graph selection. A third, Copy Region, puts the selection into a further file (C14), with an arrow beside it for another field (C18).
- **Further buttons.** Same Loudness (C17), Copy to field (C18), Mouth De-click (C69) and De-reverb (C81).
- **F-TB-19: Undo / Redo.** History split buttons. The primary segment moves one step. The menu lists up to `editor_history_size` (max 100) operation summaries, and clicking one jumps several steps. The jump is validated in Python.
- **F-TB-20: Settings.** Opens the Settings dialog. Everything that is open follows them (C41).
- **F-TB-21: Record / Stop.** A split button with the countdown seconds. Without a graph it draws it first (C42).
- **F-TB-22: Play yours / Pause yours.** Plays the learner's take. Disabled until a take exists.
- **F-TB-23: Share yours.** Uploads the learner's take to the field's share target.
- **F-TB-24: Show yours.** Reveals the learner's WAV in the file manager.
- **F-TB-25: Folded to one line.** (Owner, 2026-12-26 and 27.) The arrow first in the toolbar folds the editor to
  one line: arrow, Play, the file's name (or the file chip) and the status. A click on the line opens it. It holds for
  every sound until it is changed, also after a restart: the arrow and Settings → General are one switch
  (`editor_folded`). Play, Undo, Redo and the edits work from their shortcuts; what needs the graph or a menu opens the
  editor first. No graph is drawn by itself while it is folded. The shortcut "Fold or open the audio editor" has no key
  at first.
- **F-TB-26: A closed field of Anki.** Our editor goes away with the field (`editor_hides_with_field`) and comes
  back with it. Its sound still plays by itself, unless `play_hidden_fields` is off.
- **C14: Copy Region (owner, 2026-12-23).** A button of the selection toolbar renders the selected region into a new file and puts its sound tag right after the file's own, behind those copied from it before. The file itself, its history, graph and selection stay as they are, so a word and its sentence are both on the card. Undo does not take the copy away: it is a file of its own, removed by deleting its tag. (F-TB-18, F-OPS-21, F-SET-02)
- **C18: Copies into other fields (owner, 2026-12-23).** Copy to field puts the current file's tag at the end of another field of the note, the arrow beside Copy Region does so with the selected region. A right-click on the selection opens Play selection, Copy Region, Copy to field, Delete Region and Delete the rest. A field without audio gets its toolbar at once. After every copy the status offers "Remove again": it takes the tag out. Its file stays in the media folder, also one made for the copy: Anki's own Undo can bring the tag back. Check Media finds it once no note uses it (owner, 2027-01-01). (F-TB-18, F-GRA-06, F-STA-01, F-SET-02)
- **C20: Keyboard shortcuts (owner, 2026-12-23).** Settings → Shortcuts gives any toolbar button a key combination or none (`keyboard_shortcuts` holds what differs from the defaults). Defaults: Play Ctrl+Shift+Space, Graph Ctrl+Shift+G, Record and Compare (C31), Undo Ctrl+Shift+B ("back"), Redo Ctrl+Shift+Y (owner, 2026-12-27; Undo had Ctrl+Shift+Z, which is the Redo of the page's text and of Anki, and stays theirs; Ctrl+Shift+U is the Unicode key of IBus on Linux); on a Mac Undo ⌘⇧J and Redo ⌘⇧K, as ⌘⇧Z is Redo there. They act on the field being typed in, else on the first one with audio, and work for hidden buttons; tooltips show them; most keys that Anki uses are refused. Those that only its browser's menus have (G, S, L with Ctrl+Shift) are the toolbar's while the focus is in the editor's page, and Anki's elsewhere in that window. After a click on the graph, Space plays and pauses, but not in a review, where it is Anki's. (F-TB, F-PLY-01, F-SET, F-STA-02)
- **C31: More shortcuts (owner, 2026-12-23).** Record has Ctrl+Shift+S and Compare Ctrl+Shift+L; the same key ends what it began. Stop has Ctrl+Shift+O, the copy of a recording Ctrl+Shift+K (⌘⇧E on a Mac, where K is Redo). Compare, the copy of a recording (C33) and Stop (C32), which have no button in the toolbar, can have a key in Settings → Shortcuts too. A key that cannot do anything yet says why in the status line. Rule for later: a new feature that suits a shortcut gets one, and the owner is asked which. (F-TB-21)
- **C36: Share asks once (owner, 2026-12-23).** Before the first upload to Litterbox and before the first to Catbox a question says where the file goes, that everyone with the link can hear it, and how long it stays there. After Share it does not come again for that service (`share_agreed`); after Cancel nothing is sent. (F-TB-09)
- **C28: Plain names (owner, 2026-12-23).** The Denoise methods are Standard, Light, fast, Speech, strong and Voice without music, the pause detection is By volume or By voice; the method's own name (DeepFilterNet, RNNoise, DPDFNet, Spleeter, FFmpeg, Silero VAD) stands under it in small print. The status, the tooltips and the history use the plain names. (F-TB-13, F-TB-14, F-SET-02)
- **C42: Recording is there from the start (owner, 2026-12-24).** The Record / Play yours panel is among the buttons shown by default. Record works without a graph: it draws it first, as Graph does, and records then. If that fails nothing is recorded. The button is red once the graph is there. Convert, Pitch Hum and Volume stay hidden by default. (F-TB-01, F-TB-21)
- **C80: The editor folds to one line (owner, 2026-12-26, 27 and 31).** The same toolbar with two classes on the page (`sae-folded`, `sae-away`), so an edit, a recording or a playing sound goes on. One switch for all sounds and editors, kept in the settings; it starts open. Folded, no graph is drawn by itself, and what needs room opens the editor first. An error is there in full. Our editor goes away with a closed field of Anki, whose sound still plays by itself: both can be turned off. (F-TB-25, F-TB-26)

## F-SPL: Split-button rules

- **F-SPL-01: Two segments.** The primary segment runs with the field's current value. The secondary segment opens a popover.
- **F-SPL-02: One popover at a time.** A popover closes on an outside click, Escape, opening another popover, or dispatching a command.
- **F-SPL-03: Clamping.** The frontend clamps values, and Python validates them again.
- **F-SPL-04: Promote to default.** Every popover has "Promote these settings to default", which writes the values to config. Status: "Saved quick settings as defaults."
- **F-SPL-05: Help in popovers.** Every popover has a description and, but for Compress Audio, a "See video" link.
- **F-SPL-06: Defaults after a settings change.** Defaults come from the config. When Settings change, only the field-local values the user has not edited follow the new defaults.
- **C29: The menus' main button is blue, and preset steps are dragged (owner, 2026-12-23).** Run, Draw and the like look as Save does in Settings. A preset's steps have a grip instead of Move up and Move down: it is dragged, or moved with the arrow keys. (F-SPL-01, F-SET-03)

## F-GRA: Graph

- **F-GRA-01: What it draws.**
  - a grey intensity area
  - a green pitch line, broken at unvoiced gaps
  - Hz axis labels and a time axis
  - a cursor line with a flag showing time and pitch at the cursor
  - a playback progress line
  - a spinner while analyzing
- **F-GRA-02: Learner overlay.** The learner's pitch is drawn over the graph, aligned at `startCursorMs`. Its voice starts where the clip's does, and it can be dragged sideways or moved with Alt and an arrow key (C23). Earlier attempts stay, drawn faintly (C24).
- **F-GRA-03: Graph area controls.** An inline Play button, and a live settings bar with voice range and a "Connect holes" slider.
- **F-GRA-04: Zoom.**
  - Buttons: fit, zoom in, zoom out, zoom to selection.
  - The mouse wheel zooms; shift-wheel and the horizontal wheel pan.
  - Keys: `+`/`=` zoom in, `-`/`_` zoom out, `0` fits, ArrowLeft/Right pan by 20%.
  - Limits: minimum view 250 ms, zoom factor 1.25, selection padding 10%. Zooming out goes on until the whole clip shows (C9).
- **F-GRA-05: Cursor.** A click or drag sets or scrubs the cursor. Playing audio pauses during the drag and resumes after it.
- **F-GRA-06: Selection.**
  - Shift-drag creates a selection: minimum 50 ms, 4 px drag threshold.
  - Dragging an edge resizes it.
  - Clicking outside it extends it to that point.
  - Escape cancels the gesture.
  - Backspace with the graph focused deletes the region.
- **F-GRA-07: Selection marker shift buttons** (`selection_marker_shift_buttons_enabled`). They move the selection start or end to the previous or next marker. They are disabled, with a tooltip, when there is no earlier or later marker, when the move would cross the other edge, or when the selection would become too short.
- **F-GRA-08: Redraw on resize.** The graph redraws when its width changes.
- **F-GRA-09: Graph by default.** With `show_graph_by_default`, graphs for every audio field are drawn automatically, one after another.
- **F-GRA-10: Analysis cache.** An LRU of 32 analyses, keyed by path, size, mtime and graph settings.
- **F-GRA-11: Analysis settings.**
  - Voice range floor/ceiling: bass 50–300, low 60–400, general 75–500, high 100–700, child 150–1000 Hz.
  - Recording condition sets the silence threshold, voicing threshold, minimum RMS and minimum correlation. `auto` uses the `normal` profile.
  - Voice lock sets the octave and voiced-unvoiced costs.
  - Smoothness sets the time step and median window: raw 5 ms/1, balanced 10/1, smooth 10/3, very_smooth 20/5.
  - Gaps up to `graph_connect_short_dropouts_ms` are bridged.
  - Analysis uses Praat `To Pitch (ac)` and `To Intensity`.
- **F-GRA-12: Language contours.** The graph shows real tone and pitch-accent contours. These cases from `e2e/test_editor_language_contours.py` are part of the acceptance suite:
  - Japanese nakadaka (drop inside the word)
  - Japanese odaka (drop on the particle)
  - Mandarin tone 3 (dip)
  - Vietnamese hỏi (dip)
  - Vietnamese ngã (broken rise)
  - rising and falling tones in general
- **C9: Graph and playback (owner, 2026-12-21).** Play with a selection, from a stop, starts at the cursor. Zooming out stops at the clip's length, however long it is. The graph shows Hz labels. Graphs that draw themselves (`show_graph_by_default`) do not lock the toolbar (owner, 2026-12-22). (F-PLY-04, F-GRA-04, F-GRA-01, F-GRA-09)
- **C45: Redraw asks before it takes attempts away (owner, 2026-12-24).** With attempts on the graph, Redraw first says in the status line how many it removes, with "Keep them" and "Redraw" (C24). (F-TB-07)
- **C61: An MP3's graph lies on its sound (owner, 2026-12-27).** Praat's own MP3 reader drops 625 samples of every file, whatever its header says of its lead-in. So FFmpeg decodes MP3s for Praat, as the page does to play them, to the same sample; Pitch Hum of an MP3 moves with it. (F-GRA-01, F-GRA-10, F-OPS-19, F-OPS-20)
- **C66: The right button drags (owner, 2026-12-27).** In a zoomed graph a drag with the right button moves the view, with the sound under the pointer. With Shift it moves the selection at its length, and the cursor with it; the view goes along once the selection comes to its edge (owner, 2026-12-28). Both end at the clip's ends, and Escape takes them back. Without a movement (4 px) it is the right-click of C18, whose menu then opens at the release. Where nothing can move, the right button does what it did. The Help says it, and names Shift and the wheel, which move the view as before. (F-GRA-04, F-GRA-06)
- **C67: A selection can be cancelled (owner, 2026-12-27).** An X behind a thin line at the end of the selection's toolbar, Escape and the last entry of the right-click menu cancel the selection of a part: the graph is as if nothing had been selected, and the sound is not touched. It is one step for the toolbar's own Undo and Redo, before the edits, until the next edit or selection; Python is not asked. Escape does it only while our toolbar or graph was clicked last and nothing was typed elsewhere since: else it stays Anki's, whose Add window closes with it. An open menu, a drag and the countdown of a recording come first. (F-GRA-06, F-TB-18, F-HIS-01)
- **C77: Speaker's voice has Auto (owner, 2026-12-31), experimental; General stays the default.** One range for the whole clip: a first look from 60 to 700 Hz, with about 2,000 points at most, then from 0.75 times the lower quartile of the voice to 2.5 times the upper one (Hirst's method), within 50 to 1,000 Hz; General where there is hardly any voice. Two speakers are both in it. Pitch Hum uses the same range. Measured on 3 clips shifted to 9 heights each: 7.7 % of the frames wrong or missing, General 24.4 %, the best range chosen by hand 6.1 %; 20 ms more for a clip of a minute. (F-GRA-11)

## F-PLY: Playback

- **F-PLY-01: HTML audio.** All playback, including the learner's take, uses an HTML `<audio>` element in the webview, with the media URL served by Anki.
- **F-PLY-02: Repeat.**
  - Loops the selection, or the whole clip when nothing is selected.
  - "Pause between repeats": 0–10 s, with a "Repeating in Ns" countdown.
- **F-PLY-03: Play after an edit.** After a successful edit, the new file plays from the start of the effective region, keeping the repeat state from the moment the edit was dispatched. A stale edit, or one older than the latest, never plays.
- **F-PLY-04: Cursor and resume.** Playback starts at the cursor. Pause and resume work through the region-loop and resume scenarios of the e2e suite.
- **F-PLY-05: Unsupported codec.** When the webview can't play the format, AQE-PLAYBACK-002 appears with an inline "Convert to MP3" action. The action works even if Convert is hidden, and it uses an MP3 override bound to the source.
- **F-PLY-06: Native playback guard.** Playback goes only through the approved playback path.
- **C19: Slower and faster playback (owner, 2026-12-23 and 26).** A slider in the Play menu, 7 to 1600 %, what Chromium can play (it refuses less than 1/16 and more than 16), with stops close together around 100 %, at the same pitch and without a new file; "Save as default" keeps it (`playback_speed_percent`). (F-PLY, F-SPL-04)
- **C57: A card's sounds play as it opens in the browser (owner, 2026-12-26), in the window that edits the card under review, and in Add when a note that has sounds is opened there (owner, 2026-12-31).** 50 ms after a card is selected, so that passing by plays nothing, every sound of it plays once, one after another in the order of the fields; Repeat does not count for them. The toolbar and the graph show the file that is heard, and the field's first file again at the end. Another card, several selected cards, an open menu, which is about the file shown, Anki's preview, or anything the user does with playback or an edit ends it; a missing file is passed over. While the review shows only the question, only the question's sounds of that card are heard, in the Edit window as in the browser: the others would tell the answer. In Add, a sound that the note before had too, as in a pinned field, is not heard again. In no other window; not again on the note's other card while there are recordings to compare, not while Anki's preview is open, which plays the card itself, and not during a recording. `play_on_open`, `play_on_open_in_review` and `play_on_open_in_add`, all on by default, turn it off for each window.
- **C58: Play from the beginning (owner, 2026-12-26).** A shortcut without a button, Ctrl+Shift+W (⌘⇧U on a Mac, where ⌘⇧W closes windows): the clip, or its selected part, plays from its start, also while it plays or is paused, wherever the cursor is. It is for the field that plays or is paused, else for the one the other shortcuts act on (C20). (F-PLY-01)
- **C59: What is heard of a selection is what the cut holds, to the sample (owner, 2026-12-27).** "Literally the same", in every format. The page plays a part of a clip from a WAV copy in memory that ends where the part does: its own seeks are up to 30 ms off in an MP3, and a stop by the clock comes some 10 ms late. The attempt in Compare too. The engine counts a cut's times in samples; a part up to the clip's end has its last samples; and a cut of an Ogg Vorbis file with all its sound on one Ogg page is exact, too. What stays: an MP3, Ogg, Opus or M4A is encoded anew, which changes every sample a little; an M4A can end up to 21 ms of silence later, and a bare `.aac` has 21 ms of silence before its sound, for the format can't say otherwise; clips over 5 minutes have no copy; and a file whose sound changes on the way (an MP3 joined from mono and stereo, or from two sample rates) or is damaged in the middle: the page decodes and plays it only up to there, the whole clip too, while the cut holds all of it. With a cursor or selection in such a clip the status line says so (owner, 2026-12-27; a copy made by the engine is for a later version). (F-PLY-01, F-OPS-21, C14, C26)
- **C63: One sound at a time (owner, 2026-12-26 and 28).** Of all windows with our toolbar, and Anki's own player beside them, only the newest sound is heard: what started earlier stops, as with two fields of one note. It holds for a click and for a sound that starts by itself, for a clip and for an attempt. The page says that it starts (`playing`); Python has the page that played before stop, and Anki's player. When that starts (`av_player_will_play`), the page stops. A recording goes on. (F-PLY-01)
- **C71: A selection that has played starts again where the user works (owner, 2026-12-31).** Where a pass of a selection that is part of the clip begins once one has played, with Repeat and at the next Play: where the user clicked, if that is inside the selection and in view, else at the first part of the selection that is in view (`play_restarts_at` = `cursor`, the default). So the end of a long clip can be trimmed without selecting and zooming anew. Settings has three other ways: at the selection's start (`selection`), at the start of what is in view (`view`), 1.5 s before the end border if that was moved last (`border`). "In view" is what the user has zoomed to, not where the graph followed the sound; it comes back with the next pass. Play itself begins at a cursor the user sees (C9). A new selection or a moved start border takes the cursor to its start. After an edit, with Back and Forward and with Play from start, it is the selection's start as ever. Without a selection a repeat goes back to where Play began. (F-PLY-02, F-PLY-04)
- **C78: Three repairs (owner's harder tests, 2026-12-31).** Pause in the moment a selection's sound ends no longer makes the next Play begin at the clip's start: it plays the selection. Wrong answers of the audio engine (§5.1) end neither its reader nor touch a file of the user; the edit fails and the note stays. In Anki's new editor, Python tells the page what is stored right before an edit is written: a page that has not read a change from outside yet reads the note first. When something else, such as a trigger, stores the note while the user types into it, the page does not read it over that: it puts both together, and where both changed the same words the user's stay (2027-01-01). (F-PLY-04, F-OPS-22)

## F-CHO: Chorusing and practice

- **F-CHO-01: Markers.** Markers are placed every `chorusing_marker_interval_ms` (50–10000) across the base selection. A marker row under the graph adds or removes a marker on click.
- **F-CHO-02: Practice region.** The active region runs from the active marker to the end of the base selection, starting at the last marker.
- **F-CHO-03: Back / Forward.** They move the start to the previous or next marker.
- **F-CHO-04: Auto-advance.** A Play-menu checkbox plus "Advance after N repeats" (1–20). The number is off while the checkbox is (owner, 2026-12-23). After N passes, the start moves to the previous marker (backward chaining), with the Play menu's pause between repeats between passes. With no marker left, playback stops.
- **F-CHO-05: Practice programs.** once, repeat, record-once, chorusing.
- **C2.** The commands of the page are `chorusing-back` and `chorusing-forward`. The settings keep the original's names, `aqe:chorusing-next` for Back and `aqe:chorusing-previous` for Forward. (F-CHO-03)

## F-REC: Learner recording

- **F-REC-01: Recording sequence.**
  - It draws the graph if there is none (C42), stops the sound, shows the countdown, then records. Earlier attempts stay (C24).
  - States: "Recording starts in Ns", "Recording…", "Stopping recording…", "Recording ready", "Recording failed".
- **F-REC-02: Backends.**
  - macOS arm64: `aqt._macos_helper.start_wav_record`.
  - Everywhere else: Qt `QAudioSource` from the default input into WAV. The first 0.3 s is skipped, 500 ms of padding is added at stop, and float input is converted to int16.
- **F-REC-03: Saving the take.** The take is saved to Anki media as `<stem>__aqe_voice_<stamp>_<gen>.wav`, analyzed with the field's graph settings and drawn as the overlay. The note is never changed.
- **C23: Your recording fits the clip (owner, 2026-12-23; the original's issues 27, 28 and 31).** A finished take is placed so that its voice starts where the clip's does, counted from the cursor; without a voice in one of them it starts at the cursor. Its line can be dragged sideways, or moved 10 ms at a time with Alt and an arrow key on the graph. While it records, the graph shows how loud the microphone is, and the status says when it hears nothing for two seconds. On Apple silicon the level is read from the file that Anki's recorder writes. (F-REC-01, F-REC-02, F-GRA-02)
- **C24: Several attempts (owner, 2026-12-23; the original's issue 21).** A new recording does not take the last one away: up to ten attempts on a graph stay, the chosen one in full strength, the others faint. Their numbers stand under the graph. A number chooses the attempt that Play yours, Share yours, Show yours and dragging mean; while one plays, another number goes on with that one. The bin beside them takes the chosen attempt away and puts its file into Anki's media trash. A new graph takes all of them away; their files stay in the media folder. (F-REC-01, F-REC-03, F-GRA-02, F-TB-22 to F-TB-24)
- **C26: Compare (owner, 2026-12-23).** A button beside the attempts' numbers plays the speaker once, whatever Repeat says, and then the chosen attempt; of both only the selected part, if one is selected. It is Stop meanwhile, and another number chosen during the speaker's turn is the one that follows. (F-REC-03, F-PLY-01, F-TB-22)
- **C27: A note's recordings can go to the trash (owner, 2026-12-23).** The recordings stay in the media folder and would be synced. After the user has left a note on which they recorded themself, by another note, the end of the review or closing the window, a line at the bottom of that window (Anki's own if it closed) offers to move them to the trash of Anki's media, where Tools → Check Media brings them back. Unanswered for 15 s it goes away and the files stay. A file that a note uses always stays. (F-REC-01)
- **C30: What becomes of the recordings without a question (owner, 2026-12-23).** The line of C27 has a third button, Always: these and all later recordings go to the trash of Anki's media when their note is left. Settings → General, Record holds the same choice (`recordings_after_note`): Ask, Move to trash, Keep. Files that a note uses stay in every case. (F-SET-02)
- **C33: A recording can go into a field (owner, 2026-12-23).** A button beside the attempts lists the note's fields, also the one it was recorded for; the chosen attempt's file is added at that field's end. The status offers Remove again (C18). The file then belongs to the note: neither the bin nor C27 and C30 move it to the trash. An attempt stays, too, once a copy of it was edited: it is what Undo goes back to (2027-01-01). (F-REC-03)
- **C34: Compare by itself (owner, 2026-12-23).** A switch in Record's menu and in Settings (`compare_after_recording`, off) plays C26's Compare as soon as a recording is there. (F-TB-21)
- **C35: Closeness (owner, 2026-12-23).** Beside each attempt's number stands how close its melody is to the speaker's, 0 to 100 %. Only the ups and downs count: the two lines are laid over each other at their own height, one stretched along the other, and what still differs is measured against how much both voices move. A recording of only the start is compared with the start, up to the end of a word; with a part selected, with that part. Without enough voice there is no number. It is a measure for the user's own attempts: another native speaker's same word reaches about 45 to 75 %. (F-REC-03, F-GRA-02)
- **C40: A forgotten recording ends by itself (owner, 2026-12-24).** After 5 minutes a line in the window of the recording asks whether it is still used. Without an answer it ends after another 5 minutes, as with Stop: the take is drawn and stays, and the status says why. After "I am still using it" the question comes again 10 minutes later. "Stop recording" ends it at once. Settings → General, Record holds the three times (1 to 120 minutes) and a switch for the whole. (F-REC-01, F-SET-02)
- **C44: A countdown can be called off (owner, 2026-12-24).** While the numbers count down, Record is Cancel; it, its key, the Stop key and Esc end the countdown, and nothing is recorded. Neither is anything after a Stop while the graph for the recording is still drawn. (F-TB-21)

## F-OPS: Audio operations

These apply to every operation.

- **F-OPS-01: Output name.** `<stem>__aqe_<YYYYmmdd_HHMMSS_ffffff>_<8hex><ext>`, at most 120 bytes; the stem keeps its letters (C64). The file is rendered into a temp dir, then added through Anki's media API.
- **F-OPS-02: Never destructive.** The original file is never touched. Older generated files are kept. A failure leaves the field unchanged, writes no history and doesn't autoplay.
- **F-OPS-03: Output format "source".** Keeps the source extension if it is one of mp3, m4a, aac, wav, flac, ogg, oga, opus, webm; otherwise writes mp3.
- **F-OPS-04: Codecs.**
  - mp3: libmp3lame at the source bitrate, or `-q:a 4`.
  - m4a/aac: native `aac` at 192k; aac files use the ADTS container.
  - wav: pcm_s16le, or pcm_s24le for high bit depth.
  - flac: `-compression_level 5`.
  - ogg: libopus if the source is opus, otherwise libvorbis, at 128k.
  - opus/webm/oga: libopus, and libvorbis for a Vorbis source in oga or webm (C7).
  - The source sample rate and channel count are kept.
- **F-OPS-05: Accumulating edits.** Speed, volume and pause removal accumulate in an edit state:
  - Speed is multiplied or divided and clamped to `min_speed`…`max_speed`.
  - Volume is clamped to `min_volume_db`…`max_volume_db`.
  - Pause removal is a flag.

  The file is always re-rendered from the session's base file.
- **F-OPS-06: Special transforms.** convert, compress, denoise, pitch hum, region delete and presets render from the current file and make the result the new base.
- **F-OPS-07: Filter chain.** `atrim,asetpts`, then `volume=XdB`, then `atempo` steps, each within 0.5–2.0. Pause removal uses a filter_complex script: split, atrim per segment, concat, then volume and atempo.
- **F-OPS-08: Slower / Faster.** `speed_step` 1.5 (range 1.01–5), `min_speed` 0.2, `max_speed` 5.
- **F-OPS-09: Volume.** `volume_step_db` 15 (range 1–40), limits −40 to +40 dB.
- **F-OPS-10: Shorten Pauses.** Silences are cut, not sped up.
  - silencedetect presets (threshold dB / min silence s / min speech s / preprocess):
    - gentle: −42 / 0.45 / 0.12 / on
    - normal: −45 / 0.30 / 0.10 / on
    - aggressive: −52 / 0.14 / 0.04 / on
  - Silero presets (probability / min silence / min speech / preprocess):
    - gentle: 0.55 / 0.70 / 0.12 / off
    - normal: 0.50 / 0.45 / 0.10 / off
    - aggressive: 0.85 / 0.15 / 0.04 / off
  - Advanced parameters can be overridden for one operation.
  - Optional DPDFNet preprocessing runs on the detector's input only.
  - Silero runs on 16 kHz mono.
  - Speech islands shorter than min speech are merged; silences shorter than min silence are dropped.
- **F-OPS-11: Pause debug artifacts.** Kept under `<addon>/aqe_artifacts/<run_id>/`:
  - `manifest.json`
  - the working WAVs
  - stderr logs
  - interval JSON

  They are deleted after 30 days (C3).
- **F-OPS-12: Standard denoise.** 48 kHz mono s16 WAV → DeepFilterNet (`-D`, plus the post-filter when `deep_filter_post_filter` is on) → re-encode.
- **F-OPS-13: RNNoise.** 48 kHz mono s16 raw → RNNoise → encode.
- **F-OPS-14: DPDFNet.** Attenuation limit 6, 12 or 18 dB (gentle / normal / aggressive; default 12) → encode.
- **F-OPS-15: Spleeter ("voice only").** 44.1 kHz stereo → 2-stem Spleeter (fp16 models, 1 thread) → encode the vocals stem.
- **F-OPS-15a: Dialogue (Bandit v2).** 48 kHz mono → the speech stem → encode (C79).
- **F-OPS-16: Denoise failures.** A failure records a support incident and adds a "support report" hint to the status.
- **F-OPS-17: Convert.** Targets mp3, m4a, wav, flac or source. Converting to the format the file already has is a no-op; in batch it is a SKIP.
- **F-OPS-18: Compress Audio.**
  - Always writes MP3.
  - Profiles (max kbps / min kbps / multiplier / sample-rate cap / channels):
    - gentle: 96 / 48 / 0.80 / 44100 / 2
    - normal: 64 / 40 / 0.65 / 32000 / 1
    - aggressive: 40 / 24 / 0.50 / 22050 / 1
  - It never upsamples and never raises the bitrate above the source's.
  - User caps: 16–320 kbps; sample rate one of 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000; 1–2 channels.
- **F-OPS-19: Pitch Hum, direct mode.**
  - Praat pitch and intensity, then octave-spike removal, median smoothing, and dropping voiced islands under 30 ms.
  - A harmonic hum at 22050 Hz: harmonics 1/2/3 at 0.72/0.2/0.08, 15 ms ramps, 70 ms nasal onsets.
  - Encoded to the source's format.
- **F-OPS-20: Pitch Hum, `pitch_tier` mode.** Praat Manipulation/PitchTier resynthesis.
- **F-OPS-21: Delete Region / Delete the rest.**
  - Delete cuts [start, end] with atrim + concat. "Delete the rest" keeps only [start, end].
  - Rejected: an empty selection, deleting the whole clip ("Cannot delete the whole audio clip."), and keeping a selection that covers the whole clip.
  - The selection must belong to the current field and source.
- **F-OPS-22: One operation at a time.** Dispatching stops playback, cancels in-flight analysis and disables all controls. Commands for stale fields or sources are rejected.
- **F-OPS-23: Error codes.** Errors show as coded statuses with a help link:
  - MEDIA-001/002
  - RUNTIME-003 to 006
  - AUDIO-001
  - FILE-001
  - SHARE-001
  - PLAYBACK-002
  - GRAPH-001
  - RECORDING-001
  - UNDO-001
  - BATCH-001
  - SETTINGS-001
  - FRONTEND-999

  Permission errors on macOS and Windows get chmod/unblock guidance.
- **C7.** A Vorbis source in .oga or .webm keeps Vorbis (libvorbis, same sample rate and channels), as .ogg does. (F-OPS-04)
- **C10: Ogg and Opus (owner, 2026-12-23).** Denoise and Pitch Hum work on Ogg and Opus files: the result keeps the source's codec, at 128 kbit/s (a hum in Vorbis at 80, the most it takes at 22 kHz mono). Pitch Hum also works on M4A, which Praat alone cannot read. (F-OPS-12, F-OPS-19, F-OPS-20)
- **C11: More clips can be edited (owner, 2026-12-23).** MP3, AAC and Opus get the next sample rate they have, MP3 at most two channels; a clip joined from parts with other channels or rates is brought into its first part's format; where a file says no length (raw AAC, MP3 without a header, recordings of a browser), its packets are counted instead of FFmpeg's guess, which cut off the end; a WAV whose header promises far more sound than it has (16 MB and up: a program's placeholder) is analyzed by FFmpeg, as long as it is. (F-OPS-04, F-GRA-10)
- **C3.** Pause-removal debug folders under `aqe_artifacts/` older than 30 days are deleted. Cleanup runs in the background at most once a day. (F-OPS-11)
- **C17: Same Loudness (owner, 2026-12-23).** A button, Batch operation, trigger and preset step that brings a clip to −16 LUFS (ITU-R BS.1770-4, a mono clip counted as heard from both speakers) with peaks of at most −1.5 dB. One gain for the whole clip; only a clip whose peaks would go over is limited. A clip that has the loudness already, or no sound, gets no new file. (F-TB, F-OPS, F-BAT, F-TRG, F-SET-02)
- **C32: Stop (owner, 2026-12-23).** An edit, or a graph the user waits for, that runs longer than 0.8 s has a Stop beside its status. The engine ends the work, the note and its media stay as they were. An upload has none: it cannot be taken back. (F-STA-01, F-OPS-22)
- **C64: File names keep their letters (owner, 2026-12-27).** An edited file, a graph image and a recording are named after their sound with the letters and digits of every script, so `日本語.wav` becomes `日本語__aqe_….wav`. Spaces and signs still become one underscore. Anki allows a name 120 bytes, and longer names are cut there. The names in an export's zip and in the folders of Save tuning files keep only a to z. (F-OPS-01, F-BAT-04, F-REC-01)
- **C65: Add waits for the new sound (owner, 2026-12-28).** Add, by its button or its keys, while an edit or an Undo still runs in the Add window, or still waits for the page to say what was typed (5 s at most): the note is added once that is done, with the new sound, and once however often Add was pressed. When the edit fails or is stopped (C32), nothing is added; its status says why, and Add adds the note at once with the sound it has. It waits neither for an upload nor for a recording. Both of Anki's Add windows. (F-OPS-22)
- **C68: An engine that hangs keeps nobody waiting (owner, 2026-12-28).** While jobs run, the engine says every 5 s that it is alive, but only when it has used processor time: a job that waits for ever says nothing. An engine that owes a reply and gives no sign of life for 30 s is replaced; the edit fails, the note stays, and the status line says "The audio engine did not respond and was started again. Please try once more." 20 minutes are the limit for an engine that lives but never gets done. Before it is ready it has 2 minutes, for a virus scanner. Requests go to the engine on a thread of their own, as its full pipe could stop Anki's main thread. The time a computer sleeps does not count. Stop (C32) also comes to an edit that a shortcut started. (F-OPS-22, F-STA-01)
- **C69: Mouth De-click (owner, 2026-12-28).** As in the original's version 2.0. Its three filters, Speech / Mouth Click, Airwindows DeCrackle and Paradigm E Declicker, give the original's samples, computed in the engine; iZotope RX is left out, as it is a program the user would have to buy. A split button after Denoise, shown from the start (also once to users whose list of buttons was saved before): the filter, for Speech the levels Gentle (30 %, 65 %, 2 ms), Dialogue (50 %, 100 %, 5 ms) and Strong (80 %, 100 %, 5 ms), and sensitivity, strength and the longest click. Also in Settings, Batch, presets and rules, and taken over from the original's settings. A sound in which nothing is found stays as it is and the status says so. Mono and stereo at 8 to 192 kHz. (F-TB, F-OPS, F-BAT, F-PRE, F-SET)
- **C79: Denoise has Dialogue (owner, 2026-12-31: only if at least 2 dB better than Voice without music; measured 3.6).** Bandit v2, as in the original's version 2.0, takes the speech of films and series out of music and noises. Its model (81 MB, CC BY-SA 4.0) is not in the engine: `dialogue_model.py` downloads it at the first use to `user_files/models`, checks its sha256, and goes on with a broken download; the status says how far it is. Opening the menu fetches nothing. Stop ends the wait and not the download. Batch and triggers wait for it, too; after a failure they do not try again for a minute. With too little speech left, the edit ends with a message and the sound stays. So it does when less than 40 % of the speech that Silero hears before is speech afterwards (owner, 2027-01-01: a strong echo can take the voice away; measured 0 to 18 % where it was gone, 79 to 100 % elsewhere); the method's help says so. In the editor the message offers **Use it anyway**, which runs Dialogue again and takes its sound (owner, 2027-01-01); Batch, triggers and presets keep the old one. (F-TB-14)
- **C81: De-reverb (owner, 2027-01-01, after hearing nine samples).** The methods: DeepFilterNet3 (preselected; Denoise's Standard without its after-filter), WPE (as in NARA-WPE: 10 taps, 3 frames, 3 rounds), or WPE and then DeepFilterNet3. The menu calls them Standard, Gentle and Strong, with the methods in small print. The voice is as loud as before (C83), and the result as long as before. WPE works in pieces of a minute, so that the memory does not grow with the clip. A split button after Denoise, shown from the start (also once to users whose list of buttons was saved before); also in Settings, Batch, presets and rules. Presets and rules of the original come over, NARA-WPE as WPE and its other two as DeepFilterNet3; its preselected method does not. Mono and stereo at 8 to 192 kHz. (F-TB, F-OPS, F-BAT, F-PRE, F-SET)
- **C82: Denoise keeps the voice as loud as before (owner, 2027-01-01).** The models make a voice quieter, in a strong echo by up to 13 dB, and Voice without music makes every mono clip 3 dB quieter. A setting of Denoise, `denoise_keeps_loudness`, on by default, brings it back; off gives the sound as the model makes it. What counts is the sound that the source and the result share: the whole source's loudness is that of its noise, too, and would be up to 9 dB wrong. Measured with known voices in known noise: right within about half a dB when the noise is at least 10 dB softer, 1 to 5 dB too much when it is as loud. Never quieter (but see C84), at most 15 dB louder, and the peaks stay below full scale. (F-OPS-12 to F-OPS-15, F-SET-02)
- **C84: Cleaning makes no sound louder than it was (owner, 2027-01-01).** "Being startled by a really loud sound because of some model bug is not a pleasant experience." With the settings of C82 and C83 on, no 400 ms of the result are more than 1 dB louder than the loudest 400 ms of the source; else the whole result is made quieter by that. Off gives the sound as the model makes it, also then. (F-OPS-12 to F-OPS-15, F-TB)
- **C85: A result that an edit made far too loud does not play by itself (owner, 2027-01-02).** C84 can be switched off, and a fault can come from any edit. If the loudest 400 ms of a result are more than 6 dB above the source's and above -20 dB of full scale, the sound waits for Play, also after Redo, and until then no card that opens or is reviewed plays it by itself. The status says "This result is 18 dB louder than the original. Lower your volume before you play it." The file stays as it is. What Volume up was asked for does not count, and Loudness is never measured; of a preset each step counts, unless Loudness follows it. Measured in the engine, for edits in the editor only. In 2014 usual edits of 25 recordings it told nothing. After a restart of Anki, Undo and Redo play as always. (F-PLY-03, F-STA-01)
- **C86: The words under the pitch curve (owner, 2027-01-02).** After Transcribe, or by "Show words on graph" in its window, which writes nothing, each word stands below the curve in the middle of the time in which it is said; the pitch curve makes room for the row. The type is 12 px; if the words in view have no room it shrinks to 9 px, for everyone and without a setting, and below that words are left out. A word may stand up to 8 px beside its place. During playback the word that is heard lights up, and it shows even if it was left out. Two lines are a setting (`words_in_two_lines`). The words belong to the file: an edit takes them away, Undo brings them back; they are forgotten with the editor's page. TinyASR gives the whole sentence as one word in languages without spaces.
- **C87: Transcribe (owner, 2027-01-02, experimental).** The user chooses the language and the target, a field or the clipboard, once for each note type and can change them each time. An empty field gets the text at once, and so does one with sounds, pictures, frames or anything else but words, behind them; with words in it, the text is shown first, to correct, add or replace, or is always added at the end (`transcribe_always_adds`). Sounds and pictures stay, and "Remove again" takes the text back unless the field was changed since. What the user types meanwhile is stored first, and a field that has the caret shows the text, too. Check text compares without writing: a percentage, the words that differ, and the offer to take the text over. Batch leaves out fields with words or adds at their end, and never replaces; its log says which model it waits for. "Automatic" chooses among the user's own languages only. Models are downloaded at their first use or from Settings, and only those of our checked list. A large model is refused if free memory is too small, and given back 2 minutes after its last use. On the graphics card (`transcribe_on_card`, off) only the encoder runs; if that fails, the processor does the work until Anki's next start, and the user is told once. A download of a model can be canceled in Settings, for all who wait for it (owner, 2027-01-02): what has come stays, and the next one goes on from there; Batch does not begin it again.
- **C88: The readings of Japanese kanji (owner, 2027-01-02).** Text recognized as Japanese gets them (`transcribe_readings`, on), in the editor and in Batch. If a card of the note type uses `furigana:`, `kana:` or `kanji:` on the target field, they are in Anki's brackets (`私[わたし]は 猫[ねこ]`), otherwise above the kanji (`<ruby>`); the preview and the clipboard have brackets. Kana in a word belong to the text and not to the reading. Comparing a card's text leaves readings out. They come from MeCab's IPADIC (8 MB, downloaded at the first use), with fixed rules for what it reads wrong in everyday words: 一人, 二人, 日本, 行った, 後, the days of a month. They are not listened for: the recognition's own kana were wrong more often than the dictionary.
- **C89: A border outside the view waits at its edge (owner, 2027-01-02).** In a zoomed graph a border of the selection that lies outside the view has its handle at the view's edge, on its side: dashed, lower than a real one, with an arrow outwards, and its tooltip tells the border's time. A drag (4 px) brings the border under the pointer, so that it can be set precisely without zooming out; a click changes nothing. There is none when the whole selection is outside the view, and none on top of the other border. At least 50 ms stay selected, Escape puts the border back, and the drag is one step of Undo, as with a real handle. (F-GRA-04, F-GRA-06)
- **C83: De-reverb keeps the voice as loud as before (owner, 2027-01-01).** DeepFilterNet3 makes an echoing voice up to 13 dB quieter. A setting of De-reverb, `dereverb_keeps_loudness`, on by default, brings it back; off gives the sound as the method makes it. Measured as in C82, by the sound that the source and the result share, and against the source itself, also with both methods. With a voice in nine known echoes that is up to 1.5 dB nearer to the voice's true level than the loudness of the whole clip, which counts its echo, too; in real churches the result is up to 6 dB quieter than by that. (F-TB, F-SET-02)

## F-STA: Status, tooltips and help

- **F-STA-01: Status line per field.** It shows:
  - "Processing…"
  - operation-specific texts
  - operation summaries, e.g. "Increased speed to 1.5."
  - error codes with help links

  With `show_ffmpeg_commands` on, the status also shows the command line.
- **F-STA-02: Tooltips.** Rich tooltips, plus a reason on every disabled button: busy, loading metadata, recording active, no graph, no selection.
- **F-STA-03: Help popover.** Graph and region tips, button descriptions and video links.
- **C52: The Help is complete (owner, 2026-12-25).** It also has Preset, Markers, the record buttons and Settings, and two parts of their own: the user's voice, and what is good to know. (F-STA-03)

## F-HIS: Undo and history

- **F-HIS-01: In-memory undo/redo.** Kept per editor session and field: filename, edit state and summary.
  - A new edit clears redo.
  - Undo and redo trigger the post-edit playback and a graph redraw.
  - The history begins afresh for a file that did not come from our edits, or whose mtime changed (C62).
- **F-HIS-02: Persistent undo.** SQLite at `<addon>/user_files/persistent_undo.sqlite3`, table `persistent_undo_operations`. Columns:
  - collection_id, note_id, field_index
  - old and new field HTML, filenames
  - state JSON
  - sha256 and size of the old and new media
  - summary
  - created, undone and expired timestamps

  It survives closing the editor and restarting Anki. A restore needs matching media fingerprints, also of the file shown (one replaced under its name is another sound); files that are gone are passed over, and Check Media leaves the original and the last versions (C72). The history follows a sound into another field and out of a moved folder (C73). The menu shows up to 100 entries. Status "Persistent undo is unavailable…" when sqlite3 is missing.
- **C60: Redo goes on in the stored history (owner, 2026-12-27).** What was undone can be made again after the note was left, Anki was closed, or Undo went back into an earlier session. The way on from a file is the newest edit that was undone there; an edit made after an Undo takes the place of what was undone, as in the open editor. The same files are needed as for Undo, checked by their fingerprints. The schema stays as it is. A sound keeps its history when another one is taken out of the field, and an edit that fails or is stopped leaves the stored history as it was. (F-HIS-01, F-HIS-02)
- **C62: Our history follows Anki's Undo and Redo (owner, 2026-12-27).** Ctrl+Z in the browser is Anki's own Undo: it takes back a whole step of the note, often several edits and typed text at once. The file in the field says where in the stored history it stands: the edits that led to it are made, those that lead on from it are undone. So after Ctrl+Z our Redo makes the same edits again, one by one, and after Anki's own Redo our Undo takes them back. Our buttons still change only the sound, never the text. A file that did not come from our edits still starts afresh. Only for notes in the collection, as the stored history itself. (F-HIS-01, F-HIS-02)
- **C70: Edits of the Add window can be undone in the added note (owner, 2026-12-28).** The edits that led to a sound of the added note are written down with Add, from both of Anki's Add windows, and the browser's editor undoes them one by one. Those that were undone before Add are not kept. (F-HIS-02)
- **C72: Check Media leaves what Undo needs (owner, 2026-12-31).** No edit changes the original, but once no note uses it any more, Anki's Tools, Check Media offers it for deletion. So the original of each edited sound and its last versions are taken off that list before Anki shows it (`media_check_did_finish`), so Delete Unused leaves them, and the first line of the report says how many. "Last" are the ones before the file that the note shows; versions that were undone are not kept, nor anything of a note that is gone. Settings, Undo: on or off (`check_media_keeps_originals`, on) and how many versions (`check_media_keeps_versions`, 3; 0 to 100). Edits made before Anki's folder was moved or the profile renamed count, too. If the history cannot be read, the report says that originals can be deleted. Versions in between go, so Undo and Redo pass over files that are gone, to the next one that is there: one step then takes several edits, and its text says how many more ("(+2)"). It does not help where a file is deleted on another device, for there Anki knows no history of ours. Off the list goes, too, whatever is said in Settings, what is in use by now (2026-12-31): Anki reads the notes at one moment, and its page stores an edit 0.6 s later. That is what open editors show, what the notes changed since the check began name, and files of ours that have come since. A note in an open Add window counts like the others (2027-01-01). (F-HIS-02)
- **C73: The history follows its sound (owner, 2026-12-31).** The stored history knows a sound by the number of its field and by the path of the media folder. So that it holds when the fields of the note type get another order, or Anki's folder is moved or a profile renamed: when an editor shows a sound, its edits that were made in another field of the note go with it, unless that field still shows a version of it. Edits of a folder that is none of the profiles beside this one count as this collection's, where note and file are the same; those of another profile never do. A copy of an earlier version takes no history along. (F-HIS-02)

## F-BAT: Browser batch dialog

- **F-BAT-01: Operations.** graph, convert, reduce_size, denoise, dereverb, declick, remove_pauses, slower, faster, volume_down, volume_up, loudness, preset.
- **F-BAT-02: Field choices.**
  - Source field, grouped by note type.
  - Target field, needed only for graph.
  - For presets: an "Audio target field" (when the preset has transforms) and a "Graph target field" (when it has graph enabled).
- **F-BAT-03: Parameters for one run.** Speed step, volume dB, pause level/detector/advanced, output format, the method of Denoise (with DPDFNet's aggressiveness) and of De-reverb, Mouth De-click's filter and numbers, size-reduction level and caps. They apply to this run only; config is unchanged.
- **F-BAT-04: What gets written.**
  - Transforms replace the first supported reference in the source field.
  - Graph appends `<br><img src="<stem>__aqe_viz_<ts>.svg">` to the target field. The SVG is 620×150 and has dark-mode CSS via `prefers-color-scheme`.
  - Preset audio overwrites the audio target field with the source HTML, reference replaced.
- **F-BAT-05: Conflicts and undo.**
  - A field that changed during the run is skipped as a conflict. So is a note whose source field has another sound by then, or, where a preset copies the field, other text. The files made for nothing go to the trash of Anki's media.
  - The whole run is one merged undo entry, "… batch operation".
- **F-BAT-06: Running UI.**
  - Runs in the background with progress "Processed x/y notes. Current audio… Failures…".
  - Log lines `WROTE` / `SKIP` / `FAIL note <id>: msg`, then a summary.
  - Buttons: Start, Cancel (stops after the current note), Close, Copy Log.
  - Resource links.
- **F-BAT-07: Not in batch.** Region delete, pitch hum and undo.
- **C4.** The Batch "Target field" help text says what it does: "Where to put the graph image." Only graph uses it. (F-BAT-02)
- **C12: Files at the same time (owner, 2026-12-23).** A card at the end of Settings → General sets how many files Batch and Export work on at once (`batch_files_at_once`): Auto (half the cores, at most 4), 1, 2, 4 or 8, never more than the cores. (F-BAT, F-EXP, F-SET-02)
- **C48: Batch writes a preset's audio back to the source field (owner, 2026-12-25).** "Audio target field" follows "Source field" until the user chooses another. Else the content of the first field, often the headword, would be lost under the audio. (F-BAT-02)
- **C53: Batch warns before it replaces a field's content (owner, 2026-12-25).** When the audio of a preset goes to another field than the source, and that field holds something in some of the notes, the run first says in how many and shows an example. "Replace and Start" goes on, "Cancel" leaves everything as it is. "Turn this warning off" does so at once, and Settings opens at its line in "Batch and Export" and points at it for some seconds; the question stays. (F-BAT-04)

## F-EXP: Export Audio

- **F-EXP-01: Zip mode.** Entries are named `NNNN__note-<id>__<field>__NNN__<stem>.<ext>`, ZIP_DEFLATED.
- **F-EXP-02: Combined MP3 mode.** Each clip is staged as 44.1 kHz stereo WAV, `anullsrc` silence goes between clips, then everything is concatenated and encoded to MP3.
- **F-EXP-03: Options.**
  - Destination via a save dialog (`*.zip` or `*.mp3`).
  - Field checkboxes per note type; fields with audio are preselected.
  - "Silence between clips": default 1.0 s, max 10.
  - "Normalize volume": `loudnorm=I=-16:TP=-1.5:LRA=11`. In zip mode this converts the entries to mp3.
- **F-EXP-04: Every reference.** Export takes every supported reference in each field, not only the first.
- **F-EXP-05: Progress.** Progress, Cancel and a summary. A file that cannot be read counts as a failure, with a warning in the summary, and the rest is exported (owner, 2026-12-22). The description warns that more than 50 files is "very slow".

## F-REV: Reviewer

- **F-REV-01: Answer side, automatic.** Controls appear on the answer side only. With `enable_reviewer_editor` or the session toggle (F-ENT-04, F-ENT-06), the full control set is added for each audio field whose file is in the answer's AV tags or in the rendered `[sound:]` references.
- **F-REV-02: Template filter.** `{{aqe-audio-panel:Field}}` renders a "Show audio editor" button and a hidden mount point exactly where it is placed.
  - An explicit placement replaces the automatic one for that field.
  - It works even when the setting is off.
- **F-REV-03: Edits in the reviewer.** Edits go through an editor-like adapter: update the note, reload the card, re-render the side. The bridge routes add-on commands, JSON payloads and `focus:N`.
- **F-REV-04: Reset and toggle.** Answering a card resets the session and disposes the controls. The toggle lasts for the session only and doesn't change the setting.

## F-PRE: Presets

- **F-PRE-01: Shape.** A preset is `{id, name, steps[], graph{enabled, parameters}}`.
  - Step operations: convert, denoise, dereverb, declick, remove_pauses, slower, faster, volume_down, volume_up, loudness. reduce_size is not offered.
  - Steps run in order on staged temp files. With graph enabled, the graph is made from the final result.
- **F-PRE-02: Presets in the editor.** The final audio replaces the field. Graph-enabled presets draw the inline graph with the preset's graph parameters.
- **F-PRE-03: Default preset.** "Denoise, shorten pauses, louder": standard denoise, silencedetect normal with preprocessing, +15 dB.

## F-TRG: Triggers

- **F-TRG-01: Rule shape.** `{id, name, enabled, event add|edit, note_type{id,name}, source_field, action_type operation|preset, operation, preset_id, target_field, parameters}`.
  - target_field is required for graph.
  - The parameters are a snapshot of the Settings defaults taken when the operation is chosen.
- **F-TRG-02: Events.**
  - "add" fires on `add_cards_did_add_note`.
  - "edit" fires on `operation_did_execute`, only for a save from a non-Add editor that changed the note. The add-on's own changes are ignored.
- **F-TRG-03: Execution.**
  - Runs in the background; the latest run wins.
  - A state file keyed by a hash of the collection path stops the same file from being processed twice.
  - Results apply only if the source file and target fields are unchanged, through `col.update_note` and `operation_did_execute`.
- **C47: What others did is left alone (audit, 2026-12-24).** A change by another add-on during a batch run is not merged into the run's undo entry; the run goes on with a new entry. Several rules on one field know each other's results, and a rule does not repeat what the user undid. (F-BAT-05, F-TRG-03)
- **C49: Rules leave the toolbar's results alone (owner, 2026-12-25).** A rule that changes a sound does not work on what an edit, Undo or Redo in the toolbar has put into the field, neither then nor at later edits of the note. A graph that a rule draws still follows. Rules for new notes run once when the note is added, also on what the toolbar made in the Add window: they have not worked on it yet. (F-TRG-02, F-TRG-03)
- **C54: A rule says that its graph replaces the field (owner, 2026-12-25).** Under a rule's target field stands that the graph replaces everything in it. The field of the sound cannot be chosen: the graph would take the sound out of the note. (F-TRG-01)
- **C55: The toolbar writes a rule's format (owner, 2026-12-25).** When a rule converts a field's sound, alone or as a preset's step, the toolbar's edits of that sound write the rule's format at once: one file, encoded once, and Undo goes back as always. A format the user chooses in the toolbar, with Convert, Compress or a preset that converts, stays, also when the note is added, in later edits and after a restart (`user_files/chosen_formats.jsonl`), until the rule wants another one. While a note is added the rules for new notes count as well. The other rules and steps then keep the chosen format. The rule's form says so. (F-OPS-03, F-TRG-03)

## F-SET: Settings dialog

- **F-SET-01: Layout.** Tabs General, Presets, Triggers, Shortcuts (C20), Diagnostics & About, and a search (C76). Footer: Reset Defaults (with confirmation), Cancel, Apply (C43), Save. Save validates against the schema and shows a coded error on failure.
- **F-SET-02: General tab.** A card per toolbar button with "Show" and "Icon" toggles; Icon is locked for grouped panels. All settings: [§ Config keys](#config-keys).
  - Short silent videos for shorten pauses, chorusing and marker shift.
  - A "Settings button hidden" warning with an illustration when the Settings button is hidden.
  - "Show editor controls while reviewing".
- **F-SET-03: Presets tab.**
  - List, Add, Duplicate, Delete, Name.
  - Steps: add, drag (C29), remove, and edit each step's operation and parameters.
  - A "Create graph" checkbox with the graph parameters.
  - Validation: no empty names, no duplicate names, at least one step or a graph.
- **F-SET-04: Triggers tab.** List, Add, Duplicate, Delete, Name, Enabled, Event, Note type (from the collection), Source field, Action, Operation or Preset, Target field.
- **F-SET-05: Diagnostics & About tab.**
  - Settings: debug logging, with what the log has below it, and in an experimental version whether it has the notes' texts, too (off by default); Show Log File, show ffmpeg commands, windows after an error (C75).
  - Information:
    - add-on ID
    - collection availability
    - add-on folder
    - log file
    - release commit and message
    - runtime status
    - platform
    - runtime root
  - Buttons:
    - Run Health Check
    - Repair engine, Install engine from file…
    - Show Errors (C75)
    - Clear unused audios (opens Anki's `check_media_db`)
    - Reveal Support Report
  - Links: website, community, support and credits (see C6).
- **C1.** There is no key `enabled`: the add-on is turned off in Anki.
- **C5.** FFmpeg is inside the engine: no path to it can be set. "Show ffmpeg commands" shows an equivalent `ffmpeg` command line that reproduces the edit by hand. (F-SET-05, F-STA-01)
- **C22: Toolbar preview (owner, 2026-12-23).** Settings → General draws the toolbar as Show and Icon will make it, above the buttons' cards, where it stays in sight. (F-SET-02)
- **C25: Settings ask before changes are lost (owner, 2026-12-23).** Cancel, Esc, closing the window and quitting Anki or changing its profile ask "Save your changes to the settings?" with Save, Discard and Cancel, but only when something differs from what is saved. (F-SET-01)
- **C41: Everything open follows saved settings at once (owner, 2026-12-24).** Wherever Settings were opened or a default was saved: every open editor gets its new buttons and defaults, and keeps its graph, attempts, playback and undo steps; a graph is drawn again only if its own settings changed. The review screen shows or hides the editor for the answer on screen. A running edit or recording ends first. An open Settings window shows a default saved in an editor, unless it has unsaved changes, and new note types. The language, too (C15). (F-TB-20, F-REV-04)
- **C43: Apply in Settings (owner, 2026-12-24).** Cancel, Apply, Save: Apply saves and leaves the window open on its tab; it can be pressed only when something changed. Cancel drops what was changed after the last Apply, and asks first (C25). (F-SET-01)
- **C46: No minimum above its maximum (owner, 2026-12-24).** Settings do not save a minimum speed or volume above the maximum, and say so. (F-SET-01)
- **C51: Import later (owner, 2026-12-25).** While the original is installed, Settings has "Import old settings…" beside Reset Defaults. It asks first, and works as at the first start (D14): the original's changed settings replace those here, presets and triggers made here stay, and no undo entry comes twice. It waits while there are unsaved changes. Presets and rules that use a function only the original has stay there: one of them would hide all presets here, or keep Settings from being saved. A message names them after the import (owner, 2026-12-26). (F-SET-01)
- **C56: Defaults: the graph shows by itself, and Play plays once (owner, 2026-12-25 and 26).** `repeat_playback_by_default` is off; Repeat is in the Play menu. `show_graph_by_default` is on for new users, so that a sound can be played from any point and cut without a click on Graph first. Settings imported from the original keep its values, at the first import also those its user never changed. While the engine is not there yet, the toolbar shows the download, Play works, and the graphs are drawn once it can. (F-GRA-09, F-PLY-02)
- **C76: Settings has a search (owner, 2026-12-31).** A field beside the tabs, also reached with Ctrl+F. While something is typed, all tabs stand below each other with only what has the words, to be changed right there; a card's name finds the whole card, a tab's name the whole tab, and a list of presets or triggers is found as one. Every word must be found, in any order, also inside a word and without its accents. Only when nothing has them all, each word may have mistakes (a missing, extra or wrong letter, or two swapped neighbours): none up to 3 letters, one up to 7, two from 8, none in Chinese and Japanese. Escape or a tab ends it. (F-SET-01)

### Config keys

<!-- written by dev.py settings-table -->
| Key | Default | May be |
|---|---|---|
| `_config_version` | `6` |  |
| `enable_reviewer_editor` | `false` | true, false |
| `editor_folded` | `false` | true, false |
| `editor_hides_with_field` | `true` | true, false |
| `play_hidden_fields` | `true` | true, false |
| `debug_logging` | `true` | true, false |
| `log_note_texts` | `false` | true, false |
| `error_window` | `"few"` | few, every, never |
| `output_format` | `"source"` | mp3, m4a, wav, flac, source |
| `share_target` | `"litterbox"` | catbox, litterbox |
| `share_agreed` | `[]` |  |
| `size_reduction_mode` | `"normal"` | gentle, normal, aggressive |
| `size_reduction_bitrate_kbps` | `64` | 16 to 320 |
| `size_reduction_sample_rate_hz` | `32000` | 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 |
| `size_reduction_channels` | `1` | 1 to 2 |
| `deep_filter_post_filter` | `true` | true, false |
| `denoise_keeps_loudness` | `true` | true, false |
| `denoise_algorithm` | `"standard"` | standard, rnnoise, dpdfnet, voice_only, dialogue |
| `dpdfnet_attn_limit_db` | `12` | 6, 12, 18 |
| `dereverb_algorithm` | `"deep_filter"` | deep_filter, wpe, both |
| `dereverb_keeps_loudness` | `true` | true, false |
| `declick_algorithm` | `"speech"` | speech, decrackle, declicker |
| `declick_sensitivity` | `50` | 0 to 100 |
| `declick_strength` | `100` | 0 to 100 |
| `declick_max_click_ms` | `5.0` | 0.1 to 5 |
| `pitch_hum_mode` | `"direct"` | direct, pitch_tier |
| `pause_aggressiveness` | `"normal"` | gentle, normal, aggressive |
| `pause_detection_algorithm` | `"silencedetect"` | silencedetect, silero_vad |
| `pause_silencedetect_threshold_db` | `-45.0` | -100 to 0 |
| `pause_silencedetect_min_silence_seconds` | `0.3` | 0.01 to 10 |
| `pause_silencedetect_min_speech_seconds` | `0.1` | 0.01 to 10 |
| `pause_silencedetect_preprocess_denoise` | `true` | true, false |
| `pause_silero_threshold` | `0.5` | 0 to 1 |
| `pause_silero_min_silence_seconds` | `0.45` | 0.01 to 10 |
| `pause_silero_min_speech_seconds` | `0.1` | 0.01 to 10 |
| `pause_silero_preprocess_denoise` | `false` | true, false |
| `speed_step` | `1.5` | 1.01 to 5 |
| `min_speed` | `0.2` | 0.2 to 5 |
| `max_speed` | `5.0` | 0.2 to 5 |
| `volume_step_db` | `15.0` | 1 to 40 |
| `min_volume_db` | `-40.0` | -40 to 40 |
| `max_volume_db` | `40.0` | -40 to 40 |
| `show_ffmpeg_commands` | `false` | true, false |
| `check_media_keeps_originals` | `true` | true, false |
| `check_media_keeps_versions` | `3` | 0 to 100 |
| `editor_history_size` | `100` | 1 to 100 |
| `batch_files_at_once` | `0` | 0, 1, 2, 4, 8 |
| `batch_warn_before_replacing` | `true` | true, false |
| `language` | `""` | "", en, de, ja, ru, vi, zh_CN, zh_TW |
| `interface_size_percent` | `100` | 80 to 200 |
| `repeat_playback_by_default` | `false` | true, false |
| `repeat_pause_seconds` | `0.0` | 0 to 10 |
| `show_graph_by_default` | `true` | true, false |
| `play_on_open` | `true` | true, false |
| `play_on_open_in_review` | `true` | true, false |
| `play_on_open_in_add` | `true` | true, false |
| `play_restarts_at` | `"cursor"` | cursor, selection, view, border |
| `selection_marker_shift_buttons_enabled` | `false` | true, false |
| `graph_voice_range` | `"general"` | auto, bass, low, general, high, child |
| `graph_recording_condition` | `"auto"` | auto, very_noisy, noisy, normal, clean, studio |
| `graph_smoothness` | `"very_smooth"` | raw, balanced, smooth, very_smooth |
| `graph_connect_short_dropouts_ms` | `240` | 0 to 500 |
| `graph_voice_lock` | `"balanced"` | loose, balanced, stable |
| `chorusing_marker_interval_ms` | `500` | 50 to 10000 |
| `chorusing_auto_advance_by_default` | `false` | true, false |
| `chorusing_auto_advance_repeats` | `3` | 1 to 20 |
| `playback_speed_percent` | `100` | 7 to 1600 |
| `voice_recording_countdown_seconds` | `0` | 0 to 10 |
| `compare_after_recording` | `false` | true, false |
| `recordings_after_note` | `"ask"` | ask, trash, keep |
| `transcribe_always_adds` | `false` | true, false |
| `transcribe_choices` | `{}` |  |
| `transcribe_languages` | `[]` | array |
| `transcribe_models` | `{}` | object |
| `transcribe_on_card` | `false` | true, false |
| `transcribe_readings` | `true` | true, false |
| `words_in_two_lines` | `false` | true, false |
| `recording_reminder` | `true` | true, false |
| `recording_reminder_minutes` | `5` | 1 to 120 |
| `recording_stop_minutes` | `5` | 1 to 120 |
| `recording_reminder_again_minutes` | `10` | 1 to 120 |
| `visible_editor_buttons` | 27 entries | array |
| `editor_button_modes` | 31 entries | object |
| `keyboard_shortcuts` | `{}` | object |
| `audio_processing_presets` | 1 entries | array |
| `audio_trigger_rules` | `[]` | array |
<!-- until here -->

## F-RUN: Runtime and diagnostics

- **F-RUN-01: Engine pack.** A checksum-verified download per platform, in the background and without a dialog ([SPEC.md §7](SPEC.md#7-distribution-and-engine-install)).
- **F-RUN-02: Logs and crash data.**
  - A rotating log: 1 MB × 3.
  - `*_events.jsonl` breadcrumbs, more of them when debug logging is on.
  - Debug logging has the editor's steps in their order (keys saved, fields left, notes shown, our edits), with note
    numbers, files' names and text lengths, never a note's text. Settings says what the log has and that only the user
    sends it, with a report.
  - A session marker that detects a dirty exit; Anki's own `crash.log` is read for the report.
  - Uncaught errors with a line of ours in them.
  - Frontend logs and errors forwarded to Python.
  - Release provenance from `release_info.json`.
- **F-RUN-03: Support report.**
  - tool health
  - the latest failed edits with what they were asked
  - the log tail
  - recent events
  - crash forensics
- **F-RUN-04: Health check.** Checks every part of the engine and every model.
- **F-RUN-05: External links.** Every external link opens through a trusted-URL bridge.
- **F-RUN-06: Debugger.** An optional debugpy attach when `DEBUG_ANKI` is set.
- **C6.** The links are those of D13. Graphs are made by Praat in the engine alone (D7). (F-RUN, F-GRA-01)
- **C37: A support report without the user's name (owner, 2026-12-23).** The home folder stands as `~`, the user's name in other paths as `<user>`, and the folder of the Anki profile as `<profile>`. Names of audio files stay: they are often the problem. (F-RUN-03)
- **C75: A window after an unexpected error (owner, 2026-12-31).** An error of ours that nobody expected opens a window with the whole report: the error, the versions and the last events, without the user's name (C37). It sends nothing: “Report on GitHub” opens a filled-in issue in the browser, “Copy” copies the text. At most 3 windows until Anki is closed (or every new error, or none: `error_window`), always a minute apart, never two at once, and the same error once; the others are counted and listed in the next one, and “Show Errors” under Diagnostics shows them all. No window for a full or write-protected disk, or for an error that Anki itself shows. It takes no key that the user types, and waits while another window asks something. (F-RUN-02, F-SET-05)

## F-UX: Cross-cutting

- **F-UX-01: Languages.** de, en, ja, ru, vi, zh_CN and zh_TW. The language follows Anki's or the choice in Settings (C15), and RTL direction is detected.
- **F-UX-02: Dark mode.** Follows Anki's night mode. Batch SVGs use `prefers-color-scheme`.
- **F-UX-03: No system notifications.** Results and errors appear only as inline statuses, dialogs and the clipboard.
- **F-UX-04: Closed editor.** A result that arrives after its editor closed is dropped silently, with no error dialog.
- **C13: Straight and centred (owner, 2026-12-23).** The text of buttons, fields and dropdowns is in the middle; fields and buttons in the windows are 30 px high; choices start under their name, in Batch in a row of their own; the advanced settings leave out the unit their name already has. The windows follow Anki's theme, not the desktop's. `tests/screenshots/straight.py` measures it in every pictured state. (F-UX, F-BAT, F-EXP, F-SET, F-TB)
- **C15: The add-on's language (owner, 2026-12-23).** The first setting of Settings → General (`language`): "Like Anki", or one of the seven languages. "Like Anki" is read when Anki starts, as Anki's own is; a choice in Settings holds at once (owner, 2026-12-31): open editors load their scripts once more in that language, the note's text and the histories stay, and so does what is set in the toolbars and not saved: values of the menus, the picked file, the graph with its selection, markers and part in view. Settings come again after Apply. An editor where something runs waits for it, and one with attempts that are not saved keeps its language until the next note; Batch and Export keep theirs until they are closed. (F-UX-01, F-SET-02)
- **C16: Clearer to look at (owner, 2026-12-23).** An error in the status line stands on a red ground with a red bar, its text as readable as any other; the marker strip is dark in the dark theme; the shift buttons stand at half height, off the Hz numbers; Undo and Redo wrap together; the dropdowns in Presets and Triggers show their arrow; a Settings card with nothing but Show and Icon is one line. (F-STA-01, F-CHO-01, F-GRA-07, F-TB-19, F-SET)
- **C21: Text size (owner, 2026-12-23).** Settings → General sets the size of the toolbar, its menus and the add-on's windows, 80 to 200 % (`interface_size_percent`), with a slider in steps of 5 or a typed whole number; the preview of the toolbar shows it at once, the window itself after Apply or Save. Anki's own "User interface size" still enlarges everything, ours with it. (F-UX, F-SET-02)
- **C38: Readable grey, drawn symbols, credit (owner, 2026-12-23).** Secondary text is Anki's `--fg-subtle` with a quarter of `--fg`, so that it has a contrast of at least 4.5:1 in both themes. The two buttons beside each shortcut have drawn icons. About has the credit in the words that the original's license asks for, in every language. (F-SET-05)

## Kept for existing collections and files

- generated file names (`__aqe_` in F-OPS-01, `__aqe_voice_`, `__aqe_viz_`);
- the template filter name `{{aqe-audio-panel:Field}}`;
- the persistent undo schema;
- the error code names (`AQE-…`).
