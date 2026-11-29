"""The checks of the rule pack yyt2029 that NeuroGrid measures itself (P8; RP-02, RP-06, A-118 to A-121).

Most requirements of the norm are duties to record or describe something; their rules use evidence.document
(semi-automatic: the filed document exists, is no link and its hash matches, A-15; manual where a judgement
is needed). The checks below cover what the data show and the four test methods of the norm (RP-06: the
method as the norm names it, the clause cited at each check). Clause numbers are those of the norm; every
text here is NeuroGrid's own (A-55).

- ``yyt2029.metadata_format`` (clause 4, should): the dataset holds its metadata in a structured format,
  BIDS or GB/T 47127 (AF-13). A single file: not applicable.
- ``yyt2029.signal_type`` (5.2.4): per recording, the signal type is recorded by the layout (the BIDS
  datatype folder with its channels.tsv, the GB/T 47127 modality folder); the types NeuroGrid derives
  from the header labels of a raw folder are no record (AF-11).
- ``yyt2029.sampling_rate`` (5.2.7): per recording, every EEG channel has a sampling rate.
- ``yyt2029.resolution`` (5.2.8): per recording, every EEG channel has its resolution (physical units per
  digital step) from the header.
- ``yyt2029.line_noise`` and ``yyt2029.noise_floor`` (5.2.6, method 8.2.2 a and b; quality.noise): per EEG
  channel, measured in the streaming pass and compared with the value the dataset's maker states (rule
  parameters; -1 = not stated: not checkable, the measured value is reported).
- ``yyt2029.label_values`` (6.4, should): per annotated recording, every label value consists of digits or
  letters only. ``yyt2029.label_times`` (6.4, should): label times are sample indices (BrainVision markers,
  EEGLAB latencies, or an events.tsv with a filled ``sample`` column).
- ``yyt2029.labels_present`` (6.5.1): once the dataset carries labels at all, every signal recording carries
  labels in its data files (events.tsv, annotations of the file). Without any label anywhere it cannot be
  told whether the dataset needs annotation: not checkable (one dataset-level measurement).
- ``yyt2029.label_vocabulary`` (6.5.2): per annotated recording and label value: in the declared vocabulary
  (``[annotation] vocabulary``, else the events.json Levels of the code column). Without one: not checkable.
- ``yyt2029.time_difference`` (6.5.3, method 8.3.2.1): ΔT = |onset − reference| for the instant labels
  (duration 0 or n/a) of each events table, all of them (AF-4: every label instead of a sample of at least
  10 %); the reference times come from the column ``[annotation] reference_onset_column`` (AF-9). Value:
  max, mean and min of ΔT; the maximum is compared with the stated value.
- ``yyt2029.segment_deviation`` (6.5.3, method 8.3.2.2): for the segment labels (duration > 0) with a
  reference onset and duration (``reference_onset_column``, ``reference_duration_column``): the onset and end
  differences and the deviation rate η = |D_ref − D_label| / D_ref × 100 %; the maxima are compared.
- ``yyt2029.alignment`` (6.6, method 8.3.3): for the events with a time in both systems (``onset`` and
  ``[annotation] alignment_onset_column``), the error series e = second − onset; its mean (absolute) and
  variance (population) are compared with the stated values.
- ``yyt2029.roles`` (7.8): the role register of NeuroVault (roles.yaml) exists and lists roles.
- ``yyt2029.access_log`` (7.9): every event of the NeuroVault access log before the cut of CORE-NV04-01
  records the accessor (role or initials), the time, the terminal and the operation (action and objects);
  events written before the field ``terminal`` existed (format version 1) have none (A-121, AF-8).

Values from files are never shown as text: label values only as counts (A-51).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
from typing import Any

from neurogrid.checks import access, annotation
from neurogrid.checks import gbt47127 as gbt_checks
from neurogrid.checks.context import CheckContext, RecordingState
from neurogrid.io.annotations import AnnotatedRecording, AnnotationsUnreadable, read_events
from neurogrid.io.bids import no_value
from neurogrid.kernel.errors import InputError
from neurogrid.kernel.rules import CheckSpec, Evaluation, Measurement, ParamSpec, ParamValue, is_true
from neurogrid.vault import ledger
from neurogrid.vault import lock as vault_lock
from neurogrid.vault import roles as vault_roles
from neurogrid.vault.lock import VaultLocked

METADATA_FORMAT = "yyt2029.metadata_format"
SIGNAL_TYPE = "yyt2029.signal_type"
SAMPLING_RATE = "yyt2029.sampling_rate"
RESOLUTION = "yyt2029.resolution"
LINE_NOISE = "yyt2029.line_noise"
NOISE_FLOOR = "yyt2029.noise_floor"
LABEL_VALUES = "yyt2029.label_values"
LABEL_TIMES = "yyt2029.label_times"
LABELS_PRESENT = "yyt2029.labels_present"
LABEL_VOCABULARY = "yyt2029.label_vocabulary"
TIME_DIFFERENCE = "yyt2029.time_difference"
SEGMENT_DEVIATION = "yyt2029.segment_deviation"
ALIGNMENT = "yyt2029.alignment"
ROLES = "yyt2029.roles"
ACCESS_LOG = "yyt2029.access_log"

STREAM_CHECKS = frozenset({LINE_NOISE, NOISE_FLOOR})
NOT_STATED = -1  # the default of a stated value: not stated, the rule is not checkable
DATASET = "dataset"
SAMPLE_SOURCES = frozenset({"vmrk", "eeglab_event"})  # sources whose label times are sample positions
_ALNUM = re.compile(r"[0-9A-Za-z]+")
# every reason key of this module (some pass through variables), for the language tables
REASONS = (
    "yyt2029.single_file",
    "yyt2029.no_metadata_format",
    "yyt2029.signal_type_not_recorded",
    "yyt2029.rate_missing",
    "yyt2029.resolution_missing",
    "yyt2029.no_stated_value",
    "yyt2029.label_values_not_alphanumeric",
    "yyt2029.label_times_not_samples",
    "yyt2029.no_labels",
    "yyt2029.no_labels_anywhere",
    "yyt2029.labels_missing",
    "yyt2029.no_vocabulary",
    "yyt2029.column_not_set",
    "yyt2029.no_event_table",
    "yyt2029.event_table_unreadable",
    "yyt2029.column_missing",
    "yyt2029.no_instant_labels",
    "yyt2029.no_segment_labels",
    "yyt2029.no_paired_events",
    "yyt2029.no_events",
    "yyt2029.access_fields_missing",
    "noise.no_floor_band",
)


def _claims(*pairs: tuple[str, str]) -> Callable[[Measurement, Mapping[str, ParamValue]], Evaluation]:
    """An evaluator comparing measured values (keys of the value mapping, or the scalar value for key "")
    with the stated values (parameters; negative = not stated). Not stated at all: not checkable."""

    def evaluate(measurement: Measurement, params: Mapping[str, ParamValue]) -> Evaluation:
        stated = {name: params[name] for name, _key in pairs if float(params[name]) >= 0}
        if not stated:
            return Evaluation(passed=False, not_checkable="yyt2029.no_stated_value")
        value = measurement.value

        def measured(key: str) -> float:
            return float(value[key] if key else value)

        passed = all(measured(key) <= float(params[name]) for name, key in pairs if name in stated)
        return Evaluation(passed=passed, threshold=stated)

    return evaluate


def _within_abs(measurement: Measurement, params: Mapping[str, ParamValue]) -> Evaluation:
    """8.3.3: |mean| and variance of the error series against the stated values."""
    stated = {
        name: params[name] for name in ("max_abs_mean_s", "max_variance_s2") if float(params[name]) >= 0
    }
    if not stated:
        return Evaluation(passed=False, not_checkable="yyt2029.no_stated_value")
    value = measurement.value
    passed = True
    if "max_abs_mean_s" in stated:
        passed &= abs(float(value["mean_s"])) <= float(stated["max_abs_mean_s"])
    if "max_variance_s2" in stated:
        passed &= float(value["variance_s2"]) <= float(stated["max_variance_s2"])
    return Evaluation(passed=passed, threshold=stated)


def _stated(name: str) -> dict[str, ParamSpec]:
    return {name: ParamSpec("number", NOT_STATED)}


SPECS = (
    CheckSpec(id=METADATA_FORMAT, evaluate=is_true),
    CheckSpec(id=SIGNAL_TYPE, evaluate=is_true),
    CheckSpec(id=SAMPLING_RATE, evaluate=is_true),
    CheckSpec(id=RESOLUTION, evaluate=is_true),
    CheckSpec(
        id=LINE_NOISE,
        evaluate=_claims(("max_uvpp", "uvpp"), ("max_uv2_per_hz", "uv2_per_hz")),
        params={**_stated("max_uvpp"), **_stated("max_uv2_per_hz")},
    ),
    CheckSpec(id=NOISE_FLOOR, evaluate=_claims(("max_uvrms", "")), params=_stated("max_uvrms")),
    CheckSpec(id=LABEL_VALUES, evaluate=is_true),
    CheckSpec(id=LABEL_TIMES, evaluate=is_true),
    CheckSpec(id=LABELS_PRESENT, evaluate=is_true),
    CheckSpec(id=LABEL_VOCABULARY, evaluate=is_true),
    CheckSpec(id=TIME_DIFFERENCE, evaluate=_claims(("max_s", "max_s")), params=_stated("max_s")),
    CheckSpec(
        id=SEGMENT_DEVIATION,
        evaluate=_claims(
            ("max_onset_s", "onset_max_s"),
            ("max_offset_s", "offset_max_s"),
            ("max_rate_percent", "rate_max_percent"),
        ),
        params={**_stated("max_onset_s"), **_stated("max_offset_s"), **_stated("max_rate_percent")},
    ),
    CheckSpec(
        id=ALIGNMENT,
        evaluate=_within_abs,
        params={**_stated("max_abs_mean_s"), **_stated("max_variance_s2")},
    ),
    CheckSpec(id=ROLES, evaluate=is_true),
    CheckSpec(id=ACCESS_LOG, evaluate=is_true),
)


# --- helpers ------------------------------------------------------------------------------------------------


def _on_recording(rec: RecordingState, check_id: str, **kwargs: Any) -> Measurement:
    return Measurement(
        check_id=check_id, object=rec.object_id, file=rec.file, identity=rec.identity, **kwargs
    )


def _on_object(obj: AnnotatedRecording, check_id: str, **kwargs: Any) -> Measurement:
    return Measurement(
        check_id=check_id,
        object=obj.found.display_id,
        file=obj.found.display_file,
        identity=obj.found.identity,
        **kwargs,
    )


def _dataset(check_id: str, **kwargs: Any) -> Measurement:
    return Measurement(check_id=check_id, object=DATASET, **kwargs)


def _unreadable(rec: RecordingState, check_id: str) -> Measurement | None:
    """The reason a recording has nothing to judge: an annotation-only file, an unreadable header."""
    if rec.annotations_only:
        return _on_recording(rec, check_id, state="not_applicable", reason="recording.annotations_only")
    if rec.recording is None:
        return _on_recording(rec, check_id, state="not_checkable", reason="header.unreadable")
    if not rec.recording.eeg_channels:
        return _on_recording(rec, check_id, state="not_checkable", reason="signal.no_eeg_channels")
    return None


def _number(cell: str | None) -> float | None:
    if cell is None or no_value(cell):
        return None
    try:
        value = float(cell)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


# --- clause 4, 5.2.4, 5.2.7, 5.2.8 --------------------------------------------------------------------------


def measure_metadata_format(ctx: CheckContext) -> list[Measurement]:
    """Clause 4 (should): a metadata format fit for chapters 5 to 7 (AF-13: BIDS or GB/T 47127)."""
    if ctx.scan.single_file:
        return [_dataset(METADATA_FORMAT, state="not_applicable", reason="yyt2029.single_file")]
    layout = "bids" if ctx.scan.is_bids else "gbt47127" if ctx.scan.is_gbt47127 else "raw"
    structured = layout != "raw"
    return [
        _dataset(
            METADATA_FORMAT,
            value=structured,
            reason=None if structured else "yyt2029.no_metadata_format",
            details={"layout": layout},
        )
    ]


def measure_signal_type(ctx: CheckContext) -> list[Measurement]:
    """5.2.4: the signal type is recorded by the layout (AF-11)."""
    layout = "bids" if ctx.scan.is_bids else "gbt47127" if ctx.scan.is_gbt47127 else "raw"
    out: list[Measurement] = []
    for rec in ctx.recordings:
        missing = _unreadable(rec, SIGNAL_TYPE)
        if missing is not None:
            out.append(missing)
            continue
        recorded = layout != "raw"
        out.append(
            _on_recording(
                rec,
                SIGNAL_TYPE,
                value=recorded,
                reason=None if recorded else "yyt2029.signal_type_not_recorded",
                details={"layout": layout},
            )
        )
    return out


def measure_sampling_rate(ctx: CheckContext) -> list[Measurement]:
    """5.2.7: every EEG channel has a sampling rate."""
    out: list[Measurement] = []
    for rec in ctx.recordings:
        missing = _unreadable(rec, SAMPLING_RATE)
        if missing is not None:
            out.append(missing)
            continue
        assert rec.recording is not None
        without = sum(1 for ch in rec.recording.eeg_channels if not ch.sampling_rate_hz)
        out.append(
            _on_recording(
                rec,
                SAMPLING_RATE,
                value=without == 0,
                reason=None if without == 0 else "yyt2029.rate_missing",
                details={"channels": len(rec.recording.eeg_channels), "without": without},
            )
        )
    return out


def measure_resolution(ctx: CheckContext) -> list[Measurement]:
    """5.2.8: every EEG channel has its resolution (physical units per digital step)."""
    out: list[Measurement] = []
    for rec in ctx.recordings:
        missing = _unreadable(rec, RESOLUTION)
        if missing is not None:
            out.append(missing)
            continue
        assert rec.recording is not None
        without = sum(1 for ch in rec.recording.eeg_channels if not ch.resolution)
        out.append(
            _on_recording(
                rec,
                RESOLUTION,
                value=without == 0,
                reason=None if without == 0 else "yyt2029.resolution_missing",
                details={"channels": len(rec.recording.eeg_channels), "without": without},
            )
        )
    return out


# --- 5.2.6 with 8.2.2: system noise ----------------------------------------------------------------------


def _stream_unavailable(rec: RecordingState, check_id: str) -> Measurement | None:
    missing = _unreadable(rec, check_id)
    if missing is not None:
        return missing
    result = rec.quality
    if result is None or result.stream is None:
        reason = result.reason if result is not None and result.reason else "quality.not_computed"
        return _on_recording(rec, check_id, state="not_checkable", reason=reason)
    return None


def measure_line_noise(ctx: CheckContext) -> list[Measurement]:
    """8.2.2 a: per EEG channel the largest line component (µVpp and µV²/Hz) over f0 and its harmonics."""
    out: list[Measurement] = []
    for rec in ctx.recordings:
        missing = _stream_unavailable(rec, LINE_NOISE)
        if missing is not None:
            out.append(missing)
            continue
        assert rec.quality is not None and rec.quality.stream is not None
        common = {
            "line_frequency_hz": rec.quality.line_frequency_hz,
            "line_frequency_source": rec.quality.line_frequency_source,
        }
        for channel in rec.quality.stream.channels:
            found = channel.noise_line
            if channel.noise_line_state != "measured" or found is None:
                state = "not_applicable" if channel.noise_line_state == "not_applicable" else "not_checkable"
                out.append(
                    _on_recording(
                        rec,
                        LINE_NOISE,
                        subkey=channel.name,
                        channel=channel.name,
                        state=state,
                        reason=channel.noise_line_reason,
                        details=common,
                    )
                )
                continue
            details = {
                **common,
                "uvpp_at_hz": found.uvpp_hz,
                "uv2_per_hz_at_hz": found.uv2_per_hz_hz,
                "harmonics": found.harmonics,
            }
            out.append(
                _on_recording(
                    rec,
                    LINE_NOISE,
                    subkey=channel.name,
                    channel=channel.name,
                    value={"uvpp": found.uvpp, "uv2_per_hz": found.uv2_per_hz},
                    details=details,
                )
            )
    return out


def measure_noise_floor(ctx: CheckContext) -> list[Measurement]:
    """8.2.2 b: per EEG channel the RMS (µV) after the band-pass near half the sampling rate."""
    out: list[Measurement] = []
    for rec in ctx.recordings:
        missing = _stream_unavailable(rec, NOISE_FLOOR)
        if missing is not None:
            out.append(missing)
            continue
        assert rec.quality is not None and rec.quality.stream is not None
        for channel in rec.quality.stream.channels:
            details: dict[str, Any] = {}
            if channel.noise_floor_band_hz is not None:
                details["band_hz"] = list(channel.noise_floor_band_hz)
            if channel.noise_floor_state != "measured" or channel.noise_floor_uvrms is None:
                out.append(
                    _on_recording(
                        rec,
                        NOISE_FLOOR,
                        subkey=channel.name,
                        channel=channel.name,
                        state="not_checkable",
                        reason=channel.noise_floor_reason,
                        details=details,
                    )
                )
                continue
            out.append(
                _on_recording(
                    rec,
                    NOISE_FLOOR,
                    subkey=channel.name,
                    channel=channel.name,
                    value=channel.noise_floor_uvrms,
                    details=details,
                )
            )
    return out


# --- 6.4, 6.5.1, 6.5.2: labels ----------------------------------------------------------------------------


def _objects(ctx: CheckContext, check_id: str) -> tuple[list[Measurement], list[AnnotatedRecording]]:
    """Not checkable for the objects whose annotations cannot be read, and the readable signal objects;
    an annotation-only file that belongs to no recording is no data file of its own and left out."""
    issues: list[Measurement] = []
    readable: list[AnnotatedRecording] = []
    for obj in ctx.annotations().objects:
        if obj.unassigned:
            continue
        if obj.issue:
            issues.append(_on_object(obj, check_id, state="not_checkable", reason=obj.issue))
        else:
            readable.append(obj)
    return issues, readable


def _labelled(
    ctx: CheckContext,
    check_id: str,
    judge: Callable[[AnnotatedRecording], Measurement],
) -> list[Measurement]:
    out, readable = _objects(ctx, check_id)
    if not any(obj.annotations for obj in readable):
        return [*out, _dataset(check_id, state="not_applicable", reason="yyt2029.no_labels")]
    for obj in readable:
        if not obj.annotations:
            out.append(_on_object(obj, check_id, state="not_applicable", reason="yyt2029.no_labels"))
        else:
            out.append(judge(obj))
    return out


def measure_label_values(ctx: CheckContext) -> list[Measurement]:
    """6.4 (should): label values of digits or letters; only counts are shown (A-51)."""

    def judge(obj: AnnotatedRecording) -> Measurement:
        codes = {a.code for a in obj.annotations}
        other = sum(1 for code in codes if not _ALNUM.fullmatch(code))
        return _on_object(
            obj,
            LABEL_VALUES,
            value=other == 0,
            reason=None if other == 0 else "yyt2029.label_values_not_alphanumeric",
            details={"values": len(codes), "not_alphanumeric": other},
        )

    return _labelled(ctx, LABEL_VALUES, judge)


def _sample_column(ctx: CheckContext, obj: AnnotatedRecording) -> bool:
    """An events.tsv whose rows with a label value all carry a sample index."""
    try:
        table = read_events(ctx.root, obj.found.relative)
    except AnnotationsUnreadable:
        return False
    if table is None:
        return False
    sample = table.column("sample")
    code = table.column("trial_type") if table.column("trial_type") is not None else table.column("value")
    if sample is None or code is None:
        return False
    rows = [row for row in table.rows if not no_value(row[code])]
    return bool(rows) and all(_number(row[sample]) is not None for row in rows)


def measure_label_times(ctx: CheckContext) -> list[Measurement]:
    """6.4 (should): label times as sample indices."""

    def judge(obj: AnnotatedRecording) -> Measurement:
        sources = {track.source for track in obj.tracks if track.annotations}
        samples = all(
            source in SAMPLE_SOURCES or (source == "events_tsv" and _sample_column(ctx, obj))
            for source in sources
        )
        return _on_object(
            obj,
            LABEL_TIMES,
            value=samples,
            reason=None if samples else "yyt2029.label_times_not_samples",
            details={"sources": sorted(sources)},
        )

    return _labelled(ctx, LABEL_TIMES, judge)


def measure_labels_present(ctx: CheckContext) -> list[Measurement]:
    """6.5.1: once the dataset carries labels, every signal recording carries labels in its data files."""
    out, readable = _objects(ctx, LABELS_PRESENT)
    if not any(obj.annotations for obj in readable):
        return [*out, _dataset(LABELS_PRESENT, state="not_checkable", reason="yyt2029.no_labels_anywhere")]
    for obj in readable:
        present = bool(obj.annotations)
        out.append(
            _on_object(
                obj,
                LABELS_PRESENT,
                value=present,
                reason=None if present else "yyt2029.labels_missing",
                details={"labels": len(obj.annotations)},
            )
        )
    return out


def measure_label_vocabulary(ctx: CheckContext) -> list[Measurement]:
    """6.5.2: every label value is in the declared vocabulary (AF-6); per object and value as M10 shows it."""
    configured = annotation.settings(ctx).vocabulary
    out, readable = _objects(ctx, LABEL_VOCABULARY)
    if not any(obj.annotations for obj in readable):
        return [*out, _dataset(LABEL_VOCABULARY, state="not_applicable", reason="yyt2029.no_labels")]
    for obj in readable:
        vocabulary = configured or obj.vocabulary
        if not obj.annotations:
            out.append(_on_object(obj, LABEL_VOCABULARY, state="not_applicable", reason="yyt2029.no_labels"))
        elif not vocabulary:
            out.append(
                _on_object(obj, LABEL_VOCABULARY, state="not_checkable", reason="yyt2029.no_vocabulary")
            )
        else:
            out.extend(annotation.code_measurements(obj, vocabulary, LABEL_VOCABULARY))
    return out


# --- 6.5.3 with 8.3.2, 6.6 with 8.3.3: times of the events tables -----------------------------------------


@dataclass(frozen=True)
class _Table:
    """The events table of a recording: header names and the rows as column -> cell."""

    columns: tuple[str, ...]
    rows: tuple[Mapping[str, str], ...]

    def name(self, wanted: str) -> str | None:
        key = wanted.strip().casefold()
        return next((column for column in self.columns if column.casefold() == key), None)


def _gbt_events(ctx: CheckContext, relative: PurePosixPath) -> _Table | str | None:
    for _subject, _session, folder in gbt_checks.dataset(ctx).modality_folders():
        for signal in folder.signals:
            if signal.relative != relative:
                continue
            if len(signal.events) != 1:
                return None
            table = signal.events[0]
            if table.problem:
                return "yyt2029.event_table_unreadable"
            return _Table(table.columns, table.rows)
    return None


def _events_table(ctx: CheckContext, rec: RecordingState) -> _Table | str | None:
    """The events table of a recording (BIDS events.tsv by the inheritance principle, the GB/T 47127 event
    table), a reason key when it cannot be read, or None when there is none."""
    if ctx.scan.is_bids:
        try:
            table = read_events(ctx.root, rec.found.relative)
        except AnnotationsUnreadable:
            return "yyt2029.event_table_unreadable"
        if table is None:
            return None
        return _Table(table.columns, tuple(dict(zip(table.columns, row, strict=False)) for row in table.rows))
    if ctx.scan.is_gbt47127:
        return _gbt_events(ctx, rec.found.relative)
    return None


def _timed(
    ctx: CheckContext,
    check_id: str,
    configured: Sequence[str | None],
    measure: Callable[[RecordingState, _Table, Sequence[str]], Measurement],
) -> list[Measurement]:
    """Per recording with an events table: the configured columns resolved, then ``measure``. A column that
    is not configured: one dataset-level measurement, not checkable."""
    if any(not column for column in configured):
        return [_dataset(check_id, state="not_checkable", reason="yyt2029.column_not_set")]
    out: list[Measurement] = []
    for rec in ctx.recordings:
        if rec.annotations_only:
            out.append(
                _on_recording(rec, check_id, state="not_applicable", reason="recording.annotations_only")
            )
            continue
        table = _events_table(ctx, rec)
        if table is None:
            out.append(_on_recording(rec, check_id, state="not_applicable", reason="yyt2029.no_event_table"))
            continue
        if isinstance(table, str):
            out.append(_on_recording(rec, check_id, state="not_checkable", reason=table))
            continue
        names = [table.name(str(column)) for column in configured]
        absent = [str(c) for c, name in zip(configured, names, strict=True) if name is None]
        if absent:
            out.append(
                _on_recording(
                    rec,
                    check_id,
                    state="not_checkable",
                    reason="yyt2029.column_missing",
                    details={"columns": absent},
                )
            )
            continue
        out.append(measure(rec, table, [str(name) for name in names]))
    return out


def _stats(values: Sequence[float], prefix: str) -> dict[str, float]:
    return {f"{prefix}max_s": max(values), f"{prefix}mean_s": sum(values) / len(values)}


def measure_time_difference(ctx: CheckContext) -> list[Measurement]:
    """8.3.2.1: ΔT = |T_label − T_reference| over the instant labels (duration 0 or n/a)."""
    section = ctx.config.annotation

    def measure(rec: RecordingState, table: _Table, names: Sequence[str]) -> Measurement:
        onset, reference = names
        duration = table.name("duration")
        differences = []
        for row in table.rows:
            length = _number(row.get(duration)) if duration is not None else None
            if length not in (None, 0.0):
                continue
            label, ref = _number(row.get(onset)), _number(row.get(reference))
            if label is not None and ref is not None:
                differences.append(abs(label - ref))
        if not differences:
            return _on_recording(
                rec, TIME_DIFFERENCE, state="not_applicable", reason="yyt2029.no_instant_labels"
            )
        value = {**_stats(differences, ""), "min_s": min(differences), "count": len(differences)}
        return _on_recording(rec, TIME_DIFFERENCE, value=value)

    return _timed(ctx, TIME_DIFFERENCE, ("onset", section.reference_onset_column), measure)


def measure_segment_deviation(ctx: CheckContext) -> list[Measurement]:
    """8.3.2.2: onset and end differences and the deviation rate η of the segment labels (duration > 0)."""
    section = ctx.config.annotation

    def measure(rec: RecordingState, table: _Table, names: Sequence[str]) -> Measurement:
        onset, duration, ref_onset, ref_duration = names
        onsets, offsets, rates = [], [], []
        for row in table.rows:
            start, length = _number(row.get(onset)), _number(row.get(duration))
            ref_start, ref_length = _number(row.get(ref_onset)), _number(row.get(ref_duration))
            if None in (start, length, ref_start, ref_length):
                continue
            assert (
                start is not None and length is not None and ref_start is not None and ref_length is not None
            )
            if length <= 0 or ref_length <= 0:
                continue
            onsets.append(abs(start - ref_start))
            offsets.append(abs((start + length) - (ref_start + ref_length)))
            rates.append(abs(ref_length - length) / ref_length * 100.0)
        if not rates:
            return _on_recording(
                rec, SEGMENT_DEVIATION, state="not_applicable", reason="yyt2029.no_segment_labels"
            )
        value = {
            **_stats(onsets, "onset_"),
            **_stats(offsets, "offset_"),
            "rate_max_percent": max(rates),
            "rate_mean_percent": sum(rates) / len(rates),
            "count": len(rates),
        }
        return _on_recording(rec, SEGMENT_DEVIATION, value=value)

    configured = ("onset", "duration", section.reference_onset_column, section.reference_duration_column)
    return _timed(ctx, SEGMENT_DEVIATION, configured, measure)


def measure_alignment(ctx: CheckContext) -> list[Measurement]:
    """8.3.3: error series e = T_second − T_onset of the events with both times; mean and variance."""
    section = ctx.config.annotation

    def measure(rec: RecordingState, table: _Table, names: Sequence[str]) -> Measurement:
        first, second = names
        errors = []
        for row in table.rows:
            a, b = _number(row.get(first)), _number(row.get(second))
            if a is not None and b is not None:
                errors.append(b - a)
        if not errors:
            return _on_recording(rec, ALIGNMENT, state="not_applicable", reason="yyt2029.no_paired_events")
        mean = sum(errors) / len(errors)
        variance = sum((e - mean) ** 2 for e in errors) / len(errors)
        value = {"mean_s": mean, "variance_s2": variance, "count": len(errors)}
        return _on_recording(
            rec, ALIGNMENT, value=value, details={"min_s": min(errors), "max_s": max(errors)}
        )

    return _timed(ctx, ALIGNMENT, ("onset", section.alignment_onset_column), measure)


# --- 7.8, 7.9: NeuroVault -----------------------------------------------------------------------------------


def measure_roles(ctx: CheckContext) -> list[Measurement]:
    """7.8: the role register exists and lists roles (A-93)."""
    found = access.present_vault(ctx, ROLES)
    if isinstance(found, list):
        return found
    loaded = ctx.roles if ctx.roles is not None else vault_roles.load_for_check(found)
    register = access.register_file(ctx, found)
    if loaded.file is None:
        return access.measurement_at(ROLES, register, value=False, reason="roles.no_register")
    if not loaded.file.roles:
        return access.measurement_at(ROLES, register, value=False, reason="roles.empty")
    return access.measurement_at(ROLES, register, value=True, details={"roles": len(loaded.file.roles)})


def measure_access_log(ctx: CheckContext) -> list[Measurement]:
    """7.9: every event before the cut records accessor, time, terminal and operation (AF-8)."""
    found = access.present_vault(ctx, ACCESS_LOG)
    if isinstance(found, list):
        return found
    file = access.log_file(ctx, found)
    cut = access.event_cut(ctx.as_of or date.today())
    events = without_role = without_terminal = 0
    first: int | None = None
    try:
        size = ledger.snapshot(found, vault_lock.LOCK_TIMEOUT_S)
        for entry in ledger.iter_entries(found.log, size):
            event = entry.event
            if event is None or not event.time < cut:
                continue
            events += 1
            lacks_role, lacks_terminal = event.role is None, event.terminal is None
            without_role += lacks_role
            without_terminal += lacks_terminal
            if (lacks_role or lacks_terminal) and first is None:
                first = entry.line
    except VaultLocked:
        return access.measurement_at(ACCESS_LOG, file, state="not_checkable", reason="vault.locked")
    except FileNotFoundError:  # CORE-NV03-01 reports the missing log
        return access.measurement_at(ACCESS_LOG, file, state="not_checkable", reason="vault.log_missing")
    except (OSError, InputError):
        return access.measurement_at(ACCESS_LOG, file, state="not_checkable", reason="vault.log_unreadable")
    if not events:
        return access.measurement_at(ACCESS_LOG, file, state="not_applicable", reason="yyt2029.no_events")
    complete = without_role == 0 and without_terminal == 0
    details: dict[str, Any] = {
        "events": events,
        "without_role": without_role,
        "without_terminal": without_terminal,
    }
    if first is not None:
        details["first_line"] = first
    return access.measurement_at(
        ACCESS_LOG,
        file,
        value=complete,
        reason=None if complete else "yyt2029.access_fields_missing",
        details=details,
    )


MEASURERS = {
    METADATA_FORMAT: measure_metadata_format,
    SIGNAL_TYPE: measure_signal_type,
    SAMPLING_RATE: measure_sampling_rate,
    RESOLUTION: measure_resolution,
    LINE_NOISE: measure_line_noise,
    NOISE_FLOOR: measure_noise_floor,
    LABEL_VALUES: measure_label_values,
    LABEL_TIMES: measure_label_times,
    LABELS_PRESENT: measure_labels_present,
    LABEL_VOCABULARY: measure_label_vocabulary,
    TIME_DIFFERENCE: measure_time_difference,
    SEGMENT_DEVIATION: measure_segment_deviation,
    ALIGNMENT: measure_alignment,
    ROLES: measure_roles,
    ACCESS_LOG: measure_access_log,
}
