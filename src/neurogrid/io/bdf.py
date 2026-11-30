"""BDF/BDF+ adapter (NG-F01, M01, A-24; module layout per PRD §13, TECH-01).

BDF shares the header layout of EDF and differs only in the version field and 24-bit samples, so the adapter
uses the header parser of :mod:`neurogrid.io.edf`. edfio reads EDF only; the own parser is the BDF header
check (A-24). Data readability is checked with MNE.
"""

from __future__ import annotations

from pathlib import Path

from neurogrid.io.base import mne_read_check
from neurogrid.io.edf import EdfAdapter


class BdfAdapter(EdfAdapter):
    format: str = "BDF"
    extensions: tuple[str, ...] = (".bdf",)
    variant: str = "BDF"

    def _cross_check(self, path: Path) -> tuple[str, ...]:
        return ()  # edfio reads EDF only; the own parser is the BDF check (A-24)

    def read_check(self, path: Path) -> str | None:
        import mne

        return mne_read_check(mne.io.read_raw_bdf, path)
