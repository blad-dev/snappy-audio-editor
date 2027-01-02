"""Dialogue's model: fetched once, checked, and kept (SPEC C79). A small local server stands for Hugging Face."""

from __future__ import annotations

import hashlib
import random
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from snappy_audio_editor.dialogue_model import MODEL, DialogueModel, downloading, steps_with_it
from snappy_audio_editor.engine_install import InstallError, StoppedError

from tests.fake_server import FakeServer, Handler, file, use_proxy

DATA = MODEL.starts + random.Random(2).randbytes(900_000)
STEP = {"op": "denoise", "algorithm": "dialogue", "post_filter": True, "limit_db": 12}


class Server(FakeServer):
    def __init__(self) -> None:
        super().__init__(self._serve)
        self.data = DATA
        self.hold = threading.Event()
        self.hold.set()

    def _serve(self, handler: Handler) -> None:
        self.hold.wait(5)
        file(self.data)(handler)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Server]:
    use_proxy(monkeypatch, None)
    served = Server()
    yield served
    served.hold.set()
    served.close()


@pytest.fixture
def model(server: Server, tmp_path: Path) -> DialogueModel:
    return _model(server, tmp_path)


def _model(server: Server, tmp_path: Path) -> DialogueModel:
    sha = hashlib.sha256(DATA).hexdigest()
    pack = MODEL._replace(url=f"{server.url}/m.onnx", size=len(DATA), sha256=sha)
    return DialogueModel(tmp_path / "models", pack, pauses=(0.0,))


def test_it_is_fetched_once_and_then_stays(server, model, tmp_path) -> None:
    told: list[int] = []
    assert not model.ready()
    model.ensure(told.append)
    assert model.ready()
    assert model.path.read_bytes() == DATA
    assert told == sorted(told)
    assert [path.name for path in model.path.parent.iterdir()] == ["m.onnx"]
    model.ensure()
    later = _model(server, tmp_path)  # in the next session
    assert not later.ready()
    assert later.check()
    later.ensure()
    assert len(server.asked) == 1


def test_looking_for_it_fetches_nothing(server, model) -> None:
    assert not model.check()
    assert len(server.asked) == 0


def test_a_damaged_one_is_fetched_again(server, model) -> None:
    model.path.parent.mkdir()
    model.path.write_bytes(DATA[:-1] + b"x")
    assert not model.check()
    model.ensure()
    assert model.path.read_bytes() == DATA


def test_two_edits_at_once_fetch_it_once(server, model) -> None:
    server.hold.clear()
    both = [threading.Thread(target=model.ensure) for _ in range(2)]
    for each in both:
        each.start()
    server.hold.set()
    for each in both:
        each.join(10)
    assert model.ready()
    assert len(server.asked) == 1


def test_whoever_stops_leaves_the_download_to_go_on(server, model) -> None:
    server.hold.clear()
    with pytest.raises(StoppedError):
        model.ensure(canceled=lambda: True)
    server.hold.set()
    until = time.monotonic() + 10
    while not model.ready() and time.monotonic() < until:
        time.sleep(0.01)
    assert model.ready()
    assert len(server.asked) == 1


def test_closing_ends_the_wait(server, model) -> None:
    server.hold.clear()
    threading.Timer(0.2, model.close).start()
    with pytest.raises(StoppedError):
        model.ensure()


def test_a_wrong_file_is_refused_and_not_kept(server, model) -> None:
    server.data = DATA[:-1] + b"x"
    with pytest.raises(InstallError, match=r"^The downloaded file is damaged\.$"):
        model.ensure()
    assert list(model.path.parent.iterdir()) == []


def test_a_failure_says_why_and_a_batch_does_not_try_for_each_note(server, model, monkeypatch) -> None:
    server.data = b"<html>Sign in</html>"
    for again, asked in ((True, True), (False, False), (True, True)):
        before = len(server.asked)
        with pytest.raises(InstallError, match=r"^The model for Dialogue could not be downloaded: .*sign-in page"):
            model.ensure(again=again)
        assert (len(server.asked) > before) == asked
    monkeypatch.setattr("snappy_audio_editor.downloaded_model.FAILED_SECONDS", 0.0)
    server.data = DATA
    model.ensure(again=False)
    assert model.ready()


def test_only_a_job_with_dialogue_is_told_where_it_is(model) -> None:
    other = {"steps": [{**STEP, "algorithm": "standard"}]}
    assert steps_with_it(other) == steps_with_it({"path": "x"}) == []
    assert model.into(other) is other
    params = {"source": "a", "steps": [STEP]}
    assert model.into(params) == {"source": "a", "steps": [{**STEP, "model_file": str(model.path)}]}
    assert params["steps"] == [STEP]


def test_what_the_user_reads_meanwhile() -> None:
    assert downloading(12) == "Downloading the model for Dialogue… 12%"
