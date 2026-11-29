"""Check registry: every check ID a rule pack may use, with its parameters (A-13)."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from neurogrid.checks import (
    access,
    ai_dataset,
    annotation,
    bids,
    consent,
    gbt47127,
    metadata,
    provenance,
    quality,
    retention,
    signal,
    structure,
    yyt2029,
)
from neurogrid.checks.context import CheckContext
from neurogrid.kernel.rules import CheckSpec, Measurement, evidence_spec

Measurer = Callable[[CheckContext], list[Measurement]]

# NeuroVault is a supplier of the checks (ARC-01): access reads the vault's access log (P6) and compares it
# with the role register, consent its consent records (P6), retention the retention periods and the impact
# assessment (P9); yyt2029 the role register and the access log for the clauses on access (P8)
_MODULES = (
    structure,
    metadata,
    signal,
    quality,
    bids,
    ai_dataset,
    provenance,
    annotation,
    consent,
    access,
    retention,
    gbt47127,
    yyt2029,
)

REGISTRY: dict[str, CheckSpec] = {spec.id: spec for module in _MODULES for spec in module.SPECS}
REGISTRY[evidence_spec().id] = evidence_spec()

MEASURERS: dict[str, Measurer] = {}
for _module in _MODULES:
    MEASURERS.update(_module.MEASURERS)


def measure(ctx: CheckContext, check_ids: Iterable[str]) -> dict[str, list[Measurement]]:
    """Run the measurers needed by the loaded rules, in a fixed order."""
    return {
        check_id: MEASURERS[check_id](ctx) for check_id in sorted(set(check_ids)) if check_id in MEASURERS
    }
