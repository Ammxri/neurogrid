"""Units of the signal values: which header texts are known, and the scaling of BrainVision values that MNE
takes as V (NG-F01, D-29)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from gen_fixtures import write_brainvision  # type: ignore[import-not-found]
from neurogrid.io.brainvision import BrainVisionAdapter
from neurogrid.io.units import microvolts
from neurogrid.quality.source import open_signals

LABELS = ("Fz", "Cz", "Pz")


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
