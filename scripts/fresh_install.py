"""The packed add-on in a new Anki: Anki installs the file, a click on Slower makes a new sound.

`python fresh_install.py PACKAGE [--engine PACK [--arrives SECONDS]]`, with the Python that has Anki; needs a display.

With --engine, the pack is put in place as if the user had chosen its file: it has to be the one the package names.
With --arrives,
the add-on downloads it from there, and it is in place so long after the user has opened a note.
Without, the add-on downloads it, as it does for users. Everything happens in a folder of its own."""

from __future__ import annotations

import argparse
import atexit
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import wave
from contextlib import suppress
from pathlib import Path
from typing import Any
from unittest.mock import patch

BY_HAND = """
import importlib, sys, types
from pathlib import Path
addon, pack = Path(sys.argv[1]), Path(sys.argv[2])
package = types.ModuleType("packed")  # without its __init__, which wants Anki
package.__path__ = [str(addon)]
sys.modules["packed"] = package
installer = importlib.import_module("packed.engine_install")
runtime = (addon / "runtime.py").read_text(encoding="utf-8")
version = next(line for line in runtime.splitlines() if line.startswith("ENGINE_VERSION = ")).split('"')[1]
wanted = installer.load_pack(addon / "engine.lock.json", sys.argv[3])
folder = addon / "user_files" / "engine" / f"{version}-{sys.argv[3]}"
installer.install(wanted, folder, lambda _percent: None, file=pack)
print("the engine is the one that the package names:", version)
"""
ENGINE_SECONDS = 240
EDIT_SECONDS = 60


def installed(package: Path, addons: Path) -> Path:
    from aqt.addons import AddonManager

    manager: Any = object.__new__(AddonManager)
    profiles = type("Profiles", (), {"addonFolder": lambda _self: str(addons)})()
    manager.mw, manager.dirty = type("Window", (), {"pm": profiles})(), False
    addons.mkdir(parents=True, exist_ok=True)
    result = AddonManager.install(manager, str(package))
    folder = addons / "snappy_audio_editor"
    if not (folder / "__init__.py").exists():
        raise SystemExit(f"Anki does not install it: {result}")
    print("installed:", getattr(result, "name", result), flush=True)
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--arrives", type=float, metavar="SECONDS")
    args = parser.parse_args()
    if args.arrives is not None and not args.engine:
        parser.error("--arrives needs --engine")

    base = Path(tempfile.mkdtemp(prefix="anki-fresh-"))
    atexit.register(shutil.rmtree, base, True)
    os.environ["ANKI_BASE"] = str(base)
    addon = installed(args.package.resolve(), base / "addons21")
    if args.engine and args.arrives is None:
        target = args.engine.stem.split("-", 3)[3]
        subprocess.run([sys.executable, "-c", BY_HAND, addon, args.engine.resolve(), target], check=True)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import aqt
    from aqt import gui_hooks
    from aqt.profiles import ProfileManager
    from PyQt6.QtCore import QTimer

    from tests.e2e import evidence

    evidence.listen()
    opened = threading.Event()
    patience = EDIT_SECONDS if args.arrives is None else 12  # here it takes less than 1 s

    def first_start(self: Any, _index: int) -> None:
        self.meta["defaultLang"], self.meta["check_for_updates"] = "en_US", False
        self.meta["check_for_addon_updates"] = False  # a slow network would hold up what Anki stores

    def end(well: bool, told: str) -> None:
        print(told, flush=True)
        if not well:  # what the page says is most often the answer
            print(evidence.collect("fresh-install", base / "pictures"), flush=True)
        from aqt import sound

        if sound.mpvManager is not None:  # Anki's own player would live on, and hold the output open
            with suppress(Exception):
                sound.mpvManager.close()
        shutil.rmtree(base, ignore_errors=True)
        os._exit(0 if well else 1)

    def bring() -> None:
        """Before the add-on asks for its engine: the download is a copy, and the last step waits for its moment."""
        installer: Any = importlib.import_module("snappy_audio_editor.engine_install")
        move = installer._move

        def download(_pack: Any, part: Path, tell: Any, *_rest: Any) -> bool:
            tell(0)
            part.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(args.engine, part)
            return False

        def moved(folder: Path, place: Path) -> None:
            opened.wait(ENGINE_SECONDS)
            time.sleep(args.arrives)
            move(folder, place)

        installer._download, installer._move = download, moved

    def unforeseen(kind: type[BaseException], error: BaseException, trace: Any) -> None:
        """Anki would show it in a window, and wait for ever."""
        end(False, "".join(traceback.format_exception(kind, error, trace)))

    def begin() -> None:
        from aqt.addcards import AddCards

        window: Any = aqt.mw
        media = Path(window.col.media.dir())
        with wave.open(str(media / "a.wav"), "wb") as sound:
            sound.setparams((1, 2, 16000, 16000, "NONE", ""))
            sound.writeframes(b"\1\0" * 16000)
        note = window.col.new_note(window.col.models.by_name("Basic"))
        note["Front"], note["Back"] = "[sound:a.wav]", "text"
        add: Any = AddCards(window)
        add.show()
        add.editor.set_note(note)
        opened.set()
        started = time.monotonic()

        def engine() -> None:
            if any((addon / "user_files" / "engine").glob("*/manifest.json")):
                print(f"the engine is there after {time.monotonic() - started:.0f} s", flush=True)
                QTimer.singleShot(4000, click)
            elif time.monotonic() - started > ENGINE_SECONDS:
                end(False, f"no engine after {ENGINE_SECONDS} s")
            else:
                QTimer.singleShot(500, engine)

        def click() -> None:
            add.editor.web.eval("document.querySelector('[data-sae-command=slower]').click()")
            clicked = time.monotonic()

            def look() -> None:
                front = note["Front"]
                if front == "[sound:a.wav]" and time.monotonic() - clicked < patience:
                    QTimer.singleShot(300, look)
                    return
                there = (media / front.removeprefix("[sound:").removesuffix("]")).is_file()
                well = front != "[sound:a.wav]" and there and note["Back"] == "text" and (media / "a.wav").is_file()
                word = "good" if well else "BAD"
                end(well, f"after Slower the field has {front}, the file is there: {there}: {word}")

            look()

        engine()

    gui_hooks.main_window_did_init.append(lambda: setattr(sys, "excepthook", unforeseen))
    if args.arrives is not None:
        gui_hooks.main_window_did_init.append(bring)  # before Anki loads the add-on, and so before its own
    gui_hooks.main_window_did_init.append(lambda: QTimer.singleShot(1500, begin))
    with (
        patch.object(ProfileManager, "setDefaultLang", first_start),
        patch.object(aqt.AnkiApp, "secondInstance", lambda _self: False),
        patch.object(sys, "argv", ["anki"]),
    ):
        aqt.run()
    end(False, "Anki ended before the edit")


if __name__ == "__main__":
    main()
