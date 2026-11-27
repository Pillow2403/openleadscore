"""Check the Excel file of `ols quickstart` against `examples/quickstart/expected.csv` (CI).

Usage: python scripts/check_quickstart.py <quickstart.xlsx> [expected.csv]
Exit code 1 lists every lead whose label or total differs, or that is missing or extra.
"""

import csv
import sys
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

EXPECTED = Path(__file__).resolve().parents[1] / "examples" / "quickstart" / "expected.csv"


def leads(path: Path) -> dict[str, tuple[str, int]]:
    sheet = load_workbook(path, read_only=True)["Leads"]
    rows = sheet.iter_rows(values_only=True)
    header = list(next(rows))
    at = {name: header.index(name) for name in ("source_id", "label", "total")}
    return {
        str(row[at["source_id"]]): (str(row[at["label"]]), int(str(row[at["total"]])))
        for row in rows
    }


def expected(path: Path) -> dict[str, tuple[str, int]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return {r["source_id"]: (r["label"], int(r["total"])) for r in csv.DictReader(handle)}


def problems(found: dict[str, tuple[str, int]], wanted: dict[str, tuple[str, int]]) -> list[str]:
    return [
        f"{lead}: expected {wanted.get(lead)}, found {found.get(lead)}"
        for lead in sorted(found.keys() | wanted.keys())
        if found.get(lead) != wanted.get(lead)
    ]


def main(argv: list[str]) -> int:
    found = leads(Path(argv[1]))
    issues = problems(found, expected(Path(argv[2]) if len(argv) > 2 else EXPECTED))
    for issue in issues:
        print(issue)
    labels = Counter(label for label, _ in found.values())
    print("Labels: " + ", ".join(f"{k} {n}" for k, n in sorted(labels.items())))
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
