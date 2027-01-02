"""The workflows of GitHub fit together: a cache that is stored under other paths than it is looked for is never found,
and nothing says so."""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import limits
import other_addons
import pipeline

GITHUB = Path(__file__).resolve().parents[2] / ".github"
CRATES = "hashFiles('engine/Cargo.lock', 'engine/Cargo.toml', 'engine/rust-toolchain.toml')"


def text(name: str) -> str:
    return (GITHUB / name).read_text(encoding="utf-8")


def cached(*names: str) -> list[tuple[str, ...]]:
    """The paths of every cache of an engine in these files."""
    found = re.findall(r"path: \|\n((?: +\S[^\n]*\n)+?) +key:", "".join(text(name) for name in names))
    lists = [tuple(line.strip() for line in each.splitlines()) for each in found]
    return [each for each in lists if "dist/*.zip" in each]


def test_a_tested_engine_is_stored_as_it_is_looked_for() -> None:
    for names in (
        ("workflows/engine-linux.yml", "workflows/linux.yml"),
        ("workflows/engine-windows.yml", "workflows/windows.yml"),
        ("actions/engine-mac/action.yml",),
    ):
        lists = cached(*names)
        assert len(lists) >= 2, names
        assert len(set(lists)) == 1, names


def test_a_new_engine_is_kept_only_after_its_tests() -> None:
    for name, tests in (
        ("workflows/linux.yml", ".github/engine-tests.sh"),
        ("workflows/windows.yml", ".github/engine-tests.sh"),
        ("actions/engine-mac/action.yml", "cargo test --locked"),
    ):
        whole = text(name)
        saved = [each.start() for each in re.finditer(r"path: \|\n +dist/\*\.zip", whole)]
        assert whole.index(tests) < saved[-1], name
    for name in ("workflows/engine-linux.yml", "workflows/engine-windows.yml"):
        assert not re.search(r"cache/save@\S+\n(?: +[^\n]*\n){1,4} +dist/\*\.zip", text(name)), name


def test_the_rust_libraries_have_the_same_key_everywhere() -> None:
    for name in ("engine-linux", "linux", "engine-windows", "windows"):
        assert CRATES in text(f"workflows/{name}.yml"), name
    assert CRATES in text("actions/engine-mac/action.yml")


def test_a_push_of_documentation_has_its_own_workflow_and_no_other() -> None:
    kinds = '["**.md", "docs/**"]'
    assert f"paths: {kinds}" in text("workflows/documentation.yml")
    for name in ("linux", "windows", "pipeline"):
        assert f"paths-ignore: {kinds}" in text(f"workflows/{name}.yml"), name


def test_whatever_a_run_does_the_next_step_waits_for_it() -> None:
    for name in ("linux", "windows", "systems"):
        jobs = re.findall(r"^  ([\w-]+):$", text(f"workflows/{name}.yml").partition("\njobs:\n")[2], re.MULTILINE)
        needed = re.search(r"\n  after:\n    needs: \[(.*)\]", text(f"workflows/{name}.yml"))
        assert needed
        assert {*needed[1].split(", "), "after"} == set(jobs), name


def test_the_night_has_a_slow_computer_of_each_kind_and_a_red_one_holds_up_no_release() -> None:
    assert "start one -f what=slow -f system=" in text("workflows/nightly.yml")
    assert "options: [one, random, slow, little, long, beside, speed]" in text("workflows/one.yml")
    assert "inputs.what == 'slow'" in text("actions/e2e/action.yml")
    assert "one" not in {part.workflow for part in pipeline.FULL}


def test_a_step_of_the_first_part_runs_however_many_parts_there_are() -> None:
    everything = "".join(each.read_text(encoding="utf-8") for each in GITHUB.rglob("*.yml"))
    assert "startsWith(inputs.part, '1/')" in everything
    assert not re.search(r"part == '\d/\d'", everything)


def test_the_night_has_a_computer_with_little_memory() -> None:
    assert "start one -f what=little -f system=linux" in text("workflows/nightly.yml")
    step = text("actions/e2e/action.yml").partition(
        "- name: Notes, cards and files on a computer with little memory\n"
    )[2]
    step = step.partition("\n    - ")[0]
    assert "inputs.what == 'little'" in step and "--data-safety" in step
    given = re.search(r'SNAPPY_MEMORY_MB: "(\d+)"', step)
    assert given and 1200 < int(given[1]) < limits.LIMITS["test-e2e"].megabytes  # less than here, and enough
    others = re.findall(r"if: (.*inputs\.what != 'slow'.*)", text("actions/e2e/action.yml"))
    assert others and all("inputs.what != 'little'" in each for each in others)


def test_the_night_has_a_long_working_day_that_may_last_as_long_as_it_says() -> None:
    minutes = re.search(r"start one -f what=long -f system=linux -f minutes=(\d+)", text("workflows/nightly.yml"))
    most = re.search(r"timeout-minutes: \$\{\{ inputs.what == 'long' && (\d+)", text("workflows/one.yml"))
    assert minutes and most
    assert int(minutes[1]) + 60 <= int(most[1])  # the engine, the tools and the last look come on top
    action = text("actions/e2e/action.yml")
    assert "SNAPPY_LONG_DAY_MINUTES: ${{ inputs.minutes }}" in action
    others = re.findall(r"if: (.*inputs\.what != 'slow'.*)", action)
    assert others and all("inputs.what != 'long'" in each for each in others)


def test_the_night_compares_the_speed_on_every_system() -> None:
    assert "for system in linux windows mac-intel mac-apple; do\n            grep -q" in text("workflows/nightly.yml")
    assert "start one -f what=speed -f system=" in text("workflows/nightly.yml")
    assert "fetch-depth: ${{ inputs.what != 'speed' && 1 || 0 }}" in text("workflows/one.yml")  # 0 counts as false
    others = re.findall(r"if: (.*inputs\.what != 'slow'.*)", text("actions/e2e/action.yml"))
    assert others and all("inputs.what != 'speed'" in each for each in others)


def test_other_peoples_add_ons_find_no_key_and_no_network() -> None:
    assert "persist-credentials: ${{ inputs.what != 'beside' }}" in text("workflows/one.yml")
    step = text("actions/e2e/action.yml").partition("- name: Notes, cards and files beside another add-on\n")[2]
    step = step.partition("\n    - ")[0]
    (tests,) = [line for line in step.splitlines() if "test-e2e" in line]
    assert tests.strip().startswith("bash .github/without_network.sh ")
    assert "secrets." not in text("workflows/one.yml") + text("actions/e2e/action.yml")
    others = re.findall(r"if: (.*inputs\.what != 'slow'.*)", text("actions/e2e/action.yml"))
    assert others and all("inputs.what != 'beside'" in each for each in others)


def test_the_night_finds_every_other_add_on_by_its_name() -> None:
    names = re.findall(
        r'^name = "([a-z-]*)"', (GITHUB.parent / "tests" / "other-add-ons.toml").read_text("utf-8"), re.M
    )
    assert names == list(other_addons.known())
    assert "tests/other-add-ons.toml); do" in text("workflows/nightly.yml")


def test_a_release_waits_for_an_older_windows_and_for_other_distributions() -> None:
    full = {(part.workflow, part.title) for part in pipeline.FULL}
    assert {("windows", "Anki stable, 2022"), ("systems", "Anki all")} <= full
    assert "inputs.what == '2022' && 'windows-2022'" in text("workflows/windows.yml")
    systems = text("workflows/systems.yml")
    for how in ("fedora", "archlinux", "opensuse/tumbleweed", "gentoo/stage3", "debian:oldstable", "--cpu Nehalem"):
        assert how in systems, how


def test_no_value_has_a_colon_that_yaml_takes_for_a_key() -> None:
    """GitHub refused experimental.yml whole for that (2027-01-02), and nobody was told before its first run."""
    plain = re.compile(r"^\s*(?:- )?[\w-]+: (?![\"'>|{\[&*#])(?P<value>.*)$")
    wrong, block = [], None
    for path in sorted(GITHUB.rglob("*.yml")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            indent = len(line) - len(line.lstrip())
            if block is not None and (not line.strip() or indent > block):
                continue  # text, such as a script
            block = indent if re.search(r": [>|][-+]?(?: #.*)?$", line) else None
            if (found := plain.match(line)) and re.search(r":(?: |$)", found["value"].partition(" #")[0]):
                wrong.append(f"{path.relative_to(GITHUB)}:{number}")
    assert not wrong
