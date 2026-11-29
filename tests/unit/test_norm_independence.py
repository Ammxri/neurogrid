"""Norm texts stay out of the repository (A-55, A-122); version 0.1 used no content of YY/T 2029-2026 (V-06).

Up to P7 this file pinned the placeholder scaffold yyt2029 and listed every line that named the norm (A-92).
With P8 the pack follows the clause inventory of the norm text (A-118): clause numbers and own short texts are
allowed now, the wording of the norm never is. V-06 holds for the release 0.1.0 (its tree has no norm-based
content, tools/acceptance_g1.py checked it at G1); the pages state both in one sentence each.

The wording guard compares the repository with the norm texts in ``.local/normen/`` (never versioned, so the
test runs only where they are, e.g. on the lead's machine before a commit; CI has no copy): no line of a
tracked
or new file may share a run of MIN_RUN Han characters with a norm text. Both sides are reduced to their Han
characters, so spacing, punctuation and line breaks do not hide a copy. The decision log docs/umsetzung/ is
not part of the product and not scanned. The tools of the interpretation questions keep their own guard
(tools/gen_docs.py: no question names the norm or the pack); its patterns are the ones of this file."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MENTION = re.compile(r"(?i)YY\s*/?\s*T\s*2029|yyt\s*2029")
# A clause number (4.2, 5.3.1) within 40 characters after the norm's name (gen_docs: interpretation questions)
CLAUSE = re.compile(r"(?i)(?:YY\s*/?\s*T\s*2029|yyt2029)[^\n]{0,40}?\b\d+(?:\.\d+)+")
NORM_TEXTS = ("YYT-2029-2026.compact.txt", "GBT-47127-2026.compact.txt")
MIN_RUN = 10
HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
# The sentence of the pages index, limitations and rulepacks, one line each (V-06 for 0.1, A-55 since 0.2).
STATEMENT_EN = (
    "Version 0.1 contains no content from YY/T 2029-2026; the rule pack yyt2029 of the later versions "
    "follows the clause inventory of the norm, with clause numbers and own short texts, never the wording "
    "of the norm."
)
STATEMENT_ZH = (
    "0.1 版不包含 YY/T 2029-2026 的任何内容；之后版本中的规则包 yyt2029 依据该标准的条款清单编制，"
    "仅含条款号和自编的简短说明，从不引用标准原文。"
)
PAGES = ("index", "limitations", "rulepacks")


def _files() -> list[str]:
    """Tracked and new (not ignored) files of the working copy, without docs/umsetzung/."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    names = [name for name in listed.split("\0") if name]
    return sorted(n for n in names if not n.startswith("docs/umsetzung/") and (ROOT / n).is_file())


def han(text: str) -> str:
    return "".join(HAN.findall(text))


def runs(text: str, size: int = MIN_RUN) -> set[str]:
    reduced = han(text)
    return {reduced[i : i + size] for i in range(len(reduced) - size + 1)}


def test_statement_on_the_pages() -> None:
    for lang, statement in (("en", STATEMENT_EN), ("zh", STATEMENT_ZH)):
        for page in PAGES:
            text = (ROOT / "docs" / lang / f"{page}.md").read_text(encoding="utf-8")
            lines = [line.strip().removeprefix("- ") for line in text.splitlines()]
            assert statement in lines, f"docs/{lang}/{page}.md"


@pytest.mark.parametrize("name", NORM_TEXTS)
def test_no_norm_wording_in_the_repository(name: str) -> None:
    norm_file = ROOT / ".local" / "normen" / name
    if not norm_file.is_file():
        pytest.skip(f"norm text {name} not present (never versioned, A-55)")
    norm = runs(norm_file.read_text(encoding="utf-8"))
    assert len(norm) > 1000, "the norm text has Han characters"
    hits = []
    for file in _files():
        data = (ROOT / file).read_bytes()
        if b"\0" in data[:8192]:
            continue  # binary (fonts, fixtures)
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), start=1):
            if len(han(line)) >= MIN_RUN and runs(line) & norm:
                hits.append(f"{file}:{number}")
    assert not hits, ("lines sharing a run of Han characters with the norm text; rephrase in own words", hits)


def test_guard_finds_a_copy() -> None:
    norm = runs("示例文本：记录者应当保存每一段数据的采样参数说明。")  # invented, no norm text
    assert runs("应当保存每一段数据的 采样参数说明") & norm  # spacing does not hide a copy
    assert not runs("采样参数已保存（每段数据）") & norm


def test_generator_guard_is_this_guard() -> None:
    """tools/gen_docs.py refuses interpretation questions that name the norm and generated lines with a
    clause number after its name (A-92); its patterns are the ones of this file."""
    import gen_docs  # type: ignore[import-not-found]  # tools/ is on sys.path (tests/conftest.py)

    assert gen_docs.NORM_MENTION.pattern == MENTION.pattern
    assert gen_docs.NORM_CLAUSE.pattern == CLAUSE.pattern


@pytest.mark.parametrize(
    ("text", "hit"),
    [
        ("YY/T 2029-2026 clause 5.3.1 requires", True),
        ("yyt2029 4.2", True),
        ("Version 0.1 contains no content from YY/T 2029-2026.", False),
        ("0.1 版不包含 YY/T 2029-2026 的任何内容", False),
        ("follows with the yyt2029 pack in version 0.2.", True),
        ("rulepack: yyt2029 version: 0.2.0-draft", True),
        (STATEMENT_EN, False),
        (STATEMENT_ZH, False),
    ],
)
def test_clause_pattern(text: str, hit: bool) -> None:
    assert bool(CLAUSE.search(text)) is hit
