# Acceptance scenarios

Written by `scripts/dev.py acceptance` from `tests/e2e/`. Do not edit: `scripts/dev.py check` fails when it differs.

652 scenarios run in real Anki, many of them in several forms. The 443 with a ★ are promised to the owner: they
may not be removed, nor check less, without the owner's yes (`tests/e2e/promised.txt`).

## add waits for the edit

Add pressed while a sound is still being made waits for it, in both of Anki's Add windows (SPEC C65).

- ★ `test_the_note_gets_the_new_sound`
- ★ `test_an_edit_that_still_waits_for_what_was_typed_counts`: It begins once the page has said what the fields have now: slowly on a busy computer.
- ★ `test_nothing_is_added_when`: The user hears why, and decides.
- ★ `test_what_goes_wrong_beside_the_edit_does_not_hold_the_note_back`: A graph that fails meanwhile is no reason: the edit the user waits for succeeds.

## beside other add ons

Beside another add-on that changes the editor, too (tests/other-add-ons.toml): it runs, and so does ours.

- ★ `test_the_other_add_on_really_runs`: Some do not start when they see a test program: then all beside it would be green for nothing.
- ★ `test_an_edit_and_undo_in_the_editor`

## browser audio export workflow

Export from the browser: the files it writes, and that the notes stay as they were (F-EXP).

- ★ `test_browser_audio_export_zip_leaves_note_fields_unchanged`
- ★ `test_browser_audio_export_combined_mp3_leaves_note_fields_unchanged`
- ★ `test_browser_audio_export_normalized_zip_writes_mp3_entries_and_leaves_note_fields_unchanged`
- ★ `test_browser_audio_export_normalized_combined_mp3_leaves_note_fields_unchanged`
- ★ `test_closing_the_window_stops_the_export_and_leaves_no_file`
- ★ `test_the_extension_is_added_without_overwriting_another_export`

## browser batch modal smoke

Batch's window opens, blocks Anki and closes again (F-BAT-06).

- ★ `test_browser_batch_dialog_runs_and_finishes_real_modal_loop`

## browser batch operations workflow

What Batch's operations write, heard back from the files (F-BAT-01..04).

- ★ `test_browser_batch_convert_writes_decodable_requested_codec`
- ★ `test_browser_batch_remove_pauses_shortens_decoded_tone_silence_tone`
- ★ `test_browser_batch_standard_denoise_changes_decoded_noisy_pcm`
- ★ `test_browser_batch_graph_appends_real_svg_to_selected_target_field`
- ★ `test_browser_batch_default_preset_changes_decoded_audio_semantics`
- ★ `test_a_preset_with_a_graph_fills_both_its_target_fields`

## browser batch race workflow

Batch's controls while it runs (F-BAT-06). Features: F-OPS-14, F-BAT-05.

- ★ `test_batch_dialog_running_controls_explain_disabled_tooltip`
- ★ `test_batch_dialog_emits_saved_dpdfnet_aggressiveness`
- ★ `test_the_browser_can_close_after_the_dialog_with_nothing_drawn_between`: The dialog's window stays, hidden.
- ★ `test_a_change_by_another_add_on_during_a_run_stays_when_the_run_is_undone`: AnkiConnect and others work behind the dialog.

## browser batch workflow

Batch operations from the Browse window (F-BAT, F-ENT-05).

- ★ `test_browser_batch_simple_transforms_change_decoded_audio_semantics`
- ★ `test_browser_batch_reduce_size_renders_smaller_mp3_from_selected_row`
- ★ `test_browser_batch_multi_note_partial_failure_keeps_missing_media_unchanged`
- ★ `test_browser_batch_multi_field_note_changes_only_selected_source_field`
- ★ `test_browser_batch_cancel_stops_before_the_next_selected_note`
- ★ `test_batch_works_on_as_many_files_at_once_as_settings_says`
- ★ `test_closing_the_window_stops_the_run_and_the_next_one_starts_afresh`
- ★ `test_one_undo_takes_back_a_run_longer_than_ankis_undo_queue`
- ★ `test_what_is_typed_in_the_browsers_editor_is_saved_before_the_window_opens`
- ★ `test_a_browser_closed_before_its_editor_is_ready_opens_nothing`
- ★ `test_the_window_blocks_the_others_and_offers_every_note_types_fields`
- ★ `test_a_run_that_cannot_start_says_so_and_can_be_tried_again`: Without room for its files, for example.
- ★ `test_a_run_that_replaces_words_waits_for_a_yes`: SPEC C53.
- ★ `test_the_warning_still_works_when_cancel_was_pressed_as_it_came`
- ★ `test_a_run_that_replaces_nothing_starts_at_once`
- ★ `test_the_warning_is_turned_off_and_settings_shows_where`
- ★ `test_settings_that_is_open_keeps_its_changes_when_the_warning_is_turned_off`

## cancel selection

A selection cancelled in the real page (SPEC C67): with the X, and with Escape, which else closes an Add window.

- `test_the_x_cancels_it_and_undo_brings_it_back`
- `test_a_clip_that_plays_is_heard_to_its_end`: A part plays from a copy that ends where the part does: with the selection gone it ended there all the same.
- `test_escape_cancels_it_once_and_closes_the_window_as_ever`

## card plays as it opens

A card opened in the browser, in the review's Edit window or in Add plays its sounds by itself, without a click anywhere (SPEC C57).

- `test_each_card_plays_once_and_silences_the_one_before`
- `test_a_sound_that_is_far_too_loud_by_fault_is_passed_over_until_it_was_played`: SPEC C85.
- `test_the_other_card_of_the_note_plays_too_and_several_cards_are_silent`
- `test_it_is_silent_when`
- `test_an_open_menu_keeps_its_file`: The next sound would change the file under it: "Copy to field" then copied another one than the user saw.
- `test_ankis_preview_silences_the_editor`
- `test_the_card_under_review_keeps_its_answer_to_itself_in_the_browser`: Browse, or B, shows it there: until the answer is shown only the question's sounds are heard.
- `test_the_edit_window_plays_the_question_and_all_once_the_answer_is_shown`
- `test_the_edit_window_is_silent_when_that_is_turned_off`
- `test_a_note_opened_in_the_add_window_plays_once`: As with Create Copy in the browser.
- `test_the_users_attempts_stay_when_the_notes_other_card_is_selected`: With several files in the field, the next one to be heard took them away.
- `test_another_window_with_an_editor_is_silent`

## caret after an edit

A user leaves the field while its sound is edited, comes back with the keyboard and types on.

- ★ `test_what_is_typed_after_an_edit_never_lands_in_the_sounds_name`: Anki puts the caret where it was when the field was left.
- `test_the_caret_is_right_also_when_a_slow_computer_is_late`

## check media workflow

Anki's Tools, Check Media deletes what no note uses.

- ★ `test_the_original_and_the_last_versions_stay_and_undo_reaches_them`
- ★ `test_the_user_says_how_much_stays`
- ★ `test_the_original_stays_after_ankis_folder_was_moved`
- ★ `test_nothing_is_kept_for_a_note_that_was_deleted`
- ★ `test_the_sound_that_an_open_editor_shows_stays_though_anki_has_not_stored_it_yet`: Anki's page stores an edit only 0.6 s later.
- ★ `test_what_a_note_got_while_the_check_ran_stays`: An edit, a trigger or a batch run that ends meanwhile: the check has read the note before.
- ★ `test_a_file_of_ours_that_comes_while_the_check_runs_stays`: It is in the folder a moment before its note is written.
- ★ `test_an_open_editor_goes_on_to_the_original_too`: Its own history still names the versions that Check Media has deleted meanwhile.

## closed editors

What is left of an editor once its window is closed: nothing.

- `test_a_closed_editor_does_not_stay_in_memory`: Its shortcuts held its page, and the page the editor: each closed window stayed until Anki was closed.

## dereverb workflow

De-reverb in the editor and in Batch (SPEC C81).

- `test_the_button_takes_the_echo_out_and_undo_brings_it_back`
- `test_the_menu_runs_the_chosen_method_and_saves_it_only_when_asked`
- `test_batch_takes_the_echo_out`

## dialog host workflow

Dialog host (D12, P7, P10): one prepared window serves the whole session.

- `test_closing_a_dialog_keeps_its_window_for_the_next_open`
- `test_the_session_window_is_shown_once_off_screen_before_the_first_open`
- `test_ankis_window_stays_one_window_beside_ours`: Asking a window of ours for its id gave each part of Anki's main window one of its own.
- ★ `test_what_a_window_is_told_before_it_has_its_page_arrives_after_the_view`: The engine's state reaches a window that is still being built.

## dialogue workflow

Denoise with Dialogue (SPEC C79): its model comes at the first use.

- `test_the_first_use_fetches_the_model_and_the_next_one_has_it`
- `test_stop_during_the_download_leaves_the_note_as_it_was`
- `test_without_a_connection_the_note_stays_and_the_user_reads_why`
- `test_a_voice_that_dialogue_loses_stays_in_the_note`: A strong echo can take the voice away.
- `test_batch_and_triggers_wait_for_the_model`: They ask the engine on threads of their own.

## edit current filtered deck workflow

Edit Current, opened from a card reviewed in a filtered deck, gets audio controls (F-FLD-05).

- ★ `test_edit_current_from_filtered_deck_shows_audio_controls`
- ★ `test_edit_current_from_filtered_deck_recovers_when_fields_render_late`

## editor async race workflow

Results that come back after the editor moved on are dropped (F-OPS-22, SPEC §5.2 rule 4).

- ★ `test_stale_standard_render_does_not_mutate_new_note_or_write_media`
- ★ `test_stale_region_delete_does_not_mutate_new_field_or_write_media`: Another note is shown while the region is cut: no field of either note changes, and no file is written.

## editor audible playback interactions workflow

What is heard when a repeat is interrupted (F-PLY-01, F-PLY-04).

- ★ `test_audible_replacing_selection_during_repeat_cancels_the_old_region`: Neither a pass nor a timer of the old selection survives its replacement.
- `test_audible_selection_ends_where_it_should_in_a_hidden_window`: No frames are drawn there, and the page hears of the clip's position only every 250 ms.
- ★ `test_audible_transform_during_repeat_stops_old_audio_and_autoplays_new_source`: An edit silences the old file at once, and the new file plays from its start.

## editor audible playback workflow

Real-webview playback checked on the PCM it really emits (F-PLY-01, F-PLY-04).

- ★ `test_audible_wav_playback_emits_the_requested_source_prefix`: Real browser playback emits addressable, non-silent PCM from the start of the file.
- ★ `test_audible_selected_playback_emits_only_the_selected_region`: No wrong start, and no sound from beyond the selection's end.
- ★ `test_audible_selected_repeat_has_bounded_passes_gap_and_terminal_silence`: Each pass starts at the selection, and no timer is left once Repeat is off.
- ★ `test_audible_unsupported_m4a_recovery_converts_plays_and_preserves_history`: A refused m4a is silent; "Convert to MP3" plays the MP3, keeps the settings and can be undone.
- ★ `test_audible_pause_reposition_resume_emits_silence_then_new_cursor`: Moving the cursor while paused is silent, and Play goes on from there.

## editor chorusing auto advance pause workflow

Auto-advance turned on while a repeated selection is paused (F-CHO-04).

- ★ `test_play_split_auto_advance_after_paused_selected_repeat`
- ★ `test_play_split_auto_advance_after_split_repeat_pause`
- ★ `test_play_split_auto_advance_after_pausing_during_repeat_wait`

## editor chorusing markers workflow

The marker strip and the Markers panel (F-CHO-01..03).

- ★ `test_chorusing_marker_row_is_immediately_editable_after_graph_shows`
- ★ `test_chorusing_marker_placement_uses_zoomed_viewport`
- ★ `test_chorusing_marker_rail_does_not_steal_top_of_graph_cursor_drag`

## editor chorusing playback workflow

Back, Forward and auto-advance move the selection that plays (F-CHO-02..05). Features: F-CHO-03.

- ★ `test_chorusing_marker_navigation_selects_suffixes_for_normal_play`
- ★ `test_chorusing_auto_advance_walks_suffixes_without_manual_navigation`
- ★ `test_chorusing_auto_advance_uses_live_html_progress_boundaries`
- ★ `test_chorusing_auto_advance_handles_navigation_and_marker_edits`

## editor closed during work workflow

Engine work that finishes after the editor closed (F-UX-04).

- ★ `test_default_graph_result_is_ignored_after_the_editor_closed`

## editor convert workflow

Convert and Folder: a new file in another format, the playback recovery, and revealing the file (F-TB-08, F-TB-11, F-OPS-17, F-PLY-05).

- ★ `test_editor_convert_split_button_creates_selected_format_without_changing_settings`
- ★ `test_editor_convert_same_extension_notifies_and_leaves_field_unchanged`
- ★ `test_unplayable_audio_offers_convert_to_mp3_which_plays_and_undoes`: F-PLY-05 without the M2 graph: no Chromium plays ALAC, so it offers the MP3; undo brings the M4A back. (PyPI's does not play AAC either, but that of Fedora, Arch and openSUSE does.)
- ★ `test_folder_button_reveals_the_current_audio_file`

## editor copy and loudness workflow

Same Loudness, Copy to field with its menus and "Remove again", slower playback, Space on the graph and the keyboard shortcuts (SPEC C17 to C20), with real clicks and keys on a real recording. Features: C14.

- ★ `test_same_loudness_brings_quiet_and_loud_clips_to_the_same_level`: A quiet and a loud copy of a clip measure the same afterwards.
- ★ `test_a_file_copied_into_another_field_plays_there_and_can_be_removed_again`: The other field gets the sound and a toolbar; Remove again takes both away.
- ★ `test_a_right_click_on_the_selection_copies_it_into_another_field`: The menu lists the note's other fields, and the chosen one gets the selection as a file.
- ★ `test_playback_at_another_speed_keeps_the_file_and_takes_that_much_longer`: At 7, 50 and 200 % the clip takes that much longer or shorter, and no file is made.
- ★ `test_a_shortcut_plays_from_the_beginning_while_it_plays`
- ★ `test_the_fastest_playback_reaches_the_end`: Chromium plays up to 16 times as fast, and refuses anything beyond.
- ★ `test_space_plays_and_pauses_after_a_click_on_the_graph`: Space does so on the graph, and writes a space in a field.
- ★ `test_the_shortcuts_work_while_typing_and_leave_the_text_alone`: Real key presses in the field.
- ★ `test_in_the_browser_a_key_is_the_toolbars_in_the_page_and_ankis_elsewhere`: SPEC C20: Anki's browser has Ctrl+Shift+S, G and L in its menus, and Qt runs neither of two equal ones.

## editor deep filter failure workflow

Denoise with Standard against the original's own program, and when it fails (F-OPS-12, F-OPS-16).

- ★ `test_standard_denoise_menu_matches_direct_deep_filter_output`
- ★ `test_standard_denoise_failure_leaves_note_unchanged`

## editor deep filter pause workflow

Shorten Pauses with Silero, and with a clip cleaned by DPDFNet searched for the pauses (F-TB-13, F-OPS-10..11).

- ★ `test_shorten_pauses_uses_dpdfnet_analysis_and_retains_artifacts`
- `test_shorten_pauses_with_silero_keeps_the_spoken_word`: Not in the original's e2e: its Linux had no Silero.
- ★ `test_shorten_pauses_invalid_source_leaves_note_unchanged`
- `test_shorten_pauses_accumulates_with_the_other_edits_of_the_same_file`: Not in the original's e2e.

## editor deep filter workflow

Denoise with Standard, DeepFilterNet (F-TB-14, F-OPS-12), and with RNNoise (F-OPS-13), with the real engine. Features: C32.

- ★ `test_standard_denoise_menu_runs_deep_filter_and_is_undoable`
- ★ `test_standard_denoise_menu_click_then_undo_and_redo_restores_reference`
- ★ `test_standard_denoise_menu_undo_with_user_meta_settings`
- ★ `test_standard_denoise_menu_undo_with_user_meta_settings_on_local_sample`
- ★ `test_standard_denoise_menu_undo_with_user_meta_settings_and_multiple_audio_fields`
- `test_rnnoise_from_the_menu_keeps_the_sources_format_and_is_undoable`
- `test_dpdfnet_from_the_menu_uses_the_chosen_aggressiveness_and_is_undoable`
- `test_spleeter_from_the_menu_makes_the_vocals_and_is_undoable`
- ★ `test_stop_ends_a_long_edit_and_the_next_one_works`: SPEC C32: the engine really stops, the note stays, and no file is left behind.

## editor engine failure workflow

An engine that does not run: each click says so, and the toolbar stays usable (F-RUN-03).

- ★ `test_what_runs_on_the_main_thread_runs_after_the_caller`: Anki's own run_on_main runs it at once there: an answer came before the request had returned its number.
- ★ `test_a_click_without_an_engine_fails_each_time`

## editor exact cut workflow

What is heard of a selection is what the finished file holds, to the sample (the owner's rule for cuts). Features: F-PLY-01, F-OPS-21, C59.

- ★ `test_a_selection_is_heard_exactly_to_its_borders`
- ★ `test_the_file_that_keeps_a_selection_sounds_as_the_selection_did`
- ★ `test_copying_and_deleting_a_selection_use_the_borders_that_were_heard`
- ★ `test_each_pass_of_a_repeated_selection_is_heard_exactly`
- ★ `test_at_another_speed_a_selection_sounds_as_its_file_does`
- ★ `test_play_pause_play_before_the_copy_is_made_plays_the_selection`: On a slow computer: the copy a part plays from takes a while.
- ★ `test_a_selection_says_when_the_page_can_play_only_part_of_the_clip`

## editor faster workflow

M0 editor workflow: Faster renders through the engine, updates one field and saves; Play plays.

- `test_faster_replaces_the_field_with_a_faster_file_and_saves_the_note`
- `test_play_plays_the_field_audio_in_the_page`

## editor graph area controls workflow

The graph area's own controls: an inline Play, Speaker's voice and Connect holes (F-GRA-03).

- ★ `test_graph_area_settings_redraw_active_graph`
- `test_auto_draws_a_voice_that_is_too_low_for_the_normal_range`
- ★ `test_graph_area_action_rail_stays_play_only_with_recording_configured`
- `test_a_real_click_focuses_the_graph_without_a_focus_ring`: Its keys work after a click; the ring is for the keyboard (the original showed none after a click).

## editor graph parameters workflow

The Graph menu's smoothness reaches the analysis, for files Praat reads and files FFmpeg decodes (F-GRA-11).

- ★ `test_graph_smoothness_changes_real_praat_rendered_pitch_density`
- ★ `test_graph_smoothness_changes_real_ffmpeg_pcm_rendered_pitch_density`

## editor graph prefetch workflow

The graph's analysis ahead of the click (P5; owner, 2026-12-20): short clips, once a note stays shown.

- `test_a_shown_clip_is_analyzed_once_and_the_click_takes_that_result`
- `test_switching_notes_faster_than_the_dwell_analyzes_only_the_last`
- `test_no_analysis_ahead_of_the_click`
- `test_an_edited_file_is_analyzed_too`

## editor graph right drag workflow

The right button drags the zoomed graph and, with Shift, the selection (SPEC C66): with a real mouse in the page, as only that shows when the menu's event comes.

- `test_it_drags_the_view_and_a_click_still_opens_the_menu`
- `test_with_shift_it_drags_the_selection`
- `test_with_shift_the_zoomed_view_goes_along`

## editor graph visualizer edges workflow

Graph edge cases: Redraw, cursor mapping at several widths, silence, and a failed analysis (F-GRA-01).

- ★ `test_redraw_button_resets_cursor_and_reanalyzes_current_clip`
- ★ `test_cursor_normalization_matches_pointer_position_at_multiple_widths`
- ★ `test_visualizer_splits_internal_silence_into_separate_pitch_paths`
- ★ `test_silence_visualizer_renders_pitch_gaps_without_crashing`
- ★ `test_visualizer_failure_is_non_mutating_and_edit_buttons_still_work`

## editor graph visualizer workflow

The inline graph: what it draws, dark mode, long clips, redraw after an edit, note switch (F-GRA-01, F-GRA-08).

- ★ `test_visualizer_renders_pitch_intensity_paths_and_cursor`
- ★ `test_editor_controls_and_graph_are_dark_mode_aware`
- ★ `test_visualizer_uses_second_axis_for_long_clip`
- ★ `test_graph_redraw_resets_after_audio_edit_when_active`
- ★ `test_graph_hides_when_browser_editor_switches_to_another_note`

## editor graph workflow

Graphs drawn by themselves for every audio field: show_graph_by_default (F-GRA-09). Features: F-TB-07, F-GRA-10, F-PLY-02, F-GRA-06.

- ★ `test_show_graph_by_default_auto_analyzes_all_audio_fields`
- `test_a_new_user_sees_the_graph_without_a_click_and_play_plays_once`
- ★ `test_manual_graph_after_clearing_default_graph_field_shows_error_without_analyzing`
- ★ `test_show_graph_default_setting_change_applies_to_later_editor_loads`
- ★ `test_graph_default_auto_analysis_supports_region_selection`
- ★ `test_graph_default_repeat_can_be_turned_off_for_selected_region_playback`
- `test_passing_by_notes_asks_the_engine_for_no_graph`: New in v2: holding the arrow key in the browser costs nothing; only the note one stays on gets its graph.

## editor graph zoom advanced workflow

The graph's zoom with the cursor (F-GRA-04).

- ★ `test_editor_graph_zoom_scroll_hides_and_restores_stopped_cursor`

## editor graph zoom basic workflow

The graph's zoom: the first view, zoom in and out, the scroller and Fit (F-GRA-04).

- ★ `test_editor_graph_short_clip_initial_viewport_fits_whole_clip`
- ★ `test_editor_graph_long_clip_initial_viewport_fits_whole_clip`
- ★ `test_editor_graph_zoom_in_narrows_viewport_around_cursor`
- ★ `test_editor_graph_zoom_scroll_to_end_snaps_viewport`
- ★ `test_editor_graph_zoom_fit_restores_full_viewport`
- `test_editor_graph_wheel_zooms_with_ctrl_and_keys_zoom_in_the_real_page`
- `test_a_long_clip_shows_as_a_whole_again_after_zooming_out`: It stopped at 25 ms per pixel: 12 to 14 s of a clip in a window of usual width.

## editor hand edited source workflow

A sound tag the user changes by hand (F-HIS-01, F-PLY-01): the toolbar follows the field's file.

- ★ `test_hand_typed_sound_tag_plays_the_new_file_and_starts_a_new_history`
- ★ `test_hand_removed_sound_tag_explains_play_and_edits`

## editor language contours

The pitch line shows the movements learners look for: accents and tones (F-GRA-12).

- ★ `test_visualizer_shows_japanese_nakadaka_internal_pitch_drop`
- ★ `test_visualizer_shows_japanese_odaka_drop_on_particle`
- ★ `test_visualizer_shows_language_specific_rising_and_falling_tones`
- ★ `test_visualizer_shows_mandarin_tone3_dip`
- ★ `test_visualizer_shows_vietnamese_hoi_dip`
- ★ `test_visualizer_shows_vietnamese_nga_broken_rise`

## editor late save workflow

Anki's page saves a field 600 ms after it changed, so an edit's save can come after the next edit is there.

- ★ `test_a_late_save_of_the_last_edit_does_not_undo_the_next_one`

## editor log

The editor's steps are in the log in their order, and no word of the note (F-RUN-02).

- `test_the_log_has_the_editors_steps_and_no_word_of_the_note`

## editor multi file workflow

Several audio files in one field: one toolbar with a file picker (SPEC C8, F-FLD-02, F-HIS). Features: F-GRA.

- ★ `test_a_command_is_for_the_file_the_toolbar_shows`: The field can change without the page knowing yet: before Anki saves it, or while something runs.
- ★ `test_one_file_field_has_no_file_picker`: A field with one supported file looks as before; an unsupported reference does not count, so `a.mp3 [sound:c.txt]` has no picker either.
- ★ `test_two_file_field_has_one_toolbar_whose_picker_starts_on_the_first_file`: `[sound:a.mp3] text [sound:b.ogg]` gets exactly one toolbar; the chip reads `1/2 a.mp3 ▾`; a long name is cut in the middle with `…` and the chip's tooltip has the full name.
- ★ `test_picker_menu_switches_the_file_that_toolbar_graph_and_play_act_on`: The menu lists `1 a.mp3` and `2 b.ogg` with the current one checked; picking 2 changes the chip to `2/2 b.ogg ▾`, and Play and Folder act on b.
- ★ `test_edit_replaces_only_the_picked_file_reference`: Faster on file 2 changes only b's tag; the rest of the field HTML stays byte for byte, a.mp3 on disk is untouched, the chip shows the new name, and post-edit playback plays the new b.
- ★ `test_each_file_keeps_its_own_edit_state_and_undo_redo`: Faster twice on b, then Faster on a: a renders at one step from its own original; a's Undo menu lists only a's edit and b's lists only b's two; undoing on a leaves b's file and redo alone.
- ★ `test_switching_file_stops_playback`: Playing a, then picking b stops playback; Play then plays b from its start.
- ★ `test_picker_is_locked_while_any_edit_runs`: During a render the chip and its menu are disabled like the other modification controls, and enabled again when it ends.
- ★ `test_hand_edit_keeps_histories_by_filename`: Removing b's tag by hand removes the picker and keeps a's history; adding a third file shows `1/3` and keeps the histories of files still in the field; if the picked file is gone, the picker falls back to file 1.
- ★ `test_next_note_starts_on_the_first_file_again`: Picking 2, switching to another note and back shows `1/2` again.
- ★ `test_persistent_undo_follows_each_file_chain_after_reopen`: Edit a, then b, then a again; reopen the editor: file 1's Undo menu lists a's two edits, file 2's lists b's one; undo on 2 restores b's original while a keeps both edits.
- ★ `test_persistent_undo_rows_keep_the_original_schema`: The rows of these edits use the original's columns only, one `old_filename` → `new_filename` row per edit with the note and field index.
- ★ `test_editor_file_chip_sits_on_the_toolbar_border_and_moves_no_button`: Showing the chip must not relayout the toolbar (P1): it is out of the flow, on the top border.
- ★ `test_switching_file_keeps_each_file_graph_cursor_and_selection`: The graph shows the picked file; a cursor and selection set on a are back when a is picked again after b.

## editor note switch workflow

Selecting another note in an open editor (ported from linux-support:e2e/test_editor_note_switch_workflow.py).

- ★ `test_next_note_reuses_the_loaded_editor_program`
- ★ `test_a_note_without_audio_right_after_the_first_one_gets_no_toolbar`: The program is still loading for the first note then; it showed that one's toolbar on the second.
- ★ `test_menus_load_on_first_use_once_per_page`: P12, SPEC §5.3: the popovers live in editor-lazy.js, fetched at the first menu and kept across notes.
- ★ `test_skipped_notes_get_no_controls`: After rapid switching, exactly one set of controls exists, for the current note, and no stale engine work is applied.

## editor persistent history workflow

Persistent history across editor sessions: menu labels, depth jumps, undone rows (F-HIS-02).

- ★ `test_processing_persistent_history_survives_editor_reopen`

## editor persistent undo workflow

Persistent undo across editor sessions (F-HIS-02). Features: C60, C62.

- ★ `test_persistent_undo_restores_last_edit_after_reopening_editor`
- ★ `test_redo_comes_though_anki_stores_the_old_text_at_that_moment`: Anki's page saves a field 600 ms after it changed: also after our Undo, when it has not made that yet.
- ★ `test_persistent_undo_is_unavailable_after_original_media_is_removed`
- ★ `test_files_deleted_as_unused_are_neither_brought_back_nor_needed`: Check Media deletes what no note uses: here the file an open editor's edits started from.
- ★ `test_older_history_goes_on_behind_an_edit_undone_in_the_editor`
- ★ `test_redo_goes_on_after_the_note_was_left`
- ★ `test_an_edit_without_a_result_leaves_the_stored_history_that_was_still_being_read`: On a slow disk: Faster is clicked before what can be undone is known, and fails or is stopped.
- ★ `test_redo_passes_no_version_when_undo_went_from_this_session_into_the_stored_history`
- ★ `test_redo_makes_again_what_ankis_undo_took_back`: SPEC C62: Anki joins the edits of a note into one step, so one Ctrl+Z in the browser takes back all of them.

## editor playback resume behavior

Cursor placement, Play from the cursor, and resume (F-GRA-05, F-PLY-04).

- ★ `test_playback_starts_from_graph_positioned_cursor`
- ★ `test_playback_completion_clears_status_and_returns_cursor_to_anchor`
- ★ `test_drag_while_playing_restarts_playback_from_released_cursor`

## editor playback workflow

Play and Pause with HTML audio (F-PLY-01, F-TB-06). Features: F-PLY-01..02.

- ★ `test_play_without_graph_shown_uses_html_pause_button_until_playback_ends`
- ★ `test_a_sound_whose_end_the_browser_does_not_tell_of_still_stops`: On a busy Mac Chromium now and then leaves "ended" out: the button stayed on Pause (2026-12-29).
- ★ `test_play_after_field_changes_to_missing_media_shows_error`
- ★ `test_play_from_zero_uses_original_file_without_segment`
- ★ `test_drag_to_70_percent_play_starts_html_audio_at_cursor`
- ★ `test_drag_to_70_percent_plays_html_audio_70_to_100_without_backend_seek`
- ★ `test_cursor_drag_updates_session_and_play_uses_html_audio`
- ★ `test_pause_shows_where_the_sound_is_when_no_frame_was_drawn`: The line stayed at the last frame on a busy Mac, 300 ms behind.
- ★ `test_pause_drag_then_play_restarts_from_dragged_cursor`

## editor post edit playback workflow

Play after an edit (F-PLY-03).

- ★ `test_standard_edit_plays_new_generated_audio`
- ★ `test_post_edit_playback_waits_for_frontend_ready_event`
- ★ `test_standard_edit_waits_for_generated_audio_metadata_before_html_playback`
- ★ `test_post_edit_playback_ready_uses_the_rendered_graph_when_one_is_already_visible`

## editor processing busy workflow

One operation at a time: the busy lock (F-OPS-22, F-STA-02).

- ★ `test_fast_clicks_are_ignored_while_processing`
- ★ `test_three_audio_fields_fast_cross_clicks_lock_globally_and_do_not_corrupt_fields`
- ★ `test_processing_command_locks_playback_recording_history_graph_and_modification_controls`
- ★ `test_still_processing_status_is_replaced_after_mid_render_undo_request`
- `test_a_button_pressed_while_another_field_is_worked_on_does_not_lock_the_toolbars_for_good`: The page took an error for the edit's end and unlocked itself, while Python still worked on it.

## editor processing graph default workflow

Edits, undo and redo while the fields' graphs draw themselves (F-GRA-09).

- ★ `test_multi_field_processing_undo_redo_survives_graph_default_auto_analysis`

## editor processing presets

Presets in the editor (F-PRE-02, F-TB-04, F-TB-10).

- ★ `test_editor_runs_processing_preset_against_current_field`
- `test_the_shipped_preset_runs_its_steps_on_each_others_files`
- `test_a_preset_can_end_with_a_graph_or_be_one`
- `test_leaving_the_note_drops_the_rest_of_a_preset`
- `test_leaving_the_note_between_two_steps_drops_the_file_of_the_first`: The engine has answered, and the note goes before the next step is asked for.
- `test_no_preset_no_button_and_a_deleted_one_says_so`

## editor processing split buttons parameter workflow

Split buttons apply the field's own values without changing settings (F-SPL-01, F-TB-13, F-TB-16, F-TB-17).

- ★ `test_grouped_volume_and_speed_split_buttons_apply_local_values_without_changing_settings`
- ★ `test_pause_split_button_applies_local_aggressiveness_without_changing_settings`
- `test_pitch_hum_split_button_hums_an_ogg_recording_with_the_fields_mode`: Not in the original's e2e.

## editor processing split buttons workflow

Speed and Volume split buttons: the field's own value, and promoting it to the default (F-SPL-01..04).

- ★ `test_volume_split_button_uses_settings_default_and_local_value`
- ★ `test_split_tooltip_save_icon_promotes_local_volume_value_to_settings`

## editor processing workflow

Editor processing: edits change the decoded audio as the original's did; command status (F-OPS-05..09, F-STA-01).

- ★ `test_processing_toolbar_exposes_the_shipped_operation_contract`
- ★ `test_an_edit_leaves_the_other_fields_as_they_were`
- ★ `test_processing_button_changes_decoded_audio_semantics`
- ★ `test_ffmpeg_command_status_respects_settings_flag`

## editor real media post edit repeat workflow

Repeat survives edits: each new file keeps playing in a loop (F-PLY-02, F-PLY-03).

- ★ `test_real_hidden_repeat_speed_sequence_uses_generated_html_audio`
- ★ `test_real_hidden_repeat_rapid_speed_sequence_uses_last_generated_html_audio`
- ★ `test_real_repeat_speed_sequence_without_intermediate_playback_waits`
- ★ `test_real_repeat_speed_sequence_keeps_each_generated_audio_playing`
- ★ `test_real_repeat_post_edit_operation_keeps_generated_audio_local`: With a selection on the graph: the original's sine tone is a real recording here.

## editor real media repeat workflow

Repeat with a real recording in the webview (F-PLY-02).

- ★ `test_real_media_repeat_keeps_audio_playing_after_repeated_full_file_loops`
- ★ `test_real_m4a_reports_browser_audio_error_in_local_webview`
- ★ `test_real_mp3_playback_advances_graph_cursor_without_test_driver`

## editor real media transform stress workflow

Repeat goes on through long runs of edits that wait for nothing but the new file (F-OPS-05..07).

- ★ `test_real_repeat_survives_mixed_generated_transform_stress`

## editor region delete workflow

Delete Region and Delete the rest cut the graph's selection out of the clip, or everything else (F-OPS-21). Features: F-GRA-06.

- ★ `test_delete_region_button_cuts_middle_region_and_redraws_graph`
- ★ `test_delete_rest_button_keeps_selected_middle_region_and_redraws_graph`
- ★ `test_delete_region_after_resize_uses_resized_range`
- ★ `test_backspace_with_the_graph_focused_deletes_the_region_and_leaves_the_field_text_alone`
- ★ `test_a_region_of_a_file_the_field_no_longer_has_is_refused`: The page and Python can disagree for a moment; Python checks the file the selection was made on.
- ★ `test_closing_the_editor_while_the_graph_follows_an_edit_keeps_the_add_on_working`: After an edit the page asks for the new file's graph by itself.
- ★ `test_copy_region_puts_the_selection_beside_the_clip_as_a_second_file`: A word cut out for learning, with its sentence left as it is (SPEC C14).

## editor region loop workflow

Selecting a region of the graph with the pointer (F-GRA-05, F-GRA-06). Features: F-GRA-04, F-PLY-02.

- ★ `test_graph_render_selects_full_region_and_outside_click_expands_boundaries`
- ★ `test_region_selection_gestures_create_replace_clamp_and_preserve_normal_cursor`
- ★ `test_timecode_flag_updates_while_dragging_left_selection_handle`
- ★ `test_resize_handles_update_stopped_selection_and_preserve_graph_gestures`
- ★ `test_editor_graph_zoom_to_selection_fits_active_region`
- `test_a_border_outside_the_zoomed_view_waits_at_its_edge_and_is_dragged_from_there`
- ★ `test_editor_graph_zoom_selection_handles_follow_true_visible_edges`

## editor region playback workflow

Playing a selection: one-shot, repeat, pause and resume, resize while playing (F-PLY-02, F-PLY-04, F-GRA-06). Features: F-GRA-05, F-GRA-04.

- ★ `test_selected_one_shot_playback_respects_region_boundaries`
- ★ `test_full_cover_repeat_playback_starts_from_moved_cursor`
- ★ `test_paused_selected_one_shot_reposition_restarts_and_completion_resets`
- ★ `test_paused_full_playback_uses_new_selection_start_after_shift_drag`
- ★ `test_clearing_selection_while_paused_replays_full_audio_from_cursor`
- `test_selected_repeat_loops_from_the_selection_start`
- ★ `test_selected_repeat_play_after_pause_restarts_from_selection_start`
- ★ `test_full_region_repeat_resume_loops_from_beginning`
- ★ `test_selected_non_repeat_resume_completion_resets_to_selection_start`
- `test_pause_in_the_moment_the_sound_is_over_leaves_the_selection_to_play_next`: The browser starts a sound that is over from 0: what stood before the selection was heard.
- ★ `test_resize_while_playing_restarts_progress_from_resized_region_start`
- ★ `test_resize_paused_and_repeat_playback_use_updated_boundaries`
- ★ `test_selected_repeat_loops_pauses_restarts_and_can_finish_current_pass`
- ★ `test_selected_repeat_restarts_from_segment_start_after_repositioned_paused_cursor`
- ★ `test_selected_repeat_waits_configured_pause_between_html_loop_passes`
- ★ `test_repeat_playback_interactions_replace_clear_and_clamp_region`
- ★ `test_processing_during_selected_repeat_stops_playback_and_redraw_clears_selection`
- ★ `test_zoomed_selected_repeat_stops_before_transformation_and_redraws_cleanly`
- ★ `test_zoomed_selected_playback_pans_to_offscreen_selection_start`
- ★ `test_editor_graph_zoom_playback_follow_and_completion_restore_cursor`
- ★ `test_selected_one_shot_playback_warns_without_temporary_segment_when_browser_audio_rejects`
- ★ `test_aac_full_repeat_stops_with_warning_when_browser_audio_rejects_after_graph`
- ★ `test_two_audio_fields_keep_region_state_scoped_and_single_active_playback`
- ★ `test_note_switching_stops_looping_playback_and_clears_stale_selection`
- ★ `test_repeat_default_config_initializes_editor_controls_and_selected_loop`
- ★ `test_hidden_full_repeat_resume_loops_from_beginning_without_graph`
- ★ `test_hidden_default_repeat_ended_replays_browser_audio_with_stale_field_state`

## editor selection marker shift workflow

The buttons that move the selection's edges from marker to marker, and the marker strip (F-GRA-07, F-CHO-01).

- ★ `test_selection_marker_shift_buttons_track_marker_changes_and_hide_inner_pair`
- ★ `test_selection_marker_shift_click_moves_edge_and_keeps_html_playback_running`
- `test_a_real_click_reaches_the_strip_and_the_buttons`: Neither lies under the plot's other parts: the cursor's flag, the selection's handles, its toolbar.

## editor selection toolbar workflow

The small toolbar at the end of the graph's selection (F-TB-18).

- ★ `test_selection_toolbar_appears_and_remains_visible`
- `test_selection_toolbar_stays_inside_the_graph_for_a_selection_at_its_start`
- ★ `test_selection_toolbar_delete_hover_previews_clear_and_switch`
- ★ `test_selection_toolbar_play_pause_uses_selected_html_audio`
- ★ `test_selection_toolbar_delete_rest_keeps_selected_audio`
- ★ `test_selection_toolbar_shows_for_whole_clip_selection`

## editor settings workflow

Settings from the editor's toolbar (F-TB-03, F-TB-20). Features: F-TB-07, F-GRA-10.

- ★ `test_visible_editor_buttons_can_hide_settings`
- ★ `test_editor_settings_save_refreshes_current_editor_button_modes`
- ★ `test_editor_settings_close_without_save_reports_closed_status`
- ★ `test_editor_settings_save_refreshes_current_editor_repeat_default`
- `test_an_edit_can_still_be_undone_after_settings_were_saved`
- `test_the_editor_may_show_a_note_without_audio_when_settings_close`
- `test_settings_saved_during_an_edit_wait_for_it`
- `test_audio_removed_during_an_edit_loses_its_toolbar_once_that_is_over`: Without a further click: it stayed until the next one.
- `test_settings_closed_during_a_recording_do_not_end_it`: The toolbar was free again then, without Stop, and the microphone went on.
- `test_audio_removed_by_hand_does_not_come_back_with_new_settings`
- `test_a_hidden_window_keeps_what_was_changed`: Minimizing hides the page as closing does.
- `test_another_profile_closes_the_window`

## editor share workflow

Share: upload the field's file and copy the link (F-TB-09). Features: C36.

- ★ `test_share_button_uploads_to_litterbox_then_catbox_without_mutating_note`
- ★ `test_the_first_share_with_a_service_asks_first`: SPEC C36: Cancel uploads nothing and frees the toolbar; after Share it never asks for that service again.
- ★ `test_share_button_uses_saved_default_target`
- ★ `test_share_target_state_is_isolated_per_field`
- ★ `test_a_failed_upload_says_why_and_unlocks_the_toolbar`
- ★ `test_an_upload_that_hangs_does_not_hold_up_ankis_own_work`: Not in the original's e2e.
- ★ `test_a_file_that_took_the_place_of_the_shown_one_is_not_uploaded`: The page has not read the note yet: the user would send a recording they have not seen here.

## editor size reduction workflow

Compress Audio (F-TB-12, F-OPS-18) with the real engine.

- ★ `test_compress_audio_button_renders_compressed_mp3_with_real_ffmpeg`
- ★ `test_compress_popover_shows_the_source_and_applies_the_fields_level_and_caps`
- ★ `test_audio_already_compact_is_left_unchanged_and_says_so`

## editor tooltips and help workflow

Tooltips, the Help panel, error help links and the Play popover's save button, in real Anki (F-STA, F-SPL-04).

- `test_a_disabled_button_shows_its_tooltip_with_the_reason_under_a_real_pointer`
- `test_a_shortcut_changed_in_settings_shows_and_works_at_once_in_an_open_editor`
- `test_an_edit_shows_no_tooltip_at_a_pointer_that_rests_on_the_button_clicked_before`: The edit disables that button and takes its focus; its tooltip flashed up for as long as the edit took.
- `test_help_and_video_links_open_in_the_browser_and_the_editor_stays`
- `test_the_play_popover_saves_repeat_and_the_pause_as_defaults`

## editor typing workflow

Text the user is still typing survives an edit: Anki's page saves a field only 600 ms after the last key.

- ★ `test_text_just_typed_survives`
- ★ `test_typing_on_in_the_audio_field_keeps_the_new_file`: Anki leaves the text the caret is in as it is when the note changes; the next key would save the old file.
- ★ `test_the_undo_of_an_earlier_session_goes_on_while_typing`
- ★ `test_a_presets_graph_is_drawn_while_typing`
- ★ `test_a_change_from_elsewhere_survives_an_edit_right_after_it`: Another program changes the field that the user is just leaving.

## editor undo redo workflow

Editor undo/redo and history split buttons (F-HIS-01, F-TB-19). Features: C20.

- ★ `test_undo_restores_previous_generated_reference`
- ★ `test_processing_undo_redo_and_new_edit_clears_redo`
- ★ `test_processing_history_split_buttons_jump_multiple_steps`
- ★ `test_history_resets_when_the_field_gets_other_audio_outside_the_toolbar`
- ★ `test_the_texts_own_redo_brings_the_text_back_and_not_a_rejected_edit`: SPEC C20: Ctrl+Shift+Z was our Redo's once, and took the place of the text's.

## editor ux parity workflow

What the original's editor did for the user that no ported scenario covers: the caret stays in the field, the graph follows Anki's theme, narrow windows give the plot its own row, and only a field with several files makes room for the file picker (F-TB, F-GRA-01, SPEC C8).

- `test_toolbar_clicks_keep_the_caret_in_the_field`
- `test_a_shown_graph_follows_the_theme`
- `test_a_narrow_window_gives_the_plot_its_own_row`
- `test_only_a_field_with_several_files_makes_room_for_the_picker`
- `test_dropdowns_and_inputs_follow_ankis_theme_not_the_desktops`

## editor voice recording comparison workflow

Recording the user's voice over a graph (F-REC-01..03, F-TB-21..24, F-GRA-02). Features: C23, C24, C26, C27, C30, C31, C34, C35, C33.

- ★ `test_editor_voice_recording_comparison_workflow`
- ★ `test_a_recording_that_fails_says_why_and_the_editor_goes_on`
- ★ `test_a_recording_the_page_knows_nothing_of_ends`: On a slow computer a Stop pressed before could end it on the page alone.
- ★ `test_leaving_the_note_or_closing_the_editor_ends_the_recording`
- ★ `test_a_second_editor_waits_for_the_first_ones_recording`
- ★ `test_a_take_starts_with_the_words_voice_and_can_be_dragged`: The voice is the clip's own from 400 ms on: recorded at the clip's start, it belongs 400 ms later (SPEC C23).
- ★ `test_attempts_are_kept_heard_and_removed`: SPEC C24: each recording of a graph stays, a number chooses the one that Play yours, Folder and Share mean.
- ★ `test_compare_plays_the_selected_part_of_the_speaker_and_then_of_the_attempt`: SPEC C26, with real sound in both turns.
- ★ `test_a_forgotten_recording_asks_and_then_ends_by_itself`: SPEC C40, with minutes of 0.3 s.
- ★ `test_a_recording_keeps_its_stop_when_the_sound_is_told_again_as_it_starts`: While somebody types, Anki's page may say the field once more just then: the microphone ran on without a Stop.
- ★ `test_a_take_whose_pitch_cannot_be_found_is_kept_all_the_same`: The engine crashed, say: what the user said is there, to hear and to share, without a line.
- ★ `test_a_microphone_that_goes_away_ends_the_recording_with_a_word`
- ★ `test_a_silent_take_says_why_it_has_no_line`
- ★ `test_record_in_a_second_window_says_where_the_microphone_is`
- ★ `test_recording_is_said_only_once_the_words_count`: The first 0.3 s are left out of the take: who is told "Recording..." then would lose the first sound.
- `test_recording_is_said_also_while_anki_stores_something`: Anki's own timers wait until it is no longer busy; the words count from 0.3 s on (GitHub's Mac, 2027-01-01).
- ★ `test_a_window_closed_as_the_recording_starts_is_no_error`: The word that it records comes 0.3 s later; pytest-qt fails the test for an error in the event loop.
- ★ `test_a_sound_replaced_a_moment_ago_is_not_recorded_against_the_old_graph`
- ★ `test_several_cards_selected_during_a_recording_lock_nothing`
- ★ `test_several_cards_selected_during_an_edit_lock_nothing`
- ★ `test_quitting_that_is_cancelled_leaves_no_recording_locked`
- ★ `test_quitting_that_is_cancelled_leaves_no_work_locked`
- ★ `test_quitting_that_is_cancelled_goes_on_with_the_engines_download`
- ★ `test_a_note_loaded_again_goes_on_also_after_an_edit_and_in_a_new_window`: In a window just opened the note comes before the page starts to load, which is no reason to begin anew.
- ★ `test_a_change_of_the_note_from_elsewhere_ends_no_recording`: A tag, a trigger's result or another window's edit: Anki loads the note again, and the user goes on speaking.
- ★ `test_leaving_the_note_offers_to_trash_its_recordings`: SPEC C27: nothing happens without a word; the trash is Anki's own, and what a note uses stays.
- ★ `test_always_moves_recordings_to_the_trash_without_asking_again`: SPEC C30.
- ★ `test_a_recording_that_is_still_read_goes_to_the_trash_a_moment_later`: SPEC C24, C27: Windows moves no file that Anki's media server still sends to the page.
- ★ `test_practice_with_the_keyboard_alone`: SPEC C31, C34, C35: the shortcut starts and ends a recording, then both voices play by themselves.
- ★ `test_a_recording_copied_into_a_field_belongs_to_the_note`: SPEC C33: it stays when the attempt is removed and the note left; Remove again takes it back out.

## engine failures

Suite #5 (SPEC §8.4): the engine fails while the user edits.

- ★ `test_an_engine_killed_during_an_edit_leaves_the_note_and_the_next_click_works`
- ★ `test_an_answer_that_names_another_file_costs_no_sound`: The file that the engine says it made is added to the collection and then deleted.

## engine install

The engine is not there yet: it is downloaded in the background while Anki goes on (F-RUN-01, SPEC §7).

- `test_the_editor_waits_for_the_download_and_works_after_it`
- `test_an_engine_that_is_there_while_the_editor_opens_unlocks_it`: Anki runs a new page's first script late: the "0%" in it came after "the engine is there", and stayed.
- `test_the_graph_comes_by_itself_once_the_engine_is_there`
- `test_diagnostics_installs_the_users_file_and_repairs`
- `test_the_next_profile_goes_on_with_the_download`: Closing a profile ends the engine's download; opening one is all that happens until Anki starts again.
- `test_the_folder_for_new_files_goes_when_anki_closes`

## error window

The window after an unexpected error (SPEC C75).

- `test_an_error_opens_the_window_which_sends_nothing_by_itself`
- `test_never_opens_none_and_the_button_shows_them_all_the_same`
- `test_a_hundred_errors_a_second_open_one_window`

## evidence

What a failure tells of itself (evidence.py): on 2026-12-29 the page said "Downloading 0%", and the log "BAD".

- `test_a_failure_tells_what_the_page_shows_and_what_was_said_last`
- `test_a_page_that_does_not_answer_is_told_and_waited_for_only_a_moment`
- `test_a_failure_tells_every_step_of_the_page_in_order_and_no_text_of_the_note`: 2027-01-02: a text landed in the next note, and only a trial run on GitHub showed the wrong step.
- `test_a_page_that_does_not_come_is_told_with_what_the_server_does`: 2026-12-31, once on GitHub: Anki's page stayed empty for 15 s, and the report said "no page is shown".
- `test_what_goes_wrong_while_it_looks_hides_no_failure`
- `test_a_scenario_that_cleans_up_after_itself_is_seen_before_it_does`
- `test_what_a_scenario_expects_or_a_helper_deals_with_is_no_failure`
- `test_a_window_that_an_earlier_scenario_left_is_named_with_that_scenario`
- `test_a_failure_says_that_anki_was_storing_something_and_what`: GitHub's Mac, 2027-01-01: Anki's timers waited for 10 s, and nothing said for what.
- `test_this_anki_never_goes_online_by_itself`: Two red runs on GitHub's Mac, 2027-01-01: Anki asked for updates of its add-ons, and stored no note for 23 s.

## exact sound

The judge of the exact cuts, on sound it is given: what counts as a busy computer's gap, and what never does.

- `test_a_gap_of_whole_blocks_is_the_computers`
- `test_everything_else_is_a_fault`
- `test_a_gap_spoils_no_other_pass`
- `test_no_gap_is_overlooked_elsewhere`
- `test_what_is_right_stays_as_it_is`

## first start import

The original add-on beside this one (D14), and this one twice (SPEC C50, C51).

- ★ `test_the_originals_data_comes_over_and_it_is_turned_off`
- ★ `test_what_cannot_come_over_is_named`
- ★ `test_without_the_import_the_original_can_still_be_turned_off`
- ★ `test_the_question_comes_again_when_anki_is_closed_over_it`
- ★ `test_without_the_original_nothing_is_asked`
- ★ `test_settings_take_the_originals_data_over_later`: After a No at the first start; what was made here since stays (SPEC C51).
- ★ `test_of_two_copies_the_chosen_one_is_turned_off`
- ★ `test_two_copies_can_be_kept`

## folded editor workflow

The editor folded to one line, and beside a closed field of Anki (F-TB-25, F-TB-26).

- `test_one_click_folds_every_open_editor_and_the_next_ones_until_it_is_changed`
- `test_the_arrow_takes_neither_the_caret_nor_what_is_typed`
- `test_folded_it_plays_edits_and_undoes_and_says_so_in_its_line`
- `test_graph_opens_it_and_draws_to_the_full_width`
- `test_settings_and_the_arrow_are_one_switch`
- `test_with_a_closed_field_the_editor_goes_and_comes_back`
- `test_a_field_that_anki_keeps_closed_has_no_editor_but_its_sound`: Anki remembers closed fields for the note type: the card opens with it closed (F-TB-26).
- `test_it_folds_in_the_new_editor_and_an_edit_goes_in`

## full disk

Anki's whole profile on a disk that is full: the note stays as it is, nothing half made stays, the user is told, and once there is room again all goes on.

- `test_an_edit_changes_nothing_and_says_why`
- `test_an_undo_is_stored_once_there_is_room`: Anki cannot store the note then, and does not try again.
- `test_what_was_typed_is_stored_though_the_editor_shows_another_note`
- `test_what_somebody_else_did_since_stays`
- `test_a_text_and_a_tag_of_the_new_editor_are_stored_once_there_is_room`

## harness click helper

Real-WebEngine canaries for the synthetic click contract (ported from main:e2e/test_harness_click_helper.py).

- ★ `test_click_helper_rejects_non_user_clickable_targets`
- ★ `test_click_helper_scrolls_offscreen_target_then_checks_real_hit_target`
- `test_a_page_that_answers_late_is_heard`

## harness isolation sentinels

Order-independent sentinels for process-global E2E isolation (ported from main:e2e).

- ★ `test_isolation_sentinel_mutates_process_global_state`
- ★ `test_isolation_sentinel_observes_canonical_baseline`

## install lifecycle

Suite #10 (SPEC §8.4): Anki updates and deletes the add-on while it is in use.

- ★ `test_an_update_replaces_the_add_on_and_keeps_what_is_the_users`
- ★ `test_nothing_is_in_use_any_more_when_anki_deletes_it`

## keyboard only

Suite #12 (SPEC §8.4): everything on the toolbar works without a mouse.

- `test_tab_reaches_every_control_and_leaves_the_toolbar_again`
- `test_an_edit_and_its_menu_without_a_mouse`

## languages

Anki in another language (F-UX-01): the pages come in it.

- `test_the_editor_and_the_settings_are_in_ankis_language`
- `test_an_open_editor_changes_its_language_at_once_and_loses_nothing`: SPEC C15: what was just typed is Anki's, the histories are ours, and each click still counts once.
- `test_what_is_set_in_the_toolbars_goes_on_in_the_other_language`: The picked file, the graph with its selection, markers and part in view, and the values of the menus that nobody saved, also those of a field that this note does not have.
- `test_a_new_note_loses_nothing_while_an_edit_runs`: What is typed in the Add window is nowhere else yet, and the edit still has to put its sound beside it.
- `test_a_number_being_typed_in_a_menu_counts`
- `test_a_sound_taken_out_by_hand_comes_back_with_its_history`
- `test_the_toolbar_on_a_card_changes_its_language_too`
- `test_attempts_that_are_not_saved_keep_the_language_until_the_next_note`
- `test_settings_come_again_in_the_language_just_applied`
- `test_the_dialogs_read_from_right_to_left_where_anki_does`

## long day

One Anki that stays open for a long working day: random users one after another, in window after window, thousands of steps.

- `test_a_long_day_leaves_nothing_behind`

## loud result workflow

A result that an edit made far too loud by fault does not play by itself (SPEC C85).

- `test_a_result_far_too_loud_waits_for_play`: It waits after the edit and after Redo; Play plays it, and Undo plays the old sound as always.
- `test_a_step_of_a_preset_far_too_loud_counts_unless_loudness_follows`

## mouth declick workflow

Mouth De-click in the editor and in Batch (SPEC C69), after the original's e2e/test_declick_workflow.py.

- `test_the_button_takes_two_real_clicks_out_and_undo_brings_them_back`
- `test_a_clip_without_clicks_stays_as_it_is_and_the_user_hears_why`
- `test_the_menu_runs_the_chosen_filter_and_saves_it_only_when_asked`
- `test_batch_and_a_preset_take_the_clicks_out`
- `test_help_comes_when_it_is_opened`: P12: Help is a file of its own, which no page fetches before.

## names keep their letters

An edited file is named after its sound, in every script (SPEC C64): it is made, stored, played and undone.

- ★ `test_edits_of_a_sound`

## native playback guard

The harness guard: editor playback never goes through Anki's native player unnoticed (F-PLY-06).

- ★ `test_approved_native_playback_seam_records_every_operation`

## needed files

A sound that one note or editor lets go of can still be another's, or the original of one: it stays then. Features: C14, C17 to C20, C18.

- ★ `test_ankis_undo_brings_a_removed_copy_back_with_its_file`: Its file went to Anki's trash before: the card showed a sound that was gone.
- ★ `test_check_media_finds_a_removed_copy`
- ★ `test_an_attempt_whose_copy_was_edited_stays_for_undo`
- ★ `test_recordings_of_the_last_note_stay_for_undo`: Settings can say that recordings go to the trash when the note is left, without a question.
- ★ `test_check_media_leaves_the_original_of_a_sound_in_an_add_window`
- ★ `test_edits_of_an_add_window_are_not_forgotten_when_the_user_stays`: Anki asks whether to quit, the user presses Cancel, and adds the note after all: Undo is still there, and its file, too, whatever Check Media deletes before.

## new editor workflow

The toolbar in Anki's new editor (SPEC C39), which Anki opens with its experiment "Svelte editor" or with Shift.

- ★ `test_edits_are_stored_and_undone`: Also Undo and Redo, and the other field's HTML stays as it is.
- ★ `test_undo_goes_on_when_the_page_reads_the_note_slowly`: For a moment it then has the text from before our change: that is not the user's, and ends no history.
- ★ `test_no_edit_is_lost_when_the_page_has_an_older_reading_of_the_note`: In the middle of the save the change was never stored.
- ★ `test_what_was_just_typed_stays`
- ★ `test_what_is_typed_while_an_edit_is_on_its_way_stays`: Between our question what the fields have and our change to one of them.
- `test_letters_stay_when_ankis_page_says_too_early_that_it_has_saved`: A slow computer is still at the save before the letters.
- ★ `test_what_is_typed_on_and_on_beside_an_edit_stays`: Anki's page reads the note anew after each save, over what was typed since, and an edit's text was made before it: letters in the middle were gone, in the sound's own field all of them.
- ★ `test_the_next_note_gets_its_own_toolbar`
- ★ `test_a_note_told_with_a_field_of_the_one_before_gets_its_toolbar_once_that_is_corrected`: From three fields to two, Anki's page has the third one for a moment more.
- ★ `test_a_note_told_with_the_text_of_the_one_before_has_no_toolbar_left_over`: Anki's page names the next note a moment before it has its fields.
- ★ `test_a_sound_that_was_gone_for_a_moment_has_its_toolbar_again`: Anki's page can have the text of the note before, without a sound, and correct it.
- ★ `test_a_field_of_the_note_before_that_comes_late_ends_the_toolbar_until_it_is_gone`: Anki's page can give the note a field too many also after it was shown.
- ★ `test_nothing_is_analyzed_for_a_window_that_has_closed`
- ★ `test_anki_undo_takes_the_edit_back_in_the_toolbar_too`: At once: our script still watches whether Anki's page has kept the edit, and must not put it in again.
- ★ `test_in_the_browser`
- ★ `test_nothing_plays_or_records_once_the_browser_has_hidden_the_editor`: With several cards selected it shows none of them: neither Pause nor Stop is there.
- ★ `test_audio_pasted_during_an_edit_gets_its_toolbar_once_that_is_over`
- ★ `test_an_answer_for_a_window_that_has_closed_is_dropped`
- ★ `test_a_field_gets_its_toolbar_when_audio_comes_and_loses_it_when_it_goes`
- ★ `test_a_note_that_anki_stops_loading_is_no_error`: When the next one comes.
- ★ `test_a_note_in_the_add_window`: There Python has no note at all: neither its id nor a hook when it is added.
- ★ `test_triggers_run_once_the_page_has_saved`
- ★ `test_keys_pressed_while_an_edit_is_stored_stay_when_the_user_goes_on`: Anki saves what the page has before it goes on: without what we held back, the letters were gone.
- ★ `test_keys_pressed_while_a_slow_page_reads_the_note_are_not_lost`: A Mac gives the page of a hidden window hardly any time: it reads the note for longer than we hold the keys.
- ★ `test_an_edit_that_waits_for_a_pause_is_stored_when_the_user_goes_on`: It was dropped without a word: the letters were stored, with the old sound.
- ★ `test_a_note_is_added_with_the_edit_that_is_on_its_way`: Anki's button saves and adds by itself: the sound was the old one, and held letters came into the next note.
- ★ `test_commands_keep_their_order_among_the_held_letters`: They were dropped, and the letters after them came out in the wrong place.
- ★ `test_tab_among_the_held_letters_goes_where_it_always_goes`
- ★ `test_a_tag_typed_while_an_edit_comes_stays_one_tag`
- ★ `test_a_tag_begun_while_an_edit_is_stored_stays_whole`: Anki's page then builds the tags of a stored note anew, under the user's hands.
- ★ `test_a_click_on_our_buttons_ends_the_tag_as_any_other_click_does`: They leave the focus where it is, and the edit would wait for as long.
- ★ `test_a_tag_ended_while_the_page_reads_the_note_is_not_overwritten`: Anki stores the tag, but what the page has read is from before it: our save must not put that over the tag.
- ★ `test_a_save_that_arrives_late_does_not_take_a_tag_away`: From a field into the tags: Anki's page saves the field, then the tag, and does not wait for the first save.
- `test_an_older_text_that_arrives_late_does_not_take_letters_away`: Out of a field, and back into it to type on: each time Anki's page has the field's text made ready for the note, and puts in what it gets.
- ★ `test_the_page_reads_a_note_whose_type_has_changed_though_its_fields_are_the_same`: As without this add-on: only what is stored already is not read again.
- ★ `test_keys_in_a_tag_while_an_edit_is_stored_do_what_they_always_do`
- ★ `test_the_window_of_the_current_card_closes_with_the_edit_stored`: The page is hidden then, and Anki's page saves by itself: its word of that closed the window too early.
- ★ `test_keys_pressed_in_the_html_view_while_an_edit_is_stored_keep_their_order`
- ★ `test_the_caret_stays_where_it_was_when_an_edit_is_stored`: Anki's page puts it at the end of a field it reads anew; what is typed on in the middle then went there.
- ★ `test_letters_stay_however_late_anki_hears_of_what_was_stored`: Our save comes in the middle of the typing.
- ★ `test_keys_pressed_while_an_edit_is_stored_keep_their_order`
- ★ `test_a_click_into_another_field_while_an_edit_is_stored`
- ★ `test_a_number_typed_in_our_menu_while_the_note_is_stored_stays_out_of_the_note`: A button that needs the field as it is stores the note first: ``ask``.
- ★ `test_letters_stay_when_anki_hears_late_of_what_was_stored`: Its page reads the note once more then, which ends our reading: the keys wait for that one, too.
- ★ `test_a_click_while_an_edit_is_stored_stays_where_it_was`: Also when nothing is typed after it before the edit is stored: Anki's page puts the caret at the field's end.
- ★ `test_the_field_with_the_caret_gets_the_new_sound_from_the_exchange_alone`: The toolbar had written the name there first: Anki's page took that for typing, saved it on its own and read the note anew when our exchange was over, over what was typed since.
- ★ `test_backspace_waits_for_the_letters_before_it_on_a_mac_too`: There Chromium sends no "beforeinput" for it: it overtook the held letters, and took away another one.
- ★ `test_the_field_that_a_script_goes_to_gets_the_keys`: Anki itself, or another add-on, moves the focus while an edit is stored: no click and no key of the user's.
- ★ `test_whatever_is_typed_around_an_edit_comes_out_as_typed`: Keys at random moments before, while and after an edit is stored, against a text and a caret kept here.
- ★ `test_a_tag_typed_right_after_a_field_stays_though_the_window_closes`: A busy computer stores the field's text late, in a note that has no tag yet.
- ★ `test_letters_typed_while_a_change_from_elsewhere_is_read_stay_where_they_are_typed`: The user has only put the caret there, when a sync or another window changes the note, and types just then.
- ★ `test_a_trigger_takes_no_letter_away_that_is_typed_meanwhile`: It changes the sound a moment after a save, when the user types again already.
- `test_the_tags_of_one_note_never_land_in_the_next_one`: As the texts above: the tags are left while the page has the next note, but still shows those of the last one.
- `test_the_text_of_one_note_never_lands_in_the_next_one`: Anki's page has the next note before it shows its texts.

## one sound at a time

Only one sound at a time, whichever window it comes from: the newest wins (SPEC C63).

- `test_the_window_that_started_earlier_stops`
- `test_a_sound_of_ankis_own_silences_the_editor`
- `test_the_editor_silences_ankis_own_sound_and_what_would_follow`

## play restarts workflow

Where a selection that has played starts again (SPEC C71): the end of a clip can be trimmed zoomed in.

- `test_the_end_is_trimmed_zoomed_in`: Zoomed to the last part, the user moves the end border and listens, again and again.
- `test_each_pass_starts_where_the_user_clicked`
- `test_the_next_play_starts_where_the_user_clicked`
- `test_a_moved_start_border_is_heard`: The click inside the selection does not hide what was cut at its start.
- `test_a_repeat_goes_on_in_the_part_the_user_looks_at`: The graph follows the sound to the end: that is not where the user looks.

## random playback

Someone who presses Play and Pause, selects and moves the cursor in no sensible order, at every speed, while the page now and then stands still.

- `test_button_sound_line_and_selection_agree_whatever_is_pressed`

## random user

A user who does things in no sensible order: clicks, types, changes notes, undoes, loses files.

- ★ `test_a_user_who_does_anything`

## reviewer audio editor workflow answer actions

The audio editor on the answer side in review (F-REV-01, F-REV-03, F-REV-04, F-ENT-04, F-ENT-06).

- ★ `test_reviewer_audio_editor_answer_workflow`
- `test_a_cards_own_css_changes_nothing_of_the_controls`
- `test_answering_the_card_drops_an_edit_still_running`
- `test_a_note_edited_elsewhere_shows_its_new_audio`
- `test_an_edit_keeps_what_was_changed_in_the_note_since_the_card_came`: Edit Current or the Browser may have changed the note, which the reviewer reads again only later.
- `test_the_toolbar_works_on_after_settings_were_saved`

## reviewer audio editor workflow template filters

``{{aqe-audio-panel:Field}}`` in a card template (F-REV-02), and what adds it (F-ENT-07).

- ★ `test_reviewer_audio_panel_template_filter_opens_controls`
- ★ `test_reviewer_audio_panel_template_filter_opens_front_field_controls`
- ★ `test_reviewer_audio_panel_template_filter_ignores_disabled_setting`
- `test_card_templates_window_adds_the_filter`

## settings dialog diagnostics

The Diagnostics & About tab (F-SET-05, F-RUN).

- ★ `test_diagnostics_can_reveal_support_report_and_open_log_file`
- ★ `test_diagnostics_can_open_check_media`
- `test_the_health_check_tries_every_part_of_the_engine`
- `test_a_health_check_that_ends_after_the_window_closed_says_nothing`
- `test_the_tab_follows_the_engine`
- `test_debug_logging_takes_effect_when_saved`
- `test_an_error_of_the_page_is_shown_and_logged`
- `test_only_our_own_errors_in_the_editor_are_logged`

## settings dialog shell

The Settings window's frame (F-SET-01, F-ENT-03). Features: F-REC, C25.

- ★ `test_tools_menu_action_opens_settings_dialog`
- `test_the_config_button_of_anki_opens_settings`
- `test_settings_can_be_used_over_ankis_list_of_add_ons`: That list blocks all of Anki's windows while it is open, and Settings stood there frozen (owner, 2026-12-24).
- ★ `test_settings_dialog_uses_anki_dark_theme_classes_and_readable_colors`
- ★ `test_the_window_opens_with_the_saved_settings`: The original's test_initial_state_is_embedded: the page never shows other values first.
- ★ `test_the_view_has_every_setting`: The original's test_initial_state_shape.
- `test_reset_asks_first_and_then_restores_the_defaults`
- ★ `test_closing_over_unsaved_changes_asks_first`: SPEC C25: Cancel, Esc and the title bar's button; an unchanged window closes at once.

## settings follow workflow

Whatever is open follows the settings just saved, wherever they were opened (F-TB-20; owner, 2026-12-24). Features: C41 to C43.

- ★ `test_apply_saves_and_leaves_the_window_open`: The next Apply, another editor's default and Cancel all go on from what was applied (SPEC C43).
- ★ `test_every_open_editor_shows_a_button_as_soon_as_it_is_switched_on`
- ★ `test_the_graph_the_attempts_and_the_sound_stay`
- ★ `test_record_draws_the_graph_first`
- ★ `test_a_running_recording_goes_on_and_the_new_button_comes_after_it`
- ★ `test_a_drawn_graph_follows_its_new_defaults`
- ★ `test_the_buttons_beside_the_graph_follow_too`
- ★ `test_a_default_saved_in_one_editor_reaches_the_others_and_the_settings_window`
- `test_apply_and_save_leave_a_default_saved_meanwhile_in_an_editor_alone`
- `test_settings_saved_while_a_recording_counts_down_reach_the_graph_after_it`
- `test_the_settings_window_shows_what_the_question_after_a_recording_saved`
- ★ `test_the_settings_window_stays_on_its_tab_when_an_editor_saves_a_default`
- ★ `test_the_review_screen_follows_its_setting_at_once`
- `test_the_review_setting_waits_for_an_edit_and_counts_more_than_an_earlier_hide`
- `test_an_open_menu_and_the_help_close_when_the_buttons_change`
- `test_the_review_setting_never_shows_the_answer_to_a_question`
- `test_the_number_of_steps_to_undo_follows_too`
- `test_a_playing_sound_keeps_its_pause_button_among_new_buttons`
- `test_graphs_by_default_come_at_once_and_record_is_red_only_beside_one`
- ★ `test_the_engine_takes_the_new_number_of_files_at_once`
- ★ `test_triggers_offer_a_note_type_made_while_settings_are_open`
- `test_new_graph_buttons_leave_the_attempts_on_the_graph`
- `test_quitting_anki_asks_about_unsaved_settings`: Quitting and changing the profile tell the add-ons, and then close every window that Anki knows.
- `test_a_save_that_fails_while_quitting_quits_no_later`
- `test_a_card_shown_anew_says_that_it_ended_the_recording`
- `test_settings_that_could_not_be_written_can_be_saved_again`

## settings hidden warning

The warning that the Settings button is hidden (F-SET-02).

- ★ `test_hidden_settings_warning_expands_thumbnail_in_qt_webview`

## settings presets and triggers

Presets and trigger rules made in the Settings window (F-SET-03, F-SET-04). Features: F-REC, C29, F-PRE, F-TRG.

- ★ `test_settings_dialog_constructs_and_saves_processing_preset`
- ★ `test_user_created_add_trigger_converts_audio_on_added_card`
- ★ `test_a_preset_that_can_not_run_is_not_saved_and_the_window_stays`
- ★ `test_a_preset_step_is_dragged_to_another_place`: (v2): C29, with the mouse.

## settings save flows

Settings that are changed and saved in one go (F-SET). Features: F-OPS-14, F-SPL-06.

- ★ `test_show_graph_by_default_checkbox_toggles_and_saves_in_one_session`
- ★ `test_pitch_hum_default_mode_select_saves_in_one_session`
- ★ `test_share_target_select_saves_in_one_session`
- ★ `test_settings_dialog_saves_dpdfnet_aggressiveness`
- ★ `test_toolbar_button_mode_toggle_saves_in_one_session`
- `test_what_a_popover_saved_meanwhile_stays`: The window saves only what was changed in it (the original wrote every setting back as it had opened).

## settings search

The search in the Settings window, with real keys (SPEC C76).

- `test_keys_search_all_tabs_and_escape_ends_the_search_not_the_window`

## slow

The slow computer (slow.py) is slow where it says so, in the order of things, and only while it is asked for.

- `test_the_same_seed_stalls_at_the_same_moments_whatever_the_others_do`
- `test_the_engine_is_late_for_a_user_who_goes_on_but_a_long_queue_is_not_held_up_each_time`
- `test_an_edit_on_a_slow_computer_waits_for_each_of_them_and_is_right`
- `test_a_sound_tells_late_and_in_order`
- `test_afterwards_the_computer_is_as_fast_as_before`

## text size workflow

The size setting (SPEC C21): the toolbar, its menus and the windows grow, and the mouse still hits what it is on.

- ★ `test_the_toolbar_its_menus_and_the_graph_work_at_every_size`: Clicks, menus and the graph's cursor are where they are drawn, at each size.
- ★ `test_the_windows_are_as_large_as_the_setting_says`: Settings opens larger, and never larger than the screen.

## time limits

An engine that hangs: Anki stays usable, the edit can be stopped, and after a while the engine is replaced (C68).

- ★ `test_what_holds_us_up_is_told_from_a_pause_of_the_machine`
- ★ `test_the_user_goes_on_and_the_engine_comes_back`

## transcribe workflow

Transcribe (beta 6): what is heard goes into a field.

- `test_the_words_stand_on_the_graph_and_light_up`: C86.
- `test_an_empty_field_gets_the_text_at_once_and_it_can_be_taken_back`
- `test_a_field_with_words_gets_the_corrected_text_only_when_the_user_says_so`
- `test_a_cards_text_is_checked_and_what_was_heard_can_be_taken_over`
- `test_what_is_typed_while_the_text_comes_stays`: A field that was empty at the click gets the text at once, but not over letters that Anki has not stored yet.
- `test_typing_on_in_the_field_that_gets_the_text_keeps_both`: The letters come before, while and after the text is added at the end.
- `test_in_review_the_text_goes_into_the_note_too`
- `test_the_field_with_the_caret_shows_the_text`: Anki leaves the input with the caret as it is, and its next key would store what that shows.
- `test_a_note_of_another_type_has_fields_and_a_choice_of_its_own`: The page kept those of the first note: the text went into the field at the same place, unasked.
- `test_each_sound_takes_back_its_own_text`: The button of the first took the text of the second away.
- `test_what_is_no_text_stays_beside_the_new_one`
- `test_a_refusal_leaves_nothing_locked`: Python has no more what the page asks for, or is busy with something else: each time the page hears of it.
- `test_silence_changes_nothing`
- `test_a_real_recording_is_written_down`
- `test_japanese_gets_readings_as_the_cards_show_them`: C88, in the editor and in Batch, with the real engine, model and dictionary.
- `test_a_large_model_writes_a_recording_down_when_the_user_chose_it`: Also on the graphics card, where the computer has one; if that fails, the processor does it.
- `test_batch_fetches_the_model_that_listens_and_says_so`: It fetched TinyASR's for a language that has another chosen, and stopped at one that only a large model knows.
- `test_the_download_of_a_model_is_canceled_in_settings_and_goes_on_later`: Also while the server says nothing any more.
- `test_batch_writes_down_the_recordings_of_many_notes`

## trigger action workflows

Triggers in real Anki: a saved edit and an added note (F-TRG).

- ★ `test_editor_edit_trigger_converts_once_across_later_text_edits`
- ★ `test_the_rule_runs_for_the_note_that_was_edited_not_for_the_next_one`: Anki saves in the background, and shows the next note before it is done.
- `test_a_rule_made_later_leaves_a_note_alone_that_was_only_left`: Leaving the field told of the note once more, after it was stored, and it waited for the next save of any other note: GitHub's Linux, 2027-01-02, where the rule converted the sound of a note from before the rule.
- ★ `test_a_rule_leaves_the_toolbars_results_alone_and_undo_goes_back`: After Volume + the rule made the clip faster once more, and Undo was empty (owner, 2026-12-25).
- ★ `test_a_rule_writes_after_what_is_being_typed`: Anki's windows read the note anew after it, and what Anki had not saved yet was lost.
- ★ `test_a_trigger_asks_for_the_collection_on_the_main_thread`: Anki calls it a bug elsewhere.
- ★ `test_add_trigger_runs_graph_only_preset_and_replaces_target`
- ★ `test_add_trigger_converts_the_added_notes_audio_and_can_be_undone`
- ★ `test_anki_does_not_wait_for_a_triggers_engine`: While it works, the user goes on adding, saving and answering: all of that needs the collection.
- ★ `test_a_rule_for_edits_leaves_what_the_toolbar_made_in_the_add_window`
- ★ `test_the_toolbar_writes_the_format_of_a_convert_rule_and_undo_goes_back`: An old WAV stayed one for good after Volume + (SPEC C55).
- ★ `test_a_format_chosen_with_convert_stays_also_in_later_edits_and_after_a_restart`
- ★ `test_a_rule_for_new_notes_gives_the_toolbar_its_format_in_the_add_window`
- ★ `test_a_format_chosen_in_the_add_window_stays_when_the_note_is_added`
- ★ `test_every_edit_of_the_toolbar_writes_the_rules_format`
- ★ `test_a_preset_that_converts_is_a_choice_of_format`
- ★ `test_a_copied_region_is_not_the_rules_sound`: Rules work on a field's first sound; the copy stands behind it.
- ★ `test_a_save_asks_the_collection_only_when_there_are_rules`: Another change may be on its way to the disk just then: the question would wait for it, and Anki too (P7).

## typing

Somebody types on and on in Anki's new editor, with edits of the sound in between, and no letter may be lost.

- ★ `test_no_letter_is_lost_around_edits`

## undo after add

The edits of the Add window can be undone once the note is added, from both of Anki's Add windows (SPEC C70).

- ★ `test_the_added_note_is_the_one_of_this_window`: Not the one with the highest number: that can be another one.
- ★ `test_the_edits_of_the_add_window_can_be_undone_in_the_added_note`
- ★ `test_an_edit_taken_back_before_add_is_forgotten`: Redo is gray in the added note, until the user undoes something there.

## undo edge cases

Undo where something other than the editor has changed the note since: it goes back to the right sound in the right field, or is not offered.

- ★ `test_a_note_deleted_and_brought_back_keeps_its_history`
- ★ `test_the_history_goes_with_a_field_that_has_another_place_now`: The journal knows a field by its number (SPEC C73).
- ★ `test_the_history_is_there_after_ankis_folder_was_moved`
- ★ `test_one_window_undoes_what_the_other_has_edited`
- ★ `test_the_history_goes_with_the_note_into_another_note_type`: Change Note Type puts the sound into another field.
- ★ `test_a_copy_of_the_note_has_edits_of_its_own`: Two notes with one sound: what is edited and undone in the copy leaves the first note as it is.
- ★ `test_a_change_from_outside_during_an_edit_is_not_written_over`: A sync, AnkiConnect or another window writes the note while the engine works for the browser's editor.

## versions

What docs/spec/KNOWLEDGE.md says of this Anki's Python and Qt is so (scripts/versions.py).

- `test_the_table_is_right_about_this_anki`
