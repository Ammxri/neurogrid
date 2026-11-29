"""MET-02: every parameter of the check registry can be overridden in neurogrid.toml, and the override works.

Two levels:
- every parameter of every built-in rule takes the toml value (origin "config");
- every parameter of the registry changes the outcome on a fixture when overridden. A registry parameter
  without an entry in EFFECT_CASES fails the meta-test, so new thresholds cannot go untested. A parameter
  whose default means "not stated" (the test methods of yyt2029) states a value the fixture keeps in the
  first run (STATED_BASES) and a stricter one in the second.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from importlib import resources
from pathlib import Path

import pytest
from register_setups import REGISTER_SETUPS  # type: ignore[import-not-found]
from yyt2029_setups import COLUMNS, YYT2029_SETUPS  # type: ignore[import-not-found]

from neurogrid import pipeline
from neurogrid.checks.registry import REGISTRY
from neurogrid.kernel.findings import SourceStatus, Status
from neurogrid.kernel.rules import ParamValue, load_rulepack

FIX = Path(__file__).parent.parent / "fixtures" / "synthetic"
AS_OF = date(2026, 10, 11)
OVERRIDE_VALUES: dict[str, ParamValue] = {
    "number": 123.5,
    "integer": 7,
    "boolean": True,
    "string": "override",
}

# (check, parameter) -> (fixture, override value that turns the default "passed" into "failed")
EFFECT_CASES: dict[tuple[str, str], tuple[str, ParamValue]] = {
    ("signal.sampling_rate_min", "min_hz"): ("edf_ok", 1000),
    ("signal.sampling_rate_consistency", "min_hz"): ("edf_ok", 1000),
    ("impedance.max", "max_kohm"): ("bids_ok", 3),  # bids_ok documents 3.5 kOhm per electrode
    # P3 signal quality: edf_quality_ok passes every M06–M09 rule at the defaults with these measured values
    ("quality.bad_channels", "max_fraction"): ("edf_quality_ok", 0.02),  # P8 and Pz bad: 0.1
    ("quality.line_noise", "max_ratio"): ("edf_quality_ok", 0.001),  # 2.5 µV at 50 Hz: 0.0096–0.028
    ("quality.line_frequency", "min_factor"): ("edf_quality_ok", 0.05),  # 60/50 Hz medians 0.0023/0.0184
    ("quality.flatline", "max_fraction"): ("edf_quality_ok", 0.02),  # P8 flat in 2 of 70 windows: 0.029
    ("quality.clipping", "max_fraction"): ("edf_quality_ok", 0.02),  # P8 saturated in 2 of 70 windows
    ("quality.autoreject", "max_fraction"): ("edf_quality_ok", 0.02),  # 3 of 35 epochs rejected: 0.086
    ("quality.non_brain_components", "max_fraction"): ("edf_quality_ok", 0.1),  # 5 of 17 components: 0.29
    # P4 evidence area: gxdsl008 GX-03; edf_ok is stored as EDF, so allowing only BDF fails it
    ("structure.storage_format", "formats"): ("edf_ok", "BDF"),
    # P4 ai: classes A/B/C at 0.4/0.3/0.3 in every scope of bids_ai_ok (all, train, val, test)
    ("ai.class_balance", "min_share"): ("bids_ai_ok", 0.35),
    # P4 annotation: one object with three scorers, pairwise kappa 1.0 / 0.5 / 0.5 (mean 0.667)
    ("annotation.kappa", "min_kappa"): ("annotation_continuous_ok", 0.95),
    # P9 NV05-03: the entries end in 2029, about 1000 days after AS_OF; a reminder of 5000 days fails them
    ("retention.ending", "days"): ("edf_ok", 5000),
    # P8 yyt2029, the stated values of the test methods of chapter 8 (A-120); edf_ok measures 0.94–1.31 µVpp
    # and 0.15–0.29 µV²/Hz line noise and 1.98–2.13 µVrms noise floor over its 16 channels
    ("yyt2029.line_noise", "max_uvpp"): ("edf_ok", 0.5),
    ("yyt2029.line_noise", "max_uv2_per_hz"): ("edf_ok", 0.1),
    ("yyt2029.noise_floor", "max_uvrms"): ("edf_ok", 1),
    # yyt_events (tests/rules/yyt2029_setups.py): ΔT 0.01 s; onset 0.1 s, end 0.3 s, deviation rate 9.09 %;
    # error series of the second system mean 0.005 s, variance 1e-6 s²
    ("yyt2029.time_difference", "max_s"): ("bids_ok", 0.001),
    ("yyt2029.segment_deviation", "max_onset_s"): ("bids_ok", 0.05),
    ("yyt2029.segment_deviation", "max_offset_s"): ("bids_ok", 0.2),
    ("yyt2029.segment_deviation", "max_rate_percent"): ("bids_ok", 5),
    ("yyt2029.alignment", "max_abs_mean_s"): ("bids_ok", 0.001),
    ("yyt2029.alignment", "max_variance_s2"): ("bids_ok", 1e-7),
}
# (check, parameter) -> the value of the first run for a parameter whose default means "not stated" (the
# check is then not checkable, A-120): the first run states a value the fixture keeps, the second a stricter
STATED_BASES: dict[tuple[str, str], ParamValue] = {
    ("yyt2029.line_noise", "max_uvpp"): 2,
    ("yyt2029.line_noise", "max_uv2_per_hz"): 1,
    ("yyt2029.noise_floor", "max_uvrms"): 5,
    ("yyt2029.time_difference", "max_s"): 0.05,
    ("yyt2029.segment_deviation", "max_onset_s"): 0.2,
    ("yyt2029.segment_deviation", "max_offset_s"): 0.5,
    ("yyt2029.segment_deviation", "max_rate_percent"): 10,
    ("yyt2029.alignment", "max_abs_mean_s"): 0.01,
    ("yyt2029.alignment", "max_variance_s2"): 1e-5,
}
# check -> a setup (tests/rules) that makes the fixture a dataset the check can judge: a copy with a vault,
# a copy with events tables that hold the times of a reference and of a second system
EFFECT_SETUPS: dict[str, Callable[[Path, Path], tuple[Path, dict[str, object]]]] = {
    "retention.ending": REGISTER_SETUPS["reg_complete"],
    "yyt2029.time_difference": YYT2029_SETUPS["yyt_events"],
    "yyt2029.segment_deviation": YYT2029_SETUPS["yyt_events"],
    "yyt2029.alignment": YYT2029_SETUPS["yyt_events"],
}
VAULT_SETUPS = {"retention.ending"}  # the setups whose copy has a vault
# check -> toml lines both runs need so that the check can be evaluated at all
BASE_CONFIG = {
    "impedance.max": '[metadata.defaults]\nelectrode_type = "wet"\n',
    "ai.class_balance": '[ai]\nlabels = "events:trial_type"\n',
    "annotation.kappa": '[annotation]\nmode = "continuous"\nepoch_s = 30\n',
    "yyt2029.time_difference": COLUMNS,
    "yyt2029.segment_deviation": COLUMNS,
    "yyt2029.alignment": COLUMNS,
}


def _toml_value(value: ParamValue) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return f'"{value}"'
    return str(value)


PLACEHOLDER_PACKS: set[str] = set()  # loaded only with --allow-draft-rulepacks (A-41, A-92)


def _builtin_rule_params() -> list[tuple[str, str, str]]:
    cases = []
    for entry in resources.files("neurogrid.rulepacks").iterdir():
        if not entry.name.endswith(".yaml"):
            continue
        pack = load_rulepack(entry.read_bytes(), origin="builtin").pack
        if pack.source_status is SourceStatus.PLACEHOLDER:
            PLACEHOLDER_PACKS.add(pack.rulepack)
        for rule in pack.rules:
            for name, spec in REGISTRY[rule.check].params.items():
                cases.append((pack.rulepack, rule.id, f"{name}:{spec.kind}"))
    return cases


@pytest.mark.parametrize(("pack", "rule_id", "param"), _builtin_rule_params())
def test_builtin_parameter_override_takes_effect(tmp_path: Path, pack: str, rule_id: str, param: str) -> None:
    name, kind = param.split(":")
    value = OVERRIDE_VALUES[kind]
    packs = "" if pack == "core" else f'[check]\nrulepacks = ["core", "{pack}"]\n'
    config = tmp_path / "neurogrid.toml"
    config.write_text(f'{packs}[rules."{rule_id}".params]\n{name} = {_toml_value(value)}\n', encoding="utf-8")
    options = pipeline.CheckOptions(
        config_path=config, as_of=AS_OF, allow_draft_rulepacks=pack in PLACEHOLDER_PACKS
    )
    results = pipeline.run_check(FIX / "edf_ok", options)
    effective = results.config.effective_params[rule_id][name]
    assert effective.origin == "config" and effective.value == value


def test_every_builtin_rule_with_a_threshold_is_covered() -> None:
    assert _builtin_rule_params(), "no parameterised rules found"


def test_every_registry_parameter_has_an_effect_case() -> None:
    declared = {(check_id, name) for check_id, spec in REGISTRY.items() for name in spec.params}
    assert declared == set(EFFECT_CASES)
    assert set(STATED_BASES) <= set(EFFECT_CASES)


def _meta_pack(tmp_path: Path, check_id: str) -> Path:
    pack = tmp_path / "meta.yaml"
    pack.write_text(
        "rulepack: meta\nversion: '1'\nsource: MET-02 meta-test\nsource_status: final\nrules:\n"
        "  - id: META-ACQ-001\n    clause: 'MET-02'\n    title_zh: 参数\n    title_en: Parameter\n"
        f"    phase: acquisition\n    check: {check_id}\n    severity: error\n    verification: automatic\n",
        encoding="utf-8",
    )
    return pack


@pytest.mark.parametrize(("check_id", "param"), sorted(EFFECT_CASES))
def test_parameter_override_changes_the_outcome(tmp_path: Path, check_id: str, param: str) -> None:
    fixture, value = EFFECT_CASES[(check_id, param)]
    options = {"rulepacks": (str(_meta_pack(tmp_path, check_id)),), "as_of": AS_OF}
    target = FIX / fixture
    if check_id in EFFECT_SETUPS:
        target, _extra = EFFECT_SETUPS[check_id](target, tmp_path / "setup")  # checked at AS_OF as the others
    # a toml in the dataset's .neurogrid folder: its project root is the dataset, where the vault lies (A-66)
    config_dir = target / ".neurogrid" if check_id in VAULT_SETUPS else tmp_path
    base = BASE_CONFIG.get(check_id, "")
    stated = STATED_BASES.get((check_id, param))
    base_config = config_dir / "base.toml"
    base_config.write_text(
        base if stated is None else f'{base}[rules."META-ACQ-001".params]\n{param} = {_toml_value(stated)}\n',
        encoding="utf-8",
    )
    default = pipeline.run_check(
        target,
        pipeline.CheckOptions(config_path=base_config, **options),
    )
    assert not [f for f in default.findings if f.rule_id == "META-ACQ-001"]
    assert any(p.rule_id == "META-ACQ-001" for p in default.passed)
    config = config_dir / "neurogrid.toml"
    config.write_text(
        f'{base}[rules."META-ACQ-001".params]\n{param} = {_toml_value(value)}\n', encoding="utf-8"
    )
    overridden = pipeline.run_check(
        target,
        pipeline.CheckOptions(config_path=config, **options),
    )
    statuses = {f.status for f in overridden.findings if f.rule_id == "META-ACQ-001"}
    assert statuses == {Status.FAILED}
    assert overridden.config.effective_params["META-ACQ-001"][param].origin == "config"
    assert overridden.summary.exit_code == 1
