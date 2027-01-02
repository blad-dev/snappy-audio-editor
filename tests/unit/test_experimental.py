"""Experimental releases for testers (scripts/experimental.py): never without the list of all changes, and never one
that passes for a beta."""

from __future__ import annotations

import itertools
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import experimental
import release

ROOT = release.ROOT
CHANGES = """# Changes

## 1.0.0 beta 3 (January 2027)

Hello.

**New**

- A button.
- A tag no longer gets lost.

**Known so far**

- Something.

## 1.0.0 beta 2 (December 2026)

- Old.
"""


@pytest.mark.parametrize(
    ("version", "title"), [("1.0.0b3", "1.0.0 beta 3"), ("1.0.0rc1", "1.0.0 release candidate 1"), ("1.2.0", "1.2.0")]
)
def test_the_title_of_a_version_in_the_change_list(version: str, title: str) -> None:
    assert experimental.title(version) == title


def test_the_list_of_a_version_is_the_newest_section() -> None:
    body = experimental.changes(CHANGES, "1.0.0b3")
    assert body.startswith("Hello.") and body.endswith("- Something.")
    assert "Old" not in body


@pytest.mark.parametrize("version", ["1.0.0b2", "1.0.0b4", "1.0.0", "1.0.0b30"])
def test_no_release_without_its_own_list(version: str) -> None:
    with pytest.raises(SystemExit, match=r"CHANGELOG\.md"):
        experimental.changes(CHANGES, version)


def test_nor_with_an_empty_one() -> None:
    with pytest.raises(SystemExit, match="no change"):
        experimental.changes("## 1.0.0 beta 3\n\nSoon.\n\n## 1.0.0 beta 2\n\n- Old.\n", "1.0.0b3")


def test_the_repositorys_own_list_fits_its_version() -> None:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "- " in experimental.changes(text, release.constant("VERSION"))


def test_they_are_numbered_for_each_version() -> None:
    tags = ["v1.0.0b2", "experimental-1.0.0b2.dev7", "experimental-1.0.0b3.dev1", "experimental-1.0.0b3.dev10"]
    assert experimental.number("1.0.0b3", tags) == ("1.0.0b3.dev11", "experimental-1.0.0b3.dev10")
    assert experimental.number("1.0.0b4", tags) == ("1.0.0b4.dev1", "")


def test_a_version_that_is_out_gets_no_experimental_release() -> None:
    with pytest.raises(SystemExit, match=r"runtime\.py"):
        experimental.number("1.0.0b2", ["v1.0.0b2"])


def test_what_is_new_since_the_last_one_is_marked() -> None:
    body = experimental.changes(CHANGES, "1.0.0b3")
    before = body.replace("- A tag no longer gets lost.\n", "").replace("- A button.", "- A  button.")
    marked = experimental.marked(body, before)
    assert "- A button." in marked
    assert "- 🆕 A tag no longer gets lost." in marked
    assert marked.count("🆕") == 1
    assert experimental.marked(body, "") == body  # the first one: all of it is new


def test_the_page_says_what_it_is_and_what_is_not_tested() -> None:
    page = experimental.page("1.0.0b3.dev2", "1.0.0b3", CHANGES, CHANGES, ("linux",))
    first = page.splitlines()[0]
    assert "Experimental" in first and "not to be used by other users" in first
    assert "full backup, with your media" in page and "- A button." in page
    assert (
        "**For Linux.** This time there is no version for Mac and Windows." in page and "sound files, on Linux." in page
    )
    whole = experimental.page("1.0.0b3.dev2", "1.0.0b3", CHANGES, "", ("windows", "linux", "mac"))
    assert "**For Linux, Mac and Windows.**" in whole and "no version" not in whole


def test_an_engine_that_was_not_asked_for_stays_out() -> None:
    packs = [Path(f"snappy-engine-0.4.0-{target}.zip") for target in release.TARGETS]
    left = {
        system: {pack.name[20:-4] for pack in experimental.left_out(packs, system.split())}
        for system in ("linux", "linux mac", "linux mac windows")
    }
    assert left == {
        "linux": {"x86_64-win32", "x86_64-darwin", "aarch64-darwin"},
        "linux mac": {"x86_64-win32"},
        "linux mac windows": set(),
    }


def test_it_waits_for_the_data_safety_tests_of_each_system_it_is_for() -> None:
    whole = (ROOT / ".github" / "workflows" / "experimental.yml").read_text(encoding="utf-8")
    publish = whole.partition("\n  publish:\n")[2].partition("runs-on")[0]
    assert "needs: [version, checks, data, data-mac, pack, install]" in publish
    assert "(needs.data-mac.result == 'success' || !contains(inputs.systems, 'mac'))" in publish
    assert "what: data" in whole.partition("\n  data-mac:\n")[2].partition("\n  pack:\n")[0]


def test_its_tag_never_asks_for_a_real_release() -> None:
    """pipeline.yml publishes at v*."""
    assert not experimental.tag("1.0.0b3.dev1").startswith("v")
    triggers = (ROOT / ".github" / "workflows" / "pipeline.yml").read_text(encoding="utf-8")
    assert 'tags: ["v*"]' in triggers


def test_the_package_names_its_own_version_and_its_own_engine(tmp_path, monkeypatch) -> None:
    folder = tmp_path / "addon"
    for name in release.NEEDED:
        if name not in ("LICENSE", "COPYING", "release_info.json"):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(name, encoding="utf-8")
    (folder / "runtime.py").write_bytes(b'VERSION = "1.0.0b3"\nENGINE_VERSION = "0.3.0"  # and\n')
    monkeypatch.setattr(release, "ADDON", folder)
    pack = tmp_path / "snappy-engine-0.3.0-x86_64-linux.zip"
    pack.write_bytes(b"pack")
    lock = tmp_path / "engine.lock.json"

    lock.write_text(release.lock([pack], "1.0.0b3.dev2"), encoding="utf-8")
    made = release.pack_addon(lock, tmp_path / "out", experimental="1.0.0b3.dev2")
    assert made.name == "snappy-audio-editor-1.0.0b3.dev2.ankiaddon"
    with zipfile.ZipFile(made) as archive:
        told = archive.read("runtime.py").decode()
        locked = json.loads(archive.read("engine.lock.json"))
    # Another folder than the engine of the beta to come, which may be another one with the same number.
    assert told == 'VERSION = "1.0.0b3.dev2"\nENGINE_VERSION = "0.3.0.dev2"  # and\n'
    assert locked["version"] == "0.3.0.dev2"
    url = locked["packs"]["x86_64-linux"]["url"]
    assert url.endswith("/releases/download/experimental-1.0.0b3.dev2/snappy-engine-0.3.0-x86_64-linux.zip")

    lock.write_text(release.lock([pack]), encoding="utf-8")  # an engine that is released already
    with zipfile.ZipFile(release.pack_addon(lock, tmp_path / "out", experimental="1.0.0b3.dev2")) as archive:
        assert 'ENGINE_VERSION = "0.3.0"' in archive.read("runtime.py").decode()


def test_nothing_is_published_without_the_tests_that_guard_notes_and_files() -> None:
    text = (ROOT / ".github" / "workflows" / "experimental.yml").read_text(encoding="utf-8")
    publish = text.partition("\n  publish:\n")[2]
    needs = re.search(r"needs: \[(.*)\]", publish)
    assert needs and {"version", "checks", "data", "install"} <= set(needs[1].split(", "))
    data = text.partition("\n  data:\n")[2].partition("\n  install:\n")[0]
    assert "ubuntu" in data and "windows" in data and "what: data" in data
    assert "continue-on-error" not in text


HOW = ("success", "failure", "skipped", "cancelled")


def runs(job: str, results: dict[str, str], tested: str, systems: str, trial: bool = False) -> bool:
    """What GitHub makes of the job's `if`."""
    text = (ROOT / ".github" / "workflows" / "experimental.yml").read_text(encoding="utf-8")
    found = re.search(rf"\n  {job}:\n(?:    .*\n)*?    if: \$\{{\{{ (.*) \}}\}}\n", text)
    assert found, job
    said = found[1].replace("!cancelled()", "True").replace("!inputs.trial", str(not trial))
    said = said.replace("needs.version.outputs.tested", repr(tested))
    said = re.sub(
        r"(!?)contains\(inputs\.systems, '(\w+)'\)", lambda each: str((each[2] in systems) != bool(each[1])), said
    )
    said = re.sub(r"needs\.([\w-]+)\.result", lambda each: repr(results[each[1]]), said)
    return eval(said.replace("&&", "and").replace("||", "or"), {"__builtins__": {}})


@pytest.mark.parametrize("systems", ["linux", "linux mac", "linux windows", "linux mac windows"])
@pytest.mark.parametrize("tested", ["true", "false", ""])
def test_left_out_is_not_green(tested: str, systems: str) -> None:
    for checks, data, mac, pack, install in itertools.product(HOW, repeat=5):
        results = {"checks": checks, "data": data, "data-mac": mac, "pack": pack, "install": install}
        own = checks == data == "success"
        right = (
            pack == install == "success" and (tested == "true" or own) and ("mac" not in systems or mac == "success")
        )
        assert runs("publish", results, tested, systems) == right, results
        assert not runs("publish", results, tested, systems, trial=True)
    for version, linux, windows, mac in itertools.product(HOW, repeat=4):
        results = {"version": version, "engine-linux": linux, "engine-windows": windows, "data-mac": mac}
        built = linux == "success" and ("windows" not in systems or windows == "success")
        right = version == "success" and (tested == "true" or built) and ("mac" not in systems or mac == "success")
        assert runs("pack", results, tested, systems) == right, results
        assert runs("data", results, tested, systems) == (tested != "true" and built), results


def test_what_was_tested_already_is_left_out_and_nothing_else() -> None:
    text = (ROOT / ".github" / "workflows" / "experimental.yml").read_text(encoding="utf-8")
    left_out = re.findall(r"\n  ([\w-]+):\n(?:    .*\n)*?    if: .*needs\.version\.outputs\.tested != 'true'", text)
    assert left_out == ["checks", "engine-linux", "engine-windows", "data"]


def test_each_system_that_is_asked_for_is_tested_and_installed() -> None:
    text = (ROOT / ".github" / "workflows" / "experimental.yml").read_text(encoding="utf-8")
    data = text.partition("\n  data:\n")[2].partition("\n  pack:\n")[0]
    with_windows, without = (json.loads(each) for each in re.findall(r"'(\[\{.*?\}\])'", data))
    assert [each["target"] for each in without] == ["x86_64-linux"] * 2
    assert [each["part"] for each in with_windows] == ["1/2", "2/2", "1/3", "2/3", "3/3"]
    install = text.partition("\n  install:\n")[2].partition("\n  publish:\n")[0]
    for target in release.TARGETS:
        assert target in install


def test_the_group_that_guards_notes_and_files_is_all_there() -> None:
    names = experimental.guards()
    assert len(names) == len(set(names)) >= 20
    for name in names:
        assert (ROOT / "tests" / "e2e" / name).is_file(), name
    for must in (
        "undo_redo",
        "persistent_undo",
        "add_waits",
        "note_switch",
        "late_save",
        "new_editor",
        "batch_workflow",
    ):
        assert any(must in name for name in names), must
