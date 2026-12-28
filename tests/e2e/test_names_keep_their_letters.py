"""An edited file is named after its sound, in every script (SPEC C64): it is made, stored, played and undone."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import aqt.editor
import pytest

from tests.e2e.browser_helpers import close_browser, open_browser, select_one
from tests.e2e.editor_helpers import basic_audio_note, button_selector, wait_for_single_controls
from tests.e2e.helpers import generate_tone, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click, wait_for_playback

NEW = pytest.param("new", marks=pytest.mark.skipif(not hasattr(aqt.editor, "NewEditor"), reason="no such"))


@pytest.mark.parametrize("kind", ["classic", NEW])
@pytest.mark.parametrize(
    ("name", "stem"),
    [("日本語 の ビール.mp3", "日本語_の_ビール"), ("Köln é.wav", "Köln_é"), ("สวัสดีครับ.ogg", "สวัสดีครับ")],
)
def test_edits_of_a_sound(anki_mw, kind: str, name: str, stem: str) -> None:
    media = Path(anki_mw.col.media.dir())
    generate_tone(media / name, 1.0)
    note = basic_audio_note(anki_mw, name)
    configure(anki_mw, play_on_open=False)

    def stored() -> str:
        return anki_mw.col.get_note(note.id).fields[0].removeprefix("Prompt [sound:").removesuffix("]")

    browser = open_browser(anki_mw, (note,), new_editor=kind == "new")
    try:
        select_one(browser, note.card_ids()[0])
        editor, before = browser.editor, name
        wait_for_single_controls(editor, name, timeout=15.0)
        for command in ("faster", "denoise"):
            trusted_click(editor, button_selector(command))
            wait_for_condition(lambda old=before: stored() != old, timeout=30.0, message=f"no {command}")
            before = stored()
            wait_for_single_controls(editor, before, timeout=10.0)
            assert before.lower().startswith(f"{stem.lower()}_")  # Anki may lower-case it
            assert len(before.encode()) <= 120
            assert (media / before).is_file()
            wait_for_playback(
                editor, lambda state, now=before: (unquote(state["src"]), state["state"]) == (now, "playing")
            )
        wait_for_js_condition(
            editor.web, "document.querySelector('.sae-status').dataset.saeKind ?? ''", lambda kind: kind != "error"
        )
        trusted_click(editor, button_selector("undo"))
        wait_for_condition(lambda: stored() not in {before, name}, timeout=10.0, message="no Undo")
    finally:
        close_browser(browser)
    made = stored()
    assert made not in anki_mw.col.media.check().missing  # Anki finds it under the name in the note
