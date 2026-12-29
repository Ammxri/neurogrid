"""The folder of a Neuracle (博睿康) recording session (NG-F01, NG-F08, A-126).

The recorder writes one folder per session: ``data.bdf`` (the signals), ``evt.bdf`` (the markers, BDF+) and
``recordInformation.json``. The names are fixed, so the stem rule of :mod:`neurogrid.io.annotations` cannot
bring the two BDF files together.

- ``evt.bdf`` holds its markers in the "BDF Annotations" signal and, next to it, a signal "Empty Event Data"
  that only fills the place of a data signal. A file of these two kinds of signals has no data
  (``is_placeholder``; the adapter gives the placeholder the type ANNOT).
- The onsets count from the start of ``data.bdf``. The start times of the two headers may differ by one
  second, because the header field holds whole seconds; the vendor's own reader uses the onsets as they are.
- A session that was interrupted (e.g. for an impedance check) has further parts ``data.1.bdf``,
  ``data.2.bdf``, ... with one ``evt.bdf`` for all of them. The place of a part on the time axis of the
  markers is known only from the header start times, to one second. NeuroGrid does not guess: the markers of
  such a session are attached to no part and reported (``data_files`` returns every part).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import PurePosixPath

PLACEHOLDER_LABEL = "EMPTY EVENT DATA"
_EVENT_FILE = "evt.bdf"
_DATA_FILE = "data.bdf"
_DATA_PART = re.compile(r"data(?:\.\d{1,6})?\.bdf")


def is_placeholder(label: str) -> bool:
    """The signal without data that the recorder writes next to the markers."""
    return label.strip().upper() == PLACEHOLDER_LABEL


def is_event_file(relative: PurePosixPath) -> bool:
    return relative.name.lower() == _EVENT_FILE


def data_files(event_file: PurePosixPath, others: Iterable[PurePosixPath]) -> list[PurePosixPath]:
    """The files among ``others`` that the markers of ``event_file`` may belong to: ``data.bdf`` of the same
    folder; every part when the session has several; nothing for a part without ``data.bdf``, whose start
    the onsets count from."""
    if not is_event_file(event_file):
        return []
    parts = [
        path
        for path in others
        if path.parent == event_file.parent and _DATA_PART.fullmatch(path.name.lower())
    ]
    return parts if len(parts) > 1 or any(path.name.lower() == _DATA_FILE for path in parts) else []
