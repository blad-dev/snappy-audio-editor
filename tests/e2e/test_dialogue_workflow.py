"""Denoise with Dialogue (SPEC C79): its model comes at the first use. A local server stands for Hugging Face, and sends
a model of 157 bytes that gives back what it gets; with SNAPPY_DIALOGUE_MODEL the real one."""

from __future__ import annotations

import hashlib
import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.e2e.conftest import ffmpeg_tool, import_runtime_addon_module
from tests.e2e.cursor_helpers import real_clip
from tests.e2e.editor_helpers import (
    basic_audio_note,
    button_selector,
    open_editor,
    sound_filename,
    status_js,
    wait_for_generated_file,
)
from tests.e2e.helpers import click_selector, wait_for_condition, wait_for_js_condition
from tests.e2e.playback_helpers import configure
from tests.fake_server import FakeServer, Handler, file, refused_port
from tests.media_oracles import probe_audio

ROOT = Path(__file__).parents[2]
SMALL = ROOT / "engine" / "crates" / "neural" / "tests" / "goldens" / "unchanged.onnx"
MODEL = Path(os.environ.get("SNAPPY_DIALOGUE_MODEL", SMALL))
DONE = "Cleaned audio: Dialogue."


class Server(FakeServer):
    """Sends the model once ``go`` is set."""

    def __init__(self) -> None:
        self.data, self.go = MODEL.read_bytes(), threading.Event()
        super().__init__(self._serve)

    def _serve(self, handler: Handler) -> None:
        self.go.wait(20)
        file(self.data)(handler)


@pytest.fixture
def server(anki_mw, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    served = Server()
    _from(f"{served.url}/model.onnx", tmp_path, monkeypatch)
    yield served
    served.go.set()
    served.close()
    import_runtime_addon_module(".runtime")._dialogue = None


def _from(url: str, folder: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    module = import_runtime_addon_module(".dialogue_model")
    data = MODEL.read_bytes()
    pack = module.MODEL._replace(url=url, size=len(data), sha256=hashlib.sha256(data).hexdigest())
    model = module.DialogueModel(folder / "models", pack, pauses=(0.0,))
    monkeypatch.setattr(import_runtime_addon_module(".runtime"), "_dialogue", model)
    return model


def status(editor: Any, wanted: str, timeout: float = 30.0) -> None:
    wait_for_js_condition(editor.web, status_js(), lambda text: text is not None and wanted in text, timeout=timeout)


def choose_dialogue(editor: Any) -> None:
    click_selector(editor.web, '.sae-controls[data-sae-ord="0"] [data-sae-menu="denoise"]', timeout=10.0)
    for choice in ("preset-dialogue", "run-denoise"):
        click_selector(editor.web, f'[data-testid="sae-split-0-denoise-{choice}"]', timeout=5.0)


def test_the_first_use_fetches_the_model_and_the_next_one_has_it(anki_mw, server) -> None:
    media = Path(anki_mw.col.media.dir())
    source = real_clip(anki_mw, name="editor_dialogue_source.ogg")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw)
    editor, parent = open_editor(anki_mw, note)
    try:
        choose_dialogue(editor)
        status(editor, "Downloading the model for Dialogue… 0%")
        assert sound_filename(note.fields[0]) == source.name
        server.go.set()
        made = wait_for_generated_file(note, media, source.name)
        status(editor, DONE)
        before, after = (probe_audio(ffmpeg_tool("ffprobe"), media / name) for name in (source.name, made))
        assert abs(after.duration_s - before.duration_s) < 0.1
        click_selector(editor.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(lambda: sound_filename(note.fields[0]) == source.name, timeout=5.0)

        asked = len(server.asked)
        choose_dialogue(editor)
        wait_for_generated_file(note, media, source.name)
        status(editor, DONE)
        assert len(server.asked) == asked
    finally:
        editor.set_note(None)
        parent.close()


def test_stop_during_the_download_leaves_the_note_as_it_was(anki_mw, server) -> None:
    source = real_clip(anki_mw, name="editor_dialogue_stop.ogg")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, denoise_algorithm="dialogue")
    model = import_runtime_addon_module(".runtime").dialogue_model()
    editor, parent = open_editor(anki_mw, note)
    try:
        click_selector(editor.web, button_selector("denoise"), timeout=10.0)
        status(editor, "Downloading the model")
        click_selector(editor.web, '[data-testid="sae-stop-0"]', timeout=5.0)
        status(editor, "Stopped. The note is as it was.")
        server.go.set()
        wait_for_condition(model.ready, timeout=30.0, message="the download did not go on")
        status(editor, "Stopped. The note is as it was.")
        assert sound_filename(note.fields[0]) == source.name

        click_selector(editor.web, button_selector("denoise"), timeout=5.0)  # the next one has the model
        wait_for_generated_file(note, Path(anki_mw.col.media.dir()), source.name)
    finally:
        editor.set_note(None)
        parent.close()


def test_without_a_connection_the_note_stays_and_the_user_reads_why(anki_mw, tmp_path, monkeypatch) -> None:
    _from(f"http://127.0.0.1:{refused_port()}/model.onnx", tmp_path, monkeypatch)
    source = real_clip(anki_mw, name="editor_dialogue_offline.ogg")
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, denoise_algorithm="dialogue")
    editor, parent = open_editor(anki_mw, note)
    try:
        click_selector(editor.web, button_selector("denoise"), timeout=10.0)
        status(editor, "The model for Dialogue could not be downloaded: ")
        assert sound_filename(note.fields[0]) == source.name
        click_selector(editor.web, button_selector("slower"), timeout=5.0)  # everything else works
        wait_for_generated_file(note, Path(anki_mw.col.media.dir()), source.name)
    finally:
        editor.set_note(None)
        parent.close()


def test_a_voice_that_dialogue_loses_stays_in_the_note(anki_mw, tmp_path, monkeypatch) -> None:
    """A strong echo can take the voice away. Here it is a model that leaves the deepest sounds only."""
    monkeypatch.setitem(globals(), "MODEL", SMALL.with_name("rumble.onnx"))
    served = Server()
    served.go.set()
    _from(f"{served.url}/model.onnx", tmp_path, monkeypatch)
    client = import_runtime_addon_module(".runtime").client()
    client.release_models()  # the engine keeps the one it has loaded
    source = real_clip(anki_mw, name="editor_dialogue_echo.ogg")
    for left in source.parent.glob("editor_dialogue_echo__*"):  # of this test before, when it runs several times
        left.unlink()
    note = basic_audio_note(anki_mw, source.name)
    configure(anki_mw, denoise_algorithm="dialogue")
    editor, parent = open_editor(anki_mw, note)
    try:
        click_selector(editor.web, button_selector("denoise"), timeout=10.0)
        status(editor, "Dialogue lost much of the voice, maybe because of an echo. The audio is unchanged.")
        assert sound_filename(note.fields[0]) == source.name
        assert list(Path(anki_mw.col.media.dir()).glob("editor_dialogue_echo__*")) == []
        click_selector(editor.web, '[data-testid="sae-anyway-0"]', timeout=5.0)  # the user wants it all the same
        made = wait_for_generated_file(note, Path(anki_mw.col.media.dir()), source.name)
        status(editor, "Cleaned audio: Dialogue.")
        click_selector(editor.web, button_selector("undo"), timeout=5.0)
        wait_for_condition(lambda: sound_filename(note.fields[0]) == source.name, message="not undone")
        assert made != source.name
        click_selector(editor.web, button_selector("slower"), timeout=5.0)  # everything else works
        wait_for_generated_file(note, Path(anki_mw.col.media.dir()), source.name)
    finally:
        editor.set_note(None)
        parent.close()
        served.close()
        client.release_models()


def test_batch_and_triggers_wait_for_the_model(anki_mw, server, tmp_path) -> None:
    """They ask the engine on threads of their own."""
    runtime = import_runtime_addon_module(".runtime")
    source = real_clip(anki_mw, name="batch_dialogue_source.ogg")
    config = {**runtime.config(), "denoise_algorithm": "dialogue"}
    params = import_runtime_addon_module(".jobs").job("denoise", config, source, tmp_path, lambda name: tmp_path)
    replies: list[dict[str, Any]] = []

    def ask(canceled: bool) -> threading.Thread:
        call = runtime.batch_tools(config, lambda: canceled).call
        thread = threading.Thread(target=lambda: replies.append(call("render", params)))
        thread.start()
        return thread

    def ends(thread: threading.Thread) -> None:
        wait_for_condition(lambda: not thread.is_alive(), timeout=30.0, message="Batch waits for ever")

    ends(ask(canceled=True))  # the user stops Batch during the download
    assert "ok" not in replies.pop()
    waits = ask(canceled=False)
    server.go.set()
    ends(waits)
    assert Path(replies.pop()["ok"]["output"]).is_file(), "no sound"
