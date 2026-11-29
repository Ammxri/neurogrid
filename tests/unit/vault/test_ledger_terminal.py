"""The terminal of the access events (NV-F03 details, A-121, AF-8): format version 2 records the label of
NEUROGRID_TERMINAL, version 1 events stay valid, and a log may hold both."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from neurogrid.kernel.errors import InputError
from neurogrid.model.access import FORMAT_VERSION, AccessEvent
from neurogrid.vault import ledger
from neurogrid.vault.ledger import GENESIS, event_hash, verify
from neurogrid.vault.store import VaultLocation, init_vault, locate

FIXED = datetime(2026, 10, 29, 12, 0, 0, tzinfo=UTC)
V1 = {
    "format_version": 1,
    "seq": 1,
    "time": "2026-10-29T12:00:00Z",
    "role": "data_steward",
    "action": "check",
    "objects": ["**"],
    "purpose": None,
    "approval_ref": None,
    "tool_version": "0.2.0",
    "previous_hash": GENESIS,
}


def _vault(tmp_path: Path, raw: bytes = b"") -> VaultLocation:
    location = locate(tmp_path, ".neurogrid/vault")
    init_vault(location)
    location.log.write_bytes(raw)
    return location.refreshed()


def _append(location: VaultLocation) -> ledger.AppendOutcome:
    return ledger.append(
        location,
        role="data_steward",
        action="check",
        objects=["**"],
        purpose=None,
        approval_ref=None,
        now=lambda: FIXED,
    )


def _events(location: VaultLocation) -> list[dict[str, Any]]:
    return [json.loads(line) for line in location.log.read_bytes().splitlines()]


def test_new_events_have_version_2_and_the_terminal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    location = _vault(tmp_path)
    monkeypatch.setenv("NEUROGRID_TERMINAL", "WS-03")
    assert _append(location).status == "written"
    monkeypatch.delenv("NEUROGRID_TERMINAL")
    assert _append(location).status == "written"
    first, second = _events(location)
    assert FORMAT_VERSION == 2 and first["format_version"] == second["format_version"] == 2
    assert first["terminal"] == "WS-03" and "terminal" in second and second["terminal"] is None
    assert verify(location).intact


def test_a_log_of_version_1_events_stays_valid_and_continues(tmp_path: Path) -> None:
    old = {**V1, "hash": event_hash(V1)}
    location = _vault(tmp_path, ledger.compact_event(old) + b"\n")
    assert verify(location).intact
    parsed = ledger.parse_line(ledger.compact_event(old))
    assert parsed.event is not None and parsed.hash_ok and parsed.event.terminal is None
    assert "terminal" not in parsed.event.stored() and event_hash(parsed.event) == old["hash"]
    assert _append(location).status == "written"  # a version 2 event after a version 1 event
    events = _events(location)
    assert [e["format_version"] for e in events] == [1, 2] and events[1]["previous_hash"] == old["hash"]
    assert verify(location).intact


@pytest.mark.parametrize(
    "changes",
    [
        {"terminal": "WS-01"},  # version 1 has no terminal
        {"format_version": 2},  # version 2 always has the field
        {"format_version": 2, "terminal": "a host name"},  # spaces: no label
        {"format_version": 3, "terminal": None},
    ],
)
def test_terminal_by_version_is_enforced(changes: dict[str, Any]) -> None:
    data = {**V1, **changes}
    data["hash"] = event_hash(data)
    assert ledger.parse_line(ledger.compact_event(data)).problem == "schema"


def test_an_invalid_terminal_ends_the_command_before_anything_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    location = _vault(tmp_path)
    monkeypatch.setenv("NEUROGRID_TERMINAL", "Max Muster")
    with pytest.raises(InputError) as info:
        ledger.check_fields(
            role="data_steward", action="check", objects=["**"], purpose=None, approval_ref=None
        )
    assert info.value.message_key == "vault.terminal_invalid"
    with pytest.raises(InputError):
        _append(location)
    assert location.log.read_bytes() == b""
    monkeypatch.setenv("NEUROGRID_TERMINAL", "  ")
    assert ledger.terminal() is None  # blank: none


def test_schema_states_the_rule() -> None:
    schema = AccessEvent.model_json_schema(mode="serialization")
    assert schema["properties"]["format_version"]["maximum"] == 2
    (rule,) = schema["allOf"]
    assert rule["then"] == {"not": {"required": ["terminal"]}} and rule["else"] == {"required": ["terminal"]}
