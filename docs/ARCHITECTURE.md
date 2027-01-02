# Architecture

Written by `scripts/dev.py architecture` from the code and its rules, [architecture.toml](architecture.toml).
Do not edit: `scripts/dev.py check` fails when this file, the rules and the code differ.

## The whole

```mermaid
flowchart LR
  anki["Anki<br/>editor, review screen, browser"]
  python["Python, addon/snappy_audio_editor<br/>70 modules"]
  page["The pages, ui/<br/>editor-core.js<br/>editor-lazy.js<br/>editor-help.js<br/>editor-rating.js<br/>editor-speech.js<br/>editor-words.js<br/>editor-review.js<br/>editor-svelte.js"]
  engine["The engine, engine/<br/>a process of its own<br/>crates: media, neural, ops, praat, protocol, readings"]
  media[("Anki's media folder")]
  anki -->|"hooks"| python
  python -->|"scripts and events, bridge.schema.json"| page
  page -->|"commands, bridge.schema.json"| python
  python -->|"jobs as JSON lines, engine.schema.json"| engine
  engine -->|"progress and results"| python
  engine -->|reads| media
  python -->|"puts new files into it"| media
```

## Python (`addon/snappy_audio_editor/`)

The package that Anki loads. All but the lowest layers run in Anki's process, most of it on its main thread.

```mermaid
flowchart TB
  n_start["<b>start</b><br/>__init__"]
  n_windows["<b>windows</b><br/>run_dialog, batch_dialog, export_dialog<br/>browser_menu, card_templates, media_check"]
  n_editor["<b>editor</b><br/>editor_session, media_trash, needed_files<br/>recordings_offer, recording_question, share_notice<br/>reviewer, editor_fields, editor_edits<br/>editor_files, editor_graph, editor<br/>new_editor, editor_speech, add_waits<br/>editor_log"]
  n_settings["<b>settings</b><br/>settings, settings_dialog, first_start<br/>second_copy"]
  n_runtime["<b>runtime</b><br/>runtime, dialog_host, diagnostics<br/>error_reports, support_report, error_window<br/>recording, store_again, shortcuts<br/>trigger_hooks"]
  n_engine["<b>engine</b><br/>engine_client, engine_install, engine_setup<br/>downloaded_model, dialogue_model, speech_models<br/>graph_prefetch"]
  n_sounds["<b>sounds</b><br/>operations, jobs, presets<br/>toolbar, batch, triggers<br/>export, field_session, persistent_undo<br/>review_targets, editor_mount, file_sharing<br/>file_reveal, original_import, readings<br/>transcription"]
  n_basics["<b>basics</b><br/>contracts, errors, l10n<br/>records, sound_refs, text_size<br/>stand_in, windows_job, models<br/>pause_artifacts"]
  n_sounds ==>|all layers| n_basics
  n_start -->|3| n_windows
  n_start -->|6| n_editor
  n_start -->|1| n_settings
  n_start -->|3| n_runtime
  n_start -->|1| n_sounds
  n_windows -->|2| n_editor
  n_windows -->|2| n_settings
  n_windows -->|8| n_runtime
  n_windows -->|2| n_engine
  n_windows -->|7| n_sounds
  n_editor -->|1| n_settings
  n_editor -->|23| n_runtime
  n_editor -->|6| n_engine
  n_editor -->|28| n_sounds
  n_settings -->|11| n_runtime
  n_settings -->|5| n_engine
  n_settings -->|11| n_sounds
  n_runtime -->|6| n_engine
  n_runtime -->|8| n_sounds
  n_engine -->|1| n_sounds
  n_runtime -.->|debt| n_editor
  linkStyle 21 stroke:#d33,color:#d33
  n_runtime -.->|debt| n_settings
  linkStyle 22 stroke:#d33,color:#d33
```

### What is still to untangle

25 modules use one another in a circle, because of the 13 uses in red.

```mermaid
flowchart LR
  n_editor[editor] -.-> n_editor_edits[editor_edits]
  linkStyle 0 stroke:#d33
  n_editor[editor] -.-> n_editor_graph[editor_graph]
  linkStyle 1 stroke:#d33
  n_media_trash[media_trash] -.-> n_needed_files[needed_files]
  linkStyle 2 stroke:#d33
  n_new_editor[new_editor] -.-> n_editor[editor]
  linkStyle 3 stroke:#d33
  n_reviewer[reviewer] -.-> n_editor[editor]
  linkStyle 4 stroke:#d33
  n_runtime[runtime] -.-> n_dialog_host[dialog_host]
  linkStyle 5 stroke:#d33
  n_runtime[runtime] -.-> n_editor[editor]
  linkStyle 6 stroke:#d33
  n_runtime[runtime] -.-> n_error_window[error_window]
  linkStyle 7 stroke:#d33
  n_runtime[runtime] -.-> n_first_start[first_start]
  linkStyle 8 stroke:#d33
  n_runtime[runtime] -.-> n_reviewer[reviewer]
  linkStyle 9 stroke:#d33
  n_runtime[runtime] -.-> n_second_copy[second_copy]
  linkStyle 10 stroke:#d33
  n_runtime[runtime] -.-> n_settings_dialog[settings_dialog]
  linkStyle 11 stroke:#d33
  n_trigger_hooks[trigger_hooks] -.-> n_editor_session[editor_session]
  linkStyle 12 stroke:#d33
```

### Modules

**start**: Registers the hooks; everything else is imported when first used.

| Module | What it is for | Uses |
|---|---|---|
| `__init__` | Snappy Audio Editor | add_waits, browser_menu, card_templates, editor, editor_fields, editor_log, media_check, new_editor, review_targets, reviewer, runtime, settings_dialog, store_again, trigger_hooks |

**windows**: What is opened from the browser and from Anki's menus.

| Module | What it is for | Uses |
|---|---|---|
| `run_dialog` | What the Batch and Export windows share | contracts, dialog_host, errors, models, runtime |
| `batch_dialog` | The Batch window | batch, contracts, dialog_host, editor_session, engine_install, l10n, presets, run_dialog, runtime, settings_dialog, speech_models, toolbar, transcription |
| `export_dialog` | The Export window | contracts, dialog_host, export, l10n, run_dialog, runtime |
| `browser_menu` | The Browse window's Cards menu entries (F-ENT-05), and what they open | batch_dialog, export, export_dialog, l10n, runtime |
| `card_templates` | Card Templates | errors, review_targets |
| `media_check` | Anki's Tools, Check Media offers to delete every file that no note uses, and so the original of each edited sound | l10n, needed_files, runtime, settings |

**editor**: The toolbar at a note, in each of Anki's windows.

| Module | What it is for | Uses |
|---|---|---|
| `editor_session` | What an editor shows and what runs for it | contracts, field_session, graph_prefetch, l10n, media_trash, models, recording, recordings_offer, runtime, sound_refs, stand_in, toolbar |
| `media_trash` | Files go to the trash of Anki's media | needed_files |
| `needed_files` | Which sound files are still needed though the note at hand has let go of them | editor_session, persistent_undo, runtime, sound_refs |
| `recordings_offer` | The user's own recordings stay in the media folder, and Anki would sync them | l10n, media_trash, runtime, toolbar |
| `recording_question` | Whether a long recording is still wanted (SPEC C40) | l10n, recording, recordings_offer |
| `share_notice` | Before the first upload to a service | l10n, runtime |
| `reviewer` | The audio editor on the answer side of the card in review (F-REV, F-ENT-04, F-ENT-06) | editor, editor_mount, editor_session, review_targets, runtime, stand_in, store_again |
| `editor_fields` | The files in the note's fields | contracts, editor_log, editor_session, errors, field_session, l10n, persistent_undo, reviewer, runtime, sound_refs, stand_in, trigger_hooks |
| `editor_edits` | The commands that make a new file | contracts, dialogue_model, editor, editor_fields, editor_session, engine_install, errors, field_session, jobs, l10n, operations, pause_artifacts, persistent_undo, presets, runtime, sound_refs, toolbar, trigger_hooks |
| `editor_files` | What the buttons do with a file as it is | contracts, editor_session, errors, field_session, file_reveal, file_sharing, l10n, operations, runtime, share_notice |
| `editor_graph` | The graph, and the user's own recordings, which are drawn into it | contracts, editor_edits, editor_session, errors, field_session, l10n, new_editor, recording, recording_question, runtime, toolbar |
| `editor` | Editor glue | contracts, editor_edits, editor_fields, editor_files, editor_graph, editor_log, editor_mount, editor_session, editor_speech, errors, field_session, l10n, new_editor, operations, presets, recording, reviewer, runtime, settings_dialog, shortcuts, stand_in, store_again, text_size, toolbar |
| `new_editor` | The toolbar in Anki's new editor (SPEC C39) | add_waits, editor, editor_log, runtime, stand_in, trigger_hooks |
| `editor_speech` | Transcribe | contracts, downloaded_model, editor_fields, editor_session, engine_install, errors, field_session, l10n, readings, runtime, speech_models, transcription |
| `add_waits` | Add, pressed while a sound is still being made, waits for it (SPEC C65) | editor_session |
| `editor_log` | The editor's steps in the log | runtime |

**settings**: The Settings window, and the first start beside the original.

| Module | What it is for | Uses |
|---|---|---|
| `settings` | The Settings window's config | batch, contracts, editor_mount, engine_client, error_reports, field_session, l10n, presets, recording, shortcuts, speech_models, text_size, toolbar, transcription, triggers |
| `settings_dialog` | The Settings window | contracts, dialog_host, downloaded_model, engine_install, error_window, errors, file_reveal, first_start, l10n, original_import, runtime, settings, shortcuts, speech_models, support_report, text_size |
| `first_start` | The first start next to the original add-on (D14) | l10n, original_import, runtime, trigger_hooks |
| `second_copy` | This add-on installed twice (SPEC C50) | first_start, l10n, original_import, runtime |

**runtime**: What there is once for the whole of Anki: the engine, the folders, the kept window, the reports.

| Module | What it is for | Uses |
|---|---|---|
| `runtime` | Process-wide state in Anki | batch, contracts, diagnostics, dialog_host, dialogue_model, downloaded_model, editor, engine_client, engine_install, engine_setup, error_window, errors, first_start, jobs, l10n, pause_artifacts, persistent_undo, readings, reviewer, second_copy, settings_dialog, speech_models, transcription |
| `dialog_host` | The pre-warmed hidden window for Settings, Batch and Export (D12, SPEC §5.3, P10) | contracts, runtime, text_size |
| `diagnostics` | Logs, recent events, crash data and failed jobs, for the support report (F-RUN-02, F-RUN-03) | – |
| `error_reports` | Unexpected errors of ours since Anki started | contracts, support_report |
| `support_report` | The support report | diagnostics |
| `error_window` | The window after an unexpected error of ours (SPEC C75) | error_reports, l10n, runtime |
| `recording` | Recording the user's voice to a WAV file (F-REC-02) | errors, operations, runtime |
| `store_again` | Anki stores a note once and does not try again | jobs |
| `shortcuts` | The keyboard shortcuts of the toolbar's buttons and a few more commands (SPEC C20, C31) | contracts |
| `trigger_hooks` | When triggers run | editor_session, runtime, triggers |

**engine**: The engine: fetched, started, asked.

| Module | What it is for | Uses |
|---|---|---|
| `engine_client` | The engine process | contracts, errors, jobs, l10n, windows_job |
| `engine_install` | Fetch the engine pack and put it in place (F-RUN-01, SPEC §7) | errors, l10n |
| `engine_setup` | When the engine is fetched, repaired or taken from a file, and what the user reads meanwhile (F-RUN-01, SPEC §7) | engine_install, l10n |
| `downloaded_model` | A model that few need | engine_install, l10n |
| `dialogue_model` | Dialogue's model (SPEC C79) | downloaded_model, engine_install, l10n |
| `speech_models` | The models that write speech down, fetched at their first use | contracts, downloaded_model, engine_install, l10n |
| `graph_prefetch` | Analyze a shown clip before Graph is clicked, so that click finds the result in the engine's cache (P5) | contracts, engine_client |

**sounds**: What an edit, a preset, a rule and the history are, as data. Nothing here waits for the engine or draws.

| Module | What it is for | Uses |
|---|---|---|
| `operations` | Turns an editor operation and the config into an engine job | contracts, l10n, records |
| `jobs` | One audio operation with settings of its own as an engine job | contracts, l10n, operations, toolbar |
| `presets` | Processing presets | contracts, jobs, toolbar |
| `toolbar` | Which toolbar buttons show and how, and where the Speed/Volume popovers start | contracts, operations |
| `batch` | One operation on the audio of many notes (F-BAT) | contracts, errors, jobs, l10n, operations, presets, readings, sound_refs, toolbar, transcription |
| `triggers` | Triggers | batch, contracts, errors, presets, sound_refs, toolbar |
| `export` | Export | batch, contracts, jobs, l10n, sound_refs |
| `field_session` | Per-file edit state, base file, history and stale checks | l10n, operations, records |
| `persistent_undo` | Persistent undo (F-HIS-02) | operations, records, sound_refs |
| `review_targets` | Where the audio editor goes on a card's answer side, pure (F-REV-01, F-REV-02) | contracts, sound_refs |
| `editor_mount` | Note load, pure | contracts, sound_refs |
| `file_sharing` | Share uploads to Catbox and Litterbox (F-TB-09) | errors |
| `file_reveal` | Folder | l10n |
| `original_import` | What a user of the original add-on brings along (D14) | jobs, persistent_undo, presets, triggers |
| `readings` | The readings of a Japanese text's kanji, on their way into a field (C88) | – |
| `transcription` | What was heard, on its way into a field | contracts, readings |

**basics**: What needs nothing else of ours, and what Anki itself would offer. No rule about sounds.

| Module | What it is for | Uses |
|---|---|---|
| `contracts` | Generated by contracts/codegen.py from contracts/*.schema.json | – |
| `errors` | Error types and the user-facing error codes (kept from the original | l10n |
| `l10n` | The user's language (F-UX-01), Anki's or the one chosen in Settings (SPEC C15) | – |
| `records` | A cheap value class | – |
| `sound_refs` | Helpers for parsing and replacing Anki ``[sound:...]`` references | errors, records |
| `text_size` | The size of the toolbar, its menus and the add-on's windows (SPEC C21), beside Anki's own "User interface size" | – |
| `stand_in` | What editor.py needs of an editor that is not Anki's classic one | – |
| `windows_job` | On Windows, the engine ends with Anki however Anki ends (SPEC §5.1) | – |
| `models` | How long the engine keeps its models | – |
| `pause_artifacts` | The folders that keep every stage of a Shorten Pauses run (F-OPS-11) | – |

### What only some may use

| What | Who |
|---|---|
| `aqt` | `__init__`, `add_waits`, `batch_dialog`, `browser_menu`, `card_templates`, `dialog_host`, `editor`, `editor_edits`, `editor_fields`, `editor_files`, `editor_graph`, `editor_session`, `editor_speech`, `error_window`, `export_dialog`, `file_reveal`, `first_start`, `l10n`, `media_check`, `media_trash`, `needed_files`, `new_editor`, `recording`, `recording_question`, `recordings_offer`, `reviewer`, `run_dialog`, `runtime`, `second_copy`, `settings_dialog`, `share_notice`, `shortcuts`, `store_again`, `trigger_hooks` |
| `anki` | `__init__`, `editor_fields`, `l10n`, `media_trash`, `new_editor`, `store_again` |
| `sqlite3` | `persistent_undo` |
| `subprocess` | `engine_client`, `file_reveal`, `windows_job` |
| `http` | `engine_install`, `file_sharing` |
| `urllib.request` | `engine_install`, `file_sharing` |
| `ctypes` | `recording`, `windows_job` |
| `zipfile` | `engine_install`, `export` |

## The pages (`ui/src/`)

TypeScript. editor-core.js is on the page before the toolbar shows, and everything else comes later (P12).

```mermaid
flowchart TB
  n_dialogs["<b>dialogs</b><br/>assets, batch, drag<br/>export, form, host<br/>icons, matching, operations<br/>quick-fields, run, settings-diagnostics<br/>settings-general, settings-list, settings-presets<br/>settings-search, settings-shortcuts, settings-speech<br/>settings-style, settings-triggers, settings"]
  n_editor["<b>editor</b><br/>align, beside, buttons<br/>cancel, caret, caret-keeper<br/>closeness, commands, core<br/>graph, graph-model, graph-options<br/>graph-settings, handover, help<br/>help-style, icons, icons-lent<br/>lazy, left, left-script<br/>links, markers, menu-specs<br/>next-focus, options, playback<br/>popover, rating, recording<br/>region, region-buttons, resources<br/>review, seekable, selection-toolbar<br/>shared, size, svelte<br/>test-api, languages, speech-windows<br/>titles, toolbar, tooltip<br/>transcribe, viewport, words"]
  n_shared["<b>shared</b><br/>contracts, keys, t"]
  n_dialogs -->|50| n_editor
  n_dialogs -->|20| n_shared
  n_editor -->|27| n_shared
```

### Modules

**dialogs**: The kept window: Settings, Batch and Export.

| Module | What it is for | Uses |
|---|---|---|
| `dialogs/assets` | The pictures in the add-on's web folder, which the page loads only when it shows them | – |
| `dialogs/batch` | "Run Audio Batch Operation" | dialogs/form, dialogs/operations, dialogs/quick-fields, editor/languages, editor/options, editor/popover, editor/shared, shared/t |
| `dialogs/drag` | Dragging one of a column's boxes to another place by its grip | – |
| `dialogs/export` | The Export dialog's form | dialogs/form, editor/popover, shared/t |
| `dialogs/form` | The parts the dialogs' forms are built from, with the original's look (settings_ui/src/batch/*.svelte) | editor/icons, editor/links, editor/options, editor/popover, shared/t |
| `dialogs/host` | dialogs.js | dialogs/assets, dialogs/batch, dialogs/export, dialogs/form, dialogs/run, dialogs/settings, dialogs/settings-style, editor/popover, editor/tooltip, shared/t |
| `dialogs/icons` | Icons only the dialogs show | editor/icons |
| `dialogs/matching` | What a search in Settings finds (SPEC C76) | – |
| `dialogs/operations` | The operations Batch, a preset's steps and trigger rules can run, and what each of them is run with | editor/options, editor/shared, shared/t |
| `dialogs/quick-fields` | The fields of Denoise, Compress Audio and Shorten Pauses, which Batch, the Settings window and its presets share | dialogs/form, editor/options, editor/popover, editor/shared, shared/contracts, shared/t |
| `dialogs/run` | What Batch and Export share | dialogs/form, editor/icons, editor/links, editor/popover, editor/resources, shared/t |
| `dialogs/settings-diagnostics` | Settings, Diagnostics & About (F-SET-05) | dialogs/form, editor/icons, editor/popover, editor/resources, shared/t |
| `dialogs/settings-general` | Settings, General | dialogs/assets, dialogs/form, dialogs/icons, dialogs/quick-fields, dialogs/settings-speech, editor/buttons, editor/graph-options, editor/icons, editor/options, editor/popover, editor/region-buttons, editor/shared, editor/titles, editor/toolbar, shared/contracts, shared/t |
| `dialogs/settings-list` | What the Presets and the Triggers tab are | dialogs/form, editor/popover, shared/t |
| `dialogs/settings-presets` | Settings, Presets tab | dialogs/drag, dialogs/form, dialogs/operations, dialogs/quick-fields, dialogs/settings-list, editor/graph-options, editor/icons, editor/options, editor/popover, editor/shared, shared/t |
| `dialogs/settings-search` | The search in the Settings window (SPEC C76) | dialogs/matching, editor/popover, shared/t |
| `dialogs/settings-shortcuts` | Settings, Shortcuts (SPEC C20) | editor/buttons, editor/icons, editor/popover, editor/region-buttons, shared/contracts, shared/keys, shared/t |
| `dialogs/settings-speech` | Settings, the card of Transcribe | dialogs/form, editor/languages, editor/popover, shared/t |
| `dialogs/settings-style` | The Settings window's look | dialogs/run, editor/toolbar |
| `dialogs/settings-triggers` | Settings, Triggers tab | dialogs/form, dialogs/operations, dialogs/settings-list, dialogs/settings-presets, editor/popover, editor/shared, shared/t |
| `dialogs/settings` | The Settings window (F-SET-01) | dialogs/form, dialogs/settings-diagnostics, dialogs/settings-general, dialogs/settings-presets, dialogs/settings-search, dialogs/settings-shortcuts, dialogs/settings-triggers, editor/popover, shared/t |

**editor**: The toolbar at a field: its core first, then menus, graph and recording.

| Module | What it is for | Uses |
|---|---|---|
| `editor/align` | Where a recording goes on the clip's timeline (SPEC C23) | – |
| `editor/beside` | Scripts that are fetched when they are first needed, from beside editor-lazy.js (P12) | – |
| `editor/buttons` | The toolbar's buttons in toolbar order | shared/t |
| `editor/cancel` | The selection cancelled, and brought back by the toolbar's own Undo (SPEC C67) | editor/icons, shared/t |
| `editor/caret` | Anki leaves the input the caret is in as it is when the note changes, and its next key would save the text it shows | editor/left |
| `editor/caret-keeper` | The caret of Anki's new editor, which puts it at the field's end whenever it reads the note anew | editor/next-focus |
| `editor/closeness` | How close the melody of a recording is to the clip's (SPEC C35) | – |
| `editor/commands` | What the toolbar's commands with choices of their own ask of Python (Convert, Compress, Denoise, Pitch Hum, Shorten Pauses, Share, the presets, the region's cuts), and why a clip cannot be played | editor/shared, shared/t |
| `editor/core` | editor-core.js | editor/buttons, editor/icons, editor/playback, editor/shared, editor/size, editor/toolbar, shared/t |
| `editor/graph` | The inline graph (F-GRA-01, F-GRA-03, F-GRA-08), part of editor-lazy.js | editor/align, editor/cancel, editor/graph-model, editor/graph-options, editor/graph-settings, editor/icons, editor/markers, editor/region, editor/selection-toolbar, editor/size, editor/viewport, shared/t |
| `editor/graph-model` | The graph's calculations | shared/t |
| `editor/graph-options` | The graph's texts, icons, settings and styles | editor/graph-model, shared/contracts, shared/t |
| `editor/graph-settings` | The graph's settings bar (F-GRA-03) | editor/graph-options |
| `editor/handover` | editor-handover.js | – |
| `editor/help` | editor-help.js | editor/help-style, editor/icons, editor/links, editor/popover, editor/region-buttons, editor/resources, editor/titles, shared/t |
| `editor/help-style` | The Help panel's styles, which come with all others of editor-lazy.js, and a drawing that Record needs, too | editor/icons |
| `editor/icons` | Toolbar icons, as the original drew them (F-TB-03) | – |
| `editor/icons-lent` | What build.mjs puts in the place of icons.ts where editor-core.js is there first | – |
| `editor/lazy` | editor-lazy.js | editor/beside, editor/buttons, editor/cancel, editor/caret, editor/commands, editor/graph, editor/graph-options, editor/icons, editor/links, editor/menu-specs, editor/options, editor/popover, editor/recording, editor/region-buttons, editor/seekable, editor/shared, editor/size, editor/titles, editor/tooltip, editor/transcribe, shared/contracts, shared/keys, shared/t |
| `editor/left` | The caret of an input that the user has left, whose sound gets another name meanwhile | editor/next-focus |
| `editor/left-script` | editor-left.js | editor/caret, editor/left |
| `editor/links` | Where the editor's links go (SPEC D13) | – |
| `editor/markers` | The marker strip over the graph and the four buttons that move a selection's edge from marker to marker (F-GRA-07, F-CHO-01) | editor/region, editor/size, shared/t |
| `editor/menu-specs` | What the split buttons' menus are made of | editor/graph-options, editor/help-style, editor/links, editor/markers, editor/options, editor/popover, editor/recording, editor/selection-toolbar, editor/shared, editor/titles, editor/tooltip, shared/t |
| `editor/next-focus` | Anki puts the caret of an input that gets the focus by the keyboard, or with its window, where it was when the input was left | – |
| `editor/options` | The settings that the editor's popovers and the dialogs offer | editor/popover, editor/shared, shared/contracts, shared/t |
| `editor/playback` | Playback in a field (F-PLY-01..05, F-CHO-04) | editor/buttons, editor/icons, editor/region, editor/shared, shared/t |
| `editor/popover` | The parts the popovers are built from, and their look | editor/size |
| `editor/rating` | editor-rating.js | editor/closeness |
| `editor/recording` | Recording the user's voice over a field's graph, part of editor-lazy.js | editor/align, editor/beside, editor/graph-model, editor/help-style, editor/icons, editor/popover, editor/seekable, editor/shared, shared/t |
| `editor/region` | Cursor, selection and the playback window (F-GRA-05, F-GRA-06, F-PLY-02, F-PLY-04) | – |
| `editor/region-buttons` | The selection toolbar's buttons | editor/icons, shared/t |
| `editor/resources` | Where the Help panel and the dialogs send the user | editor/links, shared/t |
| `editor/review` | The reviewer's own part of the page (F-REV) | – |
| `editor/seekable` | The page can't be trusted to play just a part of a clip (SPEC C59) | – |
| `editor/selection-toolbar` | The small toolbar at the end of the graph's selection (F-TB-18, F-GRA-06) | editor/cancel, editor/icons, editor/region-buttons, shared/t |
| `editor/shared` | What editor-core.js and editor-lazy.js both use (SPEC §5.3) | shared/t |
| `editor/size` | The size setting (SPEC C21) | – |
| `editor/svelte` | The part of our page script for Anki's new editor (SPEC C39), where the page has the note, and Python knows only its id | editor/caret-keeper |
| `editor/test-api` | editor-test.js | editor/shared |
| `editor/languages` | The languages that can be recognized, as the user calls them | shared/t |
| `editor/speech-windows` | editor-speech.js | editor/languages, editor/popover, shared/t |
| `editor/titles` | What each toolbar button does, as its tooltip says it | editor/shared, shared/t |
| `editor/toolbar` | The toolbar's buttons and look (F-TB) | editor/buttons, editor/icons, editor/shared, shared/t |
| `editor/tooltip` | The editor's tooltips (F-STA-02) | editor/shared, editor/size |
| `editor/transcribe` | Transcribe | editor/beside, editor/menu-specs, shared/t |
| `editor/viewport` | The graph's time viewport (F-GRA-04) | editor/region |
| `editor/words` | editor-words.js | editor/graph-model |

**shared**: For both: the contracts, the texts, the keys.

| Module | What it is for | Uses |
|---|---|---|
| `shared/contracts` | Generated by contracts/codegen.py from contracts/*.schema.json | – |
| `shared/keys` | Key combinations (SPEC C20), written as Python and Qt write them | shared/t |
| `shared/t` | Marks a text the user sees | – |

## The engine (`engine/crates/`)

Rust. Each crate hides one library or one task; only the program itself knows them all.

```mermaid
flowchart TB
  n_program["<b>program</b><br/>engine"]
  n_plans["<b>plans</b><br/>ops"]
  n_parts["<b>parts</b><br/>protocol, media, praat<br/>neural, readings"]
  n_program -->|1| n_plans
  n_program -->|5| n_parts
  n_plans -->|1| n_parts
```

### Modules

**program**: Reads the jobs, runs them side by side, keeps the caches.

| Module | What it is for | Uses |
|---|---|---|
| `engine` | snappy-engine | media, neural, ops, praat, protocol, readings |

**plans**: What an operation is, without doing it.

| Module | What it is for | Uses |
|---|---|---|
| `ops` | Pure operation planning | protocol |

**parts**: Each of one thing, and none knows another.

| Module | What it is for | Uses |
|---|---|---|
| `protocol` | serde types for `contracts/engine.schema.json` (protocol 1) | – |
| `media` | Safe wrapper over the C shim in `csrc/sae_media.c` (static FFmpeg 8.1.4) | – |
| `praat` | Praat 6.1.38, linked statically as parselmouth 0.4.7 builds it (SPEC D7) | – |
| `neural` | The neural models, each with exactly the processing the original's tool had around it | – |
| `readings` | The readings of a Japanese text's kanji (C88) | – |
