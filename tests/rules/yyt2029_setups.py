"""Setups for the rule cases of the rule pack yyt2029 (P8; RP-02, RP-06, A-118 to A-121).

- ``yyt_evidence``: an evidence.yaml next to one document, outside the fixture (--evidence), with the status
  ``provided`` for every rule of the pack that uses evidence.document (manual and semi-automatic).
- ``yyt_evidence_missing``: the same with a document that does not exist: the semi-automatic rules fail.
- ``yyt_events``: a copy of bids_ok whose events.tsv files hold instant labels (duration 0), segment labels
  (duration 2 s), a filled ``sample`` column and three time columns of a reference and a second system:
  ``ref_onset`` (instant labels 10 ms late, segment labels 100 ms late), ``ref_duration`` (2.2 s for the
  segments) and ``second_onset`` (4 ms and 6 ms late in turn). Expected values: ΔT 0.01 s; onset 0.1 s, end
  0.3 s, deviation rate |2.2 − 2| / 2.2 = 9.09 %; error series mean 0.005 s, variance 1e-6 s².
- ``yyt_events_one``: the same, but sub-02 has no events table: its recording carries no labels.
- ``yyt_unreadable``: a copy whose first EDF file holds no EDF header (not checkable).
- ``yyt_vault_terminal``: a copy with a vault whose two check events were written with NEUROGRID_TERMINAL set
  (format version 2 with a terminal), checked at AS_OF after the cut; the other vault setups write events
  without a terminal.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from importlib import resources
from pathlib import Path

from register_setups import AS_OF  # type: ignore[import-not-found]
from vault_setups import vault_copy  # type: ignore[import-not-found]

from neurogrid.kernel.rules import load_rulepack

Setup = Callable[[Path, Path], tuple[Path, dict[str, object]]]
EVENTS = "onset\tduration\ttrial_type\tsample\tref_onset\tref_duration\tsecond_onset\n" + "".join(
    f"{onset:.3f}\t{duration}\t{code}\t{round(onset * 256)}\t{ref:.3f}\t{ref_duration}\t{onset + lag:.3f}\n"
    for onset, duration, code, ref, ref_duration, lag in (
        (1.0, "0", "stim", 1.01, "n/a", 0.004),
        (3.0, "0", "stim", 3.01, "n/a", 0.006),
        (5.0, "2.0", "rest", 5.1, "2.2", 0.004),
        (8.0, "2.0", "rest", 8.1, "2.2", 0.006),
    )
)
COLUMNS = (
    "[annotation]\n"
    'reference_onset_column = "ref_onset"\n'
    'reference_duration_column = "ref_duration"\n'
    'alignment_onset_column = "second_onset"\n'
)


def evidence_rules() -> list[str]:
    data = resources.files("neurogrid.rulepacks").joinpath("yyt2029.yaml").read_bytes()
    return [
        rule.id for rule in load_rulepack(data, "builtin").pack.rules if rule.check == "evidence.document"
    ]


def _evidence(document_exists: bool) -> Setup:
    def setup(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
        tmp.mkdir(parents=True, exist_ok=True)
        if document_exists:
            (tmp / "dataset-description.txt").write_text("description of the dataset\n", encoding="utf-8")
        entries = "".join(
            f"  {rule}:\n    status: provided\n    document: dataset-description.txt\n"
            for rule in evidence_rules()
        )
        evidence = tmp / "evidence.yaml"
        evidence.write_text(f"format_version: 1\nevidence:\n{entries}", encoding="utf-8")
        return fixture, {"evidence_path": evidence}

    return setup


def _events(*, without_sub02: bool) -> Setup:
    def setup(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
        folder = tmp / fixture.name
        shutil.copytree(fixture, folder)
        for subject in ("sub-01", "sub-02"):
            table = folder / subject / "eeg" / f"{subject}_task-rest_events.tsv"
            if subject == "sub-02" and without_sub02:
                table.unlink()
            else:
                table.write_text(EVENTS, encoding="utf-8")
        return folder, {}

    return setup


def _vault_terminal(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    saved = os.environ.get("NEUROGRID_TERMINAL")
    os.environ["NEUROGRID_TERMINAL"] = "WS-01"
    try:
        folder, _location = vault_copy(fixture, tmp)
    finally:
        if saved is None:
            os.environ.pop("NEUROGRID_TERMINAL", None)
        else:
            os.environ["NEUROGRID_TERMINAL"] = saved
    return folder, {"as_of": AS_OF}


def _unreadable(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """A copy of the fixture whose first EDF file holds no EDF header: nothing of it can be judged."""
    folder = tmp / fixture.name
    shutil.copytree(fixture, folder)
    first = sorted(folder.rglob("*.edf"))[0]
    first.write_bytes(b"no EDF header" * 32)
    return folder, {}


def _vault_plain(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    folder, _location = vault_copy(fixture, tmp)
    return folder, {"as_of": AS_OF}


YYT2029_SETUPS: dict[str, Setup] = {
    "yyt_evidence": _evidence(True),
    "yyt_evidence_missing": _evidence(False),
    "yyt_events": _events(without_sub02=False),
    "yyt_events_one": _events(without_sub02=True),
    "yyt_unreadable": _unreadable,
    "yyt_vault_terminal": _vault_terminal,
    "yyt_vault_plain": _vault_plain,
}
