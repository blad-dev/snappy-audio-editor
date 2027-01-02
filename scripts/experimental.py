"""Experimental releases: for testers, right after quick tests (SPEC §8.2, .github/workflows/experimental.yml).

They are numbered from the version that comes next, which runtime.py has already: 1.0.0b3.dev1, 1.0.0b3.dev2. So the
same commit can become the beta once all of its tests are green. No release, experimental or not, goes out without the
list of all changes: the newest section of CHANGELOG.md, under the name of that version."""

from __future__ import annotations

import argparse
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

import release

GUARDS = release.ROOT / "tests" / "e2e" / "data-safety.txt"
KINDS = {"a": "alpha", "b": "beta", "rc": "release candidate"}
NEW = "🆕"
SYSTEMS = {  # as experimental.yml asks for them
    "linux": ("Linux", ("x86_64-linux",)),
    "mac": ("Mac", ("x86_64-darwin", "aarch64-darwin")),
    "windows": ("Windows", ("x86_64-win32",)),
}


def title(version: str) -> str:
    """1.0.0b3 as CHANGELOG.md has it: 1.0.0 beta 3."""
    found = re.fullmatch(r"([\d.]+?)(?:(a|b|rc)(\d+))?", version)
    if not found:
        raise SystemExit(f"{version} is no version")
    return f"{found[1]} {KINDS[found[2]]} {found[3]}" if found[2] else found[1]


def tag(version: str) -> str:
    return f"experimental-{version}"


def changes(text: str, version: str) -> str:
    """What CHANGELOG.md tells of ``version``, which has to be its newest section."""
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    heading, _, body = (sections[0] if sections else "").partition("\n")
    if re.sub(r" \(.*\)$", "", heading.strip()) != title(version):
        raise SystemExit(f"CHANGELOG.md starts with “{heading}”: no release without the list of {title(version)}")
    if not re.search(r"^- \S", body, re.MULTILINE):
        raise SystemExit(f"CHANGELOG.md names no change of {title(version)}")
    return body.strip()


def number(version: str, tags: Iterable[str]) -> tuple[str, str]:
    """The next experimental version of ``version``, and the tag of the one before it."""
    tags = list(tags)
    if f"v{version}" in tags:
        raise SystemExit(f"{version} is released: give runtime.py the next version, and CHANGELOG.md its section")
    pattern = re.compile(re.escape(tag(version)) + r"\.dev(\d+)")
    last = max((int(found[1]) for each in tags if (found := pattern.fullmatch(each))), default=0)
    return f"{version}.dev{last + 1}", tag(f"{version}.dev{last}") if last else ""


def marked(body: str, before: str) -> str:
    """``body`` with a sign at each change that ``before``, the list of the last experimental one, did not have."""
    if not before:
        return body
    known = {" ".join(line.split()) for line in before.splitlines()}
    return "\n".join(
        f"- {NEW} {line[2:]}" if line.startswith("- ") and " ".join(line.split()) not in known else line
        for line in body.splitlines()
    )


def left_out(packs: Iterable[Path], systems: Iterable[str]) -> list[Path]:
    """The engines of ``packs`` that are for none of ``systems``: nobody has tested them with this version."""
    wanted = tuple(f"-{target}.zip" for system in systems for target in SYSTEMS[system][1])
    return [pack for pack in packs if not pack.name.endswith(wanted)]


def _listed(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def page(version: str, base: str, text: str, before: str, systems: Iterable[str]) -> str:
    """What stands on its page on GitHub. ``before``: CHANGELOG.md at the last experimental release, or ""."""
    asked = set(systems)
    has = [name for system, (name, _) in SYSTEMS.items() if system in asked]
    lacks = [name for system, (name, _) in SYSTEMS.items() if system not in asked]
    body = marked(changes(text, base), changes(before, base) if before else "")
    since = f" {NEW}: new since the last experimental version." if before else ""
    return "\n".join(
        [
            "⚠️ **Experimental: only for developers and testers, not to be used by other users.**",
            "",
            "- **Before you try it:** make a full backup, with your media: File → Export, all decks, as an Anki "
            "collection package (.colpkg) with media. An Anki profile of its own is safer still.",
            f"- **For {_listed(has)}.**" + (f" This time there is no version for {_listed(lacks)}." if lacks else ""),
            "- **Tested:** the checks, the unit tests, the installation, and every test that guards your notes, cards "
            f"and sound files, on {_listed(has)}. Not all the other tests have run.",
            "- **To go back:** install the last beta or release over it. Your notes and sounds stay as they are.",
            "",
            "Open the file with Anki to install it. It downloads the audio engine by itself.",
            "",
            f"## All changes since the last version{'' if not since else '.'}{since}",
            "",
            body,
            "",
        ]
    )


def guards() -> list[str]:
    """The scenario files that guard notes, cards and sound files."""
    lines = GUARDS.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def _changelog_at(ref: str) -> str:
    found = subprocess.run(
        ["git", "show", f"{ref}:CHANGELOG.md"], cwd=release.ROOT, capture_output=True, check=True
    ).stdout
    return found.decode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["version", "page", "changes", "only"])
    parser.add_argument("systems", nargs="*", choices=[*SYSTEMS, []], help="page, only: for whom it is")
    args = parser.parse_args()
    base = release.constant("VERSION")
    text = (release.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if args.what == "changes":
        print(changes(text, base))
        return
    if args.what == "only":
        for pack in left_out((release.ROOT / "dist").glob("snappy-engine-*.zip"), args.systems):
            print(f"left out: {pack.name}")
            pack.unlink()
        return
    version, last = number(base, release.git("tag", "--list").splitlines())
    if args.what == "version":
        changes(text, base)  # refuses at once, not after the tests
        print(version)
        return
    print(page(version, base, text, _changelog_at(last) if last else "", args.systems))


if __name__ == "__main__":
    main()
