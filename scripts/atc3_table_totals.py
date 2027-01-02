"""Flag non-additive published means without replacing values or inferring causality."""

import argparse
import hashlib
import json
from pathlib import Path


def compare(components, total):
    """Integer means in the same displayed unit, assuming independent rounding to nearest."""
    if (
        not isinstance(components, list)
        or len(components) < 2
        or any(type(x) is not int for x in [*components, total])
    ):
        raise ValueError("Expected displayed integer means")
    calculated = sum(components)
    delta = calculated - total
    bound = (len(components) + 1) / 2
    state = (
        "matches"
        if not delta
        else "within_rounding_bound"
        if abs(delta) <= bound
        else "unresolved"
    )
    return {
        "component_sum": calculated,
        "sum_minus_reported": delta,
        "rounding_bound": bound,
        "state": state,
    }


def audit(table):
    if (
        table["measure"] != "arithmetic_mean"
        or table["unit"] != "mg/day"
        or not table["rows"]
        or not table["next_step"].strip()
        or not table["limitations"].strip()
        or not table["locator"].strip()
    ):
        raise ValueError("Incomplete or incompatible review")
    rows = {}
    for row in table["rows"]:
        phase = row["phase"]
        if not phase.strip() or phase in rows:
            raise ValueError("Missing or duplicate period")
        rows[phase] = compare([row["acidic"], row["neutral"]], row["total"])
    return {
        "scope": "reported_means_only",
        "credit": False,
        "clinical_transfer": False,
        "pmid": table["pmid"],
        "rows": rows,
    }


def report(path):
    source = path.read_bytes()
    return {
        **audit(json.loads(source)),
        "source_sha256": hashlib.sha256(source).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    print(json.dumps(report(parser.parse_args().table), indent=2))
