"""A Neuracle session folder: evt.bdf is the marker file of data.bdf (NG-F01, NG-F08, A-126)."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from gen_fixtures import (  # type: ignore[import-not-found]
    write_annotation_edf,
    write_edf,
    write_neuracle_session,
)
from neurogrid import config as config_module
from neurogrid import convert, pipeline
from neurogrid.checks import annotation as checks
from neurogrid.checks.context import CheckContext
from neurogrid.io.annotations import AnnotationIndex, read_edf_tal
from neurogrid.io.bdf import BdfAdapter
from neurogrid.io.discover import scan
from neurogrid.io.neuracle import data_files

MARKERS = ((0.5, 0.0, "7"), (2.0, 0.0, "1"), (4.25, 0.0, "2"), (6.0, 0.0, "1"))


def _index(root: Path, toml: str = "") -> tuple[AnnotationIndex, dict[str, int]]:
    ctx = CheckContext.build(scan(root), config_module.parse(toml))
    index = ctx.annotations()
    return index, {n.message_key: n.params["count"] for n in checks.notices(ctx)}


def _tracks(index: AnnotationIndex) -> dict[str, list[tuple[str, str, list[str]]]]:
    """Object -> (file, annotator, codes) of its tracks."""
    return {
        obj.found.relative.as_posix(): [
            (t.file.relative.as_posix(), t.annotator, [a.code for a in t.annotations]) for t in obj.tracks
        ]
        for obj in index.objects
    }


@pytest.mark.parametrize(
    ("event_file", "others", "expected"),
    [
        ("s1/evt.bdf", ["s1/data.bdf", "s2/data.bdf"], ["s1/data.bdf"]),
        ("s1/EVT.BDF", ["s1/Data.bdf"], ["s1/Data.bdf"]),
        ("evt.bdf", ["data.bdf", "data.1.bdf", "data.2.bdf"], ["data.bdf", "data.1.bdf", "data.2.bdf"]),
        ("evt.bdf", ["data.1.bdf"], []),  # the onsets count from data.bdf, which is not there
        ("evt.bdf", ["sub/data.bdf", "data.edf", "database.bdf", "data.x.bdf"], []),
        ("markers.bdf", ["data.bdf"], []),
    ],
)
def test_which_data_files_a_marker_file_belongs_to(
    event_file: str, others: list[str], expected: list[str]
) -> None:
    found = data_files(PurePosixPath(event_file), [PurePosixPath(name) for name in others])
    assert [path.as_posix() for path in found] == expected


def test_a_marker_file_with_the_placeholder_signal_is_annotations_only(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path, MARKERS)
    events = BdfAdapter().read(tmp_path / "evt.bdf", recording_id="e", relative_path="evt.bdf")
    assert [(ch.name, ch.type) for ch in events.channels] == [
        ("Empty Event Data", "ANNOT"),
        ("BDF Annotations", "ANNOT"),
    ]
    assert events.sampling_rate_hz is None and convert.annotations_only(events)
    data = BdfAdapter().read(tmp_path / "data.bdf", recording_id="d", relative_path="data.bdf")
    assert {ch.type for ch in data.channels} == {"EEG"} and not convert.annotations_only(data)
    listed = read_edf_tal(tmp_path / "evt.bdf").annotations
    assert tuple((a.onset_s, a.duration_s, a.code) for a in listed) == MARKERS


def test_the_placeholder_name_alone_hides_no_signal(tmp_path: Path) -> None:
    """Without markers, or next to a real signal, a signal of that name stays a signal."""
    write_edf(tmp_path / "plain.bdf", labels=("Empty Event Data",), label_prefix="", bdf=True)
    write_edf(tmp_path / "mixed.bdf", labels=("Empty Event Data", "Cz"), label_prefix="", bdf=True, plus="C")
    plain, mixed = (
        BdfAdapter().read(tmp_path / name, recording_id="r", relative_path=name)
        for name in ("plain.bdf", "mixed.bdf")
    )
    assert [ch.type for ch in plain.channels] == ["EEG"]
    assert [ch.type for ch in mixed.channels] == ["EEG", "EEG", "ANNOT"]


def test_markers_belong_to_the_recording_of_their_folder(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path / "sub-01" / "ses-01", MARKERS)
    write_neuracle_session(tmp_path / "sub-01" / "ses-02", MARKERS[:2])
    index, notices = _index(tmp_path)
    assert _tracks(index) == {
        "sub-01/ses-01/data.bdf": [("sub-01/ses-01/evt.bdf", "default", ["7", "1", "2", "1"])],
        "sub-01/ses-02/data.bdf": [("sub-01/ses-02/evt.bdf", "default", ["7", "1"])],
    }
    assert notices == {}


def test_a_session_in_several_parts_is_reported_not_guessed(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path, MARKERS, parts=("data.bdf", "data.1.bdf"))
    index, notices = _index(tmp_path)
    assert _tracks(index) == {
        "data.1.bdf": [],
        "data.bdf": [],
        "evt.bdf": [("evt.bdf", "default", ["7", "1", "2", "1"])],
    }
    assert notices == {"notice.annotations_ambiguous": 1}


def test_a_table_row_names_the_annotator_of_a_marker_file(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path, MARKERS, parts=("data.bdf", "data.1.bdf"))
    row = '[[annotation.files]]\npath = "evt.bdf"\nrecording = "data.bdf"\n'
    for toml, annotator in ((row, "default"), (row + 'annotator = "trigger"\n', "trigger")):
        index, notices = _index(tmp_path, toml)
        assert _tracks(index)["data.bdf"] == [("evt.bdf", annotator, ["7", "1", "2", "1"])]
        assert notices == {}


def test_a_scorer_file_next_to_the_markers_stays_an_annotator_of_its_own(tmp_path: Path) -> None:
    write_neuracle_session(tmp_path, MARKERS)
    write_annotation_edf(tmp_path / "data_scorer1.edf", ((0.0, 5.0, "W"),))
    index, _notices = _index(tmp_path)
    assert _tracks(index)["data.bdf"] == [
        ("evt.bdf", "default", ["7", "1", "2", "1"]),
        ("data_scorer1.edf", "scorer1", ["W"]),
    ]


def test_events_tsv_replaces_the_marker_file_in_bids(tmp_path: Path) -> None:
    (tmp_path / "dataset_description.json").write_text(
        '{"Name": "x", "BIDSVersion": "1.11.1"}', encoding="utf-8"
    )
    write_neuracle_session(tmp_path, MARKERS)
    index, _notices = _index(tmp_path)
    assert _tracks(index)["data.bdf"] == [("evt.bdf", "default", ["7", "1", "2", "1"])]
    (tmp_path / "events.tsv").write_text(
        "onset\tduration\ttrial_type\n1.0\t0\tleft\n", encoding="utf-8", newline="\n"
    )
    index, _notices = _index(tmp_path)
    assert _tracks(index)["data.bdf"] == [("data.bdf", "default", ["left"])]


def test_check_judges_no_marker_file_as_a_recording(tmp_path: Path) -> None:
    """The false findings of the first real session folders: missing metadata, unknown electrode, sampling
    rate and duplicates of evt.bdf."""
    raw = tmp_path / "raw"
    write_neuracle_session(raw / "a", MARKERS, seed=1)
    write_neuracle_session(raw / "b", MARKERS, seed=2)
    results = pipeline.run_check(
        raw, pipeline.CheckOptions(rulepacks=("core",), show_paths=True, work_base=tmp_path)
    )
    events = {"a/evt.bdf", "b/evt.bdf"}
    failed = {f.rule_id for f in results.findings if f.object in events and f.status.value == "failed"}
    assert failed <= {"CORE-M01-02", "CORE-M01-05"}  # the header itself (NUL bytes) is still checked
    reasons = {
        f.rule_id: f.reason
        for f in results.findings
        if f.object in events and f.rule_id in ("CORE-M02-01", "CORE-M04-01", "CORE-M08-01", "CORE-M12-02")
    }
    assert reasons == dict.fromkeys(
        ("CORE-M02-01", "CORE-M04-01", "CORE-M08-01", "CORE-M12-02"), "recording.annotations_only"
    )
