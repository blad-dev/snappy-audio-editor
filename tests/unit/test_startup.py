"""startup.py tells the modules above of what happens in runtime.py, which knows none of them."""

from __future__ import annotations

import sys

import pytest
from snappy_audio_editor import runtime, startup


@pytest.fixture
def listeners(monkeypatch: pytest.MonkeyPatch) -> runtime.Listeners:
    fresh = runtime.Listeners()
    monkeypatch.setattr(runtime, "listeners", fresh)
    startup._listen()
    return fresh


def test_somebody_hears_of_everything(listeners: runtime.Listeners) -> None:
    deaf = {name: heard.__name__ for name, heard in vars(listeners).items() if heard.__module__ != startup.__name__}
    assert vars(listeners)
    assert not deaf


def test_nothing_is_loaded_or_started_only_to_be_told(listeners: runtime.Listeners, monkeypatch) -> None:
    """Asking for the engine's status starts the engine: closing Anki must not, nor a download's note."""
    told = ("editor", "dialog_host", "trigger_hooks", "recording", "store_again", "settings_dialog")
    for name in told:
        monkeypatch.delitem(sys.modules, f"snappy_audio_editor.{name}", raising=False)
    monkeypatch.setattr(runtime, "client", lambda: pytest.fail("the engine was started"))
    listeners.engine_note("Downloading audio engine… 1%")
    listeners.engine_state()
    listeners.closing(True)
    assert not [name for name in told if f"snappy_audio_editor.{name}" in sys.modules]


def test_each_module_loaded_while_anki_is_idle_exists_once() -> None:
    names = startup.EDITOR_MODULES
    assert len(set(names)) == len(names)
    assert all((runtime.ADDON_DIR / f"{name}.py").is_file() for name in names)
