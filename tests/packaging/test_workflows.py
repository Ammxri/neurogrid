"""Structure of the GitHub workflows (TECH-05, TECH-08, NG-N01, NG-N04, CON-02, V-01, D-07, D-09, D-10 g).

The workflows have not run yet (no repository URL, D-09); these tests pin what can be checked without GitHub:
triggers, pinned actions, permissions, the jobs and the commands they run, and that no job uploads datasets.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import importlib.util
import inspect
import io
import itertools
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, NoReturn
from unittest import mock

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
WORKFLOWS = ROOT / ".github" / "workflows"
NAMES = (
    "ci",
    "offline",
    "corpus",
    "docs",
    "release",
    "publish-pypi",
    "mirror-gitee",
    "ci-integration",
    "research",
    "perf",
)
PINS = {
    "actions/checkout": "3d3c42e5aac5ba805825da76410c181273ba90b1",  # v7.0.1
    "astral-sh/setup-uv": "07a047e608db84b3d8c06cd9a7c7dcc9c355c18e",  # v10.3.2
    "actions/upload-artifact": "cf430e030ddbb5b0abf93d22962f4752f3646cd9",  # v7.0.2
    "actions/download-artifact": "9000827ccba6bdab643e8b6fd33ac0654aef8333",  # v8.0.2
    "actions/cache": "55cc8345863c7cc4c66a329aec7e433d2d1c52a9",  # v6.1.0
    "sigstore/cosign-installer": "6f9f17788090df1f26f669e9d70d6ae9567deba6",  # v4.1.2
    "pypa/gh-action-pypi-publish": "7245906fb61fa33a13554f9d5fb856fe61758086",  # v1.14.3 (commit of the tag)
}


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # YAML 1.1 reads the key `on` as true
    return data


def _text(name: str) -> str:
    return (WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8")


def _steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = job.get("steps", [])
    return steps


def _runs(job: dict[str, Any]) -> str:
    return "\n".join(str(step.get("run", "")) for step in _steps(job))


def _all_jobs() -> list[tuple[str, str, dict[str, Any]]]:
    return [(name, job_id, job) for name in NAMES for job_id, job in _load(name)["jobs"].items()]


def test_exactly_the_planned_workflows_exist() -> None:
    assert sorted(p.stem for p in WORKFLOWS.glob("*.yml")) == sorted(NAMES)
    assert not list(WORKFLOWS.glob("*.yaml"))


def test_every_action_is_pinned_to_a_reviewed_commit() -> None:
    for name in NAMES:
        for line in _text(name).splitlines():
            match = re.search(r"uses:\s*(\S+)", line)
            if not match:
                continue
            target = match.group(1)
            if target.startswith("./.github/workflows/"):
                assert (ROOT / target).is_file(), target
                continue
            if target == "./":  # the action of this repository (action.yml), run by ci-integration only
                assert name == "ci-integration" and (ROOT / "action.yml").is_file(), (name, line)
                continue
            action, _, ref = target.partition("@")
            assert re.fullmatch(r"[0-9a-f]{40}", ref), (name, line)
            assert PINS.get(action) == ref, (name, action, ref)
            assert re.search(r"# v\d+\.\d+\.\d+", line), (name, line)  # the tag stays readable


def test_permissions_are_least_privilege() -> None:
    writers = {}
    for name in NAMES:
        assert _load(name)["permissions"] == {"contents": "read"}, name
    for name, job_id, job in _all_jobs():
        permissions = job.get("permissions", {})
        for scope, level in permissions.items():
            if level == "write":
                writers[(name, job_id, scope)] = True
    assert set(writers) == {
        ("release", "build", "id-token"),
        ("release", "draft", "contents"),
        ("publish-pypi", "publish", "id-token"),
    }


def test_every_job_has_a_timeout_and_no_risky_trigger() -> None:
    for name, job_id, job in _all_jobs():
        if "uses" in job:  # a reusable workflow call has its own timeouts
            continue
        assert isinstance(job.get("timeout-minutes"), int), (name, job_id)
    for name in NAMES:
        assert "pull_request_target" not in _load(name)["on"], name
        assert "pull_request_target" not in _text(name)


def test_no_secret_or_event_text_is_expanded_inside_a_script() -> None:
    for name, job_id, job in _all_jobs():
        for step in _steps(job):
            run = str(step.get("run", ""))
            assert "secrets." not in run and "github.event" not in run, (name, job_id, run[:80])
            assert "github.head_ref" not in run
    secrets = {(name, s) for name in NAMES for s in re.findall(r"secrets\.([A-Z0-9_]+)", _text(name))}
    assert secrets == {("mirror-gitee", "GITEE_SSH_KEY")}


def test_no_job_uploads_datasets_or_local_files() -> None:
    for name, job_id, job in _all_jobs():
        for step in _steps(job):
            if "upload-artifact" not in str(step.get("uses", "")):
                continue
            path = str(step["with"]["path"])
            assert ".local" not in path and "tests/fixtures" not in path and "corpus" not in path, (
                name,
                path,
            )
            assert isinstance(step["with"].get("retention-days"), int), (name, job_id)


def test_scripts_and_tools_called_by_the_workflows_exist() -> None:
    for name in NAMES:
        text = _text(name)
        for script in re.findall(r"packaging/ci/[A-Za-z0-9_.-]+", text):
            assert (ROOT / script).is_file(), (name, script)
        for tool in set(re.findall(r"tools/([A-Za-z0-9_]+\.py)", text)):
            assert (TOOLS / tool).is_file(), (name, tool)


# A call of a repository tool: tools/<name>.py (also "$root/tools/..." or tools\<name>.py in PowerShell). Its
# arguments are the words up to a pipe, a separator, a redirection or the end of the line; in bash also up to
# the ")" that closes a command substitution (PowerShell lists its arguments after the closing parenthesis).
TOOL_CALL = {
    "sh": re.compile(r"tools[/\\]([A-Za-z0-9_]+\.py)\b([^|;&>)\n]*)"),
    "ps1": re.compile(r"tools[/\\]([A-Za-z0-9_]+\.py)\b([^|;&>\n]*)"),
}
OPTION = re.compile(r"--[a-z][a-z0-9-]*")
# Every --word of a call's argument text as a plain scan finds it, quoted or not. Each one must be an option
# word of the call (_hidden_options), so a word split that joins an option into a longer word can never take
# it out of the check.
PLAIN_OPTION = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
# A bash word: quoted parts and unquoted characters together.
SH_WORD = re.compile(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+""")
CALLERS = [
    *sorted((ROOT / "packaging" / "ci").glob("*.sh")),
    *sorted((ROOT / "packaging" / "ci").glob("*.ps1")),
    ROOT / "packaging" / "install.sh",
    ROOT / "packaging" / "install.ps1",
]
_MODULES = itertools.count()


def _words(arguments: str, kind: str) -> list[str]:
    """The argument words of a call without their quotes; PowerShell passes an argument array, whose words
    are separated by commas and parentheses. In bash the argument text starts right after the tool's path, so
    a quote there closes a quoted path ("$root/tools/x.py") and is dropped: paired with the next opening quote
    it would make every option up to that quote part of one word."""
    if kind == "ps1":
        parts = re.split(r"[\s,()]+", arguments)
    else:
        parts = SH_WORD.findall(arguments[1:] if arguments[:1] in ('"', "'") else arguments)
    return [word for word in (part.replace('"', "").replace("'", "") for part in parts) if word]


def _call_arguments(text: str, kind: str = "sh") -> list[tuple[str, str]]:
    """(tool file name, argument text) of every tool call in shell text; comment lines are left out and bash
    line continuations joined."""
    calls = []
    for line in re.sub(r"\\\n\s*", " ", text).splitlines():
        if line.lstrip().startswith("#"):
            continue
        calls += [(match.group(1), match.group(2)) for match in TOOL_CALL[kind].finditer(line)]
    return calls


def _tool_calls(text: str, kind: str = "sh") -> list[tuple[str, list[str]]]:
    """(tool file name, argument words) of every tool call in shell text."""
    return [(name, _words(arguments, kind)) for name, arguments in _call_arguments(text, kind)]


def _hidden_options(arguments: str, kind: str) -> list[str]:
    """The --words of a call's argument text that are no option word of the call: the word split joined them
    into a longer word, so the check would not see them."""
    return sorted(set(PLAIN_OPTION.findall(arguments)) - _options(_words(arguments, kind)))


def _options(words: list[str]) -> set[str]:
    return {word.partition("=")[0] for word in words if OPTION.fullmatch(word.partition("=")[0])}


class _Parsed(BaseException):
    """Stops a tool's main() where it parses its arguments and carries the parser it built (a BaseException,
    so that the tool's own `except SystemExit` or `except Exception` lets it through)."""

    def __init__(self, parser: argparse.ArgumentParser) -> None:
        super().__init__(parser.prog)
        self.parser = parser


@functools.cache
def _parser_of(tool: Path) -> argparse.ArgumentParser | None:
    """The real argparse parser of a tool, exactly as its main() builds it: main() runs until it parses and is
    stopped there, so the tool does nothing. None for a tool that reads sys.argv without argparse."""
    if "argparse" not in tool.read_text(encoding="utf-8"):
        return None
    name = f"_workflow_tool_{next(_MODULES)}_{tool.stem}"
    spec = importlib.util.spec_from_file_location(name, tool)
    assert spec is not None and spec.loader is not None, tool
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)

    def stop(self: argparse.ArgumentParser, *args: object, **kwargs: object) -> NoReturn:
        raise _Parsed(self)

    main = module.main
    with (
        mock.patch.object(argparse.ArgumentParser, "parse_args", stop),
        mock.patch.object(argparse.ArgumentParser, "parse_known_args", stop),
        contextlib.redirect_stdout(io.StringIO()),
        contextlib.redirect_stderr(io.StringIO()),
    ):
        try:
            if inspect.signature(main).parameters:
                main([])
            else:
                main()
        except _Parsed as parsed:
            return parsed.parser
    raise AssertionError(f"{tool.name}: main() returned without parsing its arguments")


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _positionals(parser: argparse.ArgumentParser) -> list[argparse.Action]:
    return [
        action
        for action in parser._actions
        if not action.option_strings and not isinstance(action, argparse._SubParsersAction)
    ]


def _defined_options(parser: argparse.ArgumentParser) -> set[str]:
    """Every option of the parser and of its subcommands."""
    found = set(parser._option_string_actions)
    for sub in _subcommands(parser).values():
        found |= _defined_options(sub)
    return found


def _literal(word: str) -> bool:
    """A fixed word: no variable, expression, substitution or pattern of the calling shell or workflow."""
    return not re.search(r"[$%*?`{}()\[\]]", word)


def _call_problems(name: str, parser: argparse.ArgumentParser | None, words: list[str]) -> list[str]:
    """What the tool's own parser rejects in a call: an unknown option (also one that only another subcommand
    has, or one given before the subcommand), an unknown subcommand, and a fixed value outside the choices of
    an option or a positional argument. Values from variables are not judged, and words beyond the positional
    arguments are left alone (the tool's path can also be named by cp or in a for list)."""
    if parser is None:
        return [f"{name} takes no options: {option}" for option in sorted(_options(words))]
    problems = []
    subcommands = _subcommands(parser)
    parsers, positionals = [parser], _positionals(parser)

    def check_choice(action: argparse.Action, value: str, what: str) -> None:
        if action.choices is not None and _literal(value) and value not in action.choices:
            problems.append(f"{name}: {what} {value!r} is not one of {sorted(action.choices)}")

    index = 0
    while index < len(words):
        word = words[index]
        index += 1
        option, equals, value = word.partition("=")
        if OPTION.fullmatch(option):
            known = [p._option_string_actions[option] for p in parsers if option in p._option_string_actions]
            if not known:
                problems.append(f"{name}: unknown option {option}")
                continue
            action = known[0]
            if action.nargs == 0:
                continue
            if equals:
                check_choice(action, value, option)
                continue
            while index < len(words) and not words[index].startswith("-"):
                check_choice(action, words[index], option)
                index += 1
                if action.nargs not in ("+", "*"):
                    break
        elif subcommands:
            if not _literal(word):  # chosen at run time: the options of any subcommand
                parsers, positionals = list(subcommands.values()), []
            elif word in subcommands:
                parsers, positionals = [subcommands[word]], _positionals(subcommands[word])
            else:
                problems.append(f"{name}: unknown subcommand {word!r} (one of {sorted(subcommands)})")
                parsers, positionals = [], []
            subcommands = {}
        elif positionals:
            action = positionals[0]
            if action.nargs in (None, "?"):
                positionals = positionals[1:]
            check_choice(action, word, action.dest)
    return problems


def _command_texts() -> dict[str, tuple[str, str]]:
    texts = {f"{name}.yml/{job_id}": (_runs(job), "sh") for name, job_id, job in _all_jobs()}
    for path in CALLERS:
        texts[path.name] = (path.read_text(encoding="utf-8-sig"), path.suffix.lstrip("."))
    return texts


def test_every_option_passed_to_a_tool_exists() -> None:
    """A workflow, CI script or installer that passes a tool an option or subcommand the tool does not define
    fails on every run: release.yml once passed --release to tools/licenses.py, which no area defines
    (argparse exits 2). Every P5 area is merged, so every called tool must be in the tree, and each call is
    checked against the tool's own parser (_parser_of)."""
    checked = 0
    problems = []
    for where, (text, kind) in _command_texts().items():
        for name, arguments in _call_arguments(text, kind):
            hidden = _hidden_options(arguments, kind)
            problems += [f"{where}: {name}: option inside another word, not checked: {o}" for o in hidden]
            tool = TOOLS / name
            assert tool.is_file(), (where, name)
            words = _words(arguments, kind)
            problems += [f"{where}: {problem}" for problem in _call_problems(name, _parser_of(tool), words)]
            checked += 1
    assert problems == []
    assert checked >= 25, checked


def test_the_calls_handed_over_by_the_pdf_area_are_checked() -> None:
    """The pdf area's hand-over: the installers call tools/install_pdf_browser.py with --from-zip and
    --sha256, the offline workflow downloads the shell with --download-only --platform linux64|win64 --out.
    The check reads exactly these options of these calls, so renaming or removing one of them in the tool
    fails test_every_option_passed_to_a_tool_exists."""
    passed: dict[str, set[str]] = defaultdict(set)
    for where, (text, kind) in _command_texts().items():
        for name, words in _tool_calls(text, kind):
            if name == "install_pdf_browser.py":
                passed[where.partition("/")[0]] |= _options(words)
    assert passed["install.sh"] == passed["install.ps1"] == {"--from-zip", "--sha256"}
    assert passed["offline.yml"] == {"--download-only", "--platform", "--out"}
    shell = _parser_of(TOOLS / "install_pdf_browser.py")
    assert shell is not None and set().union(*passed.values()) <= _defined_options(shell)


def test_the_option_check_finds_an_unknown_option() -> None:
    # Split, so that the option scan of the documentation tests (tests/docs/test_notices.py), which also reads
    # this file, does not take the wrong call for a real one.
    wrong = "uv run --no-sync python tools/" + "licenses.py --release\n"
    assert _tool_calls(wrong) == [("licenses.py", ["--release"])]
    assert _call_problems("licenses.py", _parser_of(TOOLS / "licenses.py"), ["--release"]) == [
        "licenses.py: unknown option --release"
    ]
    text = (
        'uv run python tools/bundle.py build --platform "$p" \\\n  --wheel w --sign sigstore | tee log\n'
        "# python tools/bundle.py --commented-out\n"
        'packages="$(python3 "$root/tools/linux_pdf_packages.py" debian12)" --not-an-option-of-it\n'
    )
    assert _tool_calls(text) == [
        ("bundle.py", ["build", "--platform", "$p", "--wheel", "w", "--sign", "sigstore"]),
        ("linux_pdf_packages.py", ["debian12"]),
    ]
    powershell = (
        "Invoke-Native $python @('-I', (Join-Path $Prefix 'tools\\install_pdf_browser.py'), '--from-zip', $z)"
    )
    assert _tool_calls(powershell, "ps1") == [("install_pdf_browser.py", ["--from-zip", "$z"])]


def test_options_between_quoted_arguments_are_their_own_words() -> None:
    """A quoted tool path closes with a quote right after the file name; that quote must not pair with the
    next opening quote, or every option in between becomes part of one word and goes unchecked (install.sh
    passes --from-zip and --sha256 that way)."""
    # Split like the calls above, so that the documentation tests do not take these for real calls.
    quoted = 'x "$r/tools/' + 't.py" --a "$v" --b "$w"\n'
    assert _tool_calls(quoted) == [("t.py", ["--a", "$v", "--b", "$w"])]
    installer = (
        '    "$prefix/python/bin/python3.12" -I "$prefix/tools/'
        + 'install_pdf_browser.py" --from-zip "$pdf_zip" \\\n'
        + "      --sha256 \"$(printf '%s' \"$pdf_sha\" | tr 'A-F' 'a-f')\" \\\n"
        + '      || fail 2 "x" "y"\n'
    )
    ((name, words),) = _tool_calls(installer)
    assert name == "install_pdf_browser.py" and _options(words) == {"--from-zip", "--sha256"}
    shell = _parser_of(TOOLS / "install_pdf_browser.py")
    renamed = installer.replace("--from-zip", "--from-zipp").replace("--sha256", "--sha-typo")
    ((_, wrong),) = _tool_calls(renamed)
    assert _call_problems("install_pdf_browser.py", shell, wrong) == [
        "install_pdf_browser.py: unknown option --from-zipp",
        "install_pdf_browser.py: unknown option --sha-typo",
    ]
    for text in (quoted, installer, renamed):
        ((_, arguments),) = _call_arguments(text)
        assert _hidden_options(arguments, "sh") == []
    # the safety net: options that a split joins into a longer word are reported
    assert _hidden_options(' "--a "$v" --b"', "sh") == ["--a", "--b"]


@pytest.mark.parametrize(
    "words, problem",
    [
        (["build", "--platform", "$p", "--wheel", "w", "--sign", "sigstore", "--cache", "c"], None),
        (["verify", "--platform", "win_amd64", "x.zip"], "unknown option --platform"),  # only build has it
        (["--sign", "none", "build"], "unknown option --sign"),  # before the subcommand: the main parser's
        (["build", "--platform", "win32"], "--platform 'win32' is not one of ['linux_x86_64', 'win_amd64']"),
        (["build", "--sign=gpg"], "--sign 'gpg' is not one of ['none', 'sigstore']"),
        (["biuld", "--wheel", "w"], "unknown subcommand 'biuld'"),
        (["$command", "--wheel", "w"], None),  # chosen at run time: the options of any subcommand
        (["$command", "--release"], "unknown option --release"),
    ],
)
def test_the_check_reads_subcommands_and_choices_from_the_real_parser(words: list[str], problem: str) -> None:
    parser = _parser_of(TOOLS / "bundle.py")
    assert parser is not None and set(_subcommands(parser)) == {"build", "verify", "sizes", "lock"}
    found = _call_problems("bundle.py", parser, words)
    if problem is None:
        assert found == []
    else:
        assert any(problem in line for line in found), found


def test_the_check_reads_positional_choices_and_tools_without_argparse() -> None:
    corpus = _parser_of(TOOLS / "corpus.py")
    assert _call_problems("corpus.py", corpus, ["verify", "--workers", "2"]) == []
    assert _call_problems("corpus.py", corpus, ["fetchh"]) == [
        "corpus.py: command 'fetchh' is not one of ['fetch', 'lock', 'verify']"
    ]
    shell = _parser_of(TOOLS / "install_pdf_browser.py")
    assert _call_problems("install_pdf_browser.py", shell, ["--download-only", "--platform", "linux64"]) == []
    assert _call_problems("install_pdf_browser.py", shell, ["--platform", "linux32"]) == [
        "install_pdf_browser.py: --platform 'linux32' is not one of ['linux64', 'win64']"
    ]
    licenses = _parser_of(TOOLS / "licenses.py")
    assert _call_problems("licenses.py", licenses, ["--groups", "runtime", "docs"]) == []
    assert _call_problems("licenses.py", licenses, ["--groups", "runtime", "test", "--download"]) == [
        "licenses.py: --groups 'test' is not one of ['dev', 'docs', 'runtime']"
    ]
    assert _parser_of(TOOLS / "strace_check.py") is None  # reads sys.argv itself
    assert _call_problems("strace_check.py", None, ["evidence", "--verbose"]) == [
        "strace_check.py takes no options: --verbose"
    ]


def test_ci_matrix_and_gates() -> None:
    ci = _load("ci")
    assert set(ci["on"]) == {"push", "pull_request", "workflow_call"}
    assert ci["on"]["push"]["branches"] == ["dev", "main"] and ci["on"]["workflow_call"] is None
    # release.yml is the only caller: the tagged commit runs this whole workflow before a draft release
    assert [name for name in NAMES if "./.github/workflows/ci.yml" in _text(name)] == ["release"]
    # the comparison takes only the samples of the test job, not the bundles and evidence of a release run
    (download,) = [s for s in _steps(ci["jobs"]["compare"]) if "download-artifact" in str(s.get("uses", ""))]
    assert download["with"]["pattern"] == "results-*" and download["with"]["merge-multiple"] is True
    assert ci["concurrency"]["cancel-in-progress"] is True
    assert ci["env"]["NEUROGRID_REQUIRE_PDF"] == "1"
    matrix = ci["jobs"]["test"]["strategy"]["matrix"]
    assert {"windows-latest", "ubuntu-24.04"} <= set(matrix["os"]) and matrix["python"] == [
        "3.11",
        "3.12",
        "3.13",
    ]
    test = _runs(ci["jobs"]["test"])
    for command in (
        "uv sync --locked --no-build",
        "ruff check",
        "ruff format --check",
        "mypy --strict src/neurogrid/kernel",
        "mypy src/neurogrid tools",
        "pytest",
        "tools/coverage_gates.py",
        "tools/install_pdf_browser.py",
        "tools/linux_pdf_packages.py ubuntu24.04",
    ):
        assert command in test, command
    assert ci["jobs"]["powershell51"]["defaults"]["run"]["shell"] == "powershell"
    assert ci["jobs"]["pwsh"]["defaults"]["run"]["shell"] == "pwsh"
    for job in ("powershell51", "pwsh"):
        assert '--format "html,pdf"' in _runs(ci["jobs"][job])
    licences = _runs(ci["jobs"]["licenses"])
    assert "tools/licenses.py" in licences and "tools/scan_runtime_network.py" in licences
    assert "tools/check_commit_ids.py" in _runs(ci["jobs"]["traceability"])


def test_offline_workflow_runs_every_offline_proof() -> None:
    offline = _load("offline")
    assert set(offline["on"]) == {"push", "workflow_dispatch", "workflow_call"}
    # D-15: the repository is public and the bundle tests run on every push to dev and main (only dev is
    # pushed until G1, so a main-only trigger never ran them). A tag v* starts release.yml, which calls this
    # workflow with the signed bundles: a tag trigger here as well would run every clean room twice per tag.
    assert offline["on"]["push"] == {"branches": ["dev", "main"]}
    # Quick dev pushes do not pile up clean-room runs; a release run (tag ref) is never cancelled.
    assert offline["concurrency"] == {
        "group": "offline-${{ github.ref }}",
        "cancel-in-progress": "${{ github.event_name == 'push' && !startsWith(github.ref, 'refs/tags/') }}",
    }
    release = _load("release")
    assert release["on"]["push"] == {"tags": ["v*"]}
    assert release["jobs"]["test"]["uses"] == "./.github/workflows/offline.yml"
    callers = [name for name in NAMES if "./.github/workflows/offline.yml" in _text(name)]
    assert callers == ["release"]
    assert offline["on"]["workflow_call"]["inputs"]["artifact"]["default"] == ""
    jobs = offline["jobs"]
    assert set(jobs) == {
        "build",
        "offline-strace",
        "cleanroom-linux",
        "glibc-refusal",
        "pdf-debian12",
        "cleanroom-windows",
    }
    build = _runs(jobs["build"])
    assert (
        "tools/build_docs.py --site-dir site" in build and "for platform in win_amd64 linux_x86_64" in build
    )
    assert "tools/bundle.py build" in build and "--sign" not in build  # development bundles are unsigned
    # The real-bundle tests run here (marker bundle), among them the comparison of the Windows prefix limit
    # that the installation pages state with the built bundle: no other workflow runs them.
    assert "python -m pytest -m bundle -p no:cacheprovider tests/packaging/test_bundle_real.py" in build
    real = (ROOT / "tests" / "packaging" / "test_bundle_real.py").read_text(encoding="utf-8")
    assert "def test_documented_windows_prefix_limit_is_the_one_of_the_built_bundle(" in real
    callers = [name for name in NAMES if "pytest -m bundle" in _text(name)]
    assert callers == ["offline"]
    assert "offline_strace_linux.sh" in _runs(jobs["offline-strace"])
    images = [entry["image"] for entry in jobs["cleanroom-linux"]["strategy"]["matrix"]["include"]]
    assert images == ["debian:12-slim", "ubuntu:22.04", "ubuntu:24.04"]
    assert "--image ubuntu:18.04 --expect-refusal" in _runs(jobs["glibc-refusal"])
    assert "pdf_debian12.sh" in _runs(jobs["pdf-debian12"])
    assert "--download-only --platform linux64" in _runs(jobs["pdf-debian12"])
    shells = [entry["shell"] for entry in jobs["cleanroom-windows"]["strategy"]["matrix"]["include"]]
    assert shells == ["powershell", "pwsh"]
    windows = _runs(jobs["cleanroom-windows"])
    assert "cleanroom_windows.ps1" in windows and "-NoOsAudit" not in windows  # the CI run has the WFP audit
    for job_id, job in jobs.items():
        if job_id != "build":
            assert job["needs"] == "build" and "!cancelled()" in job["if"], job_id


def test_rebuild_guide_states_the_offline_trigger_of_the_workflow() -> None:
    """Review R10 follow-up: after the trigger moved to dev and main, docs/umsetzung/NACHBAU.md still said
    that offline.yml ran on main pushes only and listed that as a deviation from D-15. The guide's workflow
    list names the branches of the workflow's push trigger, and no sentence keeps the main-only claim."""
    guide = (ROOT / "docs" / "umsetzung" / "NACHBAU.md").read_text(encoding="utf-8")
    flat = " ".join(guide.split())
    (listed,) = re.findall(r"`offline\.yml` \(Push ([^,;)]+)[,;)]", flat)
    branches = _load("offline")["on"]["push"]["branches"]
    assert sorted(listed.replace(" ", "").split("/")) == sorted(branches), listed
    stale = (
        r"`offline\.yml` nur",
        r"nur bei Push auf `main`",
        r"nicht bei jedem Push auf `dev`",
        r"heute nicht so konfiguriert",
        r"Abweichung von D-15: die Bündel-Tests",
    )
    for pattern in stale:
        assert not re.search(pattern, flat), pattern


def test_offline_scripts_enforce_no_network_no_python_and_strace() -> None:
    linux = (ROOT / "packaging" / "ci" / "cleanroom_linux.sh").read_text(encoding="utf-8")
    assert "--network none" in linux and "--user 1000:1000" in linux
    inside = (ROOT / "packaging" / "ci" / "cleanroom_inside.sh").read_text(encoding="utf-8")
    assert "command -v python3" in inside and "trace=connect,sendto,sendmsg" in inside
    assert "--skip-signature-check" in inside
    for needle in (
        'prefix="$room/安装 目录/neurogrid"',
        'export TMPDIR="$room/tmp"',
        "temp-left.txt",
        "BUNDLE.json python/bin/python3.12 tools/install_pdf_browser.py",
        "max_relative_install_path",
    ):
        assert needle in inside, needle
    strace = (ROOT / "packaging" / "ci" / "offline_strace_linux.sh").read_text(encoding="utf-8")
    assert "FROM debian:12-slim" in strace and "tools/strace_check.py" in strace
    windows = (ROOT / "packaging" / "ci" / "cleanroom_windows.ps1").read_text(encoding="utf-8-sig")
    for needle in ("0CCE9226-69AE-11D9-BED3-505054503030", "New-NetFirewallRule", "Id = 5156, 5157",
                   "http://127.0.0.1:9", "System32\\tar.exe", "Join-Path $room '安装 目录'", "temp-left.txt",
                   "max_relative_install_path", "'BUNDLE.json', 'python\\python.exe'"):  # fmt: skip
        assert needle in windows, needle
    # Review R11: dead proxies (127.0.0.1:9) turn a phone-home of a proxy-honouring client into a loopback
    # connect that the evidence counts as allowed. The traced Linux runs and the audited Windows run set no
    # proxy variables, and both evaluations count a loopback connect to port 9 as a network attempt.
    assert "export HTTP_PROXY" not in inside
    assert "127.0.0.1:9" not in inside.replace("such as http://127.0.0.1:9", "")
    assert "unset HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY" in inside
    proxies = re.findall(r"^\s*(.*\$env:HTTP_PROXY = .*)$", windows, re.M)
    assert proxies == [
        "$env:HTTP_PROXY = $deadProxy; $env:HTTPS_PROXY = $deadProxy; $env:ALL_PROXY = $deadProxy; "
        "$env:NO_PROXY = ''"
    ]
    assert "    if ($NoOsAudit) {\n        $env:HTTP_PROXY = $deadProxy" in windows
    assert 'Remove-Item -LiteralPath "Env:$name"' in windows
    assert "-in @('127.0.0.1', '::1') -and [string]$data['DestPort'] -ne '9'" in windows
    # The prefix has exactly install.ps1's limit and one character more is refused before anything exists;
    # without a PDF browser the report writes nothing and names the installation's own installer (B2).
    for needle in (
        "$limit = 249 - [int]$info.max_relative_install_path",
        "'install-over-limit' @(2)",
        "if (Test-Path -LiteralPath $parent) { throw",
        "characters, limit $limit)",
        '$env:NEUROGRID_PDF_BROWSER_DIR = "$room\\pdf-browser-empty"',
        "'report-pdf-without-shell' @(2)",
        "(Join-Path $work 'report-no-shell')) { throw",
        # review R07: the runnable Command Prompt and PowerShell commands NeuroGrid prints (Pdf-Hint, checked
        # against kernel/pdf.py in tests/packaging/test_cleanroom_windows.py), read from the step's stderr
        "$hint = Pdf-Hint $prefix\n    if (-not ([System.IO.File]::ReadAllText((Join-Path $Evidence "
        "'report-pdf-without-shell.err.log'), $utf8)).Contains($hint)) {",
        "return 'Install it in Command Prompt with: ' + $commands[0] + '   or in PowerShell with: ' + "
        "$commands[1]",
    ):
        assert needle in windows, needle
    # the old form ('Install it with: <~ path> <~ path>') is printed on Windows no more
    assert "'Install it with: '" not in windows and "function Shown(" not in windows


def test_release_is_started_only_by_a_tag_and_creates_a_draft() -> None:
    release = _load("release")
    assert set(release["on"]) == {"push", "workflow_dispatch"} and release["on"]["push"] == {"tags": ["v*"]}
    build = release["jobs"]["build"]
    assert build["if"] == "startsWith(github.ref, 'refs/tags/v')" and build["environment"] == "release"
    commands = _runs(build)
    for command in ("tools/release_check.py --tag", "uv lock --check", "python tools/licenses.py\n",
                    "SOURCE_DATE_EPOCH", "uv build",
                    "tools/build_docs.py --site-dir site", "tools/notices.py --download --check",
                    "--sign sigstore", "tools/bundle.py verify", "cosign sign-blob", "cosign verify-blob",
                    "sha256sum --check --strict SHA256SUMS", "--notes"):  # fmt: skip
        assert command in commands, command
    # The licence texts gate (notices.py --check exits 1 while license-gate/known_missing.toml lists a gap,
    # G1) is its own step and runs before anything is built or signed.
    steps = [str(step.get("run", "")) for step in _steps(build)]
    (texts,) = [i for i, run in enumerate(steps) if "tools/notices.py --download --check" in run]
    (building,) = [i for i, run in enumerate(steps) if "uv build" in run]
    assert texts < building and "uv build" not in steps[texts]
    assert release["jobs"]["test"]["uses"] == "./.github/workflows/offline.yml"
    assert release["jobs"]["test"]["with"] == {"artifact": "release-dist"}
    draft = _runs(release["jobs"]["draft"])
    assert "gh release create" in draft and "--draft" in draft and "--verify-tag" in draft
    # The documentation and both delivery texts say the test suite is verified in CI (tests/docs/
    # test_docs_sync.py). That was true of an earlier commit while a later one failed the suite; so the
    # tagged commit runs ci.yml itself, under the build's tag condition, and no draft exists while it fails.
    suite = release["jobs"]["suite"]
    assert suite["uses"] == "./.github/workflows/ci.yml" and suite["if"] == build["if"]
    assert "with" not in suite and "secrets" not in suite
    assert release["jobs"]["draft"]["needs"] == ["build", "suite", "test"]


def test_pypi_upload_is_manual_trusted_publishing_of_the_signed_release() -> None:
    pypi = _load("publish-pypi")
    assert set(pypi["on"]) == {"workflow_dispatch"}
    assert pypi["on"]["workflow_dispatch"]["inputs"]["repository"]["options"] == ["testpypi", "pypi"]
    assert pypi["jobs"]["fetch"]["if"] == "startsWith(github.ref, 'refs/tags/v')"
    fetch = _runs(pypi["jobs"]["fetch"])
    assert "gh release download" in fetch and "cosign verify-blob" in fetch and "uv build" not in fetch
    assert 'test "$(wc -l < wanted)" -eq 2' in fetch
    publish = pypi["jobs"]["publish"]
    assert publish["environment"] == "${{ inputs.repository }}"
    (upload,) = [s for s in _steps(publish) if "gh-action-pypi-publish" in str(s.get("uses"))]
    assert set(upload["with"]) == {"repository-url"}  # no password or token: Trusted Publishing


def test_gitee_mirror_is_switched_off_until_the_owner_enables_it() -> None:
    mirror = _load("mirror-gitee")
    assert set(mirror["on"]) == {"workflow_dispatch", "release"} and mirror["on"]["release"] == {
        "types": ["published"]
    }
    job = mirror["jobs"]["mirror"]
    assert job["if"] == "vars.GITEE_MIRROR == 'true'" and job["environment"] == "gitee"
    run = _runs(job)
    (push,) = [line.strip() for line in run.splitlines() if line.strip().startswith("git push")]
    assert push.endswith('"refs/remotes/origin/main:refs/heads/main" "refs/tags/v*:refs/tags/v*"')
    for forbidden in ("--force", "--mirror", " -f", "dev", "+refs", "--all", "--delete"):
        assert forbidden not in push, forbidden
    assert "StrictHostKeyChecking=yes" in run and "git push" not in run.replace(push, "")
    (step,) = [s for s in _steps(job) if "env" in s]
    assert step["env"]["GITEE_SSH_KEY"] == "${{ secrets.GITEE_SSH_KEY }}"


def test_gitee_release_files_are_prepared_from_the_signed_github_release() -> None:
    """Review R15 (D-15: Gitee release with wheel, sdist, SHA256SUMS, signature and a link to the GitHub
    release). No workflow prepared it. The job gitee-release takes exactly those four files from the published
    GitHub release, checks the signature and the two checksums again, renders packaging/gitee-release.md with
    the link and uploads files and text for the owner, who attaches them on Gitee: D-15 approves only the SSH
    key for Gitee, so no API call and no further secret."""
    mirror = _load("mirror-gitee")
    assert mirror["on"]["workflow_dispatch"]["inputs"]["tag"]["default"] == ""
    job = mirror["jobs"]["gitee-release"]
    assert job["needs"] == "mirror" and job["environment"] == "gitee"
    assert job["if"] == "vars.GITEE_MIRROR == 'true' && (github.event_name == 'release' || inputs.tag != '')"
    assert "permissions" not in job  # the workflow's contents: read
    (step,) = [s for s in _steps(job) if "run" in s]
    assert step["env"] == {
        "GH_TOKEN": "${{ github.token }}",
        "TAG": "${{ inputs.tag || github.event.release.tag_name }}",
    }
    run = step["run"]
    for needle in (
        'gh release download "$TAG" --repo "$GITHUB_REPOSITORY" --dir gitee-release --pattern "$wheel"',
        '--pattern "$sdist" --pattern SHA256SUMS --pattern SHA256SUMS.sigstore.json',
        'test "$(find gitee-release -type f | wc -l)" -eq 4',
        "cosign verify-blob SHA256SUMS --bundle SHA256SUMS.sigstore.json",
        '--certificate-identity "$identity" --certificate-oidc-issuer https://token.actions.githubusercontent.com',
        'identity="https://github.com/${GITHUB_REPOSITORY}/.github/workflows/release.yml@refs/tags/${TAG}"',
        'sha256sum --check --strict "$RUNNER_TEMP/wanted"',
        'url="https://github.com/${GITHUB_REPOSITORY}/releases/tag/${TAG}"',
        "packaging/gitee-release.md > gitee-release-text.md",
        "$GITHUB_STEP_SUMMARY",
    ):
        assert needle in run, needle
    assert "gitee.com" not in run and "curl" not in run and "secrets" not in str(job)
    assert "offline" not in run  # the bundles stay on GitHub
    (upload,) = [s for s in _steps(job) if "upload-artifact" in str(s.get("uses"))]
    assert upload["with"]["path"].split() == ["gitee-release/", "gitee-release-text.md"]
    template = (ROOT / "packaging" / "gitee-release.md").read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == {"version", "github_release", "identity"}
    for name in (
        "neurogrid-{{version}}-py3-none-any.whl",
        "neurogrid-{{version}}.tar.gz",
        "SHA256SUMS.sigstore.json",
    ):
        assert name in template, name
    assert "release.yml" in _text("release") and "Gitee release" in _text("release")


def test_docs_and_corpus_workflows() -> None:
    docs = _load("docs")
    assert set(docs["on"]) == {"push", "pull_request", "workflow_dispatch"}
    # The documentation build is no bundle test (D-15 covers those, offline.yml): docs build on main pushes.
    assert docs["on"]["push"] == {"branches": ["main"]}
    assert "tools/build_docs.py --site-dir site" in _runs(docs["jobs"]["build"])
    assert docs["jobs"]["browser"]["strategy"]["matrix"]["os"] == ["ubuntu-24.04", "windows-latest"]
    browser = _runs(docs["jobs"]["browser"])
    for command in ("tools/linux_pdf_packages.py ubuntu24.04", "tools/install_pdf_browser.py",
                    "tools/build_docs.py --site-dir site", "pytest -m browser tests/docs"):  # fmt: skip
        assert command in browser, command
    assert docs["env"]["NEUROGRID_REQUIRE_PDF"] == "1"
    corpus = _load("corpus")
    assert set(corpus["on"]) == {"workflow_dispatch", "push"} and corpus["on"]["push"] == {
        "branches": ["main"]
    }
    job = corpus["jobs"]["g1"]
    (cache,) = [s for s in _steps(job) if "actions/cache" in str(s.get("uses"))]
    assert cache["with"] == {
        "path": ".local/corpus",
        "key": "corpus-${{ hashFiles('tools/corpus_lock.json') }}",
    }
    run = _runs(job)
    assert "tools/corpus.py verify" in run and "tools/acceptance_g1.py" in run
    uploads = [s for s in _steps(job) if "upload-artifact" in str(s.get("uses"))]
    assert [u["with"]["path"] for u in uploads] == ["acceptance-summary/"]


def test_research_workflow_runs_lock_gate_lint_tests_and_smoke() -> None:
    """A-110 after F11 B (P11, NG-F17): research/neuroarena has its own workflow on Linux, started by changes
    of the research project, its gate lists, the gate tools or the workflow, and by hand. It checks the
    research lock, runs the research licence gate (both stages, A-108, and the native components of both
    targets), ruff, the unit tests and the smoke step on synthetic data. It downloads no dataset and uploads
    nothing (the full runs are local, F1, F3)."""
    research = _load("research")
    assert set(research["on"]) == {"push", "pull_request", "workflow_dispatch"}
    watched = [
        "research/**",
        "license-gate/research/**",
        "tools/licenses.py",
        "tools/notices.py",
        ".github/workflows/research.yml",
    ]
    assert research["on"]["push"] == {"branches": ["dev", "main"], "paths": watched}
    assert research["on"]["pull_request"] == {"paths": watched}
    assert research["concurrency"]["cancel-in-progress"] is True
    (job,) = research["jobs"].values()
    assert job["runs-on"] == "ubuntu-24.04"
    steps = [str(step.get("run", "")) for step in _steps(job)]
    order = [
        "uv lock --check --project research/neuroarena",
        "uv sync --locked --no-build --python 3.12",
        "uv sync --locked --no-build --project research/neuroarena",
        "tools/licenses.py --target research\n",
        "tools/licenses.py --target research --components --download",
        "ruff check research/neuroarena",
        '-m "not smoke" --junitxml=pytest-junit.xml',
        "-m smoke --junitxml=pytest-junit.xml",
    ]
    positions = [next(i for i, run in enumerate(steps) if command in run + "\n") for command in order]
    assert positions == sorted(positions), positions
    assert "ruff format --check research/neuroarena" in steps[positions[5]]
    (cache,) = [s for s in _steps(job) if "actions/cache" in str(s.get("uses"))]
    assert cache["with"] == {
        "path": ".local/research-wheels",
        "key": "research-wheels-${{ hashFiles('research/neuroarena/uv.lock') }}",
    }
    text = _text("research")
    assert "upload-artifact" not in text and "mne_data" not in text and ".local/arena" not in text
    assert "fetch" not in "\n".join(steps)  # no dataset download (datasets.fetch is local only)


def test_ci_integration_runs_the_action_on_github_runners() -> None:
    """A-34, A-98 (owner answer 2 of P9): the composite action of this repository (`uses: ./`) runs on
    GitHub-hosted Ubuntu and Windows runners (both script variants) with the synthetic fixtures only. Without
    allow-hosted-runner it must fail before anything is checked (no exit code of check, no results); with it,
    check, report and diff give the expected exit codes and files; the job on the self-hosted runner (label
    neurogrid) runs by hand only, never for a push or a pull request. Nothing is uploaded.
    tests/packaging/test_ci_integration.py runs the scripts of the action locally."""
    workflow = _load("ci-integration")
    assert set(workflow["on"]) == {"push", "workflow_dispatch"}
    assert workflow["on"]["push"] == {"branches": ["dev", "main"]}
    assert workflow["on"]["workflow_dispatch"]["inputs"]["self_hosted"]["default"] is False
    jobs = workflow["jobs"]
    assert list(jobs) == ["hosted-refused", "hosted-allowed", "self-hosted"]
    for job_id in ("hosted-refused", "hosted-allowed"):
        assert jobs[job_id]["strategy"]["matrix"]["os"] == ["ubuntu-24.04", "windows-latest"], job_id
    actions = [(job_id, s) for job_id, job in jobs.items() for s in _steps(job) if s.get("uses") == "./"]
    assert [job_id for job_id, _step in actions] == ["hosted-refused", *["hosted-allowed"] * 3, "self-hosted"]
    for job_id, step in actions:
        assert str(step["with"]["path"]).startswith("tests/fixtures/synthetic/"), (job_id, step["with"])
        assert step["with"].get("allow-hosted-runner", False) is (job_id == "hosted-allowed"), job_id
    refused = _steps(jobs["hosted-refused"])
    assert actions[0][1]["continue-on-error"] is True
    assert refused[-1]["if"] == (
        "steps.refused.outcome != 'failure' || steps.refused.outputs.exit-code != '' || "
        "hashFiles('neurogrid-results/**') != ''"
    )
    allowed = " ".join(str(step.get("if", "")) for step in _steps(jobs["hosted-allowed"]))
    for condition in ("steps.strict.outputs.diff-exit-code != '1'", "steps.failing.outcome != 'failure'"):
        assert condition in allowed, condition
    own = jobs["self-hosted"]
    assert own["runs-on"] == ["self-hosted", "neurogrid"]
    assert own["if"] == "github.event_name == 'workflow_dispatch' && inputs.self_hosted"
    assert "allow-hosted-runner" not in actions[-1][1]["with"]
    text = _text("ci-integration")
    assert "upload-artifact" not in text and "pull_request" not in text


def test_perf_workflow_measures_ng_n02_on_runners_with_4_vcpu_and_16_gb() -> None:
    """NG-N02 (D-12, D-14, A-50): perf.yml runs by hand only. On the GitHub-hosted runners ubuntu-24.04 and
    windows-latest (4 vCPU/16 GB for a public repository) it runs tools/benchmark.py --runner with the default
    channel counts 64, 128 and 256 and --jobs 4; the tool generates the EDF files on the runner (no dataset
    download), checks the machine and the limit of 300 s, and only the measurement is uploaded, also after a
    failure."""
    import benchmark

    perf = _load("perf")
    assert set(perf["on"]) == {"workflow_dispatch"}
    (job,) = perf["jobs"].values()
    assert job["strategy"]["matrix"]["os"] == ["ubuntu-24.04", "windows-latest"]
    run = _runs(job)
    assert "uv sync --locked --no-build" in run
    (call,) = [line for line in run.splitlines() if "tools/benchmark.py" in line]
    assert call.startswith("uv run --no-sync python tools/benchmark.py --runner --out perf-summary/"), call
    assert not {"--channels", "--jobs", "--size-gb"} & set(call.split())  # the defaults of A-50
    defaults = vars(_parser_of(TOOLS / "benchmark.py").parse_args(["--runner"]))
    assert defaults["channels"] == [64, 128, 256] and defaults["jobs"] == 4 and defaults["size_gb"] == 1.0
    assert benchmark.JOBS == 4
    (upload,) = [s for s in _steps(job) if "upload-artifact" in str(s.get("uses"))]
    assert upload["if"] == "always()" and upload["with"]["path"] == "perf-summary/"
    assert "pull_request" not in _text("perf") and "push" not in perf["on"]


def test_benchmark_runner_mode_counts_only_a_complete_run_on_the_runner_class() -> None:
    """NG-N02 (D-12, D-14): on the runner every channel count has the PRD bound of 300 s; here the bound is
    150 s up to 128 channels. A run counts only with exit 0 or 1, every sample metric computed, a peak below
    16 GB and a wall time below the limit; the runner must have 4 logical cores and 12-16 GiB of memory."""
    import benchmark

    assert [benchmark.limit_s(c) for c in (64, 128, 256)] == [150.0, 150.0, 300.0]
    assert [benchmark.limit_s(c, runner=True) for c in (64, 128, 256)] == [300.0, 300.0, 300.0]
    good = {
        "exit_code": 1,
        "sample_states": dict.fromkeys(benchmark.SAMPLE_KEYS, "measured"),
        "peak_rss_mb": 3_700,
        "wall_s": 299.9,
        "limit_s": 300.0,
    }
    assert benchmark.row_passes(good)
    for change in (
        {"exit_code": 2},
        {"sample_states": {**good["sample_states"], "M09b": "not_computed"}},
        {"peak_rss_mb": 16_000},
        {"wall_s": 300.0},
    ):
        assert not benchmark.row_passes({**good, **change}), change
    runner = {"logical_cores": 4, "ram_bytes": 16 * 2**30 - 400 * 2**20}
    assert benchmark.runner_problems(runner) == []
    assert len(benchmark.runner_problems({**runner, "logical_cores": 2})) == 1
    assert len(benchmark.runner_problems({**runner, "ram_bytes": 32 * 2**30})) == 1
    assert len(benchmark.runner_problems({**runner, "ram_bytes": 7 * 2**30})) == 1
    found = benchmark.machine()
    assert set(found) == {"platform", "physical_cores", "logical_cores", "ram_gb", "ram_bytes"}


# A step that runs pytest (not the name of its report file).
PYTEST_CALL = re.compile(r"(?:python -m |uv run --no-sync )pytest(?![-\w])")
JUNIT = "pytest-junit.xml"


def test_every_pytest_step_annotates_its_failed_tests() -> None:
    """TECH-05: a failed test must be readable without a login. Every step that runs pytest writes a JUnit
    report, and the five steps right after it run only on failure: tools/junit_annotations.py prints the
    failed tests 1-10, 11-20, 21-30 and 31-40 as error annotations in four steps (GitHub keeps 10 per step;
    CI run 40355705974 showed only 10 of 28 failures with one step), then, in its own step, one annotation
    with the counts that says how many were annotated."""
    import junit_annotations

    found = []
    tool = f"uv run --no-sync python tools/junit_annotations.py {JUNIT}"
    offsets = [index * junit_annotations.LIMIT for index in range(junit_annotations.STEPS)]
    assert offsets == [0, 10, 20, 30]
    for name, job_id, job in _all_jobs():
        steps = _steps(job)
        for index, step in enumerate(steps):
            if not PYTEST_CALL.search(str(step.get("run", ""))):
                continue
            found.append(f"{name}/{job_id}")
            assert f"--junitxml={JUNIT}" in step["run"], (name, job_id)
            after = steps[index + 1 : index + 2 + len(offsets)]
            assert len(after) == len(offsets) + 1, (name, job_id)
            for annotation in after:
                assert annotation["if"] == f"failure() && hashFiles('{JUNIT}') != ''", (name, job_id)
            assert [a["run"] for a in after[:-1]] == [f"{tool} --offset {o} --limit 10" for o in offsets]
            assert after[-1]["run"] == f"{tool} --summary --limit {len(offsets) * junit_annotations.LIMIT}"
    # research.yml runs pytest twice: the unit tests and the smoke step (F11 B)
    research = ["research/research", "research/research"]
    assert sorted(found) == ["ci/test", "docs/browser", "offline/build", *research]
    assert JUNIT in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("name", NAMES)
def test_workflows_are_lf_utf8(name: str) -> None:
    raw = (WORKFLOWS / f"{name}.yml").read_bytes()
    assert b"\r\n" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    raw.decode("utf-8")
