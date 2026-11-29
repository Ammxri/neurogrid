"""Cross-area tests of P8, the rule pack yyt2029 after the clause inventory (RP-02, RP-03, RP-06, RP-07,
RP-08, V-02, NV-F03; A-118 to A-123; DoD P8: every shall-clause a rule, coverage at least 60 %, no norm
wording).

A complete run through the command line: a BIDS dataset with events that carry reference and second-system
times, an evidence file that files one document for every evidence rule, a neurogrid.toml with the columns and
the stated values, and a vault whose events record a terminal. Two runs give byte-identical results; the
report lists the pack with its coverage in Chinese and English."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from neurogrid.cli import main
from neurogrid.kernel.engine import _coverage
from neurogrid.kernel.findings import Severity, SourceStatus, Verification
from neurogrid.kernel.rules import load_rulepack
from neurogrid.model.results import Results
from neurogrid.report.render import render_report

FIX = Path(__file__).parent.parent / "fixtures" / "synthetic"
AS_OF = "2026-11-29"
PACK = "yyt2029"
# events with reference and second-system times, as in tests/rules/yyt2029_setups.py (expected values there)
EVENTS = "onset\tduration\ttrial_type\tsample\tref_onset\tref_duration\tsecond_onset\n" + "".join(
    f"{onset:.3f}\t{duration}\t{code}\t{round(onset * 256)}\t{ref:.3f}\t{ref_duration}\t{onset + 0.005:.3f}\n"
    for onset, duration, code, ref, ref_duration in (
        (1.0, "0", "A", 1.01, "n/a"),
        (3.0, "0", "B", 3.01, "n/a"),
        (5.0, "2.0", "C", 5.1, "2.2"),
        (8.0, "2.0", "A", 8.1, "2.2"),
    )
)
COLUMNS = (
    "[annotation]\n"
    'reference_onset_column = "ref_onset"\n'
    'reference_duration_column = "ref_duration"\n'
    'alignment_onset_column = "second_onset"\n'
)
STATED = (
    '[rules."YYT2029-ACQ-014".params]\nmax_uvpp = 1e9\n'
    '[rules."YYT2029-ACQ-015".params]\nmax_uvrms = 1e9\n'
    '[rules."YYT2029-ANN-009".params]\nmax_s = 0.05\n'
    '[rules."YYT2029-ANN-010".params]\nmax_onset_s = 0.2\nmax_offset_s = 0.5\nmax_rate_percent = 10\n'
    '[rules."YYT2029-PROC-008".params]\nmax_abs_mean_s = 0.01\nmax_variance_s2 = 0.001\n'
)


def evidence_rules() -> list[str]:
    return [rule.id for rule in _pack().pack.rules if rule.check == "evidence.document"]


def _pack() -> Any:
    return load_rulepack(
        resources.files("neurogrid.rulepacks").joinpath(f"{PACK}.yaml").read_bytes(), "builtin"
    )


def test_pack_is_the_clause_inventory() -> None:
    loaded = _pack()
    pack = loaded.pack
    assert pack.version == "0.2.0-draft" and pack.source_status is SourceStatus.INVENTORY and pack.norm
    assert len(pack.rules) == 78 and all(rule.clause != "TBD" for rule in pack.rules)
    must = {rule.clause for rule in pack.rules if rule.severity is Severity.ERROR}
    assert len(must) == 53
    assert _coverage([loaded]) == {PACK: 0.9811}  # A-16; at least 0.6 (DoD P8)
    strict = {
        clause
        for clause in must
        if all(
            r.verification is not Verification.MANUAL
            for r in pack.rules
            if r.clause == clause and r.severity is Severity.ERROR
        )
    }
    assert round(len(strict) / len(must), 4) == 0.8491  # every error rule of the clause not manual
    kinds = Counter((rule.severity.value, rule.verification.value) for rule in pack.rules)
    assert kinds == {
        ("error", "semi_automatic"): 51,
        ("error", "automatic"): 12,
        ("error", "manual"): 8,
        ("warning", "automatic"): 3,
        ("warning", "semi_automatic"): 2,
        ("warning", "manual"): 2,
    }
    assert {rule.severity for rule in pack.rules} == {Severity.ERROR, Severity.WARNING}  # no permission rule


def _run(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    with pytest.raises(SystemExit) as info:
        main(args)
    out, err = capsys.readouterr()
    return int(info.value.code or 0), out + err


def _dataset(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "data"
    shutil.copytree(FIX / "bids_ai_ok", folder)
    for table in folder.rglob("*_events.tsv"):
        table.write_text(EVENTS, encoding="utf-8")
    config = folder / ".neurogrid"
    config.mkdir(exist_ok=True)
    (config / "neurogrid.toml").write_text(
        COLUMNS + '[vault]\nrole = "data_steward"\n' + STATED, encoding="utf-8"
    )
    (config / "evidence").mkdir()
    (config / "evidence" / "description.txt").write_text("dataset description\n", encoding="utf-8")
    entries = "".join(
        f"  {rule}:\n    status: provided\n    document: .neurogrid/evidence/description.txt\n"
        for rule in evidence_rules()
    )
    (config / "evidence.yaml").write_text(f"format_version: 1\nevidence:\n{entries}", encoding="utf-8")
    (config / "vault").mkdir(exist_ok=True)
    monkeypatch.setenv("NEUROGRID_TERMINAL", "WS-07")
    code, out = _run(["vault", "init", str(folder)], capsys)
    assert code == 0, out
    roles = config / "vault" / "roles.yaml"
    roles.write_text(
        "format_version: 1\nroles:\n  - {role: data_steward, description: Prepares the dataset,"
        " actions: [read, check], objects: ['**']}\n",
        encoding="utf-8",
    )
    return folder


def _statuses(results: dict[str, Any]) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for finding in results["findings"]:
        if finding["rulepack"] == PACK:
            found.setdefault(finding["rule_id"], set()).add(finding["status"])
    for entry in results["passed"]:
        if entry["rule_id"].startswith("YYT2029-"):
            found.setdefault(entry["rule_id"], set()).add("passed")
    return found


def test_complete_run_is_byte_identical_and_judges_every_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _dataset(tmp_path, capsys, monkeypatch)
    written = []
    for name in ("1.json", "2.json"):
        target = tmp_path / name
        code, out = _run(
            ["check", str(folder), "--rulepack", PACK, "--out", str(target), "--as-of", AS_OF], capsys
        )
        assert code in (0, 1), out
        written.append(target.read_bytes())
    assert written[0] == written[1]  # NG-N03; the run's own events lie after the cut
    results = json.loads(written[0])
    assert results["summary"]["coverage"][PACK] == 0.9811
    statuses = _statuses(results)
    assert set(statuses) == {rule.id for rule in _pack().pack.rules}  # every rule judged
    for rule in evidence_rules():
        assert statuses[rule] == {"passed"}, rule
    for rule in (
        "YYT2029-ACQ-009",
        "YYT2029-ACQ-014",
        "YYT2029-ACQ-015",
        "YYT2029-ACQ-016",
        "YYT2029-ACQ-017",
        "YYT2029-ACQ-037",
        "YYT2029-STO-002",
        "YYT2029-ANN-003",
        "YYT2029-ANN-004",
        "YYT2029-ANN-009",
        "YYT2029-ANN-010",
        "YYT2029-PROC-008",
        "YYT2029-ACC-001",
    ):
        assert statuses[rule] == {"passed"}, (rule, statuses[rule])
    # the access events of vault init lie before the cut only from the next day on: not applicable here
    assert statuses["YYT2029-ACC-004"] <= {"passed", "not_applicable"}
    events = [
        json.loads(line) for line in (folder / ".neurogrid/vault/access.jsonl").read_text().splitlines()
    ]
    checks = [event for event in events if event["action"] == "check"]
    assert len(checks) == 2 and all(e["format_version"] == 2 and e["terminal"] == "WS-07" for e in checks)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_report_lists_the_pack_and_its_coverage(
    lang: str, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _dataset(tmp_path, capsys, monkeypatch)
    target = tmp_path / "r.json"
    code, out = _run(
        ["check", str(folder), "--rulepack", PACK, "--out", str(target), "--as-of", AS_OF], capsys
    )
    assert code in (0, 1), out
    html = render_report(Results.model_validate_json(target.read_bytes()), lang)
    assert "YYT2029-ACQ-014" in html and "YYT2029-ACC-004" in html
    assert "98.1" in html  # the coverage measure of the pack (A-16)
