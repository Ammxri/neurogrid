"""Conversion of Neuracle session folders: the markers of evt.bdf reach events.tsv (NG-F02, A-126)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath

import pytest

from gen_fixtures import write_neuracle_session  # type: ignore[import-not-found]
from neurogrid import pipeline
from neurogrid.io.discover import pseudonym
from neurogrid.pipeline import ConvertSummary

METADATA = '[metadata.defaults]\nreference = "CPz"\nline_frequency_hz = 50\nsoftware_filters = "n/a"\n'
MARKERS = ((0.5, 0.0, "7"), (2.0, 0.0, "1"), (4.2, 0.0, "2"), (6.0, 0.0, "1"))
EVT = pseudonym(PurePosixPath("s1/evt.bdf"))
HEADER = ["onset", "duration", "trial_type", "value", "sample"]


def _convert(
    tmp_path: Path, *, files: tuple[str, ...] = ("s1/data.bdf",), to: str = "bids", strip: bool = False
) -> tuple[Path, ConvertSummary]:
    raw, out = tmp_path / "raw", tmp_path / "out"
    config = raw / ".neurogrid" / "neurogrid.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    rows = "".join(
        f'[[convert.files]]\npath = "{path}"\nsubject = "0{number}"\ntask = "imagery"\n'
        for number, path in enumerate(files, start=1)
    )
    config.write_text(METADATA + rows, encoding="utf-8")
    return out, pipeline.run_convert(raw, out, to=to, strip_identifying_headers=strip, work_base=tmp_path)


def _rows(path: Path) -> list[list[str]]:
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()]


def _files_hash(*paths: Path) -> str:
    lines = sorted(f"{p.name}\t{hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode() for p in paths)
    return hashlib.sha256(b"".join(lines)).hexdigest()


@pytest.mark.parametrize("strip", [False, True])
def test_the_markers_reach_events_tsv_with_their_numbers(tmp_path: Path, strip: bool) -> None:
    session = tmp_path / "raw" / "s1"
    write_neuracle_session(session, MARKERS)
    out, summary = _convert(tmp_path, strip=strip)
    assert (summary.converted, summary.skipped, summary.validator_errors, summary.exit_code) == (1, [], 0, 0)
    eeg = out / "sub-01" / "eeg"
    header, *rows = _rows(eeg / "sub-01_task-imagery_events.tsv")
    assert header == HEADER
    assert [[float(r[0]), float(r[1]), r[2], int(r[3]), int(r[4])] for r in rows] == [
        [0.5, 0.0, "7", 7, 125],
        [2.0, 0.0, "1", 1, 500],
        [4.2, 0.0, "2", 2, 1050],
        [6.0, 0.0, "1", 1, 1500],
    ]
    columns, *channels = _rows(eeg / "sub-01_task-imagery_channels.tsv")
    assert {row[columns.index("units")] for row in channels} == {"µV"}  # the header says "?V"
    [step] = json.loads((out / ".neurogrid" / "processing_steps.json").read_text(encoding="utf-8"))
    assert step["input_hash"] == _files_hash(session / "data.bdf", session / "evt.bdf")
    copied = (eeg / "sub-01_task-imagery_eeg.bdf").read_bytes()
    assert (copied == (session / "data.bdf").read_bytes()) is not strip
    assert [path.name for path in out.rglob("*.bdf")] == ["sub-01_task-imagery_eeg.bdf"]


def test_markers_that_are_no_numbers_keep_their_text(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "raw" / "s1", ((1.0, 0.0, "左手"), (2.0, 0.5, "1")))
    out, summary = _convert(tmp_path)
    assert summary.exit_code == 0
    _header, *rows = _rows(out / "sub-01" / "eeg" / "sub-01_task-imagery_events.tsv")
    assert [(float(row[0]), float(row[1]), row[2]) for row in rows] == [(1.0, 0.0, "左手"), (2.0, 0.5, "1")]


def test_markers_outside_the_data_are_named(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "raw" / "s1", (*MARKERS, (99.0, 0.0, "9")))
    out, summary = _convert(tmp_path)
    assert summary.converted == 1 and summary.exit_code == 1
    assert summary.skipped == [(EVT, "convert.markers_outside")]
    _header, *rows = _rows(out / "sub-01" / "eeg" / "sub-01_task-imagery_events.tsv")
    assert [row[2] for row in rows] == ["7", "1", "2", "1"]


def test_a_damaged_marker_file_is_named_and_the_signals_are_converted(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "raw" / "s1", MARKERS)
    path = tmp_path / "raw" / "s1" / "evt.bdf"
    path.write_bytes(path.read_bytes().replace(b"+0\x14\x14", b"xx\x14\x14"))
    out, summary = _convert(tmp_path)
    assert summary.converted == 1 and summary.exit_code == 1
    assert summary.skipped == [(EVT, "annotation.unreadable")]
    assert not list(out.rglob("*_events.tsv"))


def test_the_markers_of_a_session_in_parts_are_not_assigned(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "raw" / "s1", MARKERS, parts=("data.bdf", "data.1.bdf"))
    out, summary = _convert(tmp_path, files=("s1/data.bdf", "s1/data.1.bdf"))
    assert summary.converted == 2 and summary.exit_code == 1
    assert summary.skipped == [(EVT, "recording.annotations_only")]
    assert not list(out.rglob("*_events.tsv"))


def test_the_gbt47127_output_has_the_markers_too(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "raw" / "s1", MARKERS)
    out, summary = _convert(tmp_path, to="gbt47127")
    assert summary.converted == 1 and summary.skipped == []
    [events] = [
        path
        for path in out.rglob("*")
        if path.is_file() and "event" in path.name.lower() and path.suffix == ".tsv"
    ]
    assert [row[2] for row in _rows(events)[1:]] == ["7", "1", "2", "1"]
