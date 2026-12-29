"""Units of the signal values: which header texts are known, CORE-M04-06, and the scaling of BrainVision
values that MNE takes as V (NG-F01, M04, A-127)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from gen_fixtures import write_brainvision, write_edf  # type: ignore[import-not-found]
from neurogrid.io.brainvision import BrainVisionAdapter
from neurogrid.io.units import microvolts
from neurogrid.kernel.findings import Status
from neurogrid.model.results import Finding, Results
from neurogrid.pipeline import CheckOptions, run_check
from neurogrid.quality.source import open_signals

LABELS = ("Fz", "Cz", "Pz")
RULE = "CORE-M04-06"


def _set_units(path: Path, *units: bytes) -> None:
    """Write the unit fields of the first signals of an EDF file."""
    data = bytearray(path.read_bytes())
    start = 256 + int(data[252:256]) * (16 + 80)
    for index, unit in enumerate(units):
        data[start + 8 * index : start + 8 * index + 8] = unit.ljust(8)
    path.write_bytes(bytes(data))


def _check(folder: Path) -> Results:
    return run_check(folder, CheckOptions(rulepacks=("core",)))


def _findings(results: Results) -> list[Finding]:
    return [finding for finding in results.findings if finding.rule_id == RULE]


@pytest.mark.parametrize(
    ("unit", "factor"),
    [
        ("uV", 1.0),
        ("µV", 1.0),  # micro sign
        ("μV", 1.0),  # Greek mu
        ("?V", 1.0),  # Neuracle
        ("\ufffdV", 1.0),  # a byte outside ASCII, as the EDF parser reads it
        ("uV\x00\x00", 1.0),
        ("mV", 1e3),
        ("V", 1e6),
        ("nV", 1e-3),
        ("", None),
        (None, None),
        ("n/a", None),
        ("?", None),
        ("?mV", None),
        ("mVolt", None),
        ("%", None),
        ("°C", None),
    ],
)
def test_known_units(unit: str | None, factor: float | None) -> None:
    assert microvolts(unit) == factor


@pytest.mark.parametrize("unit", [b"uV", b"?V", b"mV", "µV".encode("latin-1"), "µV".encode()])
def test_a_known_unit_passes(tmp_path: Path, unit: bytes) -> None:
    write_edf(tmp_path / "rec.edf", labels=LABELS)
    _set_units(tmp_path / "rec.edf", *[unit] * 3)
    results = _check(tmp_path)
    assert _findings(results) == []
    assert [entry.rule_id for entry in results.passed if entry.rule_id == RULE] == [RULE]


def test_an_unknown_and_a_missing_unit_are_reported_with_their_channels(tmp_path: Path) -> None:
    write_edf(tmp_path / "rec.edf", labels=LABELS)
    _set_units(tmp_path / "rec.edf", b"mVolt", b"uV", b"")
    found = {finding.subkey: finding for finding in _findings(_check(tmp_path))}
    assert set(found) == {None, "mVolt"}
    assert {finding.status for finding in found.values()} == {Status.FAILED}
    assert found["mVolt"].details == {"issue": "unit.unknown", "channels": ["EEG Fz"], "channels_total": 1}
    assert found[None].details["channels"] == ["EEG Pz"]


def test_a_long_unit_text_is_cut(tmp_path: Path) -> None:
    write_brainvision(tmp_path / "rec.vhdr", labels=LABELS)
    text = (tmp_path / "rec.vhdr").read_text(encoding="utf-8").replace(",0.1,µV", ",0.1," + "x" * 500)
    (tmp_path / "rec.vhdr").write_text(text, encoding="utf-8")
    (finding,) = _findings(_check(tmp_path))
    assert (finding.subkey, finding.details["channels_total"]) == ("x" * 20, 3)


@pytest.mark.parametrize(("sidecar", "passed"), [("µV", True), ("mV", False), ("n/a", False)])
def test_channels_tsv_settles_a_missing_unit_only_if_it_gives_microvolts(
    tmp_path: Path, sidecar: str, passed: bool
) -> None:
    """The values were read as µV: channels.tsv with mV says they are wrong by a factor of 1000."""
    folder = tmp_path / "sub-01" / "eeg"
    folder.mkdir(parents=True)
    (tmp_path / "dataset_description.json").write_text('{"Name": "x", "BIDSVersion": "1.11.1"}', "utf-8")
    write_edf(folder / "sub-01_task-rest_eeg.edf", labels=LABELS)
    _set_units(folder / "sub-01_task-rest_eeg.edf", b"", b"", b"")
    rows = ["name\ttype\tunits", *(f"EEG {label}\tEEG\t{sidecar}" for label in LABELS)]
    (folder / "sub-01_task-rest_channels.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    assert (_findings(_check(tmp_path)) == []) is passed


@pytest.mark.parametrize("unit", ["µV", "μV", "uv", "furlong"])
def test_brainvision_values_do_not_depend_on_what_mne_takes_the_unit_for(tmp_path: Path, unit: str) -> None:
    """MNE takes "μV" (Greek mu), "uv" and unknown texts as V: the values were too large by 10^6."""
    vhdr = tmp_path / "rec.vhdr"
    write_brainvision(vhdr, labels=LABELS)
    vhdr.write_text(vhdr.read_text(encoding="utf-8").replace(",0.1,µV", f",0.1,{unit}"), encoding="utf-8")
    stored = np.fromfile(tmp_path / "rec.eeg", dtype="<i2").reshape(-1, len(LABELS))[:100] * 0.1
    recording = BrainVisionAdapter().read(vhdr, recording_id="rec", relative_path="rec.vhdr")
    source = open_signals(vhdr, recording)
    try:
        np.testing.assert_allclose(source.read(1, 0, 100), stored[:, 1], rtol=1e-9, atol=1e-9)
        np.testing.assert_allclose(source.read_many([2, 0], 0, 100), stored[:, [2, 0]].T, atol=1e-9)
    finally:
        source.close()
