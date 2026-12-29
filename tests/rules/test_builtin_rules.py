"""Every rule of every built-in rule pack has a positive and a negative case (NG-N08).

A case names a fixture folder (and optionally a config and further rule packs) and the expected status of
the rule there: "passed" (positive case) or a non-passing status (negative case). A case may name a setup
(SETUPS) that prepares the run in a temporary folder, e.g. a copy of the fixture with a manifest or an
evidence file, and further CheckOptions fields such as ``strict``.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

import pytest
from consent_setups import CONSENT_SETUPS  # type: ignore[import-not-found]
from gbt47127_setups import FAILING, GBT47127_SETUPS  # type: ignore[import-not-found]
from provenance_setups import PROVENANCE_SETUPS  # type: ignore[import-not-found]
from reconsent_setups import RECONSENT_SETUPS  # type: ignore[import-not-found]
from register_setups import REGISTER_SETUPS  # type: ignore[import-not-found]
from vault_setups import VAULT_SETUPS  # type: ignore[import-not-found]
from yyt2029_setups import COLUMNS, YYT2029_SETUPS, evidence_rules  # type: ignore[import-not-found]

from neurogrid import pipeline
from neurogrid.kernel.findings import Status
from neurogrid.kernel.rules import load_rulepack

FIX = Path(__file__).parent.parent / "fixtures" / "synthetic"


@dataclass(frozen=True)
class Case:
    rule: str
    folder: str
    expected: Status
    config: str | None = None
    rulepacks: tuple[str, ...] = ()
    setup: str | None = None  # name in SETUPS
    options: tuple[tuple[str, object], ...] = ()  # further CheckOptions fields, e.g. (("strict", True),)


# name -> function(fixture folder, temporary folder) -> (folder to check, further CheckOptions fields)
SETUPS: dict[str, Callable[[Path, Path], tuple[Path, dict[str, object]]]] = {}
SETUPS.update(PROVENANCE_SETUPS)  # P4 M13: manifest, manifest_outside, manifest_changed, manifest_invalid
SETUPS.update(CONSENT_SETUPS)  # P6 M14: a copy with a vault and consent records (A-91)
SETUPS.update(VAULT_SETUPS)  # P6 NV03: a vault with an intact, broken, missing, read-only or locked log
SETUPS.update(REGISTER_SETUPS)  # P9 NV04, NV05: role register, retention periods, impact assessment
SETUPS.update(RECONSENT_SETUPS)  # P9 M14-02: consent records and a risk register (A-95)
SETUPS.update(GBT47127_SETUPS)  # P7 gbt47127: a GB/T 47127 data set built from bids_ok
SETUPS.update(YYT2029_SETUPS)  # P8 yyt2029: evidence, events with reference times, a vault with terminals


def _ai_duplicate_copy(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """M12-02: a raw folder in which one recording is copied under another name (same signal hash)."""
    folder = tmp / fixture.name
    shutil.copytree(fixture, folder)
    shutil.copyfile(folder / "rec_a.edf", folder / "rec_a_copy.edf")
    return folder, {}


def _ai_participants_split(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """M12-01 through the participants.tsv split column (A-04): sub-01 has a row for train and one for val;
    without .neurogrid/splits.tsv the column is the split source."""
    folder = tmp / fixture.name
    shutil.copytree(fixture, folder)
    (folder / ".neurogrid" / "splits.tsv").unlink()
    rows = ["participant_id\tage\tsex\tsplit", "sub-01\t23\tF\ttrain", "sub-01\t23\tF\tval"]
    rows += [f"sub-0{n}\t40\tM\ttrain" for n in range(2, 7)]
    (folder / "participants.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return folder, {}


def _ai_unassigned_placeholder(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """P4 review (AI14, AI15): a splits.tsv with only its header (a split source that assigns nothing) and
    the sex of sub-03 given as the placeholder "unknown"."""
    folder = tmp / fixture.name
    shutil.copytree(fixture, folder)
    (folder / ".neurogrid" / "splits.tsv").write_text("recording\tsplit\n", encoding="utf-8")
    table = folder / "participants.tsv"
    table.write_text(
        table.read_text(encoding="utf-8").replace("sub-03\t45\tF", "sub-03\t45\tunknown"), "utf-8"
    )
    return folder, {}


SETUPS["ai_duplicate_copy"] = _ai_duplicate_copy
SETUPS["ai_participants_split"] = _ai_participants_split
SETUPS["ai_unassigned_placeholder"] = _ai_unassigned_placeholder


WET = '[metadata.defaults]\nelectrode_type = "wet"\n'
DRY = '[metadata.defaults]\nelectrode_type = "dry"\n'
RAW_DOCUMENTED = (
    '[metadata.defaults]\nreference = "Cz"\nline_frequency_hz = 50\nsoftware_filters = "n/a"\n'
    '[[convert.files]]\npath = "rec.vhdr"\nsubject = "01"\ntask = "rest"\n'
)
BIDS = ("bids",)
# documents 60 Hz for data with 50 Hz line noise (A-47)
LINE_60_HZ = "[metadata.defaults]\nline_frequency_hz = 60\n"
GX = ("gxdsl008",)
GX_ONLY = '[check]\nrulepacks = ["gxdsl008"]\n'  # gxdsl008 without core (A-02): evaluated on its own (A-40)
# the placeholder pack of the tests, with the flag (A-92, A-122; no built-in pack is a placeholder since P8)
DRAFT_PACK = (str(Path(__file__).parent.parent / "fixtures" / "rulepacks" / "draftpack.yaml"),)
DRAFT_RULE = "DRAFTPACK-ACQ-001"
YYT = ("yyt2029",)
DRAFT = (("allow_draft_rulepacks", True),)  # placeholder packs load only with --allow-draft-rulepacks (A-41)
STRICT = (("strict", True),)


def _evidence_setup(entry: str) -> Callable[[Path, Path], tuple[Path, dict[str, object]]]:
    """An evidence.yaml for GXDSL008-ACC-001 next to its document, outside the fixture (--evidence): documents
    are relative to the evidence file's folder (A-66, A-83)."""

    def setup(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
        tmp.mkdir(parents=True, exist_ok=True)
        (tmp / "it-security-sop.txt").write_bytes(
            b"AES-256 at rest; role concept v2 (synthetic test document)\n"
        )
        evidence = tmp / "evidence.yaml"
        evidence.write_text(f"format_version: 1\nevidence:\n  GXDSL008-ACC-001:\n{entry}", encoding="utf-8")
        return fixture, {"evidence_path": evidence}

    return setup


def _eeglab_v73(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """An EEGLAB data set in a MAT v7.3 (HDF5) container, written at run time (not committed, see
    tools/gen_fixtures.py)."""
    from gen_fixtures import write_eeglab_v73  # type: ignore[import-not-found]

    write_eeglab_v73(tmp / "rec.set", seed=17)
    return tmp, {}


def _nwb_setup(hdf5: bool) -> Callable[[Path, Path], tuple[Path, dict[str, object]]]:
    """GX-03 (A-83): a copy of the fixture with an NWB file next to its recordings, an HDF5 container or
    not (written at run time like the MAT v7.3 data set)."""

    def setup(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
        folder = tmp / fixture.name
        shutil.copytree(fixture, folder)
        if hdf5:
            import h5py

            with h5py.File(folder / "session.nwb", "w") as handle:
                handle.attrs["nwb_version"] = "2.7.0"
        else:
            (folder / "session.nwb").write_bytes(b"not an HDF5 container\n")
        return folder, {}

    return setup


SETUPS.update(
    {
        "nwb_hdf5": _nwb_setup(hdf5=True),
        "nwb_not_hdf5": _nwb_setup(hdf5=False),
        "evidence_provided": _evidence_setup(
            "    status: provided\n    document: it-security-sop.txt\n"
            "    reviewer: QA\n    date: 2026-10-01\n"
        ),
        "evidence_open": _evidence_setup("    status: open\n"),
        "evidence_partial": _evidence_setup("    status: partial\n    document: it-security-sop.txt\n"),
        "evidence_not_applicable": _evidence_setup(
            "    status: not_applicable\n    justification: no data at rest on this system\n"
        ),
        "eeglab_v73": _eeglab_v73,
    }
)
AI_LABELS = '[ai]\nlabels = "events:trial_type"\n'  # M11 label source (A-81)
# P4 review: subject-level label sources, withheld by the A-51 table rule (cells of 1-4 subjects)
AGE_LABELS = '[ai]\nlabels = "participants:age"\n'
SEX_LABELS_STRICT = '[ai]\nlabels = "participants:sex"\n[rules."CORE-M11-01".params]\nmin_share = 0.9\n'
# P4 annotation (M10, A-80): continuous sleep staging with the vocabulary of tools/gen_fixtures.py
CONTINUOUS = (
    '[annotation]\nmode = "continuous"\nepoch_s = 30\n'
    'vocabulary = ["W", "N1", "N2", "N3", "R", "Lights off"]\n'
)
# the hypnograms of annotation_continuous_ok under names the stem heuristic cannot attach (see SETUPS)
FILES_TABLE = CONTINUOUS + "".join(
    f'[[annotation.files]]\npath = "scoring/hyp_{n}.edf"\nrecording = "night.edf"\nannotator = "s{n}"\n'
    for n in (1, 2, 3)
)


def _renamed_hypnograms(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """A copy of the fixture whose hypnograms only [[annotation.files]] can attach (A-80)."""
    target = tmp / "renamed"
    (target / "scoring").mkdir(parents=True)
    shutil.copy2(fixture / "night.edf", target / "night.edf")
    for n in (1, 2, 3):
        shutil.copy2(fixture / f"night_scorer{n}.edf", target / "scoring" / f"hyp_{n}.edf")
    return target, {}


SETUPS["annotation_files_table"] = _renamed_hypnograms

# P4 integration: M11 class shares from the M10 annotations ([ai] labels = "annotations", A-80/A-81)
ANNOTATION_LABELS = CONTINUOUS + '[ai]\nlabels = "annotations"\n'
# scorer2 and scorer3 only: W/N1/N2/N3/R at 4/3/6/4/3 of 20 events (scorer1's "Lights off" left out)
TWO_SCORERS_LABELS = CONTINUOUS + 'annotators = ["scorer2", "scorer3"]\n[ai]\nlabels = "annotations"\n'


def _annotation_split(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
    """A copy of an annotation fixture with night.edf in train (.neurogrid/splits.tsv): its hypnograms count
    in train too (C10)."""
    folder = tmp / fixture.name
    shutil.copytree(fixture, folder)
    (folder / ".neurogrid").mkdir()
    (folder / ".neurogrid" / "splits.tsv").write_text(
        "recording\tsplit\nnight.edf\ttrain\n", encoding="utf-8"
    )
    return folder, {}


SETUPS["annotation_split"] = _annotation_split


# P4 review (R7-R9): annotation inputs that ended the run with exit 2 or were judged wrongly
def _annotation_copy(
    change: Callable[[Path], None],
) -> Callable[[Path, Path], tuple[Path, dict[str, object]]]:
    """A copy of the fixture, then ``change`` applied to the copy."""

    def setup(fixture: Path, tmp: Path) -> tuple[Path, dict[str, object]]:
        folder = tmp / fixture.name
        shutil.copytree(fixture, folder)
        change(folder)
        return folder, {}

    return setup


def _marker_night(folder: Path) -> None:
    """ANN03: night.edf as EDF+C whose only annotation is the technician's zero-duration "Lights off": no
    rater, so κ (0.667, not 0.333) and the gaps judge the three scorers alone."""
    from gen_fixtures import write_edf  # type: ignore[import-not-found]

    markers = ((12.0, 0.0, "Lights off"),)
    write_edf(folder / "night.edf", sfreq=16, seconds=300, labels=("C3", "C4"), plus="C", annotations=markers)


def _empty_scorer(folder: Path) -> None:
    """ANN04: a fourth scorer file without any annotation (a failed export): an annotator with coverage 0."""
    from gen_fixtures import write_annotation_edf  # type: ignore[import-not-found]

    write_annotation_edf(folder / "night_scorer4.edf", ())


def _negative_header_size(folder: Path) -> None:
    """ANN01: a hypnogram whose header size field reads -1 (numpy's memory map raised OverflowError)."""
    path = folder / "night_scorer1.edf"
    raw = bytearray(path.read_bytes())
    raw[184:192] = b"-1      "
    path.write_bytes(bytes(raw))


def _unknown_unit(folder: Path) -> None:
    """CORE-M04-06: the unit field of the first signal holds a text that is no unit of a voltage (A-127)."""
    path = folder / "rec_a.edf"
    raw = bytearray(path.read_bytes())
    start = 256 + int(raw[252:256]) * (16 + 80)
    raw[start : start + 8] = b"furlong "
    path.write_bytes(bytes(raw))


ODDBALL_EVENTS_TSV = Path("sub-01") / "eeg" / "sub-01_task-oddball_events.tsv"


def _overflowing_events(folder: Path) -> None:
    """ANN00: rows whose onset and duration are finite but whose end overflows (1e308 + 1e308) under both
    annotators: invalid rows, never an annotation (A-53)."""
    with (folder / ODDBALL_EVENTS_TSV).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write("1e308\t1e308\tstandard\tA1\n1e308\t1e308\tstimx\tA2\n")


def _many_annotators(folder: Path) -> None:
    """ANN05: 101 annotators with one event each, one more than MAX_KAPPA_ANNOTATORS (A-53)."""
    rows = ["onset\tduration\ttrial_type\tannotator"]
    rows += [f"{1.2 + 2 * (n % 7)}\t0.6\tstandard\tR{n}" for n in range(101)]
    (folder / ODDBALL_EVENTS_TSV).write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")


SETUPS.update(
    {
        "unknown_unit": _annotation_copy(_unknown_unit),
        "annotation_marker_track": _annotation_copy(_marker_night),
        "annotation_empty_scorer": _annotation_copy(_empty_scorer),
        "annotation_negative_header": _annotation_copy(_negative_header_size),
        "events_overflow": _annotation_copy(_overflowing_events),
        "events_many_annotators": _annotation_copy(_many_annotators),
    }
)


CASES = [
    Case("CORE-M01-01", "edf_ok", Status.PASSED),
    Case("CORE-M01-01", "empty", Status.FAILED),
    Case("CORE-M01-02", "edf_ok", Status.PASSED),
    Case("CORE-M01-02", "edf_truncated", Status.FAILED),
    Case("CORE-M01-04", "edf_ok", Status.PASSED),
    Case("CORE-M01-04", "unsupported", Status.FAILED),
    Case("CORE-M01-05", "edf_ok", Status.PASSED),
    Case("CORE-M01-05", "edf_identifying", Status.FAILED),
    Case("CORE-M03-01", "edf_ok", Status.PASSED),
    Case("CORE-M03-01", "edf_lowrate", Status.FAILED),
    Case("CORE-M03-02", "edf_ok", Status.PASSED),
    Case("CORE-M03-02", "edf_mixed", Status.FAILED),
    Case(
        "CORE-M03-02",
        "edf_mixed",
        Status.PASSED,
        '[metadata]\nmixed_sampling_rates_reason = "two amplifiers"\n',
    ),
    # P2: further formats, companions, metadata, channels, impedance and the BIDS validator
    Case("CORE-M01-01", "bdf_ok", Status.PASSED),
    Case("CORE-M01-01", "brainvision_ok", Status.PASSED),
    Case("CORE-M01-01", "eeglab_ok", Status.PASSED),
    Case("CORE-M01-01", "eeglab_embedded", Status.PASSED),
    Case("CORE-M01-01", "brainvision_missing", Status.FAILED),
    Case("CORE-M01-02", "bdf_ok", Status.PASSED),
    Case("CORE-M01-02", "bdf_truncated", Status.FAILED),
    Case("CORE-M01-02", "brainvision_truncated", Status.FAILED),
    Case("CORE-M01-03", "brainvision_ok", Status.PASSED),
    Case("CORE-M01-03", "eeglab_ok", Status.PASSED),
    Case("CORE-M01-03", "brainvision_missing", Status.FAILED),
    Case("CORE-M01-03", "brainvision_unsafe", Status.FAILED),
    Case("CORE-M01-04", "orphan", Status.FAILED),
    Case("CORE-M02-01", "bids_ok", Status.PASSED),
    Case("CORE-M02-01", "brainvision_ok", Status.PASSED, RAW_DOCUMENTED),
    Case("CORE-M02-01", "bids_issues", Status.FAILED),
    Case("CORE-M02-01", "brainvision_ok", Status.FAILED),
    Case("CORE-M02-02", "bids_ok", Status.PASSED),
    Case("CORE-M02-02", "bids_issues", Status.FAILED),
    Case("CORE-M03-03", "bids_ok", Status.PASSED),
    Case("CORE-M03-03", "bids_issues", Status.FAILED),
    Case("CORE-M04-01", "bids_ok", Status.PASSED),
    Case("CORE-M04-01", "bids_issues", Status.FAILED),
    Case("CORE-M04-01", "bids_issues", Status.PASSED, '[metadata.channel_map]\nEXG1 = "Oz"\n'),
    Case("CORE-M04-02", "bids_ok", Status.PASSED),
    Case("CORE-M04-02", "bids_issues", Status.FAILED),
    Case("CORE-M04-03", "bids_ok", Status.PASSED),
    Case("CORE-M04-03", "bids_issues", Status.FAILED),
    Case("CORE-M04-04", "bids_ok", Status.PASSED),
    Case("CORE-M04-04", "bids_issues", Status.FAILED),
    Case("CORE-M04-05", "bids_ok", Status.PASSED),
    Case("CORE-M04-05", "bids_issues", Status.FAILED),
    Case("CORE-M04-06", "bids_ok", Status.PASSED),
    Case("CORE-M04-06", "edf_ok", Status.FAILED, setup="unknown_unit"),
    Case("CORE-M05-01", "bids_ok", Status.PASSED),
    Case("CORE-M05-01", "brainvision_ok", Status.PASSED),
    Case("CORE-M05-01", "bids_issues", Status.FAILED),
    Case("CORE-M05-01", "brainvision_impedance", Status.FAILED),
    Case("CORE-M05-02", "bids_ok", Status.PASSED, WET),
    Case("CORE-M05-02", "brainvision_ok", Status.PASSED, WET),
    Case("CORE-M05-02", "bids_issues", Status.FAILED, WET),
    Case("CORE-M05-02", "brainvision_impedance", Status.FAILED, WET),
    Case("CORE-M05-02", "bids_ok", Status.NOT_CHECKABLE),
    Case("CORE-M05-02", "bids_issues", Status.NOT_APPLICABLE, DRY),
    Case("BIDS-STO-001", "bids_ok", Status.PASSED, rulepacks=BIDS),
    Case("BIDS-STO-001", "bids_issues", Status.FAILED, rulepacks=BIDS),
    Case("BIDS-STO-001", "edf_ok", Status.NOT_APPLICABLE, rulepacks=BIDS),
    Case("BIDS-STO-002", "bids_ok", Status.PASSED, rulepacks=BIDS),
    Case("BIDS-STO-002", "bids_issues", Status.FAILED, rulepacks=BIDS),
    Case("BIDS-STO-003", "bids_ok", Status.PASSED, rulepacks=BIDS),
    Case("BIDS-STO-003", "bids_issues", Status.FAILED, rulepacks=BIDS),
    # P3: signal quality M06–M09 at the calibrated thresholds, all from the measured values of the synthetic
    # recordings (tools/gen_fixtures.py): edf_quality_ok passes every rule, edf_quality_issues has one problem
    # per rule, edf_quality_artefacts is dominated by artefacts (ICLabel).
    Case("CORE-M06-01", "edf_quality_ok", Status.PASSED),  # 2 of 20 channels bad (0.1)
    Case("CORE-M06-01", "edf_quality_issues", Status.FAILED),  # 10 of 20 channels bad (0.5)
    Case("CORE-M06-01", "edf_ok", Status.NOT_CHECKABLE),  # 10 s of data: quality.too_short (A-79)
    Case("CORE-M07-01", "edf_quality_ok", Status.PASSED),  # ratios 0.0096–0.028
    Case("CORE-M07-01", "edf_quality_issues", Status.FAILED),  # 40 µV hum on T7, T8, P7, P8 (ratio ≥ 5)
    Case("CORE-M07-02", "edf_quality_ok", Status.PASSED),  # documented 50 Hz fits the 50 Hz hum
    Case("CORE-M07-02", "edf_quality_ok", Status.FAILED, LINE_60_HZ),  # 50 Hz median 8 × the 60 Hz one
    Case("CORE-M08-01", "edf_quality_ok", Status.PASSED),  # P8 flat in 2 of 70 windows (2.9 %)
    Case("CORE-M08-01", "edf_quality_issues", Status.FAILED),  # O2 flat for 10 s (14 %)
    Case("CORE-M08-02", "edf_quality_ok", Status.PASSED),  # P8 at the digital maximum in 2 of 70 windows
    Case("CORE-M08-02", "edf_quality_issues", Status.FAILED),  # F8 at the digital maximum for 6 s (8.6 %)
    Case("CORE-M09-01", "edf_quality_ok", Status.PASSED),  # 3 of 35 epochs rejected (0.086)
    Case("CORE-M09-01", "edf_quality_issues", Status.FAILED),  # 22 of 35 epochs rejected (0.63)
    Case("CORE-M09-02", "edf_quality_ok", Status.PASSED),  # 5 of 17 components not brain (0.29)
    Case("CORE-M09-02", "edf_quality_artefacts", Status.FAILED),  # 17 of 19 components not brain (0.89)
    Case("CORE-M09-02", "edf_quality_issues", Status.NOT_CHECKABLE),  # 10 good channels, ICA needs 16
    # P4 evidence area: gxdsl008 (GX-00..GX-05, A-40, A-83), loaded next to core; GX-05 with M13 (A-82)
    Case("CORE-M05-02", "edf_ok", Status.NOT_CHECKABLE),  # Q16: no impedance documented, never silent
    Case("GXDSL008-ACQ-001", "bids_ok", Status.PASSED, WET, GX),  # 3.5 kOhm per electrode
    Case("GXDSL008-ACQ-001", "brainvision_ok", Status.PASSED, WET, GX),
    Case("GXDSL008-ACQ-001", "bids_issues", Status.FAILED, WET, GX),
    Case("GXDSL008-ACQ-001", "brainvision_impedance", Status.FAILED, WET, GX),  # C3 25 kOhm
    Case("GXDSL008-ACQ-001", "bids_ok", Status.NOT_CHECKABLE, rulepacks=GX),  # electrode type unknown
    Case("GXDSL008-ACQ-001", "edf_ok", Status.NOT_CHECKABLE, rulepacks=GX),  # impedance.not_documented
    Case("GXDSL008-ACQ-001", "bids_issues", Status.NOT_APPLICABLE, DRY, GX),
    Case("GXDSL008-ACQ-002", "edf_ok", Status.PASSED, rulepacks=GX),  # 512 Hz
    Case("GXDSL008-ACQ-002", "edf_lowrate", Status.FAILED, rulepacks=GX),  # 256 Hz
    Case("GXDSL008-STO-001", "edf_ok", Status.PASSED, rulepacks=GX),
    Case("GXDSL008-STO-001", "edf_plus_d", Status.PASSED, rulepacks=GX),  # EDF+D counts as EDF
    Case("GXDSL008-STO-001", "eeglab_ok", Status.PASSED, rulepacks=GX, setup="eeglab_v73"),  # HDF5
    Case("GXDSL008-STO-001", "bdf_ok", Status.FAILED, rulepacks=GX),
    Case("GXDSL008-STO-001", "brainvision_ok", Status.FAILED, rulepacks=GX),
    Case("GXDSL008-STO-001", "eeglab_ok", Status.FAILED, rulepacks=GX),  # MATLAB v5
    # formats NeuroGrid cannot read and orphan companions, by their extension (review P4, EVI30)
    Case("GXDSL008-STO-001", "unsupported", Status.FAILED, GX_ONLY),  # legacy.cnt, core deselected (A-02)
    Case("GXDSL008-STO-001", "orphan", Status.FAILED, rulepacks=GX),  # lonely.fdt
    Case("GXDSL008-STO-001", "edf_ok", Status.PASSED, rulepacks=GX, setup="nwb_hdf5"),  # NWB in HDF5
    Case("GXDSL008-STO-001", "edf_ok", Status.FAILED, rulepacks=GX, setup="nwb_not_hdf5"),
    Case("GXDSL008-ACC-001", "edf_ok", Status.EVIDENCE_OPEN, rulepacks=GX),  # no evidence.yaml
    Case("GXDSL008-ACC-001", "edf_ok", Status.PASSED, rulepacks=GX, setup="evidence_provided"),
    Case("GXDSL008-ACC-001", "edf_ok", Status.EVIDENCE_OPEN, rulepacks=GX, setup="evidence_open"),
    Case("GXDSL008-ACC-001", "edf_ok", Status.EVIDENCE_OPEN, rulepacks=GX, setup="evidence_partial"),
    Case("GXDSL008-ACC-001", "edf_ok", Status.NOT_APPLICABLE, rulepacks=GX, setup="evidence_not_applicable"),
    # GX-05 on the M13 check provenance.manifest_matches (A-15, A-82): manifest present and every file matches
    Case("GXDSL008-STO-002", "edf_ok", Status.PASSED, rulepacks=GX, setup="manifest"),
    Case("GXDSL008-STO-002", "bids_ok", Status.PASSED, rulepacks=GX, setup="manifest_outside"),
    Case("GXDSL008-STO-002", "edf_ok", Status.FAILED, rulepacks=GX),  # no manifest: the warning
    Case("GXDSL008-STO-002", "edf_ok", Status.FAILED, rulepacks=GX, setup="manifest_changed"),
    Case("GXDSL008-STO-002", "edf_ok", Status.FAILED, rulepacks=GX, setup="manifest_invalid"),
    # a placeholder pack (A-41, A-92): the evaluated status is recorded although it never counts
    Case(DRAFT_RULE, "edf_ok", Status.PASSED, rulepacks=DRAFT_PACK, options=DRAFT),  # 512 Hz, uniform
    Case(DRAFT_RULE, "edf_lowrate", Status.FAILED, rulepacks=DRAFT_PACK, options=DRAFT),  # 256 Hz < 500
    Case(DRAFT_RULE, "edf_mixed", Status.FAILED, rulepacks=DRAFT_PACK, options=DRAFT),  # mixed, undocumented
    # P4 ai: M11/M12 (tools/gen_fixtures.py). bids_ai_ok passes every rule: classes A/B/C at 0.4/0.3/0.3 in
    # every scope, age and sex for all six subjects, subject-disjoint splits, seven different signals.
    # bids_ai_issues has one problem per rule.
    Case("CORE-M11-01", "bids_ai_ok", Status.PASSED, AI_LABELS),
    Case("CORE-M11-01", "bids_ai_issues", Status.FAILED, AI_LABELS),  # 'rare' 1 of 40 events; test lacks C
    Case("CORE-M11-01", "edf_ok", Status.NOT_APPLICABLE),  # no [ai] labels (A-81)
    Case("CORE-M11-01", "edf_ok", Status.NOT_CHECKABLE, AI_LABELS),  # events.tsv labels need BIDS
    # P4 review (A-51 table rule): age groups of 6 subjects are withheld; 1 of 6 reaches 0.05, so every
    # possible small cell passes
    Case("CORE-M11-01", "bids_ai_ok", Status.PASSED, AGE_LABELS, setup="ai_unassigned_placeholder"),
    # P4 review repair (AI10, INT38, CON48): without assigned splits the scope all surely holds the small
    # cell (sex of 5 subjects, "unknown" is no label): even 4 of 5 is below 0.9
    Case("CORE-M11-01", "bids_ai_ok", Status.FAILED, SEX_LABELS_STRICT, setup="ai_unassigned_placeholder"),
    # with splits the numbers decide neither all (6) nor train (4: 1 of 4 fails, 4 of 4 passes)
    Case("CORE-M11-01", "bids_ai_ok", Status.NOT_CHECKABLE, SEX_LABELS_STRICT),
    Case("CORE-M11-02", "bids_ai_ok", Status.PASSED, AI_LABELS),
    Case("CORE-M11-02", "bids_ai_issues", Status.FAILED, AI_LABELS),  # sub-03 age n/a, sub-04 without a row
    Case("CORE-M11-02", "bids_ok", Status.FAILED),  # participants.tsv without age and sex columns
    Case("CORE-M11-02", "edf_ok", Status.NOT_CHECKABLE),  # raw folder without mapping: subjects unknown
    # P4 review (AI15): sex "unknown" is a placeholder, not documented
    Case("CORE-M11-02", "bids_ai_ok", Status.FAILED, AGE_LABELS, setup="ai_unassigned_placeholder"),
    Case("CORE-M12-01", "bids_ai_ok", Status.PASSED, AI_LABELS),
    Case("CORE-M12-01", "bids_ai_issues", Status.FAILED, AI_LABELS),  # sub-02 in train and test (NG-F09)
    Case("CORE-M12-01", "bids_ai_ok", Status.FAILED, setup="ai_participants_split"),  # sub-01 train + val
    Case("CORE-M12-01", "bids_ok", Status.NOT_APPLICABLE),  # no splits (A-21, C11)
    # P4 review (AI14): splits.tsv with only its header assigns no recording
    Case("CORE-M12-01", "bids_ai_ok", Status.NOT_APPLICABLE, AGE_LABELS, setup="ai_unassigned_placeholder"),
    Case("CORE-M12-02", "bids_ai_ok", Status.PASSED, AI_LABELS),
    Case("CORE-M12-02", "edf_ok", Status.PASSED),  # rec_a and rec_b have different signals
    Case("CORE-M12-02", "bids_ai_issues", Status.FAILED, AI_LABELS),  # sub-05 run-1 = sub-01 run-1
    Case("CORE-M12-02", "edf_ok", Status.FAILED, setup="ai_duplicate_copy"),  # a copy under another name
    # P4 provenance (M13, A-82): manifests are built per case (tests/rules/provenance_setups.py)
    Case("CORE-M13-01", "edf_ok", Status.PASSED, setup="manifest"),
    Case("CORE-M13-01", "bids_ok", Status.PASSED, setup="manifest_outside"),
    Case("CORE-M13-01", "edf_ok", Status.FAILED),  # no manifest: warning
    Case("CORE-M13-01", "edf_ok", Status.FAILED, options=(("strict", True),)),  # --strict: error
    Case("CORE-M13-01", "edf_ok", Status.FAILED, setup="manifest_invalid"),
    Case("CORE-M13-02", "edf_ok", Status.PASSED, setup="manifest"),
    Case("CORE-M13-02", "bids_ok", Status.PASSED, setup="manifest_outside"),
    Case("CORE-M13-02", "edf_ok", Status.FAILED, setup="manifest_changed"),
    Case("CORE-M13-02", "edf_ok", Status.NOT_APPLICABLE),  # no manifest: nothing to compare (M13-01 says it)
    Case("CORE-M13-02", "edf_ok", Status.NOT_CHECKABLE, setup="manifest_invalid"),
    Case("CORE-M13-03", "provenance_ok", Status.PASSED),  # provenance.yaml with steps and software
    Case("CORE-M13-03", "edf_ok", Status.FAILED),  # no source at all
    Case("CORE-M13-03", "bids_ok", Status.FAILED),  # GeneratedBy without Version, no processing steps
    Case("CORE-M13-03", "provenance_incomplete", Status.FAILED),  # a step without version
    Case("CORE-M13-03", "provenance_steps_invalid", Status.FAILED),  # processing_steps.json not usable
    # P4 review R12: deep manifests and steps (A-53), refused names (critic X8)
    Case("CORE-M13-01", "edf_ok", Status.FAILED, setup="manifest_deep"),  # a finding, no RecursionError
    Case("CORE-M13-02", "edf_ok", Status.NOT_CHECKABLE, setup="manifest_deep"),
    Case("CORE-M13-02", "edf_ok", Status.PASSED, setup="refused_folder"),
    Case("CORE-M13-02", "edf_ok", Status.FAILED, setup="refused_folder_changed"),  # walked below it
    Case("CORE-M13-01", "edf_ok", Status.PASSED, setup="names_alike"),  # the reader takes its own manifest
    Case("CORE-M13-02", "edf_ok", Status.PASSED, setup="names_alike"),
    Case("CORE-M13-02", "edf_ok", Status.FAILED, setup="names_alike_missing"),
    Case("CORE-M13-03", "edf_ok", Status.PASSED, setup="steps_deepest"),
    Case("CORE-M13-03", "edf_ok", Status.FAILED, setup="steps_too_deep"),  # not counted as documented
    # --- P4 annotation (M10, A-80): fixtures of tools/gen_fixtures.py ---
    Case("CORE-M10-01", "annotation_continuous_ok", Status.PASSED, CONTINUOUS),  # mean kappa 0.667
    Case("CORE-M10-01", "annotation_continuous_issues", Status.FAILED, CONTINUOUS),  # mean kappa 0.024
    Case("CORE-M10-01", "edf_ok", Status.NOT_APPLICABLE),  # no annotations: one dataset-level finding
    Case(
        "CORE-M10-01",
        "annotation_continuous_ok",
        Status.PASSED,
        FILES_TABLE,
        setup="annotation_files_table",
    ),
    Case("CORE-M10-02", "annotation_continuous_ok", Status.PASSED, CONTINUOUS),
    Case("CORE-M10-02", "annotation_continuous_issues", Status.FAILED, CONTINUOUS),  # "Stage 2"
    Case("CORE-M10-02", "bids_events_issues", Status.FAILED),  # "stimx" not in events.json Levels
    Case("CORE-M10-03", "annotation_continuous_ok", Status.PASSED, CONTINUOUS),
    Case("CORE-M10-03", "annotation_continuous_issues", Status.FAILED, CONTINUOUS),  # 180-210 s unscored
    Case("CORE-M10-03", "annotation_continuous_ok", Status.NOT_APPLICABLE),  # events mode
    Case("CORE-M10-04", "annotation_continuous_ok", Status.PASSED, CONTINUOUS),
    Case("CORE-M10-04", "annotation_continuous_issues", Status.FAILED, CONTINUOUS),  # 80-90 s
    Case("CORE-M10-04", "bids_events_issues", Status.FAILED),  # two "standard" events overlap
    # --- P4 review (R7-R9): inputs that ended the run with exit 2 or were judged wrongly ---
    Case(
        "CORE-M10-01",
        "annotation_continuous_ok",
        Status.PASSED,
        CONTINUOUS,
        setup="annotation_marker_track",
    ),  # ANN03: the markers in night.edf are no rater
    Case(
        "CORE-M10-03",
        "annotation_continuous_ok",
        Status.PASSED,
        CONTINUOUS,
        setup="annotation_marker_track",
    ),  # ANN03: no coverage 0 for the markers
    Case(
        "CORE-M10-03",
        "annotation_continuous_ok",
        Status.FAILED,
        CONTINUOUS,
        setup="annotation_empty_scorer",
    ),  # ANN04: the empty scorer file has coverage 0
    Case(
        "CORE-M10-01",
        "annotation_continuous_ok",
        Status.NOT_CHECKABLE,
        CONTINUOUS,
        setup="annotation_negative_header",
    ),  # ANN01: annotation.unreadable
    Case("CORE-M10-01", "bids_events_issues", Status.PASSED, setup="events_overflow"),  # ANN00
    Case("CORE-M10-01", "bids_events_issues", Status.NOT_CHECKABLE, setup="events_many_annotators"),  # ANN05
    # --- P4 integration: CORE-M11-01 with [ai] labels = "annotations" (A-81) in the scopes all and train ---
    Case(
        "CORE-M11-01",
        "annotation_continuous_ok",
        Status.PASSED,
        TWO_SCORERS_LABELS,
        setup="annotation_split",
    ),  # every class at least 3 of 20 events
    Case(
        "CORE-M11-01",
        "annotation_continuous_issues",
        Status.FAILED,
        ANNOTATION_LABELS,
        setup="annotation_split",
    ),  # "Stage 2" 1 of 29 events
    Case("CORE-M11-01", "edf_ok", Status.NOT_CHECKABLE, '[ai]\nlabels = "annotations"\n'),  # no annotation
    # --- P6 consent (M14, A-30, A-91): vaults and records are built per case (consent_setups.py) ---
    Case("CORE-M14-01", "bids_ai_ok", Status.PASSED, setup="consent_all"),
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, setup="consent_no_training"),  # use_not_permitted
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, setup="consent_withdrawn"),  # sub-03 withdrew
    Case("CORE-M14-01", "bids_ai_ok", Status.PASSED, setup="consent_before_withdrawal"),
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, setup="consent_missing_subject"),  # sub-04 missing
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, setup="consent_future"),  # sub-05 not yet valid
    Case("CORE-M14-01", "bids_ai_ok", Status.EXCEPTED, setup="consent_excepted"),  # sub-02 / training
    # without consent data: not checkable (grey), failed with --strict or a configured [consent]
    Case("CORE-M14-01", "bids_ai_ok", Status.NOT_CHECKABLE),  # consent.no_vault
    Case("CORE-M14-01", "bids_ai_ok", Status.NOT_CHECKABLE, setup="consent_empty"),  # consent.no_consents
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, options=(("strict", True),)),
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, '[consent]\ndataset_uses = ["sharing"]\n'),
    Case("CORE-M14-01", "bids_ai_ok", Status.FAILED, setup="consent_empty", options=(("strict", True),)),
    # no needed use: not applicable, also under --strict; a single file has no vault
    Case("CORE-M14-01", "bids_ok", Status.NOT_APPLICABLE),
    Case("CORE-M14-01", "bids_ok", Status.NOT_APPLICABLE, options=(("strict", True),)),
    Case("CORE-M14-01", "edf_ok", Status.NOT_APPLICABLE, setup="consent_single_file"),
    # dataset_uses without splits
    Case("CORE-M14-01", "bids_ok", Status.FAILED, setup="consent_sharing_missing"),
    Case("CORE-M14-01", "bids_ok", Status.PASSED, setup="consent_sharing"),
    # a recording that needs a use, with an unknown subject (raw folder without mapping)
    Case("CORE-M14-01", "edf_ok", Status.NOT_CHECKABLE, setup="consent_subject_unknown"),
    Case(
        "CORE-M14-01", "edf_ok", Status.FAILED, setup="consent_subject_unknown", options=(("strict", True),)
    ),
    # --- P9 re-consent (M14-02, A-30, A-95; tests/rules/reconsent_setups.py) ---
    Case("CORE-M14-02", "bids_ai_ok", Status.PASSED, setup="reconsent_reached"),  # every version reached
    Case("CORE-M14-02", "bids_ai_ok", Status.PASSED, setup="reconsent_no_candidates"),  # for the dataset
    Case("CORE-M14-02", "bids_ai_ok", Status.FAILED, setup="reconsent_version_below"),
    Case("CORE-M14-02", "bids_ai_ok", Status.EXCEPTED, setup="reconsent_excepted"),
    # no risk judged: no vault, the empty template, only later risks, a single file
    Case("CORE-M14-02", "bids_ai_ok", Status.NOT_APPLICABLE),
    Case("CORE-M14-02", "bids_ai_ok", Status.NOT_APPLICABLE, setup="consent_all"),
    Case("CORE-M14-02", "bids_ai_ok", Status.NOT_APPLICABLE, setup="reconsent_future"),
    Case("CORE-M14-02", "edf_ok", Status.NOT_APPLICABLE, setup="consent_single_file"),
    # without consent data: not checkable, never failed (no --strict or [consent] effect)
    Case("CORE-M14-02", "bids_ai_ok", Status.NOT_CHECKABLE, setup="reconsent_no_consents"),
    Case("CORE-M14-02", "bids_ai_ok", Status.NOT_CHECKABLE, setup="reconsent_no_consents", options=STRICT),
    # --- P6 NeuroVault access log (NV03, A-30, A-90; tests/rules/vault_setups.py) ---
    Case("CORE-NV03-01", "edf_ok", Status.PASSED, setup="vault_intact"),
    Case("CORE-NV03-01", "edf_ok", Status.FAILED, setup="vault_broken"),  # vault.chain_broken
    Case("CORE-NV03-01", "edf_ok", Status.FAILED, setup="vault_log_missing"),  # never recreated silently
    Case("CORE-NV03-01", "edf_ok", Status.NOT_CHECKABLE),  # no vault: vault.not_found
    Case("CORE-NV03-01", "edf_ok", Status.NOT_CHECKABLE, options=(("strict", True),)),  # no escalation
    Case("CORE-NV03-01", "edf_ok", Status.NOT_CHECKABLE, setup="vault_locked"),  # vault.locked
    Case("CORE-NV03-01", "edf_ok", Status.NOT_CHECKABLE, setup="vault_unreadable"),  # vault.log_unreadable
    Case("CORE-NV03-01", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),  # a single file has no vault
    Case("CORE-NV03-02", "edf_ok", Status.PASSED, setup="vault_intact"),
    Case("CORE-NV03-02", "edf_ok", Status.FAILED, setup="vault_read_only"),  # A-30: warning and finding
    Case("CORE-NV03-02", "edf_ok", Status.FAILED, setup="vault_log_missing"),
    Case("CORE-NV03-02", "edf_ok", Status.NOT_CHECKABLE),
    Case("CORE-NV03-02", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),
    # --- P9 role register (NV04, A-30, A-93; tests/rules/register_setups.py), events before as_of - 1 day ---
    Case("CORE-NV04-01", "edf_ok", Status.PASSED, setup="reg_roles_permitted"),
    Case("CORE-NV04-01", "edf_ok", Status.FAILED, setup="reg_roles_action"),  # roles.action_not_allowed
    Case("CORE-NV04-01", "edf_ok", Status.FAILED, setup="reg_roles_unknown"),  # roles.role_unknown
    Case("CORE-NV04-01", "edf_ok", Status.FAILED, setup="reg_roles_object"),  # roles.object_not_allowed
    Case("CORE-NV04-01", "edf_ok", Status.FAILED, setup="reg_roles_star"),  # '*' does not cover '**'
    Case("CORE-NV04-01", "edf_ok", Status.EXCEPTED, setup="reg_roles_excepted"),  # subkey data_steward/check
    Case("CORE-NV04-01", "edf_ok", Status.NOT_CHECKABLE, setup="reg_roles_no_file"),  # roles.no_register
    Case("CORE-NV04-01", "edf_ok", Status.NOT_CHECKABLE, setup="reg_roles_empty"),  # roles.empty
    Case("CORE-NV04-01", "edf_ok", Status.NOT_CHECKABLE, setup="reg_roles_no_role"),  # roles.role_missing
    Case("CORE-NV04-01", "edf_ok", Status.NOT_APPLICABLE, setup="reg_roles_late"),  # roles.no_events
    Case("CORE-NV04-01", "edf_ok", Status.NOT_CHECKABLE),  # no vault: vault.not_found
    Case("CORE-NV04-01", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),  # a single file has no vault
    # --- P9 retention and impact assessment (NV05, A-30, A-94) ---
    Case("CORE-NV05-01", "edf_ok", Status.PASSED, setup="reg_complete"),
    Case("CORE-NV05-01", "edf_ok", Status.FAILED, setup="reg_template"),  # retention.entry_missing
    Case("CORE-NV05-01", "edf_ok", Status.FAILED, setup="reg_no_retention"),  # retention.no_file
    Case("CORE-NV05-01", "edf_ok", Status.FAILED, setup="reg_object_missing"),  # retention.object_missing
    Case("CORE-NV05-01", "edf_ok", Status.FAILED, setup="reg_log_truncated"),  # retention.log_truncated
    Case("CORE-NV05-01", "edf_ok", Status.NOT_CHECKABLE),
    Case("CORE-NV05-01", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),
    Case("CORE-NV05-02", "edf_ok", Status.PASSED, setup="reg_complete"),  # one edited file suffices
    Case("CORE-NV05-02", "edf_ok", Status.FAILED, setup="reg_template"),  # pia.template_unedited
    Case("CORE-NV05-02", "edf_ok", Status.FAILED, setup="reg_pia_missing"),  # pia.missing
    Case("CORE-NV05-02", "edf_ok", Status.FAILED, setup="reg_pia_open"),  # pia.fields_open
    Case("CORE-NV05-02", "edf_ok", Status.NOT_CHECKABLE),
    Case("CORE-NV05-02", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),
    Case("CORE-NV05-03", "edf_ok", Status.PASSED, setup="reg_complete"),  # min_until in 2029
    Case("CORE-NV05-03", "edf_ok", Status.FAILED, setup="reg_ending"),  # retention.ending (41 days)
    Case("CORE-NV05-03", "edf_ok", Status.FAILED, setup="reg_ended"),  # retention.ended
    Case("CORE-NV05-03", "edf_ok", Status.FAILED, setup="reg_review_due"),  # retention.review_due
    Case("CORE-NV05-03", "edf_ok", Status.NOT_APPLICABLE, setup="reg_template"),  # retention.no_entries
    Case("CORE-NV05-03", "edf_ok", Status.NOT_CHECKABLE),
    Case("CORE-NV05-03", "edf_ok/rec_a.edf", Status.NOT_APPLICABLE),
]

# P7 gbt47127 (A-113): the complete GB/T data set built from bids_ok passes every rule (the timestamp
# rule on a file name with a timestamp); each rule fails with its own change (gbt47127_setups.FAILING)
GBT = ("gbt47127",)
CASES += [
    Case(rule, "bids_ok", Status.PASSED, rulepacks=GBT, setup="gbt_ok")
    for rule in sorted(FAILING)
    if rule != "GBT47127-STO-011"
]
CASES += [Case("GBT47127-STO-011", "bids_ok", Status.PASSED, rulepacks=GBT, setup="gbt_timestamp_ok")]
CASES += [
    Case(rule, "bids_ok", Status.FAILED, rulepacks=GBT, setup=f"gbt_{rule.split('-', 1)[1].lower()}")
    for rule in sorted(FAILING)
]

# P8 yyt2029 (A-118 to A-121): every evidence rule passes with a filed document and is evidence_open without
# one, a semi-automatic one fails when the document is missing; the automatic rules on fixtures and setups
# (yyt2029_setups). Stated values are rule parameters in the toml (-1 = not stated: not checkable).
EVIDENCE = evidence_rules()
SEMI_EVIDENCE = [
    rule.id
    for rule in load_rulepack(
        resources.files("neurogrid.rulepacks").joinpath("yyt2029.yaml").read_bytes(), "b"
    ).pack.rules
    if rule.check == "evidence.document" and rule.verification.value == "semi_automatic"
]
CASES += [Case(rule, "edf_ok", Status.PASSED, rulepacks=YYT, setup="yyt_evidence") for rule in EVIDENCE]
CASES += [Case(rule, "edf_ok", Status.EVIDENCE_OPEN, rulepacks=YYT) for rule in EVIDENCE]
CASES += [
    Case(rule, "edf_ok", Status.FAILED, rulepacks=YYT, setup="yyt_evidence_missing") for rule in SEMI_EVIDENCE
]


def _params(rule: str, **values: float) -> str:
    return f'[rules."{rule}".params]\n' + "".join(f"{name} = {value}\n" for name, value in values.items())


CASES += [
    Case("YYT2029-STO-002", "bids_ok", Status.PASSED, rulepacks=YYT),  # BIDS
    Case("YYT2029-STO-002", "edf_ok", Status.FAILED, rulepacks=YYT),  # raw folder
    Case("YYT2029-ACQ-009", "bids_ok", Status.PASSED, rulepacks=YYT),  # the BIDS datatype eeg
    Case("YYT2029-ACQ-009", "edf_ok", Status.FAILED, rulepacks=YYT),  # types only from header labels
    Case("YYT2029-ACQ-014", "edf_ok", Status.PASSED, _params("YYT2029-ACQ-014", max_uvpp=1e9), rulepacks=YYT),
    Case(
        "YYT2029-ACQ-014",
        "edf_ok",
        Status.FAILED,
        _params("YYT2029-ACQ-014", max_uv2_per_hz=1e-12),
        rulepacks=YYT,
    ),
    Case("YYT2029-ACQ-014", "edf_ok", Status.NOT_CHECKABLE, rulepacks=YYT),  # no stated value
    Case(
        "YYT2029-ACQ-015", "edf_ok", Status.PASSED, _params("YYT2029-ACQ-015", max_uvrms=1e9), rulepacks=YYT
    ),
    Case(
        "YYT2029-ACQ-015", "edf_ok", Status.FAILED, _params("YYT2029-ACQ-015", max_uvrms=1e-12), rulepacks=YYT
    ),
    Case("YYT2029-ACQ-016", "edf_ok", Status.PASSED, rulepacks=YYT),
    Case("YYT2029-ACQ-016", "edf_ok", Status.NOT_CHECKABLE, rulepacks=YYT, setup="yyt_unreadable"),
    Case("YYT2029-ACQ-017", "edf_ok", Status.PASSED, rulepacks=YYT),  # EDF: digital and physical range
    Case("YYT2029-ACQ-017", "eeglab_ok", Status.FAILED, rulepacks=YYT),  # floating-point data
    Case("YYT2029-ACQ-037", "bids_ai_ok", Status.PASSED, rulepacks=YYT),  # age and sex of every subject
    Case("YYT2029-ACQ-037", "bids_ok", Status.FAILED, rulepacks=YYT),  # participants.tsv without them
    Case("YYT2029-ANN-002", "bids_ok", Status.PASSED, rulepacks=YYT),  # stim
    Case("YYT2029-ANN-002", "annotation_continuous_ok", Status.FAILED, rulepacks=YYT),  # sleep stage texts
    Case("YYT2029-ANN-003", "bids_ok", Status.PASSED, rulepacks=YYT, setup="yyt_events"),  # sample column
    Case("YYT2029-ANN-003", "bids_ok", Status.FAILED, rulepacks=YYT),  # onsets in seconds only
    Case("YYT2029-ANN-004", "bids_ok", Status.PASSED, rulepacks=YYT),
    Case("YYT2029-ANN-004", "bids_ok", Status.FAILED, rulepacks=YYT, setup="yyt_events_one"),  # sub-02 bare
    Case("YYT2029-ANN-004", "edf_ok", Status.NOT_CHECKABLE, rulepacks=YYT),  # no labels anywhere
    Case("YYT2029-ANN-006", "bids_ok", Status.PASSED, '[annotation]\nvocabulary = ["stim"]\n', rulepacks=YYT),
    Case("YYT2029-ANN-006", "bids_events_issues", Status.FAILED, rulepacks=YYT),  # codes outside the Levels
    Case("YYT2029-ANN-006", "bids_ok", Status.NOT_CHECKABLE, rulepacks=YYT),  # no vocabulary
    Case(
        "YYT2029-ANN-009",
        "bids_ok",
        Status.PASSED,
        COLUMNS + _params("YYT2029-ANN-009", max_s=0.05),
        rulepacks=YYT,
        setup="yyt_events",
    ),  # ΔT 0.01 s
    Case(
        "YYT2029-ANN-009",
        "bids_ok",
        Status.FAILED,
        COLUMNS + _params("YYT2029-ANN-009", max_s=0.001),
        rulepacks=YYT,
        setup="yyt_events",
    ),
    Case("YYT2029-ANN-009", "bids_ok", Status.NOT_CHECKABLE, rulepacks=YYT, setup="yyt_events"),  # no column
    Case(
        "YYT2029-ANN-010",
        "bids_ok",
        Status.PASSED,
        COLUMNS + _params("YYT2029-ANN-010", max_rate_percent=10),
        rulepacks=YYT,
        setup="yyt_events",
    ),  # η 9.09 %
    Case(
        "YYT2029-ANN-010",
        "bids_ok",
        Status.FAILED,
        COLUMNS + _params("YYT2029-ANN-010", max_offset_s=0.2),
        rulepacks=YYT,
        setup="yyt_events",
    ),  # end difference 0.3 s
    Case(
        "YYT2029-PROC-008",
        "bids_ok",
        Status.PASSED,
        COLUMNS + _params("YYT2029-PROC-008", max_abs_mean_s=0.01),
        rulepacks=YYT,
        setup="yyt_events",
    ),  # mean 5 ms
    Case(
        "YYT2029-PROC-008",
        "bids_ok",
        Status.FAILED,
        COLUMNS + _params("YYT2029-PROC-008", max_abs_mean_s=0.001),
        rulepacks=YYT,
        setup="yyt_events",
    ),
    Case("YYT2029-ACC-001", "edf_ok", Status.PASSED, rulepacks=YYT, setup="reg_roles_permitted"),
    Case("YYT2029-ACC-001", "edf_ok", Status.FAILED, rulepacks=YYT, setup="reg_roles_empty"),  # roles: []
    Case("YYT2029-ACC-001", "edf_ok", Status.NOT_CHECKABLE, rulepacks=YYT),  # no vault
    Case("YYT2029-ACC-004", "edf_ok", Status.PASSED, rulepacks=YYT, setup="yyt_vault_terminal"),
    Case("YYT2029-ACC-004", "edf_ok", Status.FAILED, rulepacks=YYT, setup="yyt_vault_plain"),  # no terminal
]


def builtin_rule_ids() -> set[str]:
    ids: set[str] = set()
    for entry in resources.files("neurogrid.rulepacks").iterdir():
        if entry.name.endswith(".yaml"):
            pack = load_rulepack(entry.read_text(encoding="utf-8"), origin="builtin").pack
            ids.update(rule.id for rule in pack.rules)
    return ids


# Statuses per rule of one run, keyed by fixture, configuration and rule packs. A run is deterministic, so
# the cases of the same run share it: the signal quality sample (M06/M09) costs seconds per recording.
_RUNS: dict[tuple[object, ...], dict[str, set[Status]]] = {}


def statuses(case: Case, tmp_path: Path) -> set[Status]:
    key = (case.folder, case.config, case.rulepacks, case.setup, case.options)
    if key not in _RUNS:
        config_path = None
        if case.config:
            config_path = tmp_path / "neurogrid.toml"
            config_path.write_text(case.config, encoding="utf-8")
        target, extra = FIX / case.folder, {}
        if case.setup:
            target, extra = SETUPS[case.setup](FIX / case.folder, tmp_path / "setup")
        options = {**dict(case.options), **extra}
        results = pipeline.run_check(
            target,
            pipeline.CheckOptions(config_path=config_path, rulepacks=case.rulepacks, **options),  # type: ignore[arg-type]
        )
        by_rule: dict[str, set[Status]] = {}
        for finding in results.findings:
            by_rule.setdefault(finding.rule_id, set()).add(finding.status)
        for passed in results.passed:
            by_rule.setdefault(passed.rule_id, set()).add(Status.PASSED)
        _RUNS[key] = by_rule
    return set(_RUNS[key].get(case.rule, set()))


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c.rule}-{c.folder}-{c.expected.value}")
def test_rule_case(case: Case, tmp_path: Path) -> None:
    found = statuses(case, tmp_path)
    if case.expected is Status.PASSED:
        assert found == {Status.PASSED}
    else:
        assert case.expected in found


def test_every_builtin_rule_has_positive_and_negative_case() -> None:
    positive = {c.rule for c in CASES if c.expected is Status.PASSED}
    negative = {c.rule for c in CASES if c.expected is not Status.PASSED}
    missing = sorted((builtin_rule_ids() - positive) | (builtin_rule_ids() - negative))
    assert not missing, f"rules without positive and negative case: {missing}"


# --- P6: M14 and CORE-M13-01 under --strict and [consent] (p6 decisions 6, A-82 note, A-91) -----------------


def _severities(tmp_path: Path, name: str, *, strict: bool, consent: bool) -> dict[str, tuple[str, str]]:
    """rule -> (status, effective severity) of CORE-M13-01 and CORE-M14-01 on bids_ai_ok without a manifest
    and without a vault."""
    config_path = None
    if consent:
        config_path = tmp_path / f"{name}.toml"
        config_path.write_text('[consent]\ndataset_uses = ["sharing"]\n', encoding="utf-8")
    results = pipeline.run_check(
        FIX / "bids_ai_ok", pipeline.CheckOptions(config_path=config_path, strict=strict, work_base=tmp_path)
    )
    return {
        f.rule_id: (f.status.value, f.severity.value)
        for f in results.findings
        if f.rule_id in ("CORE-M13-01", "CORE-M14-01")
    }


def test_consent_configuration_and_strict_mode_act_independently(tmp_path: Path) -> None:
    """[consent] does not escalate CORE-M13-01 (it keeps its strict_severity: a warning without --strict);
    M14 never uses strict_severity: its severity is always error, strict and [consent] change only its status
    (no consent data: not checkable -> failed). Under --strict both apply."""
    plain = _severities(tmp_path, "plain", strict=False, consent=False)
    assert plain == {"CORE-M13-01": ("failed", "warning"), "CORE-M14-01": ("not_checkable", "error")}
    configured = _severities(tmp_path, "consent", strict=False, consent=True)
    assert configured == {"CORE-M13-01": ("failed", "warning"), "CORE-M14-01": ("failed", "error")}
    strict = _severities(tmp_path, "strict", strict=True, consent=False)
    assert strict == {"CORE-M13-01": ("failed", "error"), "CORE-M14-01": ("failed", "error")}
