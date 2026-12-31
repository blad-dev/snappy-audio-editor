"""A made file goes into the collection's media: what the user reads when the disk has no room for it."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest
from snappy_audio_editor import jobs

Usage = namedtuple("Usage", "total used free")


class Media:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def dir(self) -> str:
        return str(self.folder)

    def add_file(self, path: str) -> str:
        raise RuntimeError("DbError { info: disk I/O error }")


@pytest.mark.parametrize(
    ("free", "full"), [(0, True), (jobs.ROOM + 9, True), (jobs.ROOM + 11, False), (1 << 40, False)]
)
def test_a_full_disk_is_named_and_no_other_fault_is_taken_for_one(tmp_path, monkeypatch, free: int, full: bool) -> None:
    made = tmp_path / "made.mp3"
    made.write_bytes(b"x" * 10)
    monkeypatch.setattr(jobs, "disk_usage", lambda folder: Usage(1 << 41, 0, free))
    with pytest.raises(jobs.NoRoomError if full else RuntimeError) as caught:
        jobs.add_file(Media(tmp_path), made)
    assert ("The disk is full. Nothing was changed." in str(caught.value)) is full
