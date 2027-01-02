"""Pin alternate searches, including negative and contradictory source checks."""

import os
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
G = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
read, sha = G["read"], G["sha"]


def test_u83_intake_distinguishes_query_retries_and_abstract_sign():
    receipts = read(D / "u83all-receipts.json")
    failed = read(D / "u83-warnings.json")
    gate = D / "u83all-preflight.json"
    review = read(D / "u83-review.json")
    assert review["preflight_sha256"] == sha(gate) and not review["credit"]
    assert len(failed) == 9 and len(receipts) == 29
    assert not failed.keys() & receipts.keys()
    assert sum(len(v["pmids"]) for v in receipts.values()) == 1515
    rows = read(gate)["records"]
    assert (
        len(rows) == 1404
        and sum(r["action"] == "quarantine" for r in rows.values()) == 10
    )
    for pid, r in review["notes"].items():
        assert (
            rows[pid]["abstract_sha256"] == r["abstract_sha256"]
            and r["stop"]
            and r["next_step"]
        )
    assert not review["notes"]["6236943"]["abstract_sha256"]
    note = review["notes"]["35711596"]
    assert note["placebo_caudate_pct"] == {"abstract": 1.2, "table1": -1.2}
    if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        c = Path(base)
        assert G["replay"](c, gate) == read(gate)
        for code, r in failed.items():
            f = c / "hits" / (code + ".json")
            assert read(f)["warnings"] == r["warnings"] and sha(f) == r["sha256"]
            assert not r["removed"] and {i["pmid"] for i in read(f)["items"]} == set(
                receipts[r["retry"]]["pmids"]
            )
        for k, s in review["sources"].items():
            if s["sha256"]:
                assert sha(c / f"u83-{k}.raw") == s["sha256"]
        x = c / "review/PMC9193582.xml"
        assert sha(x) == note["sha256"]
        m = runpy.run_path(str(ROOT / "scripts/atc3_method_leads.py"))
        root = m["_article"](x.read_bytes(), "35711596", note["pmc"])
        row = root.findall(".//table-wrap//tr")[-2]
        assert list(row.itertext())[0] == "Mean" and "−1.2" in list(row.itertext())
        abstract = next(
            i["abstract"]
            for i in read(c / "hits/u83-air.json")["items"]
            if i["pmid"] == "35711596"
        )
        assert "and 1.2% for placebo" in abstract


def test_u84_two_confirmed_partners_and_no_product_credit():
    note = read(D / "u84-name.json")
    assert not note["clinical_transfer"] and not note["credit"]
    assert all(sha(D / k) == v for k, v in note["inputs"].items())
    for seat, code in [("B06A-1", "sea"), ("B06A-2", "ser")]:
        row = note["records"][seat]
        product = read(D / "identity-114.json")["exemplars"][row["code"]]
        assert product["inserts"] == [row["source"]]
        assert row["nhi_atc"] != row["tfda_atc"] == ["V03AX"]
        assert row["cancelled"] == product["cancelled"]
        if base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert sha(Path(base) / f"u84-{code}.raw") == row["sha256"]
    patch = read(D / "progress-114-u84b.json")
    assert patch["counts"]["seats"]["after"] == {"at_least_1": 347, "at_least_3": 320}
    assert patch["seats"]["B06A-2"]["after"] == 2
    assert patch["evidence"][row["name"]]["after"] == {
        "cefotiam": ["3525882"],
        "sulbenicillin": ["853579"],
    }
    assert "B06A-1" not in patch["seats"]
