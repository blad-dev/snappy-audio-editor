"""An update as users do it: the last published add-on edits a note in a new Anki, Anki closes, installs the new package
over it and starts again. The settings, the edited sounds, the history behind Undo and the engine must be there.

`python update_install.py OLD NEW --engines OLD_PACK NEW_PACK`, with the Python that has Anki: the packages, and the
engine that each of them names."""

from __future__ import annotations

import argparse
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import wave
import zipfile
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fresh_install import BY_HAND, installed

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # for tests.e2e

NAME = "snappy_audio_editor"
SECONDS = 15  # for each step
PHASE = 45  # for each start of Anki, at most
CHANGED = {"volume_step_db": 7, "editor_history_size": 9}
Step = tuple[str, Callable[[], Any]]  # what is waited for


def constant(package: Path, name: str) -> str:
    with zipfile.ZipFile(package) as files:
        lines = files.read("runtime.py").decode("utf-8").splitlines()
    return next(line for line in lines if line.startswith(f"{name} = ")).split('"')[1]


def engine_in(addon: Path, package: Path, pack: Path) -> None:
    """As if the add-on had downloaded it, unless the one from before is the right one."""
    version = constant(package, "ENGINE_VERSION")
    if any((addon / "user_files" / "engine").glob(f"{version}-*/manifest.json")):
        print("the engine from before is the one that the new version names, too", flush=True)
        return
    target = pack.stem.split("-", 3)[3]
    subprocess.run([sys.executable, "-c", BY_HAND, addon, pack.resolve(), target], check=True)


def start(base: Path, steps: Callable[[Any], Iterator[Step]]) -> None:
    """One start of Anki, in a process of its own: does the steps, waits for each, and closes Anki as a user does."""
    import aqt
    from aqt import gui_hooks
    from aqt.profiles import ProfileManager
    from PyQt6.QtCore import QTimer

    from tests.e2e import evidence

    evidence.listen()
    done: list[bool] = []

    def first_start(self: Any, _index: int) -> None:
        self.meta["defaultLang"], self.meta["check_for_updates"] = "en_US", False

    def leave(code: int) -> None:
        from aqt import sound

        if sound.mpvManager is not None:  # Anki's own player would live on, and hold the output open
            with suppress(Exception):
                sound.mpvManager.close()
        sys.stdout.flush()
        os._exit(code)

    def wrong(told: str) -> None:
        print(told, evidence.collect("update-install", base / "pictures"), sep="\n", flush=True)
        leave(1)

    def unforeseen(kind: type[BaseException], error: BaseException, trace: Any) -> None:
        """Anki would show it in a window, and wait for ever."""
        wrong("".join(traceback.format_exception(kind, error, trace)))

    def begin() -> None:
        window: Any = aqt.mw
        ahead = steps(window)

        def go_on() -> None:
            try:
                name, there = next(ahead)
            except StopIteration:
                done.append(True)
                window.unloadProfileAndExit()
                return
            until = time.monotonic() + SECONDS

            def look() -> None:
                if there():
                    go_on()
                elif time.monotonic() > until:
                    wrong(f"BAD: {name}: not within {SECONDS} s")
                else:
                    QTimer.singleShot(50, look)

            look()

        go_on()

    gui_hooks.main_window_did_init.append(lambda: setattr(sys, "excepthook", unforeseen))
    gui_hooks.main_window_did_init.append(lambda: QTimer.singleShot(500, begin))
    with (
        patch.object(ProfileManager, "setDefaultLang", first_start),
        patch.object(aqt.AnkiApp, "secondInstance", lambda _self: False),
        patch.object(sys, "argv", ["anki"]),
    ):
        aqt.run()
    leave(0 if done else 1)


def _open(window: Any, note: Any) -> tuple[Any, Any]:
    from aqt.editor import Editor, EditorMode
    from PyQt6.QtWidgets import QWidget

    from tests.e2e.editor_helpers import EditorTestParent

    parent = EditorTestParent()
    parent.resize(1200, 800)
    parent.show()
    editor: Any = Editor(window, QWidget(parent), parent, editor_mode=EditorMode.BROWSER)
    parent.editor = editor
    editor.set_note(note, hide=False, focusTo=0)
    return editor, parent


def _free(editor: Any, command: str) -> Callable[[], bool]:
    """Whether the button can be pressed."""
    said: list[bool] = []
    script = f"[...document.querySelectorAll('[data-sae-command={command}]')].some((button) => !button.disabled)"

    def look() -> bool:
        editor.web.evalWithCallback(script, said.append)
        return any(said)

    return look


def _press(editor: Any, command: str) -> None:
    editor.web.eval(f"document.querySelector('[data-sae-command={command}]').click()")


def _sound(window: Any, note: Any) -> str:
    return window.col.get_note(note.id)["Front"].removeprefix("[sound:").removesuffix("]")


def before(base: Path) -> Callable[[Any], Iterator[Step]]:
    def steps(window: Any) -> Iterator[Step]:
        media = Path(window.col.media.dir())
        with wave.open(str(media / "a.wav"), "wb") as sound:
            sound.setparams((1, 2, 16000, 16000, "NONE", ""))
            sound.writeframes(b"\1\0" * 16000)
        note = window.col.new_note(window.col.models.by_name("Basic"))
        note["Front"], note["Back"] = "[sound:a.wav]", "text"
        window.col.add_note(note, window.col.decks.id("Default"))
        manager = window.addonManager
        manager.writeConfig(NAME, {**manager.getConfig(NAME), **CHANGED})
        editor, parent = _open(window, note)
        names = ["a.wav"]
        for command in ("slower", "faster"):
            yield f"{command} can be pressed", _free(editor, command)
            _press(editor, command)
            yield f"{command} makes a new sound", lambda: _sound(window, note) not in names
            names.append(_sound(window, note))
        (base / "state.json").write_text(json.dumps({"note": note.id, "names": names}), encoding="utf-8")
        editor.set_note(None)
        parent.close()

    return steps


def after(base: Path, version: str) -> Callable[[Any], Iterator[Step]]:
    def steps(window: Any) -> Iterator[Step]:
        state = json.loads((base / "state.json").read_text(encoding="utf-8"))
        names, media = state["names"], Path(window.col.media.dir())
        assert version == sys.modules[f"{NAME}.runtime"].VERSION, "the version from before is still there"
        config = window.addonManager.getConfig(NAME)
        kept = {name: config.get(name) for name in CHANGED}
        assert kept == CHANGED, f"the settings are gone: {kept}, not {CHANGED}"
        assert not (lost := [name for name in names if not (media / name).is_file()]), f"sounds are gone: {lost}"
        note = window.col.get_note(state["note"])
        assert (_sound(window, note), note["Back"]) == (names[-1], "text"), f"the note has changed: {note.fields}"
        editor, parent = _open(window, note)
        for name in reversed(names[:-1]):
            yield "Undo can be pressed", _free(editor, "undo")
            _press(editor, "undo")
            yield f"Undo brings {name} back", lambda name=name: _sound(window, note) == name
        yield "slower can be pressed", _free(editor, "slower")
        _press(editor, "slower")
        yield "the engine makes a new sound", lambda: _sound(window, note) not in names
        assert (media / _sound(window, note)).is_file(), "the new sound is no file"
        engines = [path.name for path in (window_addon(window) / "user_files" / "engine").iterdir()]
        print(
            f"settings, sounds, two steps of Undo and a new edit after the update, engine {engines}: good", flush=True
        )
        editor.set_note(None)
        parent.close()

    return steps


def window_addon(window: Any) -> Path:
    return Path(window.addonManager.addonsFolder(NAME))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--engines", type=Path, nargs=2, required=True, metavar=("OLD_PACK", "NEW_PACK"))
    parser.add_argument("--start", choices=["before", "after"], help="for its own use")
    args = parser.parse_args()
    if args.start:
        base = Path(os.environ["ANKI_BASE"])
        start(base, before(base) if args.start == "before" else after(base, constant(args.new, "VERSION")))
    base = Path(tempfile.mkdtemp(prefix="anki-update-"))
    atexit.register(shutil.rmtree, base, True)
    command = [sys.executable, __file__, str(args.old), str(args.new), "--engines", *map(str, args.engines)]
    for which, package, pack in zip(("before", "after"), (args.old, args.new), args.engines, strict=True):
        addon = installed(package.resolve(), base / "addons21")
        engine_in(addon, package, pack)
        env = {**os.environ, "ANKI_BASE": str(base)}
        code = subprocess.run([*command, "--start", which], env=env, check=False, timeout=PHASE).returncode
        if code:
            raise SystemExit(f"BAD: Anki {which} the update ended with {code}")


if __name__ == "__main__":
    main()
