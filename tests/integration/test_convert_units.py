"""BrainVision data that convert writes anew keep their amplitude whatever MNE takes the unit for, and data in
an unknown unit are not written with a guessed one (NG-F02, A-127)."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import mne
import numpy as np
import pytest

from gen_fixtures import write_brainvision  # type: ignore[import-not-found]
from neurogrid import pipeline
from neurogrid.io.discover import pseudonym
from neurogrid.pipeline import ConvertSummary

LABELS = ("Fz", "Cz", "Pz")


def _convert(tmp_path: Path, unit: str) -> ConvertSummary:
    """The data file has another stem than the header, so MNE-BIDS cannot copy the recording."""
    raw = tmp_path / "raw"
    (raw / ".neurogrid").mkdir(parents=True)
    write_brainvision(raw / "rec.vhdr", labels=LABELS, data_file="samples.eeg")
    text = (raw / "rec.vhdr").read_text(encoding="utf-8").replace(",0.1,µV", f",0.1,{unit}")
    (raw / "rec.vhdr").write_text(text, encoding="utf-8")
    (raw / ".neurogrid" / "neurogrid.toml").write_text(
        '[[convert.files]]\npath = "rec.vhdr"\nsubject = "01"\ntask = "rest"\n', encoding="utf-8"
    )
    return pipeline.run_convert(raw, tmp_path / "out", work_base=tmp_path)


@pytest.mark.parametrize("unit", ["µV", "μV", "mV"])
def test_rewritten_data_keep_their_amplitude(tmp_path: Path, unit: str) -> None:
    assert _convert(tmp_path, unit).skipped == []
    written = next((tmp_path / "out").rglob("*_eeg.vhdr"))
    values = mne.io.read_raw_brainvision(written, verbose="error").get_data() * 1e6
    stored = np.fromfile(tmp_path / "raw" / "samples.eeg", dtype="<i2").reshape(-1, len(LABELS)).T * 0.1
    np.testing.assert_allclose(values, stored * (1e3 if unit == "mV" else 1.0), rtol=1e-5, atol=1e-3)


def test_data_in_an_unknown_unit_are_listed_not_rewritten(tmp_path: Path) -> None:
    summary = _convert(tmp_path, "furlong")
    assert summary.skipped == [(pseudonym(PurePosixPath("rec.vhdr")), "convert.unit_unknown")]
    assert list((tmp_path / "out").rglob("*_eeg.*")) == []
