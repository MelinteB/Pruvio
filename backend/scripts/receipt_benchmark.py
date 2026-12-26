"""Score anonymized Romanian scan results offline. All money fields are integers."""
import json
import math
import sys
from pathlib import Path


def score(labels, scans):
    def index(rows):
        out = {}
        for row in rows:
            key = row["id"]
            if not isinstance(key, str) or not key.strip() or key in out:
                raise ValueError("Invalid or repeated receipt identifier")
            out[key] = row
        return out

    def integer(value):
        if type(value) is not int or value < 0:
            raise ValueError("Expected a non-negative integer")
        return value

    truth, actual = index(labels), index(scans)
    if not truth or actual.keys() - truth.keys():
        raise ValueError("Empty labels or unexpected scan")
    durations = []
    matches = lines = calls = spend = credits = errors = corrections = 0
    categories = set()
    for key, label in truth.items():
        total = integer(label["total_bani"])
        expected = label["items_bani"]
        if not isinstance(expected, list) or not expected or any(type(i) is not int for i in expected) or sum(expected) != total:
            raise ValueError("Label must reconcile including discounts and tips")
        categories.update(label["tags"])
        row = actual.get(key)
        if row is None:
            continue
        calls += integer(row["provider_calls"])
        spend += integer(row["cost_micros_ron"])
        used = integer(row["credits"])
        credits += used
        errors += used != integer(label["expected_credits"])
        elapsed = integer(row["elapsed_ms"])
        if type(row["accepted"]) is not bool:
            raise ValueError("Expected boolean outcome")
        if not row["accepted"]:
            continue
        durations.append(elapsed)
        amount = row["total_bani"]
        items = row["items_bani"]
        matches += type(amount) is int and amount == total
        lines += isinstance(items, list) and all(type(i) is int for i in items) and sorted(items) == sorted(expected)
        corrections += integer(row["corrections"])
    n, accepted = len(truth), len(durations)
    missing = sorted({"decimal", "discount", "weight", "tip"} - categories)
    return dict(labeled=n, missing_results=n-len(actual), missing_categories=missing,
                sample_complete=n >= 100 and n == len(actual) and not missing,
                accepted=accepted, failed=n-accepted, exact_totals=matches, exact_line_amounts=lines,
                corrections=corrections, credits=credits, credit_mismatches=errors,
                provider_calls=calls, cost_micros_ron=spend,
                micros_per_accepted=spend/accepted if accepted else None,
                p95_ms=sorted(durations)[math.ceil(.95*accepted)-1] if accepted else None)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Pass labels.json and scans.json")
    print(json.dumps(score(*(json.loads(Path(p).read_text()) for p in sys.argv[1:])), indent=2))
