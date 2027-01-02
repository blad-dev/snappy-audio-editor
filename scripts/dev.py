#!/usr/bin/env python3
"""The one task runner of Snappy Audio Editor (SPEC §10).

Run it with the Python of `.venv` (made by `setup`). Commands:

  setup              make .venv with the pinned dev tools and install ui/node_modules
  build-ffmpeg       build static FFmpeg 8.1.4 + LAME from pinned sources (Linux, macOS)
  build-praat        build static Praat 6.1.38 from parselmouth 0.4.7's sources (needs cmake)
  build-rnnoise      unpack the RNNoise 0.2 sources that the engine compiles
  build-litert       build static LiteRT 2.1.5 and fetch DPDFNet's model (needs cmake and git)
  build-sherpa       static sherpa-onnx 1.13.2 (Silero VAD, Spleeter) and the models, from the pinned release
  build              all of the above builds, the release engine and the UI bundles
  codegen            regenerate the contract types
  architecture       write docs/ARCHITECTURE.md, the modules and the diagrams, from the code; --check: is it up to date,
                     and does the code keep the rules of docs/architecture.toml
  acceptance         write docs/spec/ACCEPTANCE.md, all scenarios, from the tests; --check: is it up to date, and is
                     every promised one there (tests/e2e/promised.txt)
  check              ruff, pyright (for each system), tsc, eslint, clippy, rustfmt, codegen freshness, the architecture
  test               Python unit tests, cargo tests, vitest
  try                an Anki of its own (dist/try) with the add-on as it is now, to use by hand
  test-e2e           acceptance scenarios in real Anki (pytest args pass through)
  test-new COMMIT    the scenarios written or changed since then, ten times each
  preflight          before a push: static checks, unit tests, the packed add-on in a new Anki, an update,
                     and the scenarios that the changes reach, on each Anki; .githooks/pre-push asks for it
  perf               speed limits P1-P12 in real Anki; --slack N multiplies every limit
  speed              is the add-on slower than its last release? Both in turn on this computer
  readme-pictures    take the pictures of README.md again, into docs/images/
  screenshots        suite #7: pictures of the UI's states beside the approved ones; --approve takes them as approved
  diff               does any sound or graph differ from the last release's? Each difference needs the owner's yes in
                     tests/diff/changes.toml; --against v1.0.0, --clips, --cases
  elsewhere          does the Linux engine work in another distribution (--image fedora:latest, needs Docker) and on an
                     old processor (--cpu Nehalem, needs qemu-x86_64)?
  fuzz               suite #6 with cargo-fuzz: --seconds N for each target (needs `cargo install cargo-fuzz`)
  mutants            suite #13: mutation tests: python (mutmut), ui (Stryker), rust (cargo-mutants), or all of them
  pack-engine        dist/snappy-engine-<version>-<target>.zip from the release engine, with every license (SPEC §7)
  pack-addon         dist/*.ankiaddon; the engine packs it downloads are those in dist/ or, with --lock, another file's
  release-version    the tag a release of this code has; --engine: that of its engine
  outdated           newer fix releases of the C libraries that open the users' files (weekly on GitHub)
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
ENGINE = ROOT / "engine"
DIST = ROOT / "dist"
WINDOWS = sys.platform == "win32"


def run(*args: str | Path, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(str(a) for a in args), flush=True)
    result = subprocess.run([str(a) for a in args], cwd=cwd, env=env, check=False)
    if result.returncode:
        raise SystemExit(result.returncode)


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


def node_tool(package: str, script: str) -> list[str]:
    path = UI / "node_modules" / package / script
    if not path.exists():
        raise SystemExit(f"{path} is missing: run `scripts/dev.py setup`")
    return ["node", str(path)]


def anki_python() -> str:
    """The Python with Anki for e2e and perf: SNAPPY_ANKI_PYTHON, .venv-tests/venv, or this one."""
    override = os.environ.get("SNAPPY_ANKI_PYTHON")
    if override:
        return override
    local = venv_python(ROOT / ".venv-tests" / "venv")
    return str(local) if local.exists() else sys.executable


def setup(_: argparse.Namespace) -> None:
    run("git", "config", "core.hooksPath", ".githooks")  # no push that `preflight` has not found good
    venv = ROOT / ".venv"
    if not venv_python(venv).exists():
        if shutil.which("uv"):
            run("uv", "venv", "-q", venv, "--python", "3.13")
        else:
            run(sys.executable, "-m", "venv", venv)
    if shutil.which("uv"):
        run("uv", "pip", "install", "-q", "--python", venv_python(venv), "-r", "requirements-dev.txt")
    else:
        run(venv_python(venv), "-m", "pip", "install", "-q", "-r", "requirements-dev.txt")
    npm = shutil.which("npm") or "npm"
    run(npm, "ci", "--no-audit", "--no-fund", cwd=UI)


def build_ffmpeg(_: argparse.Namespace) -> None:
    run("bash", ENGINE / "third_party" / "build_ffmpeg.sh")


def build_praat(_: argparse.Namespace) -> None:
    run("bash", ENGINE / "third_party" / "build_praat.sh")


def build_rnnoise(_: argparse.Namespace) -> None:
    run("bash", ENGINE / "third_party" / "build_rnnoise.sh")


def build_litert(_: argparse.Namespace) -> None:
    run("bash", ENGINE / "third_party" / "build_litert.sh")


def build_sherpa(_: argparse.Namespace) -> None:
    run("bash", ENGINE / "third_party" / "build_sherpa.sh")


def build(args: argparse.Namespace) -> None:
    build_ffmpeg(args)
    build_praat(args)
    build_rnnoise(args)
    build_litert(args)
    build_sherpa(args)
    run("cargo", "build", "--release", "--locked", "-p", "snappy-engine", cwd=ENGINE)
    node_tool("esbuild", "package.json")
    run("node", "build.mjs", cwd=UI)


def codegen(_: argparse.Namespace) -> None:
    run(sys.executable, "contracts/codegen.py")


def architecture(args: argparse.Namespace) -> None:
    import architecture

    if wrong := architecture.main(only_check=args.check):
        raise SystemExit("\n".join(["The architecture (docs/architecture.toml says the rules):", *wrong]))


def acceptance(args: argparse.Namespace) -> None:
    import acceptance

    if wrong := acceptance.main(only_check=args.check):
        raise SystemExit("\n".join(["The scenarios:", *wrong]))


def settings_table(args: argparse.Namespace) -> None:
    from settings_table import main

    raise SystemExit(main(args.check))


def check(args: argparse.Namespace) -> None:
    run(sys.executable, "-m", "ruff", "check", ".")
    run(sys.executable, "-m", "ruff", "format", "--check", ".")
    for system in ("Linux", "Windows", "Darwin"):  # each has functions that the others lack, such as os.getuid
        run(*node_tool("pyright", "index.js"), "--pythonpath", sys.executable, "--pythonplatform", system)
    run(sys.executable, "contracts/codegen.py", "--check")
    architecture(argparse.Namespace(check=True))
    acceptance(argparse.Namespace(check=True))
    run(*node_tool("typescript", "bin/tsc"), "--noEmit", cwd=UI)
    run(*node_tool("eslint", "bin/eslint.js"), ".", cwd=UI)
    run("cargo", "fmt", "--all", "--check", cwd=ENGINE)
    if not args.no_rust_build:
        run("cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings", cwd=ENGINE)


def test(args: argparse.Namespace) -> None:
    run(sys.executable, "-m", "pytest", "-q", "tests/unit")
    ffmpeg = next((ENGINE / "third_party/build").glob("*/prefix/bin/ffmpeg*"), None)  # some of the tests want it
    found = {"SAE_E2E_FFMPEG": str(ffmpeg)} if ffmpeg else {}
    run(*node_tool("vitest", "vitest.mjs"), "run", cwd=UI, env={**found, **os.environ})
    if not args.no_rust_build:
        run("cargo", "test", "--locked", "-q", cwd=ENGINE)


def _anki_env(desktop: bool) -> dict[str, str]:
    """Offscreen by default, so no windows open; --desktop lets Anki choose, as for users."""
    env = dict(os.environ)
    if not desktop:
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
    return env


def _gc_flag(env: dict[str, str]) -> str:
    """The long day has the pages free what nobody uses before it looks at their memory (tests/e2e/long_day.py)."""
    return "--js-flags=--expose-gc" if "SNAPPY_LONG_DAY_MINUTES" in env else ""


def _offscreen_env(desktop: bool) -> dict[str, str]:
    env = _anki_env(desktop)
    if env.get("QT_QPA_PLATFORM") == "offscreen":
        # Offscreen Qt keeps losing Chromium's GL contexts, and real <audio> playback then crashes the in-process
        # GPU thread now and then (SIGSEGV in Chrome_InProcGpuThread, about 1 run in 3). Users have a real platform.
        env["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(
            filter(None, [env.get("QTWEBENGINE_CHROMIUM_FLAGS"), "--disable-gpu", _gc_flag(env)])
        )
    return _unheard(env)


SILENT = "snappy_tests"


def _unheard(env: dict[str, str]) -> dict[str, str]:
    """The tests really play their sounds, but on an output of their own that nobody hears: who works at the computer
    meanwhile is not disturbed. Only where PulseAudio or PipeWire runs; their own default output stays as it is."""
    pactl = shutil.which("pactl")
    if pactl is None or env.get("PULSE_SINK", SILENT) != SILENT:
        return env

    def ask(*args: str) -> str | None:
        found = subprocess.run([pactl, *args], capture_output=True, text=True, check=False)
        return found.stdout.strip() if found.returncode == 0 else None

    sinks, usual = ask("list", "short", "sinks"), ask("get-default-sink")
    if sinks is None:
        return env  # no sound server, as on GitHub's machines
    if SILENT not in sinks:
        name = "sink_properties=device.description=Snappy-tests-silent"
        if ask("load-module", "module-null-sink", f"sink_name={SILENT}", name) is None:
            return env
        if usual and ask("get-default-sink") != usual:
            ask("set-default-sink", usual)
    return {**env, "PULSE_SINK": SILENT}


def test_e2e(args: argparse.Namespace) -> None:
    env = _offscreen_env(args.desktop)
    try:
        run(
            anki_python(),
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            *([] if any(part.startswith("tests/") for part in args.rest) else ["tests/e2e"]),
            *args.rest,
            env=env,
        )
    except (SystemExit, subprocess.CalledProcessError):
        if (
            "CI" in env and "SNAPPY_LONG_DAY_MINUTES" not in env
        ):  # the run stays red, but says whether the test fails always, sometimes, or did so once
            import repeat_tests

            repeat_tests.again(
                repeat_tests.failed(), 10, [anki_python()], env, options=repeat_tests.slowness(args.rest)
            )
        raise


def test_new(args: argparse.Namespace) -> None:
    """What was written or changed since a commit runs many times: a test that fails now and then is found at once."""
    import repeat_tests

    wanted = repeat_tests.changed_since(args.since)
    print(f"{len(wanted)} new or changed scenarios since {args.since}")
    wanted = repeat_tests.share(wanted, args.part)
    if wanted and not repeat_tests.again(wanted, args.times, [anki_python()], _offscreen_env(args.desktop)):
        raise SystemExit(1)


def preflight(_: argparse.Namespace) -> None:
    import preflight

    others = [venv_python(ROOT / ".venv-tests" / name) for name in ("2509", "beta")]  # the oldest and the next
    if not preflight.main([anki_python()], _offscreen_env(False), this_target(), others):
        raise SystemExit(1)


def github_runs(args: argparse.Namespace) -> None:
    """How the commit's runs on GitHub stand: each cause once, what is new in full."""
    import runs

    raise SystemExit(runs.main(args.commit, args.wait, args.all))


def test_one(args: argparse.Namespace) -> None:
    """One scenario many times, here or on another system (.github/workflows/one.yml)."""
    import repeat_tests

    tests = repeat_tests.named(args.test)
    if not tests:
        raise SystemExit(f"no scenario is called {args.test}")
    env = _offscreen_env(args.desktop)
    slow = [] if args.slow is None else ["--slow", str(args.slow)]
    if not repeat_tests.again(tests, args.times, [anki_python()], env, args.minutes, slow):
        raise SystemExit(1)


def test_full_disk(args: argparse.Namespace) -> None:
    """Anki with all it has on a small disk of its own, which the scenario fills (Linux)."""
    if sys.platform != "linux":
        raise SystemExit("only Linux has such a disk")
    env = _offscreen_env(False)
    with tempfile.TemporaryDirectory(prefix="snappy-disk-") as folder:
        mount = f"mount -t tmpfs -o size=200m,mode=777 snappy {folder}"
        tests = [anki_python(), "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/e2e/test_full_disk.py"]
        tests += [f"--basetemp={folder}/run", *args.rest]
        if "GITHUB_ACTIONS" in os.environ:  # its Ubuntu lets nobody mount in a namespace of their own
            run("sudo", *mount.split())
            try:
                run(*tests, env=env)
            finally:
                run("sudo", "umount", "--lazy", folder)
        else:  # seen by nobody else, and gone with its last process
            as_user = f"exec unshare --map-user={os.getuid()} --map-group={os.getgid()}"
            run("unshare", "-rm", "sh", "-c", f'{mount} && {as_user} "$@"', "sh", *tests, env=env)


def perf(args: argparse.Namespace) -> None:
    env = _offscreen_env(args.desktop)
    env["SNAPPY_PERF_SLACK"] = str(args.slack)
    run(anki_python(), "-m", "pytest", "-q", "-p", "no:randomly", "tests/perf", *args.rest, env=env)


def speed(args: argparse.Namespace) -> None:
    """Against the last release, on the same computer (each night on every system, .github/workflows/one.yml)."""
    import speed

    if speed.main(anki_python(), _offscreen_env(args.desktop), this_target(), args.rounds):
        raise SystemExit(1)


def screenshots(args: argparse.Namespace) -> None:
    env = dict(os.environ) | {"SNAPPY_APPROVE": "1" if args.approve else ""}
    options = ("-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:cacheprovider", "-W", "ignore")
    run(anki_python(), *options, "tests/screenshots", *args.rest, env=env)


def readme_pictures(args: argparse.Namespace) -> None:
    options = ("-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:cacheprovider", "-W", "ignore")
    run(anki_python(), *options, "tests/readme/readme_pictures.py", *args.rest, env=_anki_env(False))


def diff(args: argparse.Namespace) -> None:
    import differences

    raise SystemExit(differences.main(this_target(), args.against, args.clips, args.cases))


def elsewhere(args: argparse.Namespace) -> None:
    import elsewhere

    raise SystemExit(elsewhere.main(args.image, args.cpu))


def versions(args: argparse.Namespace) -> None:
    """Anki, Python, Qt and Chromium: writes the derived ones, and tells where another stands than in its source."""
    from versions import main

    ankis = [str(venv_python(ROOT / ".venv-tests" / name)) for name in ("2509", "venv", "beta")]
    raise SystemExit(main(ankis, args.check))


def changed(args: argparse.Namespace) -> None:
    """Settings, texts, stored data, libraries and pictures beside the last release: what nobody explained stops it."""
    from changed import main

    raise SystemExit(main(args.against))


FUZZ_EXTENSIONS = ("mp3", "wav", "ogg", "opus", "flac", "m4a", "webm", "mp4")  # as in fuzz_targets/media.rs
FUZZ_SEEDS = {
    "protocol": [
        b'{"id":1,"method":"probe","params":{"path":"a.mp3"},"lane":"background","key":"1:0"}',
        b'{"id":2,"method":"render","params":{"source":"a.mp3","output_dir":"b","output_stem":"c","format":"source",'
        b'"steps":[{"op":"speed","factor":1.5},{"op":"volume","db":3}]}}',
        b'{"control":"cancel","id":2}',
        b'{"control":"shutdown"}',
    ]
}


def fuzz(args: argparse.Namespace) -> None:
    clips = [
        path
        for path in sorted((ROOT / "tests" / "e2e" / "fixtures" / "audio").iterdir())
        if path.suffix[1:] in FUZZ_EXTENSIONS
    ]
    seeds = FUZZ_SEEDS | {
        "media": [bytes([FUZZ_EXTENSIONS.index(clip.suffix[1:])]) + clip.read_bytes()[: 1 << 16] for clip in clips]
    }
    # cargo-fuzz asks for nightly's flags; the pinned compiler takes them too.
    env = {**os.environ, "RUSTC_BOOTSTRAP": "1"}
    for target, files in seeds.items():
        corpus = ENGINE / "fuzz" / "corpus" / target
        corpus.mkdir(parents=True, exist_ok=True)
        for number, data in enumerate(files):
            (corpus / f"seed{number}").write_bytes(data)
        limits = (f"-max_total_time={args.seconds}", "-timeout=30", "-rss_limit_mb=4096", "-max_len=70000")
        run("cargo", "fuzz", "run", target, "--", *limits, "-print_final_stats=1", cwd=ENGINE, env=env)


def mutants(args: argparse.Namespace) -> None:
    import mutants

    mutants.main([args.part] if args.part else ["python", "ui", "rust"], args.jobs, args.package or [])


def try_out(args: argparse.Namespace) -> None:
    import try_out

    try_out.main(anki_python(), this_target(), args.fresh, args.packed)


def this_target() -> str:
    system = {"darwin": "darwin", "win32": "win32"}.get(sys.platform, "linux")
    machine = {"arm64": "aarch64", "amd64": "x86_64"}.get(platform.machine().lower(), platform.machine().lower())
    return f"{machine}-{system}"


def pack_engine(_: argparse.Namespace) -> None:
    import release

    binary = ENGINE / "target" / "release" / ("snappy-engine.exe" if WINDOWS else "snappy-engine")
    print(release.pack_engine(binary, this_target(), DIST))


def release_version(args: argparse.Namespace) -> None:
    import release

    print(f"engine-v{release.constant('ENGINE_VERSION')}" if args.engine else f"v{release.constant('VERSION')}")


def pack_addon(args: argparse.Namespace) -> None:
    import release

    engine_lock = args.lock
    if engine_lock is None:
        engine_lock = DIST / "engine.lock.json"
        packs = list(DIST.glob(f"snappy-engine-{release.constant('ENGINE_VERSION')}-*.zip"))
        engine_lock.write_text(release.lock(packs, args.experimental), encoding="utf-8")
    made = release.pack_addon(engine_lock, DIST, args.tag, args.experimental)
    print(made, made.stat().st_size, "bytes")


def outdated(_args: argparse.Namespace) -> None:
    import outdated as libraries

    if behind := libraries.check():
        raise SystemExit("\n".join(["Newer releases, perhaps with fixes for broken files:", *behind]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, func in [
        ("setup", setup),
        ("build-ffmpeg", build_ffmpeg),
        ("build-praat", build_praat),
        ("build-rnnoise", build_rnnoise),
        ("build-litert", build_litert),
        ("build-sherpa", build_sherpa),
        ("build", build),
        ("codegen", codegen),
        ("pack-engine", pack_engine),
        ("preflight", preflight),
        ("outdated", outdated),
    ]:
        commands.add_parser(name).set_defaults(func=func)
    for name, func in (
        ("architecture", architecture),
        ("acceptance", acceptance),
        ("versions", versions),
        ("settings-table", settings_table),
    ):
        sub = commands.add_parser(name)
        sub.add_argument("--check", action="store_true")
        sub.set_defaults(func=func)
    sub = commands.add_parser("changed")
    sub.add_argument("--against", default="", metavar="TAG", help="an older release")
    sub.set_defaults(func=changed)
    sub = commands.add_parser("diff")
    sub.add_argument("--against", default="", help="a tag, as v1.0.0; else the last release")
    sub.add_argument("--clips", default="*", help="only these, as noisy*")
    sub.add_argument("--cases", default="*", help="only these, as denoise_*")
    sub.set_defaults(func=diff)
    sub = commands.add_parser("elsewhere")
    place = sub.add_mutually_exclusive_group(required=True)
    place.add_argument("--image", default="", help="a container, as fedora:latest")
    place.add_argument("--cpu", default="", help="a processor as QEMU calls it, as Nehalem")
    sub.set_defaults(func=elsewhere)
    sub = commands.add_parser("fuzz")
    sub.add_argument("--seconds", type=int, default=600)
    sub.set_defaults(func=fuzz)
    sub = commands.add_parser("mutants")
    sub.add_argument("part", nargs="?", choices=["python", "ui", "rust"])
    sub.add_argument("--jobs", type=int, default=2)
    sub.add_argument("--package", action="append", help="rust: only this crate, e.g. snappy-ops")
    sub.set_defaults(func=mutants)
    for name, func in [("check", check), ("test", test)]:
        sub = commands.add_parser(name)
        sub.add_argument("--no-rust-build", action="store_true", help="skip cargo (no FFmpeg build on this OS yet)")
        sub.set_defaults(func=func)
    sub = commands.add_parser("pack-addon")
    sub.add_argument("--lock", type=Path, help="the engine.lock.json to put in, when dist/ has no packs of its own")
    sub.add_argument("--tag", default="", help="what is being released: must be the version the code has")
    sub.add_argument("--experimental", default="", metavar="VERSION", help="for testers (scripts/experimental.py)")
    sub.set_defaults(func=pack_addon)
    sub = commands.add_parser("release-version")
    sub.add_argument("--engine", action="store_true")
    sub.set_defaults(func=release_version)
    sub = commands.add_parser("test-e2e")
    sub.add_argument("--desktop", action="store_true", help="real windows on this display, not offscreen")
    sub.add_argument("rest", nargs=argparse.REMAINDER)
    sub.set_defaults(func=test_e2e)
    sub = commands.add_parser("test-full-disk")
    sub.add_argument("rest", nargs=argparse.REMAINDER)
    sub.set_defaults(func=test_full_disk)
    sub = commands.add_parser("test-new")
    sub.add_argument("since", help="the commit before the changes")
    sub.add_argument("--part", default="1/1", help="only this part of them, as 1/2")
    sub.add_argument("--times", type=int, default=10)
    sub.add_argument("--desktop", action="store_true", help="real windows on this display, not offscreen")
    sub.set_defaults(func=test_new)
    sub = commands.add_parser("test-one")
    sub.add_argument("test", help='its name, as "test_x[new-a]"')
    sub.add_argument("--times", type=int, default=10)
    sub.add_argument("--minutes", type=int, default=15, help="at most")
    sub.add_argument("--slow", type=int, metavar="SEED", help="on a slow computer (tests/e2e/slow.py)")
    sub.add_argument("--desktop", action="store_true", help="real windows on this display, not offscreen")
    sub.set_defaults(func=test_one)
    sub = commands.add_parser("runs")
    sub.add_argument("commit", nargs="?", default="HEAD")
    sub.add_argument(
        "--wait", type=float, default=0, metavar="MINUTES", help="at most, until a job is red or all have ended"
    )
    sub.add_argument("--all", action="store_true", help="with --wait: until all have ended, though one is red")
    sub.set_defaults(func=github_runs)
    sub = commands.add_parser("perf")
    sub.add_argument("--slack", type=float, default=1.0, help="multiply every limit (CI uses 3)")
    sub.add_argument("--desktop", action="store_true", help="real windows on this display, not offscreen")
    sub.add_argument("rest", nargs=argparse.REMAINDER)
    sub.set_defaults(func=perf)
    sub = commands.add_parser("speed")
    sub.add_argument(
        "--rounds", type=int, default=3, help="so often each is measured; twice as often if one seems slower"
    )
    sub.add_argument("--desktop", action="store_true", help="real windows on this display, not offscreen")
    sub.set_defaults(func=speed)
    sub = commands.add_parser("try")
    sub.add_argument("--fresh", action="store_true", help="forget the last one's profile, notes and settings")
    sub.add_argument("--packed", type=Path, metavar="FOLDER", help="the release that GitHub packed")
    sub.set_defaults(func=try_out)
    sub = commands.add_parser("readme-pictures")
    sub.add_argument("rest", nargs=argparse.REMAINDER)
    sub.set_defaults(func=readme_pictures)
    sub = commands.add_parser("screenshots")
    sub.add_argument("--approve", action="store_true", help="the pictures as they are now become the approved ones")
    sub.add_argument("rest", nargs=argparse.REMAINDER)
    sub.set_defaults(func=screenshots)
    args, unknown = parser.parse_known_args()
    if unknown and not hasattr(args, "rest"):
        parser.error("unrecognized arguments: " + " ".join(unknown))
    if hasattr(args, "rest"):
        args.rest = unknown + args.rest
    import limits

    limits.enter(args.command)
    with limits.watched(" ".join(sys.argv[1:])):
        args.func(args)


if __name__ == "__main__":
    main()
