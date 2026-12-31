"""Scripts that the tests put into every page of Anki's.

Qt tells scripts apart by a number that starts again after 256 of them. Anki has one script object for all its pages,
with the bridge to Python. A test that makes a new object for each page gives the 256th the number of Anki's, and that
page has no bridge: the editor stays empty (2026-12-31; shown with Qt alone, 6.9 to 6.12). So each has ONE object here.
"""

from __future__ import annotations

from typing import Any

_scripts: dict[str, Any] = {}


def put(page: Any, name: str, source: str) -> None:
    """Runs ``source`` in ``page`` before anything else of it; a later source of the same name takes the object over."""
    from PyQt6.QtWebEngineCore import QWebEngineScript

    script = _scripts.get(name)
    if script is None:
        script = _scripts[name] = QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setSourceCode(source)
    page.scripts().insert(script)
