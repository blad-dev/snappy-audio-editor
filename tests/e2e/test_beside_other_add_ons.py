"""Beside another add-on that changes the editor, too (tests/other-add-ons.toml): it runs, and so does ours.

Only with ``SNAPPY_BESIDE``, its name (one.yml, `beside`). All that guards notes and files runs beside it as well."""

from __future__ import annotations

import os
from typing import Any

import pytest

from tests.e2e.cursor_helpers import real_clip
from tests.e2e.editor_helpers import basic_audio_note, button_selector, open_editor, sound_filename
from tests.e2e.editor_helpers import wait_for_single_controls as wait_for_toolbar
from tests.e2e.helpers import click_selector, wait_for_condition

BESIDE = os.environ.get("SNAPPY_BESIDE", "")
pytestmark = pytest.mark.skipif(not BESIDE, reason="only with SNAPPY_BESIDE")


def hooks_of(module: str) -> set[str]:
    """The hooks of Anki's that functions of this module wait for."""
    from anki import hooks
    from aqt import gui_hooks

    def is_its(function: Any) -> bool:
        function = getattr(function, "func", function)  # a partial
        name = str(getattr(function, "__module__", ""))
        return name == module or name.startswith(f"{module}.")

    found = {name for name, each in hooks._hooks.items() if any(map(is_its, each))}
    for place in (gui_hooks, hooks):
        for name in dir(place):
            if any(map(is_its, getattr(getattr(place, name), "_hooks", []) or [])):
                found.add(name)
    return found


def test_the_other_add_on_really_runs(anki_mw) -> None:
    """Some do not start when they see a test program: then all beside it would be green for nothing."""
    import importlib

    one = importlib.import_module("other_addons").known()[BESIDE]
    found = hooks_of(one["module"])
    print(f"{BESIDE} waits for {sorted(found)}")
    assert found
    assert anki_mw.addonManager.addonMeta(one["id"]).get("disabled") is not True


def test_an_edit_and_undo_in_the_editor(anki_mw) -> None:
    clip = real_clip(anki_mw, name="beside.ogg")
    note = basic_audio_note(anki_mw, clip.name)
    editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_toolbar(editor, clip.name)
        click_selector(editor.web, button_selector("slower"), timeout=5)
        wait_for_condition(lambda: sound_filename(anki_mw.col.get_note(note.id)["Front"]) != clip.name, timeout=20.0)
        wait_for_toolbar(editor, sound_filename(editor.note["Front"]))
        click_selector(editor.web, button_selector("undo"), timeout=5)
        wait_for_condition(lambda: sound_filename(anki_mw.col.get_note(note.id)["Front"]) == clip.name, timeout=20.0)
        assert anki_mw.col.get_note(note.id)["Back"] == "Back"
    finally:
        parent.close()
