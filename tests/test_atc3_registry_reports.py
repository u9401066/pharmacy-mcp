"""Trial reports can describe subsets, extensions or new denominators."""

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/architecture/atc3"
M = runpy.run_path(str(ROOT / "scripts/atc3_registry_reports.py"))
read = M["read"]


def test_flow_counts_are_not_assumed_to_be_enrollment():
    group = {"id": "a", "title": "A"}
    entry = {"type": "STARTED", "achievements": [{"groupId": "a", "numSubjects": "9"}]}
    period = {"title": "Initial", "milestones": [entry]}
    flow = {"groups": [group], "periods": [period]}
    trial = {"hasResults": True, "resultsSection": {"participantFlowModule": flow}}
    assert M["started"](trial, {"count": 9})["state"] == "verify_enrollment_type"
    assert (
        M["started"](trial, {"type": "ACTUAL", "count": 10})["state"]
        == "check_difference"
    )
    with pytest.raises(ValueError, match="availability"):
        M["started"]({**trial, "hasResults": False}, {})
    entry["achievements"].append({"groupId": "a", "numSubjects": "1"})
    with pytest.raises(ValueError, match="counts"):
        M["started"](trial, {})


def test_nine_reviewed_registration_groups():
    path = D / "t11-registry-plan.json"
    doc = read(D / "t11-registry.json")
    rows = doc["records"]
    assert all(M["sha"](D / name) == digest for name, digest in doc["inputs"].items())
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert (
        len(rows) == 9 and sum(len(item["references"]) for item in rows.values()) == 20
    )
    assert not any(row["not_listed"] for row in rows.values())
    assert {n: sorted(row["articles"]) for n, row in rows.items()} == read(
        D / "t09-links.json"
    )["review"]
    stage = rows["NCT02913482"]
    assert stage["registered"]["count"] == 62
    assert [g["participants"] for g in stage["flow"]["groups"].values()] == [4, 17, 41]
    assert rows["NCT02475681"]["flow"]["first_period_total"] == 535
    assert "type" not in rows["NCT01629550"]["registered"]
    assert rows["NCT01629550"]["flow"]["state"] == "no_posted_results"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit"](
                Path(folder),
                D / "t09all-receipts.json",
                D / "t09all-preflight.json",
                path,
            )
            == doc
        )


@pytest.mark.parametrize(
    ("tag", "total", "seats"),
    [
        ("t11", 306, [("M03A-2", 1), ("N06A-1", 2), ("N07A-2", 2)]),
        ("t19", 309, [("C02A-3", 3)]),
        ("t17", 308, [("L01D-3", 4)]),
        ("t15", 307, [("N01A-2", 7)]),
        ("t13", 307, [("A12C-1", 4), ("G03B-2", 1)]),
    ],
)
def test_clinical_reports_and_unverified_salts(tag, total, seats):
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    preflight = D / f"{tag}all-preflight.json"
    access = read(D / f"{tag}-access.json")
    assert access["receipts_sha256"] == M["sha"](D / f"{tag}all-receipts.json")
    archive = D / "t17-archive-preflight.json"
    gates = {"a": archive if tag == "t17" else preflight, "b": preflight}
    for suffix, source in gates.items():
        batch = f"{tag}{suffix}"
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{batch}.json")
        for row in packet["decisions"]:
            gate["check_selection"](read(source), row)
    result = read(D / f"progress-114-{tag}b.json")
    assert result["counts"]["seats"]["after"]["at_least_3"] == total
    for seat, count in seats:
        assert result["seats"][seat]["after"] == count
    missing = read(D / f"triage-114-{tag}b.json")["records"]["PENICILLAMINE D-"]
    assert missing["seats"] == ["M01C-1"] and missing["needed"] == 3
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        for path in set(gates.values()):
            gate["replay"](cache, path)
        for pid, row in access["studies"].items():
            assert (
                M["sha"](cache / "review" / f"{tag}-full-{pid}.json")
                == row["response_sha256"]
            )
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        for suffix in ("a", "b"):
            packet = read(
                ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}{suffix}.json"
            )
            for c in packet["conditions"]:
                if c["locator"] == "abstract":
                    assert (
                        read(gates[suffix])["records"][c["pmid"]]["abstract_sha256"]
                        == c["source_sha256"]
                    )
                    continue
                path = (
                    cache / "review" / (packet["papers"][c["pmid"]]["pmcid"] + ".xml")
                )
                assert (
                    update["xml_hash"](path, c["pmid"], c["locator"])
                    == c["source_sha256"]
                )
        product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
        product["extend_review"](
            read(D / f"product-114-{tag}b-review.json"), cache / "pklabels", f"{tag}b"
        )


def test_lyophilized_mitomycin_routes_require_the_product_and_indication():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    seat = "L01D-3"
    row = read(D / "product-114-t17b.json")["records"][seat]
    screen = read(D / "product-114-t17b-review.json")["route_screens"][seat]
    partners = {
        "antipyrine": ["2498398"],
        "futraful": ["3929692"],
        "glycylpressine": ["1907826"],
        "hyaluronidase": ["3083122"],
    }
    result = product["screen_routes"](row, "injection", partners, screen)
    assert not result["clinical_transfer"]
    assert result["studies"]["3083122"]["route_status_by_indication"] == {
        "bladder_instillation": "same_route",
        "general_administration": "different_route",
    }
    assert result["studies"]["1907826"]["status"] == "unknown"
    with pytest.raises(ValueError, match="mitomycin"):
        product["screen_routes"](
            {**row, "ingredient": "OTHER"}, "injection", partners, screen
        )
    with pytest.raises(ValueError, match="indication"):
        product["screen_routes"](
            row, "injection", partners, {**screen, "indication_routes": {}}
        )


def test_bisacodyl_rectal_challenge_does_not_transfer_to_enteric_tablet():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    source = D / "t21-archive-preflight.json"
    checked = read(source)
    notes = read(D / "t21-review.json")
    assert not notes["credit"] and not notes["clinical_transfer"]
    assert notes["preflight_sha256"] == M["sha"](source)
    assert len(notes["records"]) == 7
    for pid, item in notes["records"].items():
        record = checked["records"][pid]
        assert item["searches"] == record["current"]
        assert item["abstract_sha256"] == record["abstract_sha256"]
        assert item["basis"] and item["next_step"]
    batch = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t21b.json")
    for decision in batch["decisions"]:
        gate["check_selection"](checked, decision)
    for condition in batch["conditions"]:
        assert (
            condition["source_sha256"]
            == notes["records"][condition["pmid"]]["abstract_sha256"]
        )
    seat = "A06A-3"
    result = read(D / "progress-114-t21b.json")
    assert result["counts"]["seats"]["after"]["at_least_3"] == 310
    assert result["seats"][seat]["after"] == 3
    partners = result["evidence"]["BISACODYL"]["after"]
    assert partners == {
        "digoxin": ["1981783"],
        "misoprostol": ["2335275"],
        "loperamide": ["7766747"],
    }
    row = read(D / "product-114-t21b.json")["records"][seat]
    review = read(D / "product-114-t21b-review.json")
    screen = review["route_screens"][seat]
    routes = product["screen_routes"](row, "oral", partners, screen)["studies"]
    assert routes["2335275"]["status"] == "different_route"
    assert routes["7766747"]["status"] == "unknown"
    with pytest.raises(ValueError, match="original product"):
        product["screen_routes"](row, "rectal", partners, screen)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        gate["replay"](cache, source)
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        captures = {pid: r["captures"] for pid, r in notes["records"].items()}
        files = [item["file"] for group in captures.values() for item in group]
        assert methods["cached_responses"](cache / "review", files) == captures
        product["extend_review"](review, cache / "pklabels", "t21b")


def test_eye_study_cannot_override_taiwan_cream_exclusion_or_oral_route():
    from copy import deepcopy

    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    progress = read(D / "progress-114-t22b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 312
    review = read(D / "product-114-t22b-review.json")
    for key in ("D02A-1", "N07A-2"):
        row = read(D / "product-114-t22b.json")["records"][key]
        screen = deepcopy(review["route_screens"][key])
        route = review["seats"][key]["route"]
        partners = progress["evidence"][row["name"]]["after"]
        assert len(partners) == 3
        result = product["screen_routes"](row, route, partners, screen)
        eye = result["studies"]["6689446"]
        assert eye["status"] == "different_route"
        if key == "D02A-1":
            assert not result["clinical_transfer"]
            assert result["excluded_sites"] == ["eye", "periocular", "mucosa"]
            assert eye["partners"] == ["homatropine hydrobromide", "pilocarpine hcl"]
            with pytest.raises(ValueError, match="strength"):
                product["screen_routes"](
                    {**row, "ingredient": "UREA 50 MG/GM"}, route, partners, screen
                )
        else:
            assert result["studies"]["26706627"]["status"] == "unknown"
        screen["studies"]["6689446"]["route"] = "cutaneous"
        with pytest.raises(ValueError, match="ophthalmic"):
            product["screen_routes"](row, route, partners, screen)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        product["extend_review"](review, Path(folder) / "pklabels", "t22b")


def test_t22_studies_and_protocol_are_bound_to_separate_sources():
    import xml.etree.ElementTree as ET

    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    report = read(D / "t22-review.json")
    assert not report["credit"] and not report["clinical_transfer"]
    rows = report["records"]
    assert len(rows) == 13
    assert rows["31569833"]["formula"]["rows"][5][1] == "Seed"
    assert rows["29196484"]["formula"]["rows"][5][1] == "Fruit"
    for name, digest in report["inputs"].items():
        assert M["sha"](D / name) == digest
    for pid, note in rows.items():
        entry = read(D / note["gate"])["records"][pid]
        assert entry["abstract_sha256"] == note["abstract_sha256"]
        assert entry["current"] == note["searches"]
        assert note["basis"] and note["next_step"]
    folder = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    for suffix, gate in [
        ("a", "t22-archive-preflight.json"),
        ("b", "t22-preflight.json"),
    ]:
        packet = read(
            ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t22{suffix}.json"
        )
        for decision in packet["decisions"]:
            pre["check_selection"](read(D / gate), decision)
        for item in packet["conditions"]:
            note = rows[item["pmid"]]
            assert note["gate"] == gate
            if item["locator"] == "abstract":
                assert item["source_sha256"] == note["abstract_sha256"]
            elif folder:
                path = Path(folder) / "review" / (note["formula"]["pmc"] + ".xml")
                assert (
                    update["xml_hash"](path, item["pmid"], item["locator"])
                    == item["source_sha256"]
                )
    if folder:
        cache = Path(folder)
        pre["replay"](cache, D / "t22-archive-preflight.json")
        for pid, note in rows.items():
            for cap in note["captures"]:
                assert M["sha"](cache / "review" / cap["file"]) == cap["sha256"]
            if recipe := note.get("formula"):
                path = cache / "review" / (recipe["pmc"] + ".xml")
                assert M["sha"](path) == recipe["xml_sha256"]
                root = ET.parse(path)
                assert (
                    root.findtext(
                        "./front/article-meta/article-id[@pub-id-type='pmid']"
                    )
                    == pid
                )
                (table,) = [
                    t
                    for t in root.findall(".//table-wrap")
                    if t.findtext("label") == recipe["locator"]
                ]
                assert recipe["rows"] == [
                    ["".join(cell.itertext()).strip() for cell in row.findall("td")]
                    for row in table.findall(".//tbody/tr")
                ]


def test_albumin_routes_and_post_hoc_population_are_bounded_by_sources():
    import xml.etree.ElementTree as ET

    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    report = read(D / "t24-review.json")
    assert not report["credit"] and not report["clinical_transfer"]
    for filename, digest in report["inputs"].items():
        assert M["sha"](D / filename) == digest
    rows = report["records"]
    for pid, row in rows.items():
        source = read(D / row["gate"])["records"][pid]
        assert row["abstract_sha256"] == source["abstract_sha256"]
        assert row["searches"] == source["current"]
        assert row["basis"] and row["next_step"]
    for suffix, gate in (
        ("a", "t24-archive-preflight.json"),
        ("b", "t24-preflight.json"),
    ):
        packet = read(
            ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t24{suffix}.json"
        )
        for decision in packet["decisions"]:
            pre["check_selection"](read(D / gate), decision)
            if "terlipressin" in decision["pair"]:
                (finding,) = decision["findings"]
                assert finding["pmid"] == "40609902"
                assert finding["design"] == "subgroup"
                assert "post hoc" in finding["endpoint"]
                assert finding["measurements"]["target_n"] == 42
                assert finding["measurements"]["standard_n"] == 41
        for item in packet["conditions"]:
            note = rows[item["pmid"]]
            assert (
                note["gate"] == gate
                and item["source_sha256"] == note["abstract_sha256"]
            )
    progress = read(D / "progress-114-t24b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 312
    partners = progress["evidence"]["HUMAN ALBUMIN"]["after"]
    assert partners == {
        "tacrolimus": ["18089356"],
        "furosemide": sorted(["9987087", "11511790", "19142668", "42413681"]),
    }
    key = "B05A-1"
    assert key not in read(D / "product-114-t24b.json")["records"]
    note = read(D / "t24-albumin.json")
    row = note["product"]
    exemplar = read(D / "identity-114.json")["exemplars"][row["code"]]
    result = product["albumin_route_review"](exemplar)
    assert result["context_only"] == {"terlipressin": ["40609902"]}
    assert result["direct_partners"] == partners and not result["clinical_transfer"]
    partners = partners | result["context_only"]
    with pytest.raises(ValueError, match="supplemental product"):
        product["albumin_route_review"]({**exemplar, "form": "錠劑"})
    review = read(D / "product-114-t24b-review.json")
    assert not note["review"]["pairs"]
    screen = note["screen"]
    assert row["ingredient"] == "ALBUMIN HUMAN 250 MG/ML"
    result = product["screen_routes"](row, "injection", partners, screen)
    assert not result["clinical_transfer"]
    assert result["studies"]["18089356"]["status"] == "unknown"
    assert result["strength_pct"] == 25
    with pytest.raises(ValueError, match="strength"):
        product["screen_routes"](
            {**row, "ingredient": "ALBUMIN HUMAN 200 MG/ML"},
            "injection",
            partners,
            screen,
        )
    with pytest.raises(ValueError, match="injection"):
        product["screen_routes"](
            row, "injection", partners, {**screen, "administration_sha256": "0" * 64}
        )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        for name in ("t24-preflight.json", "t24-archive-preflight.json"):
            pre["replay"](cache, D / name)
        product["extend_review"](review, cache / "pklabels", "t24b")
        product["albumin_route_review"](exemplar, cache / "pklabels")
        for row in rows.values():
            for cap in row["captures"]:
                assert M["sha"](cache / "review" / cap["file"]) == cap["sha256"]
        protocol = rows["30344180"]["protocol"]
        path = cache / "review" / (protocol["pmc"] + ".xml")
        assert M["sha"](path) == protocol["xml_sha256"]
        xml = ET.parse(path)
        assert (
            xml.findtext("./front/article-meta/article-id[@pub-id-type='pmid']")
            == "30344180"
        )
        paras = [
            " ".join("".join(q.itertext()).split()) for q in xml.findall(".//body//p")
        ]
        (para,) = [
            t for t in paras if t.startswith(protocol["locator"].split(" / ")[1])
        ]
        assert f"≥{protocol['target_g_l']} g/L" in para
        assert f"below {protocol['intervention_below_g_l']} g/L" in para


def test_registration_dates_do_not_impute_order_or_conflate_posting():
    status = {
        "startDateStruct": {"type": "ACTUAL", "date": "2025-04-10"},
        "studyFirstSubmitDate": "2025-04-09",
        "studyFirstPostDateStruct": {"type": "ACTUAL", "date": "2025-04-15"},
    }
    dates = M["chronology"](status)
    assert (
        dates["submission_vs_start"] == "before"
        and dates["posting_vs_start"] == "after"
    )
    for change in [
        {"type": "ESTIMATED", "date": "2025-04-10"},
        {"type": "ACTUAL", "date": "2025-04"},
    ]:
        assert (
            M["chronology"]({**status, "startDateStruct": change})[
                "submission_vs_start"
            ]
            == "unknown"
        )
    assert (
        M["chronology"]({**status, "studyFirstSubmitDate": "2025-04-10"})[
            "submission_vs_start"
        ]
        == "same_day"
    )
    with pytest.raises(ValueError, match="precedes"):
        M["chronology"]({**status, "studyFirstSubmitDate": "2025-04-16"})


@pytest.mark.parametrize(
    ("tag", "pid", "timing", "total"),
    [("", "41814182", "before", 162), ("archive-", "43150982", "after", 100)],
)
def test_t26_trial_timing_is_separate_from_confirmed_partners(tag, pid, timing, total):
    report = read(D / f"t26-{tag}timing.json")
    assert not report["credit"] and not report["clinical_transfer"]
    for filename, digest in report["inputs"].items():
        assert M["sha"](D / filename) == digest
    row = report["records"][pid]
    assert (
        row["dates"]["submission_vs_start"]
        == row["dates"]["posting_vs_start"]
        == timing
    )
    assert row["enrollment"] == {"count": total, "type": "ACTUAL"}
    assert not row["has_results"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit_dates"](
                Path(folder),
                D / ("t26-archive.json" if tag else "t26-receipts.json"),
                D / f"t26-{tag}preflight.json",
                D / f"t26-{tag}timing-plan.json",
            )
            == report
        )


def test_t26_conflicts_are_bound_to_full_text_and_quarantined():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    folder = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    for suffix, gate in [
        ("a", "t25-preflight.json"),
        ("ab", "t26-archive-preflight.json"),
        ("b", "t26-preflight.json"),
    ]:
        packet = read(
            ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t26{suffix}.json"
        )
        (decision,) = packet["decisions"]
        pre["check_selection"](read(D / gate), decision)
        assert decision["follow_up"]["scope"] == "signal"
        for item in packet["conditions"]:
            pid = item["pmid"]
            if item["locator"] == "abstract":
                assert (
                    item["source_sha256"]
                    == read(D / gate)["records"][pid]["abstract_sha256"]
                )
            else:
                pmc = {
                    "42708226": "PMC13550937",
                    "41814182": "PMC13094117",
                    "43150982": "PMC13841373",
                }[pid]
                if folder:
                    assert (
                        update["xml_hash"](
                            Path(folder) / "review" / (pmc + ".xml"),
                            pid,
                            item["locator"],
                        )
                        == item["source_sha256"]
                    )
    progress = read(D / "progress-114-t26b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 312
    assert progress["evidence"]["FUSIDIC ACID"]["held"] == {
        "diltiazem": ["43150982"],
        "rifampin": ["27682068", "27813241", "42708226"],
    }
    exemplar = read(D / "identity-114.json")["exemplars"]["KC00197248"]
    detail = product["albumin_route_review"](
        exemplar, Path(folder) / "pklabels" if folder else None, batch="t26b"
    )
    assert detail["context_only"] == {
        "terlipressin": ["40609902"],
        "phenylephrine": ["41814182"],
    }
    assert (
        detail["snapshot"] == progress["snapshot"] and not detail["clinical_transfer"]
    )
    assert len(detail["direct_partners"]) == 2
    if folder:
        product["extend_review"](
            read(D / "product-114-t26b-review.json"), Path(folder) / "pklabels", "t26b"
        )


def test_t31_registry_requires_reciprocal_evidence_for_other_body_trial():
    from xml.etree import ElementTree

    root = ElementTree.fromstring(
        "<article><front><article-meta><abstract><sec><title>Trial registration</title><p>NCT01000649</p></sec></abstract></article-meta></front></article>"
    )
    fn = M["registration_source"]
    other = {"NCT02508649"}
    checked = {"other_trials": {"NCT02508649": "different trial"}}
    trial = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT01000649"},
            "designModule": {"enrollmentInfo": {}},
            "statusModule": {"lastUpdatePostDateStruct": {}},
        },
        "hasResults": False,
    }

    def match(nct, choice):
        return fn(root, trial, "28807037", nct, other, choice)

    with pytest.raises(ValueError, match="registration"):
        match("NCT02508649", None)
    with pytest.raises(ValueError, match="identity"):
        match("NCT01000649", None)
    with pytest.raises(ValueError, match="all other"):
        match("NCT01000649", {"other_trials": {}})
    with pytest.raises(ValueError, match="reciprocal"):
        match("NCT01000649", checked)
    trial["protocolSection"]["referencesModule"] = {
        "references": [{"pmid": "28807037", "type": "RESULT"}]
    }
    assert match("NCT01000649", checked)["registry_check"]["references"] == {
        "28807037": ["RESULT"]
    }


def test_posted_participant_counts_must_match_arm_ids_and_outcome_unit():
    fn = M["outcome_slice"]
    request = {"measure": "A", "time": "7", "unit": "µg/kg"}
    rows = [{"groupId": "G", "value": "0", "spread": "1"}]
    result = {
        "type": "PRIMARY",
        "reportingStatus": "POSTED",
        "title": "A",
        "paramType": "MEAN",
        "dispersionType": "Standard Deviation",
        "unitOfMeasure": "µg/kg",
        "groups": [{"id": "G", "title": "test"}],
        "denoms": [
            {"units": "Participants", "counts": [{"groupId": "G", "value": "11"}]}
        ],
        "classes": [{"title": "7", "categories": [{"measurements": rows}]}],
    }
    trial = {
        "hasResults": True,
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [result]}},
    }
    assert fn(trial, request)["G"]["denominator"] == 11
    with pytest.raises(ValueError, match="definition"):
        fn(trial, request | {"unit": "mg/kg"})
    rows.append(rows[0])
    with pytest.raises(ValueError, match="Repeated"):
        fn(trial, request)
    rows.pop()
    rows[0]["groupId"] = "X"
    with pytest.raises(ValueError, match="Incomplete"):
        fn(trial, request)

    result.update(
        type="SECONDARY",
        paramType="MEDIAN",
        dispersionType="95% Confidence Interval",
        unitOfMeasure="months",
    )
    request["unit"] = "months"
    rows[0] = {"groupId": "G", "value": "13", "lowerLimit": "2.1", "upperLimit": "NA"}
    with pytest.raises(ValueError, match="interval"):
        fn(trial, request, interval="duration")
    rows[0]["comment"] = "Not estimable"
    assert fn(trial, request, interval="duration")["G"]["upperLimit"] == "NA"
    rows[0]["upperLimit"] = "3"
    with pytest.raises(ValueError, match="interval"):
        fn(trial, request, interval="duration")


def test_t31_replays_distinct_randomized_dosed_and_posted_denominators():
    frozen = read(D / "t31-timing.json")
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    article = frozen["records"]["28807037"]
    assert article["dates"]["posting_vs_start"] == "unknown"
    assert article["enrollment"]["count"] == 53
    assert article["registry_check"]["flow"]["first_period_total"] == 52
    assert sum(row["denominator"] for row in article["posted_groups"].values()) == 50
    assert article["posted_groups"]["OG001"]["mean"] == "245"
    assert article["posted_groups"]["OG002"]["mean"] == "824"
    second = frozen["records"]["41965525"]
    assert not second["has_results"] and second["dates"]["posting_vs_start"] == "before"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit_dates"](
                Path(folder),
                D / "t29-receipts.json",
                D / "t29-preflight.json",
                D / "t31-timing-plan.json",
            )
            == frozen
        )


def test_t35_fulltext_claims_remain_bound_to_reviewed_sources():
    timing = read(D / "t31-timing.json")["records"]
    gate = read(D / "t29-preflight.json")
    pre = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    for suffix, pid in [("a", "28807037"), ("ab", "41965525"), ("b", "43229610")]:
        packet = read(
            ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-t35{suffix}.json"
        )
        (decision,) = packet["decisions"]
        pre["check_selection"](gate, decision)
        source = read(D / "t32-screen.json")["records"][pid]["review"]
        assert packet["conditions"][0]["source_sha256"] == source["xml_sha256"]
        if pid in timing:
            assert timing[pid]["xml_sha256"] == source["xml_sha256"]
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
            assert (
                update["xml_hash"](
                    Path(folder) / "review" / (source["pmc"] + ".xml"),
                    pid,
                    packet["conditions"][0]["locator"],
                )
                == source["xml_sha256"]
            )
    progress = read(D / "progress-114-t35b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 312
    assert progress["evidence"]["NOREPINEPHRINE (AS BITARTRATE)"]["held"][
        "ephedrine"
    ] == ["41965525"]
    assert progress["evidence"]["ESCITALOPRAM (AS OXALATE)"]["held"]["celecoxib"] == [
        "43229610"
    ]


def test_t37_albumin_enters_cohort_without_promoting_post_hoc_or_disputed_arms():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = read(D / "t37-preflight.json")
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t37b.json")
    (decision,) = packet["decisions"]
    runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))["check_selection"](
        gate, decision
    )
    progress = read(D / "progress-114-t37b.json")
    assert progress["counts"]["seats"]["after"]["at_least_3"] == 313
    assert progress["evidence"]["HUMAN ALBUMIN"]["after"][
        "piperacillin and tazobactam"
    ] == ["38069908"]
    detail = product["lookup"]("KC00197248")
    assert not detail["clinical_transfer"] and not detail["pairs"]
    assert detail["context_only"] == {
        "terlipressin": ["40609902"],
        "phenylephrine": ["41814182"],
    }
    assert set(detail["context_routes"]) == {"40609902", "41814182"}
    assert (
        not detail["context_routes"].keys() & detail["route_screen"]["studies"].keys()
    )
    assert "20%" in detail["route_screen"]["studies"]["38069908"]["basis"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        update = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))
        (cond,) = packet["conditions"]
        assert (
            update["xml_hash"](
                cache / "review/PMC10832600.xml", "38069908", cond["locator"]
            )
            == cond["source_sha256"]
        )
        product["extend_review"](
            read(D / "product-114-t37b-review.json"), cache / "pklabels", "t37b"
        )


def test_u13_registered_outcome_rank_requires_bidirectional_link():
    trial = {
        "hasResults": False,
        "protocolSection": {
            "identificationModule": {"nctId": "NCT12345678"},
            "designModule": {"enrollmentInfo": {"count": 9, "type": "ACTUAL"}},
            "statusModule": {"lastUpdatePostDateStruct": {"date": "2026-02-01"}},
            "referencesModule": {"references": [{"type": "DERIVED", "pmid": "88"}]},
            "outcomesModule": {
                "primaryOutcomes": [{"measure": "lipolysis"}],
                "secondaryOutcomes": [{"measure": "insulin sensitivity"}],
            },
        },
    }
    note = {
        "nct": "NCT12345678",
        "primary_phrase": "The primary outcome was insulin sensitivity",
        "registry_phrase": "insulin sensitivity",
    }
    abstract = note["primary_phrase"] + ". NCT12345678"
    rank = M["outcome_rank"]
    result = rank(trial, "88", abstract, note)
    assert result["status"] == "check_rank_difference"
    assert (
        result["registry_index"] == 0
        and result["registry_group"] == "secondaryOutcomes"
    )
    assert abstract[slice(*result["abstract_primary_span"])] == note["primary_phrase"]
    for bad in (
        abstract + " NCT87654321",
        abstract + abstract,
        abstract.replace("primary", "secondary"),
        "NCT12345678",
    ):
        with pytest.raises(ValueError):
            rank(trial, "88", bad, note)
    section = trial["protocolSection"]
    section["outcomesModule"]["primaryOutcomes"].append(
        {"measure": "insulin sensitivity"}
    )
    with pytest.raises(ValueError, match="ambiguous"):
        rank(trial, "88", abstract, note)
    section["outcomesModule"]["secondaryOutcomes"] = []
    assert rank(trial, "88", abstract, note)["status"] == "check_definition"
    section["referencesModule"]["references"][0]["type"] = "BACKGROUND"
    with pytest.raises(ValueError, match="link"):
        rank(trial, "88", abstract, note)


def test_u13_report_preserves_endpoint_and_timing_differences():
    report = read(D / "u13-report.json")
    assert not report["credit"] and not report["clinical_transfer"]
    assert all(
        M["sha"](D / name) == digest for name, digest in report["inputs"].items()
    )
    r = report["records"]["32945898"]
    assert r["registered"] == {"type": "ACTUAL", "count": 9}
    assert r["dates"]["submission_vs_start"] == "after"
    assert r["dates"]["posting_vs_start"] == "unknown"
    assert r["references"] == {"32945898": ["DERIVED"]}
    assert r["status"] == "check_rank_difference" and "FFA" in r["primary_measures"][0]
    assert "GIR" in r["registered_measure"]["measure"]
    assert r["flow"]["state"] == "no_posted_results"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert (
            M["audit_outcomes"](
                Path(folder),
                D / "u13-archive.json",
                D / "u13-preflight.json",
                D / "u13-outcomes.json",
            )
            == report
        )


def test_u33_posted_outcomes_keep_participant_sets_and_unavailable_limit():
    frozen = read(D / "u33-outcomes.json")
    src = D / "u32-references.json"
    assert not frozen["credit"] and not frozen["clinical_transfer"]
    assert M["sha"](src) == frozen["references_sha256"]
    records = frozen["trials"]
    response, duration = records["NCT00843882"]["outcomes"]
    assert "ECOG-E2905" in records["NCT00843882"]["secondary_ids"]
    assert "ECOG-E1912" in records["NCT02048813"]["secondary_ids"]
    assert [r["denominator"] for r in response["groups"].values()] == [96, 99]
    assert [r["denominator"] for r in duration["groups"].values()] == [11, 28]
    assert duration["groups"]["OG001"]["upperLimit"] == "NA"
    onset, recovery = records["NCT02495038"]["outcomes"]
    assert onset["groups"]["OG001"]["mean"] == "230.1"
    assert recovery["groups"]["OG000"]["sd"] == "8.4"
    assert "20 mcg" in records["NCT00926380"]["protocol_description"]
    assert records["NCT02483611"]["outcomes"][0]["groups"]["OG002"]["denominator"] == 15
    for nct, entry in records.items():
        assert entry["sha256"] == read(src)["reviews"][nct]["sha256"]
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            path, log, url = M["registry_capture"](
                Path(folder), "u32", nct, entry["sha256"]
            )
            assert entry["observed"] == log["observed"] and entry["url"] == url
            trial = read(path)
            protocol = trial["protocolSection"]
            assert protocol["identificationModule"]["nctId"] == nct
            if "secondary_ids" in entry:
                assert entry["secondary_ids"] == [
                    r["id"]
                    for r in protocol["identificationModule"]["secondaryIdInfos"]
                ]
            if "protocol_description" in entry:
                assert [entry["protocol_description"]] == [
                    r["description"]
                    for r in protocol["armsInterventionsModule"]["interventions"]
                    if r["name"] == "teriparatide"
                ]
            for item in entry["outcomes"]:
                assert (
                    M["outcome_slice"](
                        trial, item["selection"], interval=item["interval"]
                    )
                    == item["groups"]
                )


def test_u37_registry_outcomes_keep_the_posted_polarity_and_group_identity():
    audit = read(D / "u37-comparisons.json")
    assert not audit["credit"] and not audit["clinical_transfer"]
    assert audit["scan_sha256"] == M["sha"](D / "u34-scan.json")
    assert audit["receipts_sha256"] == M["sha"](D / "u36-receipts.json")
    records = audit["reviews"]
    assert len(records) == 7
    need, loss, tone, transfusion = records["NCT03904446"]["outcomes"]
    assert "Unsatisfactory" in tone["title"]
    for item, values in [
        (need, ["80", "80"]),
        (loss, ["967", "1315"]),
        (tone, ["64", "33"]),
        (transfusion, ["4", "18"]),
    ]:
        observed = item["classes"][0]["categories"][0]["measurements"]
        assert {v["groupId"]: v["value"] for v in observed} == dict(
            zip(("OG000", "OG001"), values, strict=True)
        )
    assert records["NCT00487032"]["salt_intervention"] == "Prazosin hydrochloride"
    assert records["NCT01928628"]["enrollment"]["count"] == 449
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for nct, row in records.items():
            p, log, url = M["registry_capture"](Path(folder), "u36", nct, row["sha256"])
            trial = read(p)
            assert (log["observed"], url) == (row["observed"], row["url"])
            protocol = trial["protocolSection"]
            assert protocol["identificationModule"]["nctId"] == nct
            assert protocol["designModule"]["enrollmentInfo"] == row["enrollment"]
            assert any(
                ref.get("pmid") == row["pmid"] and ref["type"] in {"RESULT", "DERIVED"}
                for ref in protocol["referencesModule"]["references"]
            )
            if "salt_intervention" in row:
                assert row["salt_intervention"] in {
                    i["name"]
                    for i in protocol["armsInterventionsModule"]["interventions"]
                }
            for endpoint in row["outcomes"]:
                measures = trial["resultsSection"]["outcomeMeasuresModule"][
                    "outcomeMeasures"
                ]
                (measure,) = [m for m in measures if m["title"] == endpoint["title"]]
                assert measure["reportingStatus"] == "POSTED"
                for key, value in endpoint.items():
                    if key == "groups":
                        assert [
                            {"id": g["id"], "title": g["title"]} for g in measure[key]
                        ] == value
                    else:
                        assert measure[key] == value
