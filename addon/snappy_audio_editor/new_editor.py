"""The toolbar in Anki's new editor (SPEC C39): ``aqt.editor.NewEditor``, a Svelte page that has the note itself.

Python knows only the note's id there, and in the Add window not even that. Our script in the page
(ui/src/editor/svelte.ts) says which note it shows and what is in its fields, and puts our edits in; Anki's page stores
them. editor.py runs this editor as it runs Anki's classic one, through ``NewEditorNote``.
"""

from __future__ import annotations

import json
import weakref
from collections.abc import Callable
from typing import Any

from aqt import mw

from . import editor_log, runtime
from .stand_in import StandIn

ATTRIBUTE = "_snappy_audio_editor"
AWAKE_MS = 30_000  # no longer: a page that stays hidden needs no time


class NewEditorNote(StandIn):
    def __init__(self, editor: Any) -> None:
        self._editor = weakref.ref(editor)
        self.note: Any | None = None
        self.unsaved = False  # the page has changed a field, and Anki may not have stored it yet
        self._known: list[str] = []  # the fields as the page has them
        self._other: tuple[int, list[str]] | None = None  # the type and tags Anki had stored when we last looked
        self._due: list[str] = []  # what Anki has stored for this note, until we change it
        self._load = 0  # which of the page's notes ``note`` is
        self._writes = 0
        self._asked = 0
        self._waiting: dict[int, Callable[[], object]] = {}

    @property
    def web(self) -> Any:
        editor = self._editor()
        return None if editor is None else editor.web

    @property
    def parentWindow(self) -> Any:  # noqa: N802 - as Anki's editors call it
        editor = self._editor()
        return None if editor is None else editor.parentWindow

    @property
    def adding(self) -> bool:
        editor = self._editor()
        return editor is not None and editor.addMode

    @property
    def hidden(self) -> bool:
        """Anki's browser hides the editor when several cards are selected, and says nothing about the note."""
        return self.web is None or not self.web.isVisible()

    def when_current(self, work: Callable[[], object], *, typed: bool) -> None:
        if self.web is None:
            return  # its window has closed
        self._asked += 1
        self._waiting[self._asked] = work
        self.web.eval(f"__snappyN.ask({self._asked},{json.dumps(typed)})")

    def write(self) -> None:
        assert mw is not None and mw.col is not None and self.note is not None
        self._writes += 1
        self._due = []
        texts = {
            ord_: (known, value)
            for ord_, (value, known) in enumerate(zip(self.note.fields, self._known, strict=True))
            if value != known
        }
        changes = {ord_: mw.col.media.escape_media_filenames(value) for ord_, (_known, value) in texts.items()}
        self._known = list(self.note.fields)
        names = json.dumps(list(self.note.keys()))
        stored = json.dumps(self._stored_fields())
        said = ",".join((str(self._writes), str(self._load), names, json.dumps(changes), json.dumps(texts), stored))
        self.web.eval(f"__snappyN.write({said})")

    def _stored_fields(self) -> list[str] | None:
        """What Anki has for the note now: a sync or another window may have changed it a moment ago, and the page would
        put its older text over that together with our edit."""
        from anki.errors import NotFoundError

        if self.adding or self.note is None:
            return None
        assert mw is not None and mw.col is not None
        try:
            return list(mw.col.get_note(self.note.id).fields)
        except NotFoundError:
            return None

    def tell_what_is_stored(self) -> None:
        """Anki tells the page next that a note has changed. The page reads its note anew then, over what is typed
        meanwhile: it need not when it has all that is stored. It does not tell us its tags and type:
        new ones are read."""
        from anki.errors import NotFoundError

        if self.web is None or self.adding or self.note is None:
            return
        assert mw is not None and mw.col is not None
        fields, names = None, list(self.note.keys())
        try:
            stored = mw.col.get_note(self.note.id)
        except NotFoundError:
            pass
        else:
            if (other := (stored.mid, list(stored.tags))) == self._other:
                fields = stored.fields
            self._other = other
        editor_log.stored(self.note, fields)
        said = ",".join((json.dumps(str(self.note.id)), json.dumps(fields), json.dumps(names)))
        self.web.eval(f"window.__snappyN?.stored({said})")

    def adds(self) -> None:
        """Add was pressed on the page, where something runs: it asks whether to go on, and when."""
        from .add_waits import once_made

        def answer(go: bool) -> None:
            if self.web is not None:
                self.web.eval(f"__snappyN.add({json.dumps(go)})")

        once_made(self, lambda: answer(True), lambda: answer(False))

    def told(self, said: dict[str, Any]) -> None:
        """The page has another note, other fields, or answers a question."""
        from . import editor as editor_glue

        if self.web is None:
            return  # its window has closed
        fields = [str(text) for text in said["fields"]]
        # Anki's page can have the text of the note before in this one, and correct it a moment later: the note begins
        # anew then. What the user has typed or taken out is no such correction.
        corrected = self.note is not None and fields == self._due != self.note.fields and not said.get("typed")
        if said["load"] != self._load or self.note is None or corrected:
            self._load, self._known = said["load"], fields
            self.note, stored = _note(int(said["id"]), int(said["mid"]), fields)
            self._due = [] if self.adding else stored
            self._other = None if self.note is None else (self.note.mid, list(self.note.tags))
            if self.note is None:
                editor_glue.close(self)
            else:
                self.web.eval(editor_glue.on_will_load_note("", self.note, self))
        elif len(fields) != len(self.note.fields):  # one of the note before came late: Anki cannot store it now
            self.note = None
            editor_glue.close(self)
        elif said["writes"] == self._writes and fields != self.note.fields:
            self.note.fields[:] = self._known = fields
            self.unsaved = True
            editor_glue.on_field_changed_by_user(self.note)
            editor_glue.show_new_audio(self)
            saved(self)
        work = self._waiting.pop(said.get("answers", 0), None)
        if work is not None:
            work()


_open: weakref.WeakSet[NewEditorNote] = weakref.WeakSet()


def _note(note_id: int, notetype_id: int, fields: list[str]) -> tuple[Any | None, list[str]]:
    """The note as the page has it, and the fields that Anki has stored for it."""
    from anki.errors import NotFoundError
    from anki.models import NotetypeId
    from anki.notes import Note

    assert mw is not None and mw.col is not None
    try:
        note = mw.col.get_note(note_id) if note_id else Note(mw.col, NotetypeId(notetype_id))  # type: ignore[arg-type]
    except NotFoundError:
        return None, []  # deleted a moment ago
    stored = list(note.fields)
    if len(stored) != len(fields):
        return None, []  # its note type is being changed
    note.fields[:] = fields
    return note, stored


def is_new_editor(editor: Any) -> bool:
    from aqt import editor as anki

    kind = getattr(anki, "NewEditor", None)  # not in every Anki we support
    return kind is not None and isinstance(editor, kind)


def of(editor: Any) -> NewEditorNote | None:
    return getattr(editor, ATTRIBUTE, None) if is_new_editor(editor) else None


def on_editor_did_init(editor: Any) -> None:
    """The page of an editor is ready: a new one gets our script."""
    if not is_new_editor(editor) or editor.web is None:
        return
    note = NewEditorNote(editor)
    setattr(editor, ATTRIBUTE, note)
    _open.add(note)
    keep_awake(editor.web)
    url = json.dumps(runtime.web_url("editor-svelte.js"))
    editor.web.eval(f"(s=>{{s.src={url};document.head.append(s)}})(document.createElement('script'))")


def keep_awake(web: Any) -> None:
    """Anki hides a window first, and then its page stores the note. A Mac gives the page of a hidden window hardly any
    time: the window was still open for Anki 20 s later, and letters typed last were lost. So the page is told later.
    """
    from aqt.qt import QEvent, QObject, QTimer, sip

    def tell(visible: bool) -> None:
        if not sip.isdeleted(web) and not web.isVisible() and (page := web.page()) is not None:
            page.setVisible(visible)

    class Hides(QObject):
        def eventFilter(self, _web: Any, event: Any) -> bool:  # noqa: N802 - Qt's name
            if event.type() == QEvent.Type.Hide and not event.spontaneous():
                QTimer.singleShot(0, lambda: tell(True))
                QTimer.singleShot(AWAKE_MS, lambda: tell(False))
            return False

    web.installEventFilter(Hides(web))


def on_operation() -> None:
    """Anki stored something, perhaps for a page: it names the window that is active by then, which may be any."""
    for editor in list(_open):
        if not editor.adding:
            saved(editor)


def tell_what_is_stored() -> None:
    for editor in list(_open):
        editor.tell_what_is_stored()


def on_undo() -> None:
    """The user has undone something in Anki, whose pages read their note next: our script must not put it in again."""
    for editor in list(_open):
        if not editor.adding and editor.web is not None:
            editor.web.eval("window.__snappyN?.undid()")


def on_added(answer: bytes) -> None:
    """The page of an Add window got this answer from Anki, which names the note that it has added."""
    from anki.errors import NotFoundError
    from anki.notes import NoteId
    from anki.notes_pb2 import AddNoteResponse

    from . import trigger_hooks

    note_id = AddNoteResponse.FromString(answer).note_id
    assert mw is not None and mw.col is not None
    try:
        note = mw.col.get_note(NoteId(note_id))
    except NotFoundError:
        return
    runtime.on_note_added(note)
    trigger_hooks.on_note_added(note)


def saved(editor: NewEditorNote) -> None:
    """Triggers run once Anki has stored what the page changed (F-TRG-02): the page's word may come before or after."""
    from anki.errors import NotFoundError

    from . import trigger_hooks

    if not editor.unsaved or editor.adding or editor.note is None:
        return
    assert mw is not None and mw.col is not None
    try:
        stored = mw.col.get_note(editor.note.id)
    except NotFoundError:
        return
    if stored.fields == editor.note.fields:
        editor.unsaved = False
        trigger_hooks.on_note_edited(stored)
