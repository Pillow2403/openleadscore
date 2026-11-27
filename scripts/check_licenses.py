"""Fail when an installed dependency has a license outside the allowlist.

Reads the JSON list printed by `pip-licenses --from=mixed --format=json` on stdin.

Allowed: MIT, BSD, Apache-2.0, ISC, the Python licenses (PSF and its predecessor CNRI-Python),
MPL-2.0, and LGPL. LGPL is allowed because these packages are only installed and imported as
libraries; no LGPL code is copied (vendored) into this repository. GPL, AGPL and unknown licenses
fail. In a license expression, "OR" needs one allowed choice and "AND" needs every part allowed.
"""

import json
import re
import sys
from collections.abc import Iterable

ALLOWED = ("MIT", "BSD", "Apache-2.0", "ISC", "PSF", "MPL-2.0", "LGPL")

_FAMILIES = (
    # Order matters: LGPL and AGPL before GPL, "Lesser General Public" before "General Public".
    ("LGPL", r"\bLGPL|Lesser General Public"),
    ("AGPL", r"\bAGPL|Affero"),
    ("GPL", r"\bGPL|General Public License"),
    ("MPL-2.0", r"MPL[- ]?2\.0|Mozilla Public License 2\.0"),
    ("Apache-2.0", r"Apache"),
    ("BSD", r"\bBSD\b|BSD-"),
    ("MIT", r"\bMIT\b|MIT-"),
    ("ISC", r"\bISC\b|ISCL"),
    ("PSF", r"\bPSF\b|PSF-|Python Software Foundation|CNRI-Python"),
)


def family(license_name: str) -> str | None:
    """The license family of one license name or SPDX id; None when not recognised."""
    for name, pattern in _FAMILIES:
        if re.search(pattern, license_name):
            return name
    return None


def allowed(license_text: str) -> bool:
    """Is a license (a name, a "; "-separated list, or an SPDX expression) acceptable?"""
    parts = [p.strip() for p in license_text.split(";") if p.strip()]
    if not parts:
        return False
    return all(_expression_allowed(part) for part in parts)


def _expression_allowed(expression: str) -> bool:
    expression = expression.strip("() ")
    if " OR " in expression:
        return any(_expression_allowed(choice) for choice in expression.split(" OR "))
    if " AND " in expression:
        return all(_expression_allowed(part) for part in expression.split(" AND "))
    return family(expression) in ALLOWED


def problems(packages: Iterable[dict[str, str]]) -> list[str]:
    return [
        f"{p['Name']} {p['Version']}: {p['License'] or 'UNKNOWN'}"
        for p in packages
        if not allowed(p["License"] or "")
    ]


def main() -> int:
    found = problems(json.load(sys.stdin))
    for line in found:
        print(f"license not allowed: {line}")
    if not found:
        print("all dependency licenses are allowed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
