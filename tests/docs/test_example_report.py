"""The public example report and the README that shows it (examples/, tools/gen_example.py; REP-00, A-07).

The dataset is not committed; the tests generate it, look for the problems that examples/README.md
announces and read the committed PDFs. They do not repeat the check run: the metrics have their own tests, and
the numbers of the report belong to the released version that printed it."""

from __future__ import annotations

import csv
import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import pypdf
import pytest

from neurogrid.kernel.safety import load_yaml
from neurogrid.report.texts import tables

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
PAGES = [ROOT / "README.md", EXAMPLES / "README.md"]
LINK = re.compile(r"\]\(([^)\s]+)\)")
REPORT_VERSION = "0.2.1"


@pytest.fixture(scope="module")
def generator() -> Any:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        return importlib.import_module("gen_example")
    finally:
        sys.path.remove(str(ROOT / "tools"))


@pytest.fixture(scope="module")
def dataset(generator: Any, tmp_path_factory: pytest.TempPathFactory) -> Path:
    target: Path = tmp_path_factory.mktemp("example") / "dataset"
    generator.generate(target)
    return target


def _anchors(page: Path) -> set[str]:
    """Heading anchors as GitHub builds them, plus the explicit {#id} of the documentation pages."""
    anchors = set()
    for heading in re.findall(r"^#{1,6} (.+)$", page.read_text(encoding="utf-8"), flags=re.M):
        explicit = re.search(r"\{#([^}]+)\}", heading)
        text = re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")
        anchors.add(explicit.group(1) if explicit else text)
    return anchors


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_every_relative_link_has_a_target(page: Path) -> None:
    links = [link for link in LINK.findall(page.read_text(encoding="utf-8")) if "://" not in link]
    assert links
    for link in links:
        name, _, anchor = link.partition("#")
        target = (page.parent / name).resolve() if name else page
        assert target.exists(), link
        if anchor:
            assert anchor in _anchors(target), link


def test_the_readme_starts_in_chinese_and_shows_the_report() -> None:
    text = PAGES[0].read_text(encoding="utf-8")
    assert text.index(tables()["zh"]["disclaimer"]) < text.index("\n## English\n")
    assert text.index("\n## English\n") < text.index(tables()["en"]["disclaimer"])
    assert {"examples/report.zh.png", "examples/report.zh.pdf", "examples/report.en.pdf"} <= set(
        LINK.findall(text)
    )
    assert (EXAMPLES / "report.zh.png").read_bytes().startswith(b"\x89PNG\r\n")


@pytest.mark.parametrize(
    ("lang", "synthetic"), [("zh", "示例数据集（人工生成）"), ("en", "NeuroGrid example dataset (synthetic)")]
)
def test_the_committed_report_says_what_it_is(lang: str, synthetic: str) -> None:
    reader = pypdf.PdfReader(EXAMPLES / f"report.{lang}.pdf")
    pages = [re.sub(r"\s+", "", page.extract_text()) for page in reader.pages]
    disclaimer = re.sub(r"\s+", "", tables()[lang]["disclaimer"])
    assert all(disclaimer in page for page in pages)
    assert re.sub(r"\s+", "", synthetic) in pages[0]
    assert f"NeuroGrid{REPORT_VERSION}" in pages[0]
    whole = "".join(pages)
    for rule in (
        "CORE-M02-01",
        "CORE-M07-01",
        "CORE-M08-01",
        "CORE-M08-02",
        "CORE-M10-02",
        "CORE-M12-01",
        "YYT2029-STO-009",
    ):
        assert rule in whole, rule
    assert "ExamplePerson" not in whole  # the invented header entry is reported, never repeated


def test_the_dataset_is_deterministic_and_synthetic(generator: Any, dataset: Path, tmp_path: Path) -> None:
    again = tmp_path / "again"
    generator.generate(again)
    names = sorted(p.relative_to(dataset).as_posix() for p in dataset.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(again).as_posix() for p in again.rglob("*") if p.is_file())
    assert all((dataset / name).read_bytes() == (again / name).read_bytes() for name in names)
    assert len([name for name in names if name.endswith(".edf")]) == 5
    assert "not recordings of any person" in (dataset / "README").read_text(encoding="utf-8")


def test_the_announced_problems_are_in_the_dataset(dataset: Path) -> None:
    def rows(name: str) -> list[dict[str, str]]:
        with (dataset / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream, delimiter="\t"))

    splits = {(row["recording"][:6], row["split"]) for row in rows(".neurogrid/splits.tsv")}
    assert {split for subject, split in splits if subject == "sub-01"} == {"train", "test"}
    assert {row["participant_id"]: row["age"] for row in rows("participants.tsv")}["sub-03"] == "n/a"
    events = rows("sub-03/eeg/sub-03_task-motorimagery_run-1_events.tsv")
    assert [row["trial_type"] for row in events].count("rigth") == 1
    without = []
    for sidecar in sorted(dataset.rglob("*_eeg.json")):
        if json.loads(sidecar.read_text(encoding="utf-8")).get("EEGReference") is None:
            without.append(sidecar.parent.parent.name)
    assert without == ["sub-04"]
    named = [
        p.parent.parent.name for p in sorted(dataset.rglob("*.edf")) if b"Example Person" in p.read_bytes()
    ]
    assert named == ["sub-04"]


def test_six_evidence_documents_are_missing(generator: Any, dataset: Path) -> None:
    """Every evidence rule of yyt2029 has an entry except the six announced ones."""
    pack = load_yaml((ROOT / "src/neurogrid/rulepacks/yyt2029.yaml").read_text(encoding="utf-8"))
    assert isinstance(pack, dict)
    rules = {rule["id"] for rule in pack["rules"] if rule["check"].startswith("evidence.")}
    entries = json.loads((dataset / ".neurogrid/evidence.yaml").read_text(encoding="utf-8"))["evidence"]
    missing = {f"YYT2029-{rule}" for rule in generator.EVIDENCE_OPEN}
    assert len(missing) == 6 and rules - set(entries) == missing and set(entries) < rules
    documents = {entry["document"] for entry in entries.values() if entry["status"] == "provided"}
    assert all("Empty example" in (dataset / name).read_text(encoding="utf-8") for name in documents)


def test_an_existing_folder_is_never_overwritten(
    generator: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "mine.txt").write_text("mine", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["gen_example.py", str(tmp_path)])
    assert generator.main() == 2
    assert [p.name for p in tmp_path.iterdir()] == ["mine.txt"]
