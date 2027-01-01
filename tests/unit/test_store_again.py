"""What Anki could not store on a full disk is stored once there is room, and never over another change (C74)."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import aqt.operations
import pytest
from anki.collection import Collection
from anki.notes_pb2 import UpdateNotesRequest

from addon.snappy_audio_editor import store_again


class Anki:
    """Its main window with a real collection, on a disk that has room or not."""

    def __init__(self, folder: Path) -> None:
        self.col: Any = Collection(str(folder / "collection.anki2"))
        self.room = False
        self.tries = 0
        self.initiators: list[Any] = []
        self.waits: list[tuple[int, Callable[[], None]]] = []
        self.windows: list[Any] = []
        self.progress = SimpleNamespace(single_shot=lambda ms, work, _needs_col: self.waits.append((ms, work)))
        self.app = SimpleNamespace(topLevelWidgets=lambda: self.windows)

    def note(self, back: str = "old") -> Any:
        note = self.col.new_note(self.col.models.by_name("Basic"))
        note["Front"], note["Back"] = "front", back
        self.col.add_note(note, 1)
        return note

    def back(self, note: Any) -> str:
        return str(self.col.get_note(note.id)["Back"])

    def passes(self) -> int:
        """The time until the next try, which happens."""
        [(ms, work)] = self.waits
        self.waits.clear()
        work()
        return ms


@pytest.fixture
def anki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Anki]:
    made = Anki(tmp_path)

    class Operation:
        def __init__(self, _parent: Any, op: Any) -> None:
            self.op = op

        def success(self, then: Any) -> Operation:
            self.then = then
            return self

        def failure(self, then: Any) -> Operation:
            self.failed = then
            return self

        def run_in_background(self, *, initiator: Any) -> None:
            made.tries += 1
            made.initiators.append(initiator)
            try:
                changes = self.op(made.col)
            except Exception as error:
                self.failed(error)
            else:
                self.then(changes)

    monkeypatch.setattr(store_again, "mw", made)
    monkeypatch.setattr(store_again, "_room", lambda: made.room)
    monkeypatch.setattr(store_again, "_unstored", {})
    monkeypatch.setattr(store_again, "_collection", "")
    monkeypatch.setattr(store_again, "_running", False)
    monkeypatch.setattr(store_again, "_wait_ms", store_again.TRY_MS)
    monkeypatch.setattr(aqt.operations, "CollectionOp", Operation)
    yield made
    if made.col is not None:
        made.col.close()


def typed(note: Any, text: str) -> Any:
    note["Back"] = text
    store_again.being_stored(note)
    return note


def test_the_last_text_and_the_tags_are_stored_once_there_is_room(anki: Anki) -> None:
    note = typed(typed(anki.note(), "a"), "ab")
    note.tags = ["verb"]
    store_again.being_stored(note)
    anki.passes()
    anki.passes()
    assert (anki.back(note), anki.tries) == ("old", 0)
    anki.room = True
    anki.passes()
    assert anki.back(note) == "ab"
    assert anki.col.get_note(note.id).tags == ["verb"]
    assert anki.col.undo_status().undo  # as any change of a note
    anki.passes()
    assert (anki.waits, anki.tries) == ([], 1)


def test_with_room_nothing_is_held_nor_for_a_note_that_is_not_added_yet(anki: Anki) -> None:
    new = anki.col.new_note(anki.col.models.by_name("Basic"))
    typed(new, "x")
    anki.room = True
    typed(anki.note(), "x")
    assert not anki.waits


def test_a_save_of_ankis_that_went_through_ends_it(anki: Anki) -> None:
    """The user may undo it by then, or change the note anywhere."""
    note = typed(anki.note(), "new")
    anki.col.update_note(note)
    anki.room = True
    anki.passes()
    anki.passes()
    note["Back"] = "old"
    anki.col.update_note(note)
    assert anki.back(note) == "old"
    assert not anki.waits


def test_an_undo_right_after_a_save_that_went_through_stays(anki: Anki) -> None:
    note = typed(anki.note(), "new")
    anki.col.update_note(note)
    store_again.on_stored()
    note["Back"] = "old"
    anki.col.update_note(note)
    anki.room = True
    anki.passes()
    assert anki.back(note) == "old"


def test_an_undo_of_the_text_before_the_last_stays(anki: Anki) -> None:
    note = typed(anki.note(), "stored")
    anki.col.update_note(note)
    store_again.being_stored(note)
    typed(note, "stored, not stored")
    store_again.on_stored()
    note["Back"] = "old"
    anki.col.update_note(note)
    store_again.on_stored()
    anki.room = True
    anki.passes()
    assert anki.back(note) == "old"


@pytest.mark.parametrize("theirs", ["text", "deleted", "note type"])
def test_what_somebody_else_did_since_stays(anki: Anki, theirs: str) -> None:
    note = typed(anki.note(), "ours")
    if theirs == "text":
        other = anki.col.get_note(note.id)
        other["Back"] = "theirs"
        anki.col.update_note(other)
    elif theirs == "deleted":
        anki.col.remove_notes([note.id])
    else:
        kind = anki.col.models.by_name("Basic")
        anki.col.models.add_field(kind, anki.col.models.new_field("More"))
        anki.col.models.update_dict(kind)
    anki.room = True
    anki.passes()
    if anki.waits:
        anki.passes()
    assert not anki.waits
    if theirs == "deleted":
        assert not anki.col.find_notes("")
    else:
        assert anki.back(note) == ("theirs" if theirs == "text" else "old")


def test_what_was_typed_after_another_program_changed_the_note_counts(anki: Anki) -> None:
    """The user saw that change: the editor showed it when they went on."""
    note = typed(anki.note(), "a")
    anki.col.update_note(note)
    typed(note, "ab")
    anki.room = True
    anki.passes()
    assert anki.back(note) == "ab"


def test_a_try_that_fails_is_made_again_more_seldom_and_the_others_first(
    anki: Anki, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = typed(anki.note(), "1"), typed(anki.note(), "2")
    anki.room = True
    store = store_again._store

    def full(col: Any, note_id: int, *more: Any) -> Any:
        if note_id == first.id:
            raise OSError("disk full")
        return store(col, note_id, *more)

    monkeypatch.setattr(store_again, "_store", full)
    waits = [anki.passes() for _ in range(9)]
    assert (anki.back(first), anki.back(second)) == ("old", "2")
    assert waits[:3] == [2000, 4000, 4000]
    assert waits[-1] == store_again.SELDOM_MS
    monkeypatch.setattr(store_again, "_store", store)
    anki.passes()
    assert anki.back(first) == "1"


def test_the_editor_that_shows_the_note_does_not_read_it_anew(anki: Anki) -> None:
    note = typed(anki.note(), "a")
    editor = SimpleNamespace(note=note)
    anki.windows = [object(), SimpleNamespace(editor=None), SimpleNamespace(editor=editor)]
    anki.room = True
    anki.passes()
    assert anki.initiators == [editor]


def test_a_failed_save_of_the_new_editor(anki: Anki) -> None:
    note = anki.note()
    request = UpdateNotesRequest()
    said = request.notes.add(id=note.id, notetype_id=note.mid)
    said.fields.extend(["front", "typed"])
    said.tags.append("noun")
    store_again.not_stored(request.SerializeToString())
    anki.room = True
    anki.passes()
    assert anki.back(note) == "typed"
    assert anki.col.get_note(note.id).tags == ["noun"]


def test_a_profile_that_closes_stores_it_if_there_is_room_and_forgets_it(anki: Anki) -> None:
    note = typed(anki.note(), "typed")
    store_again.close()
    assert anki.back(note) == "old"
    anki.room = True
    store_again.close()
    assert anki.back(note) == "typed"
    anki.col.close()
    anki.col = None
    anki.passes()
    assert not anki.waits
    assert not store_again._unstored


def test_the_next_profile_gets_nothing_of_the_one_before(anki: Anki, tmp_path: Path) -> None:
    """A copied profile has the same notes with the same ids."""
    note = typed(anki.note(), "typed")
    store_again.close()
    anki.col.close()
    (tmp_path / "other").mkdir()
    shutil.copy(tmp_path / "collection.anki2", tmp_path / "other")
    anki.col = Collection(str(tmp_path / "other" / "collection.anki2"))
    anki.room = True
    anki.passes()
    assert (anki.back(note), anki.tries, anki.waits) == ("old", 0, [])
