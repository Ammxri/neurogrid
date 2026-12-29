"""Units of the signal values in file headers (NG-F01, NG-F02, M04, A-127).

``microvolts`` knows the voltage units. A character other than ASCII, or the "?" some recorders write in its
place (Neuracle, A-126), can only be the "µ" in front of "V": no other prefix of the volt lies outside ASCII.
Everything else, and a missing unit, is unknown; the signal metrics then take the values as µV and
CORE-M04-06 reports it. MNE takes an unknown unit as V, and with it "μV" (Greek mu) in a BrainVision header,
so values that come through MNE are scaled with ``io.brainvision.microvolts_per_volt``.
"""

from __future__ import annotations

import re

_MICROVOLTS = {"uv": 1.0, "microvolt": 1.0, "nv": 1e-3, "mv": 1e3, "v": 1e6}
_DAMAGED_MICRO = re.compile(r"(?:\?|[^\x00-\x7f]+)v")


def microvolts(unit: str | None) -> float | None:
    """µV per unit of a header text (upper and lower case alike); None if the unit is missing or unknown."""
    text = (unit or "").split("\x00")[0].strip().lower()
    if _DAMAGED_MICRO.fullmatch(text):
        return 1.0
    return _MICROVOLTS.get(text)


__all__ = ["microvolts"]
