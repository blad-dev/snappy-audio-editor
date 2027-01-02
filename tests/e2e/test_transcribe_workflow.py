"""Transcribe (beta 6): what is heard goes into a field. The engine's answer is given here, so that the tests are about
the way into the field; the last one hears a real recording, where TinyASR's models lie (SNAPPY_TINYASR_MODELS)."""

from __future__ import annotations

import array
import hashlib
import os
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import aqt.editor
import pytest
from PyQt6.QtTest import QTest

from tests.e2e.browser_helpers import browser_dialog, choose, finish, press
from tests.e2e.conftest import import_runtime_addon_module
from tests.e2e.cursor_helpers import real_clip
from tests.e2e.dialog_helpers import open_settings_dialog
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    focused,
    open_editor,
    sound_filename,
    status_js,
    type_into_field,
    wait_for_single_controls,
)
from tests.e2e.graph_helpers import wait_for_track
from tests.e2e.helpers import click_selector, run_js, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure, trusted_click
from tests.e2e.reviewer_helpers import leave_review, prepare_reviewer, show_answer, wait_for_controls
from tests.e2e.test_editor_typing_workflow import type_js
from tests.e2e.test_new_editor_workflow import new_editor, open_html_view  # noqa: F401
from tests.fake_server import FakeServer, use_proxy
from tests.fake_server import file as sends

MODELS = os.environ.get("SNAPPY_TINYASR_MODELS")
LARGE = os.environ.get("SNAPPY_LARGE_SPEECH_MODELS")  # a folder with parakeet, cohere-nano and cohere
WHEEL = os.environ.get("SNAPPY_WEBGPU_WHEEL")  # onnxruntime's plugin for the graphics card
JAPANESE = os.environ.get("SNAPPY_TINYASR_JAPANESE")  # speech, 16,000 floats a second
DICTIONARY = os.environ.get("SNAPPY_IPADIC_ARCHIVE")
TEXT = '[data-testid="sae-transcribed-0-text"]'


def _note(anki_mw: Any, clip: str) -> Any:
    """A note with the recording in its first field and nothing in the other."""
    note = basic_audio_note(anki_mw, clip)
    note.fields[1] = ""
    anki_mw.col.update_note(note)
    return note


def _models(folder: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    models = import_runtime_addon_module(".speech_models").SpeechModels(folder, pauses=(0.0,))
    monkeypatch.setattr(import_runtime_addon_module(".runtime"), "_speech", models)
    return models


@pytest.fixture
def says(anki_mw, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The words the engine will answer with; the model is there already."""
    model = _models(tmp_path, monkeypatch).model("de")
    model.path.write_bytes(b"x")
    model._whole = True
    words: list[str] = []
    client = import_runtime_addon_module(".runtime").client()
    real = client.request

    def request(method: str, params: dict[str, Any], **more: Any) -> int:
        if method != "transcribe":
            return real(method, params, **more)
        assert params["language"] == "de" and Path(params["path"]).is_file()
        said = [{"text": word, "start_ms": 300 * at, "end_ms": 300 * at + 250} for at, word in enumerate(words)]
        reply = {"ok": {"words": said}}
        anki_mw.progress.single_shot(50, lambda: more["callback"](reply))
        return -1

    monkeypatch.setattr(client, "request", request)
    return words


def _set(editor: Any, test_id: str, value: str) -> None:
    run_js(
        editor.web,
        f"(() => {{ const node = document.querySelector('[data-testid=\"{test_id}\"]'); node.value = {value!r};"
        " node.dispatchEvent(new Event(node.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true })); })()",
    )


def _begin(editor: Any, to: int, how: str = "run", language: str = "de", opens: str = "") -> None:
    trusted_click(editor, opens or button_selector("transcribe"))
    wait_for_js_condition(editor.web, "!!document.querySelector('[data-testid=\"sae-transcribe-language\"]')", bool)
    _set(editor, "sae-transcribe-language", language)
    _set(editor, "sae-transcribe-to-0", str(to))
    trusted_click(editor, f'[data-testid="sae-transcribe-0-{how}"]')


def _status(editor: Any, wanted: str, timeout: float = 30.0) -> None:
    wait_for_js_condition(editor.web, status_js(), lambda text: text is not None and wanted in text, timeout=timeout)


def test_the_words_stand_on_the_graph_and_light_up(anki_mw, says: list[str]) -> None:
    """C86. They are written nowhere; an edit takes them away with their sound, and Undo brings them back."""
    configure(anki_mw, show_graph_by_default=True)
    says.extend(["Guten", "Tag", "zusammen"])
    note = _note(anki_mw, real_clip(anki_mw, name="words.ogg").name)
    editor, parent = open_editor(anki_mw, note)
    heard = "document.querySelector('[data-testid=\"sae-word-heard\"]')"
    lit = f"{heard} && !{heard}.hidden ? {heard}.textContent : ''"
    try:
        wait_for_track(editor)
        trusted_click(editor, button_selector("transcribe"))
        wait_for_js_condition(editor.web, "!!document.querySelector('[data-testid=\"sae-transcribe-language\"]')", bool)
        _set(editor, "sae-transcribe-language", "de")
        trusted_click(editor, '[data-testid="sae-transcribe-0-words"]')
        wait_for_js_condition(editor.web, f"{heard}?.dataset.shown", lambda shown: shown == "3", timeout=15)
        assert note.fields[1] == "" == anki_mw.col.get_note(note.id).fields[1]
        run_js(
            editor.web,
            f"(() => {{ const node = {heard}; window.lit = []; new MutationObserver(() =>"
            " { if (!node.hidden && window.lit.at(-1) !== node.textContent) window.lit.push(node.textContent); })"
            ".observe(node, { attributes: true, childList: true }); })()",
        )
        trusted_click(editor, button_selector("play"))
        wait_for_js_condition(editor.web, "window.lit.join(' ')", lambda text: text == "Guten Tag zusammen", timeout=10)
        wait_for_js_condition(editor.web, lit, lambda text: text == "", timeout=10)
        trusted_click(editor, button_selector("slower"))
        wait_for_js_condition(editor.web, f"!{heard}", bool, timeout=20)
        trusted_click(editor, button_selector("undo"))
        wait_for_js_condition(editor.web, f"{heard}?.dataset.shown", lambda shown: shown == "3", timeout=20)
    finally:
        parent.close()


def _stored(anki_mw: Any, note: Any, ord_: int, wanted: str) -> None:
    wait_for_condition(lambda: note.fields[ord_] == wanted, message=f"the note has not {wanted!r}")
    wait_for_condition(
        lambda: anki_mw.col.get_note(note.id).fields[ord_] == wanted, message=f"{wanted!r} is not stored"
    )


def test_an_empty_field_gets_the_text_at_once_and_it_can_be_taken_back(anki_mw, says) -> None:
    says += ["Ein", "<Vertrag>."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    sound = note.fields[0]
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    button = f"document.querySelector({button_selector('transcribe')!r})"
    try:
        wait_for_single_controls(editor, sound_filename(sound))
        run_js(editor.web, f"{button}.theSame = true")
        _begin(editor, 1)
        _status(editor, "Wrote the text into Back.")
        # to remember the choice builds no toolbar anew
        assert wait_for_js_condition(editor.web, f"[{button}.theSame]") == [True]
        _stored(anki_mw, note, 1, "Ein &lt;Vertrag&gt;.")
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _status(editor, "Removed the text again.")
        _stored(anki_mw, note, 1, "")
        trusted_click(editor, button_selector("transcribe"))  # the note type has its choice now
        _status(editor, "Wrote the text into Back.")
        _stored(anki_mw, note, 1, "Ein &lt;Vertrag&gt;.")
        assert note.fields[0] == sound
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize(
    ("how", "wanted"),
    [("add", "<b>old</b> [sound:x.mp3]<br>Ein Vertrag."), ("replace", "Ein Vertrag.<br>[sound:x.mp3]")],
)
def test_a_field_with_words_gets_the_corrected_text_only_when_the_user_says_so(anki_mw, says, how, wanted) -> None:
    says += ["Ein", "Fertrag."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    note.fields[1] = before = "<b>old</b> [sound:x.mp3]"
    anki_mw.col.update_note(note)
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1)
        wait_for_js_condition(
            editor.web, f"document.querySelector({TEXT!r})?.value", lambda text: text == "Ein Fertrag."
        )
        assert note.fields[1] == before
        _set(editor, "sae-transcribed-0-text", "Ein Vertrag.")
        trusted_click(editor, f'[data-testid="sae-transcribed-0-{how}"]')
        _status(editor, "Wrote the text into Back.")
        _stored(anki_mw, note, 1, wanted)
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _stored(anki_mw, note, 1, before)
    finally:
        editor.set_note(None)
        parent.close()


def test_a_cards_text_is_checked_and_what_was_heard_can_be_taken_over(anki_mw, says) -> None:
    says += ["Ein", "Fertrag", "<b>."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    note.fields[1] = before = "Ein <b>Vertrag</b>. [sound:x.mp3]"
    anki_mw.col.update_note(note)
    configure(anki_mw, transcribe_always_adds=True)  # a check adds nothing all the same
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1, "check")
        match = '[data-testid="sae-transcribed-0-match"]'
        wait_for_js_condition(
            editor.web,
            f"Array.from(document.querySelectorAll({match + ' mark'!r}), (each) => each.textContent)",
            lambda marked: marked == ["Vertrag.", "Fertrag <b>."],
        )
        assert note.fields[1] == before
        trusted_click(editor, '[data-testid="sae-transcribed-0-replace"]')
        _status(editor, "Wrote the text into Back.")
        _stored(anki_mw, note, 1, "Ein Fertrag &lt;b&gt;.<br>[sound:x.mp3]")
        says[:] = ["Ein", "Fertrag", "b"]
        trusted_click(editor, '[data-sae-menu="transcribe"]')
        trusted_click(editor, '[data-testid="sae-transcribe-0-check"]')
        _status(editor, "The text matches the recording.")
        note.fields[1] = ""
        trusted_click(editor, '[data-sae-menu="transcribe"]')
        trusted_click(editor, '[data-testid="sae-transcribe-0-check"]')
        _status(editor, "The field has no text to check.")
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("always_add", [True, False])
def test_what_is_typed_while_the_text_comes_stays(anki_mw, says, always_add: bool) -> None:
    """A field that was empty at the click gets the text at once, but not over letters that Anki has not stored yet."""
    says += ["Ein", "Vertrag."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw, transcribe_always_adds=always_add)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1)
        _stored(anki_mw, note, 1, "Ein Vertrag.")
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _stored(anki_mw, note, 1, "")
        click = f"document.querySelector({button_selector('transcribe')!r}).click();"
        run_js(editor.web, click + type_js(1, "typed"))
        if always_add:
            _stored(anki_mw, note, 1, "typed<br>Ein Vertrag.")
        else:
            wait_for_js_condition(
                editor.web, f"document.querySelector({TEXT!r})?.value", lambda text: text == "Ein Vertrag."
            )
            _stored(anki_mw, note, 1, "typed")
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize("kind", ["classic", "new"])
def test_typing_on_in_the_field_that_gets_the_text_keeps_both(anki_mw, says, request, kind: str) -> None:
    """The letters come before, while and after the text is added at the end."""
    says += ["Ein", "Vertrag."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw, transcribe_always_adds=True)
    parent = None
    if kind == "new":
        if not hasattr(aqt.editor, "NewEditor"):
            pytest.skip("this Anki has only the classic editor")
        editor = request.getfixturevalue("new_editor")
        editor.set_note(note)
    else:
        editor, parent = open_editor(anki_mw, note)
    try:
        wait_for_single_controls(editor, Path(sound_filename(note.fields[0])).name)
        _begin(editor, 1)
        _stored(anki_mw, note, 1, "Ein Vertrag.") if kind == "classic" else _in_collection(
            anki_mw, note, "Ein Vertrag."
        )
        type_into_field(editor, "a", 1)  # over what was there
        run_js(editor.web, f"document.querySelector({button_selector('transcribe')!r}).click()")
        text = "abcdefghijklmnopqrstuvwxyz"
        for letter in text[1:]:
            QTest.keyClicks(focused(), letter)
            QTest.qWait(50)
        _in_collection(anki_mw, note, f"{text}<br>Ein Vertrag.")
    finally:
        editor.set_note(None)
        if parent is not None:
            parent.close()


def test_in_review_the_text_goes_into_the_note_too(anki_mw, says) -> None:
    says += ["Ein", "Vertrag."]
    configure(anki_mw, enable_reviewer_editor=True)
    reviewer, note, _, ord_ = prepare_reviewer(anki_mw, "transcribe_review.mp3")
    target = next(at for at in range(len(note.fields)) if at != ord_)
    before = list(note.fields)
    try:
        show_answer(reviewer)
        wait_for_controls(reviewer.web)
        trusted_click(reviewer, button_selector("transcribe", ord_))
        wait_for_js_condition(
            reviewer.web, "!!document.querySelector('[data-testid=\"sae-transcribe-language\"]')", bool
        )
        _set(reviewer, "sae-transcribe-language", "de")
        _set(reviewer, f"sae-transcribe-to-{ord_}", str(target))
        trusted_click(reviewer, f'[data-testid="sae-transcribe-{ord_}-run"]')
        heard = f"document.querySelector('[data-testid=\"sae-transcribed-{ord_}-text\"]')?.value"
        wait_for_js_condition(reviewer.web, heard, lambda text: text == "Ein Vertrag.")
        trusted_click(reviewer, f'[data-testid="sae-transcribed-{ord_}-add"]')
        wanted = f"{before[target]}<br>Ein Vertrag."
        wait_for_condition(lambda: anki_mw.col.get_note(note.id).fields[target] == wanted, timeout=10.0)
        assert anki_mw.col.get_note(note.id).fields[ord_] == before[ord_]
    finally:
        leave_review(anki_mw)


@pytest.mark.parametrize("view", ["rich", "html"])
def test_the_field_with_the_caret_shows_the_text(anki_mw, says, view: str) -> None:
    """Anki leaves the input with the caret as it is, and its next key would store what that shows."""
    says += ["Ein", "Vertrag."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    shown = "document.querySelector('.field-container[data-index=\"1\"] .rich-text-editable').shadowRoot"
    shown += ".querySelector('anki-editable').innerHTML"
    if view == "html":
        shown = "document.querySelector('.field-container[data-index=\"1\"] .CodeMirror').CodeMirror.getValue()"
    try:
        wait_for_single_controls(editor, sound_filename(note.fields[0]))
        if view == "html":
            open_html_view(editor, "", 1)
        else:
            type_into_field(editor, "", 1)
        _begin(editor, 1)
        wait_for_js_condition(editor.web, shown, lambda text: text.removesuffix("<br>") == "Ein Vertrag.")
        QTest.qWait(900)  # past the page's own save
        _stored(anki_mw, note, 1, "Ein Vertrag.")
        run_js(editor.web, "focusField(1)") if view == "rich" else None
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        wait_for_js_condition(editor.web, shown, lambda text: text in ("", "<br>"))
        _stored(anki_mw, note, 1, "")
    finally:
        editor.set_note(None)
        parent.close()


def _in_collection(anki_mw: Any, note: Any, wanted: str) -> None:
    def there() -> str:
        return anki_mw.col.get_note(note.id).fields[1]

    try:
        wait_for_condition(lambda: there() == wanted, timeout=10.0)
    except TimeoutError:
        raise AssertionError(f"stored is {there()!r}, not {wanted!r}") from None


def _of_type(anki_mw: Any, name: str, fields: dict[str, str]) -> Any:
    """A note of a type of its own with these fields."""
    col = anki_mw.col
    kind = col.models.new(name)
    for field in fields:
        col.models.add_field(kind, col.models.new_field(field))
    card = col.models.new_template("Card 1")
    card["qfmt"] = card["afmt"] = f"{{{{{next(iter(fields))}}}}}"
    col.models.add_template(kind, card)
    col.models.add(kind)
    note = col.new_note(col.models.by_name(name))
    note.fields[:] = fields.values()
    col.add_note(note, col.decks.id("Default"))
    return note


@pytest.fixture(params=["classic", "new"])
def either_editor(anki_mw, request) -> Iterator[Any]:
    """Anki's classic editor or its new one: a function that shows a note in it."""
    if request.param == "new":
        if not hasattr(aqt.editor, "NewEditor"):
            pytest.skip("this Anki has only the classic editor")
        editor = request.getfixturevalue("new_editor")

        def show(note: Any) -> Any:
            editor.set_note(note)
            return editor

        yield show
        editor.set_note(None)
        return
    opened: list[Any] = []

    def open_or_show(note: Any) -> Any:
        if opened:
            opened[0].set_note(note, focusTo=0)
        else:
            opened.extend(open_editor(anki_mw, note))
        return opened[0]

    yield open_or_show
    opened[0].set_note(None)
    opened[1].close()


def _names(editor: Any, ord_: int = 0) -> list[str]:
    options = f"document.querySelectorAll('[data-testid=\"sae-transcribe-to-{ord_}\"] option')"
    return wait_for_js_condition(editor.web, f"[...{options}].map(one => one.textContent)", bool)


def test_a_note_of_another_type_has_fields_and_a_choice_of_its_own(anki_mw, says, either_editor) -> None:
    """The page kept those of the first note: the text went into the field at the same place, unasked."""
    says += ["Ein", "Vertrag."]
    clip = real_clip(anki_mw).name
    sound = f"[sound:{clip}]"
    one = _of_type(anki_mw, "First", {"Audio": sound, "Transcript": "", "Meaning": ""})
    two = _of_type(anki_mw, "Second", {"Audio": sound, "Source": "", "Transcript": ""})
    configure(anki_mw)
    editor = either_editor(one)
    wait_for_single_controls(editor, clip)
    _begin(editor, 1)
    _in_collection(anki_mw, one, "Ein Vertrag.")
    either_editor(two)
    wait_for_js_condition(editor.web, status_js(), lambda text: text == "")
    wait_for_single_controls(editor, clip)
    trusted_click(editor, button_selector("transcribe"))
    assert _names(editor)[1:4] == ["Audio", "Source", "Transcript"]
    assert anki_mw.col.get_note(two.id).fields[1:] == ["", ""]
    run_js(editor.web, "document.body.click()")
    _begin(editor, 2)
    wait_for_condition(lambda: anki_mw.col.get_note(two.id).fields[1:] == ["", "Ein Vertrag."])


def test_each_sound_takes_back_its_own_text(anki_mw, says) -> None:
    """The button of the first took the text of the second away."""
    says += ["Ein", "Vertrag."]
    sound = f"[sound:{real_clip(anki_mw).name}]"
    note = _of_type(anki_mw, "Two sounds", {"One": sound, "Two": sound, "Three": "", "Four": ""})
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 2)
        _stored(anki_mw, note, 2, "Ein Vertrag.")
        trusted_click(editor, '[data-sae-ord="1"] [data-sae-menu="transcribe"]')
        _names(editor, 1)
        _set(editor, "sae-transcribe-to-1", "3")
        trusted_click(editor, '[data-testid="sae-transcribe-1-run"]')
        _stored(anki_mw, note, 3, "Ein Vertrag.")
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _stored(anki_mw, note, 2, "")
        assert note.fields[3] == "Ein Vertrag."
        trusted_click(editor, '[data-testid="sae-take-text-back-1"]')
        _stored(anki_mw, note, 3, "")
    finally:
        editor.set_note(None)
        parent.close()


def test_what_is_no_text_stays_beside_the_new_one(anki_mw, says) -> None:
    says += ["Ein", "Vertrag."]
    frame = '<iframe src="about:blank" width="10"></iframe>'
    note = _of_type(anki_mw, "Framed", {"Audio": f"[sound:{real_clip(anki_mw).name}]", "Map": frame})
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1)
        _stored(anki_mw, note, 1, f"{frame}<br>Ein Vertrag.")
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _stored(anki_mw, note, 1, frame)
    finally:
        editor.set_note(None)
        parent.close()


def test_a_refusal_leaves_nothing_locked(anki_mw, says) -> None:
    """Python has no more what the page asks for, or is busy with something else: each time the page hears of it."""
    says += ["Ein", "Vertrag."]
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw, transcribe_languages=["de", "en"])
    editor, parent = open_editor(anki_mw, note)
    unlocked = f"!document.querySelector({button_selector('transcribe')!r}).disabled"
    speech = import_runtime_addon_module(".editor_speech")
    try:
        # The page still has "Automatic", and Settings have only one language by now.
        config = import_runtime_addon_module(".runtime").config()
        config["transcribe_languages"] = ["de"]
        anki_mw.addonManager.writeConfig(import_runtime_addon_module(".runtime").__package__, config)
        _begin(editor, 1, language="auto")
        _status(editor, "Choose the language and the field again.")
        wait_for_js_condition(editor.web, unlocked, bool)

        _begin(editor, 1, opens='[data-sae-menu="transcribe"]')
        _stored(anki_mw, note, 1, "Ein Vertrag.")
        session = speech.session_of(editor)
        session.restoring = True
        trusted_click(editor, '[data-testid="sae-take-text-back-0"]')
        _status(editor, "Still processing.")
        session.restoring = False
        wait_for_js_condition(editor.web, unlocked, bool)

        trusted_click(editor, button_selector("transcribe"))  # the field has words: the text is shown first
        wait_for_js_condition(editor.web, f"!!document.querySelector('{TEXT}')", bool)
        _set(editor, "sae-transcribed-0-text", "Kein Vertrag.")
        session.restoring = True
        trusted_click(editor, '[data-testid="sae-transcribed-0-replace"]')
        QTest.qWait(300)
        session.restoring = False
        assert wait_for_js_condition(editor.web, f"document.querySelector('{TEXT}')?.value", bool) == "Kein Vertrag."
        trusted_click(editor, '[data-testid="sae-transcribed-0-replace"]')
        _stored(anki_mw, note, 1, "Kein Vertrag.")
    finally:
        editor.set_note(None)
        parent.close()


def test_silence_changes_nothing(anki_mw, says) -> None:
    note = _note(anki_mw, real_clip(anki_mw).name)
    before = list(note.fields)
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1)
        _status(editor, "No speech was recognized.")
        assert list(note.fields) == before
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.skipif(MODELS is None, reason="SNAPPY_TINYASR_MODELS says where the models lie")
@pytest.mark.parametrize("language", ["de", "auto"])
def test_a_real_recording_is_written_down(anki_mw, monkeypatch, language) -> None:
    assert MODELS is not None
    _models(Path(MODELS), monkeypatch)
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw, transcribe_languages=["en", "de", "ja"])
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1, language=language)
        _status(editor, "Wrote the text into Back.", timeout=60.0)
        assert "vertrag" in note.fields[1].lower()
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.skipif(None in (MODELS, JAPANESE, DICTIONARY), reason="the Japanese model, a recording, the dictionary")
@pytest.mark.parametrize("brackets", [True, False])
def test_japanese_gets_readings_as_the_cards_show_them(anki_mw, monkeypatch, tmp_path, brackets) -> None:
    """C88, in the editor and in Batch, with the real engine, model and dictionary."""
    assert MODELS and JAPANESE and DICTIONARY
    folder = tmp_path / f"models-{brackets}"
    folder.mkdir()
    for file in (Path(MODELS) / "ja.tzf.gz", Path(DICTIONARY)):
        (folder / file.name).symlink_to(file)
    models = _models(folder, monkeypatch)
    assert models.dictionary().path.is_file()
    samples = array.array("f", Path(JAPANESE).read_bytes()[: 4 * 16_000 * 12])
    clip = Path(anki_mw.col.media.dir()) / "japanese.wav"
    with wave.open(str(clip), "wb") as written:
        written.setparams((1, 2, 16_000, 0, "NONE", ""))
        written.writeframes(array.array("h", (int(32_000 * max(-1, min(1, each))) for each in samples)).tobytes())
    note = _note(anki_mw, clip.name)
    note_type = note.note_type()  # all tests share it, and they come in any order
    back = note_type["tmpls"][0]["afmt"].replace("{{furigana:Back}}", "")
    note_type["tmpls"][0]["afmt"] = back + "{{furigana:Back}}" * brackets
    anki_mw.col.models.update_dict(note_type)
    note = anki_mw.col.get_note(note.id)
    configure(anki_mw, transcribe_readings=True)
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1, language="ja")
        _status(editor, "Wrote the text into Back.", timeout=60.0)
        text = note.fields[1]
        assert ("[" in text and "<" not in text) if brackets else ("<ruby>" in text and "[" not in text), text
        trusted_click(editor, '[data-sae-menu="transcribe"]')
        trusted_click(editor, '[data-testid="sae-transcribe-0-check"]')  # readings are not compared
        _status(editor, "The text matches the recording.", timeout=60.0)
    finally:
        editor.set_note(None)
        parent.close()
    other = _note(anki_mw, clip.name)
    with browser_dialog(anki_mw, other) as dialog:
        choose(dialog, "batch-operation", "transcribe")
        choose(dialog, "batch-language", "ja")
        choose(dialog, "batch-target-field", "Back")
        press(dialog, "batch-start")
        finish(dialog)
    assert anki_mw.col.get_note(other.id).fields[1] == text


@pytest.mark.skipif(LARGE is None, reason="SNAPPY_LARGE_SPEECH_MODELS says where the models lie")
@pytest.mark.parametrize("model", ["parakeet", "cohere-nano"])
@pytest.mark.parametrize("card", ["", "works", "fails"])
def test_a_large_model_writes_a_recording_down_when_the_user_chose_it(
    anki_mw, monkeypatch, tmp_path, model, card
) -> None:
    """Also on the graphics card, where the computer has one; if that fails, the processor does it."""
    assert LARGE is not None
    # A folder of its own name: pytest gives the next test the same one again, and the engine keeps a model by its path.
    folder = tmp_path / (card or "processor")
    folder.mkdir()
    files = folder / model
    if card != "fails":
        files.symlink_to(Path(LARGE) / model)
    else:  # the plugin, once the engine has loaded it, stays; so it is the encoder that is none
        (files / "card").mkdir(parents=True)
        for file in (path for path in (Path(LARGE) / model).iterdir() if path.is_file()):
            (files / file.name).symlink_to(file)
        (files / "card" / "encoder-model.fp16.onnx").write_bytes(bytes(1000))
    models = _models(folder, monkeypatch)
    if card:
        if WHEEL is None:
            pytest.skip("SNAPPY_WEBGPU_WHEEL says where the plugin lies")
        (folder / Path(WHEEL).name).symlink_to(WHEEL)
        models._plugin = import_runtime_addon_module(".speech_models").card_plugin("x86_64-linux")
        models.offers("de", on_card=True)
        models._files[f"{model}/card"]._whole = True  # or else a damaged file is fetched again
    note = _note(anki_mw, real_clip(anki_mw).name)
    configure(anki_mw, transcribe_models={"de": model}, transcribe_on_card=bool(card))
    editor, parent = open_editor(anki_mw, note)
    try:
        _begin(editor, 1)
        _status(editor, "Wrote the text into Back.", timeout=60.0)
        assert "Vertrag" in note.fields[1]
        assert bool(models.card_failed) == (card == "fails"), models.card_failed
    finally:
        editor.set_note(None)
        parent.close()


@pytest.mark.parametrize(
    ("language", "fetched"), [("mt", ["parakeet"]), ("de", ["parakeet"]), ("auto", ["lid", "parakeet"])]
)
def test_batch_fetches_the_model_that_listens_and_says_so(anki_mw, tmp_path, monkeypatch, language, fetched) -> None:
    """It fetched TinyASR's for a language that has another chosen, and stopped at one that only a large model knows."""
    _models(tmp_path, monkeypatch)
    runtime = import_runtime_addon_module(".runtime")
    came: list[str] = []

    def ensure(model: Any, tell: Any = lambda _: None, canceled: Any = None, *, again: bool = True) -> None:
        if not model._whole:
            came.append("parakeet" if "parakeet" in str(model.path) else "lid" if "lid" in str(model.path) else "tiny")
            tell(0)
            tell(100)
            model._whole = True

    def answer(method: str, params: dict[str, Any], **_: Any) -> dict[str, Any]:
        if method == "spoken_language":
            return {"ok": {"language": "de"}}
        return {"ok": {"words": [{"text": "Hallo", "start_ms": 0, "end_ms": 300}]}}

    monkeypatch.setattr(import_runtime_addon_module(".downloaded_model").DownloadedModel, "ensure", ensure)
    monkeypatch.setattr(runtime, "engine_call", answer)
    configure(anki_mw, transcribe_languages=["en", "de", "mt"], transcribe_models={"de": "parakeet"})
    note = _note(anki_mw, real_clip(anki_mw).name)
    with browser_dialog(anki_mw, note) as dialog:
        choose(dialog, "batch-operation", "transcribe")
        choose(dialog, "batch-language", language)
        choose(dialog, "batch-target-field", "Back")
        press(dialog, "batch-start")
        lines = finish(dialog)
    assert anki_mw.col.get_note(note.id).fields[1] == "Hallo", lines
    assert list(dict.fromkeys(came)) == fetched
    assert any("Downloading" in line and " MB)" in line for line in lines), lines  # the large one


def test_the_download_of_a_model_is_canceled_in_settings_and_goes_on_later(anki_mw, tmp_path, monkeypatch) -> None:
    """Also while the server says nothing any more. What has come stays."""
    use_proxy(monkeypatch, None)
    downloaded = import_runtime_addon_module(".downloaded_model")
    tiny = import_runtime_addon_module(".speech_models").SpeechModels(tmp_path).model("de")
    (_path, pack), *_ = tiny._files.items()
    data = pack.starts + bytes(3_000_000 - len(pack.starts))
    server = FakeServer(sends(data, cut=2_000_000, stall=True), sends(data))
    sha = hashlib.sha256(data).hexdigest()
    small = pack._replace(url=f"{server.url}/de.onnx", size=len(data), sha256=sha)
    model = downloaded.DownloadedModel("recognition", tmp_path, small, pauses=(0.0,))
    models = _models(tmp_path, monkeypatch)
    monkeypatch.setattr(models, "model", lambda _language: model)
    configure(anki_mw, transcribe_languages=["de"])
    dialog = open_settings_dialog(anki_mw)
    row = "document.querySelector('[data-testid=\"transcribe-model-de\"]')?.textContent ?? ''"
    try:
        click_selector(dialog, '[data-testid="transcribe-model-de-fetch"]', timeout=5.0)
        wait_for_js_condition(dialog, row, lambda text: "Downloading… 66%" in text, timeout=5.0)
        click_selector(dialog, '[data-testid="transcribe-model-de-cancel"]', timeout=5.0)
        wait_for_js_condition(dialog, row, lambda text: "Download (1 MB)" in text, timeout=2.0)
        server.closed.set()  # the silent connection ends
        click_selector(dialog, '[data-testid="transcribe-model-de-fetch"]', timeout=5.0)
        wait_for_js_condition(dialog, row, lambda text: "Remove from this computer" in text, timeout=10.0)
        assert model.path.read_bytes() == data
    finally:
        server.close()
        dialog.close()


@pytest.mark.skipif(MODELS is None, reason="SNAPPY_TINYASR_MODELS says where the models lie")
def test_batch_writes_down_the_recordings_of_many_notes(anki_mw, monkeypatch) -> None:
    assert MODELS is not None
    _models(Path(MODELS), monkeypatch)
    configure(anki_mw, transcribe_languages=["en", "de"])
    clip = real_clip(anki_mw).name
    empty, full = _note(anki_mw, clip), _note(anki_mw, clip)
    full.fields[1] = "mine"
    anki_mw.col.update_note(full)
    with browser_dialog(anki_mw, empty, full) as dialog:
        choose(dialog, "batch-operation", "transcribe")
        choose(dialog, "batch-language", "auto")
        choose(dialog, "batch-target-field", "Back")
        press(dialog, "batch-start")
        lines = finish(dialog)
    assert lines[-1] == "Completed: 2/2 notes processed, 1 written, 1 skipped, 0 failures."
    assert "vertrag" in anki_mw.col.get_note(empty.id).fields[1].lower()
    assert anki_mw.col.get_note(full.id).fields[1] == "mine"
