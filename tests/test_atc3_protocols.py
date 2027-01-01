import json
import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(ROOT / "scripts/atc3_protocols.py"))


def read(name):
    return json.loads((M["DATA"] / f"s57-{name}.json").read_bytes())


def test_protocol_reconciliation():
    spec = read("protocols")
    report = read("replay")
    assert not report["credit"] and (not report["clinical_transfer"])
    assert len(report["abstract_sha256"]) == 8 and len(report["sources"]) == 11
    for code, row in spec["trials"].items():
        trial = report["trials"][code]
        if code == "NP28673":
            assert "hold" in row and "registry_pct_90ci" not in trial
        else:
            assert trial["registry_pct_90ci"] == {
                m: row["fda_pct_90ci"][m] for m in M["METRICS"]
            }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert M["replay"](Path(cache)) == report


@pytest.mark.parametrize(
    "field", ["arms", "pk_n", "contrast", "estimate", "analyte", "interval", "endpoint"]
)
def test_refuse_wrong_trial_comparison(field):
    row = read("protocols")["trials"]["NP28990"]
    ids = ["OG000", "OG001"]
    analysis = {
        "groupIds": ids,
        "estimateComment": "percentages (Period 3/Period 1)",
        "paramType": "Geometric Least Square Mean Ratio",
        "ciPctValue": "90",
        "ciNumSides": "TWO_SIDED",
        "paramValue": "118",
        "ciLowerLimit": "102",
        "ciUpperLimit": "137",
    }
    outcome = {
        "title": "Cmax of Alectinib: Cohort B",
        "groups": [
            {"id": i, "title": t} for i, t in zip(ids, row["arms"], strict=True)
        ],
        "denoms": [
            {
                "units": "Participants",
                "counts": [{"groupId": i, "value": "16"} for i in ids],
            }
        ],
        "analyses": [analysis],
    }
    check = M["compare"]
    assert check(outcome, "parent_cmax", row) == [118, 102, 137]
    if field == "arms":
        row[field].reverse()
    elif field == "pk_n":
        row[field] = 17
    elif field == "contrast":
        row[field] = "Period 1/Period 3"
    elif field == "estimate":
        analysis["paramValue"] = "117"
    elif field == "interval":
        analysis["ciPctValue"] = "95"
    elif field == "endpoint":
        outcome["title"] = "AUC0-inf of Alectinib"
    else:
        outcome["title"] = "Cmax of RO5468924"
    with pytest.raises(ValueError, match="Protocol mismatch"):
        check(outcome, "parent_cmax", row)


@pytest.mark.parametrize(
    "tag,prev,one,three,matched,papers",
    [
        ("s57b", "s55b", 299, 283, 183, 1071),
        ("s60b", "s57b", 301, 284, 184, 1075),
        ("s62b", "s60b", 304, 287, 186, 1081),
        ("s66b", "s62b", 306, 288, 186, 1085),
        ("s68b", "s66b", 306, 289, 187, 1086),
        ("s70b", "s68b", 306, 289, 187, 1087),
        ("s73b", "s70b", 306, 289, 187, 1093),
        ("s75b", "s73b", 306, 290, 188, 1095),
        ("s76b", "s75b", 306, 290, 188, 1101),
        ("s78b", "s76b", 307, 291, 188, 1111),
        ("s80b", "s78b", 311, 295, 190, 1125),
        ("s82b", "s80b", 312, 297, 190, 1132),
        ("s84b", "s82b", 314, 297, 190, 1138),
        ("s86b", "s84b", 316, 298, 190, 1145),
        ("s88b", "s86b", 321, 299, 191, 1155),
        ("s90b", "s88b", 321, 300, 192, 1161),
        ("s92b", "s90b", 322, 300, 192, 1167),
        ("s94b", "s92b", 322, 300, 192, 1182),
        ("s96b", "s94b", 322, 302, 193, 1186),
        ("s98b", "s96b", 324, 303, 194, 1192),
        ("s99b", "s98b", 324, 304, 194, 1195),
        ("t01b", "s99b", 326, 305, 194, 1199),
        ("t03b", "t01b", 329, 305, 194, 1208),
    ],
)
def test_protocol_receipts_and_sweep(tag, prev, one, three, matched, papers):
    DATA = M["DATA"]

    def read(path):
        return json.loads(path.read_bytes())

    patch = DATA / f"progress-114-{tag}.json"
    current = read(patch)
    assert current["counts"]["seats"]["after"] == {
        "at_least_1": one,
        "at_least_3": three,
    }
    assert current["counts"]["seats"]["field_match_and_3"] == matched
    triage = runpy.run_path(str(ROOT / "scripts/atc3_triage.py"))
    queue = read(DATA / f"sweep-114-{tag}.json")
    assert triage["reading_changes"](DATA / f"sweep-114-{prev}.json", queue) == read(
        DATA / f"reading-changes-{tag}.json"
    )
    status = read(DATA / f"{tag}-status.json")
    assert status["graph"] == {
        "total": papers,
        "seen": papers,
        "missing": [],
        "flagged": [],
    }
    if cache := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        assert triage["queue"](patch, Path(cache)) == read(
            DATA / f"triage-114-{tag}.json"
        )
        files = [DATA / file for file in queue["receipts"]]
        assert (
            triage["sweep"](
                patch, Path(cache), files, split_reviewed=True, challenges=True
            )
            == queue
        )
        history = runpy.run_path(
            str(
                Path(__file__).resolve().parents[1]
                / "scripts/atc3_publication_status.py"
            )
        )["history"]
        assert (
            history(
                Path(cache),
                DATA / f"sweep-114-{tag}.json",
                [DATA / "s50index-receipts.json"],
            )
            == status
        )


def test_three_protocols_per_product():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    _, index, review = product["locations"]("s57b")
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s57b") == json.loads(index.read_bytes())
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s57b")
    for seat in ("L01E-2", "N02C-2", "N06A-3"):
        row = notes["seats"][seat]
        assert len(row["pairs"]) == 3
        assert all(
            t["status"] == "same_route" for t in row["route_screen"]["studies"].values()
        )
    assert "穩態" in notes["seats"]["N06A-3"]["pairs"]["paroxetine"]["limits"]


def test_requip_chinese_mention_needs_exact_section_and_permit():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    _, index, review = product["locations"]("s60b")
    doc = json.loads(index.read_bytes())
    item = doc["records"]["N04B-3"]
    (capture,) = item["captures"]
    assert capture["reviewed_chinese"] == {"levodopa": ["左多巴"]}
    assert product["reviewed_terms"](item["permit"], "左多巴", {"levodopa"}) == {}
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s60b") == doc
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s60b")
    pairs = notes["seats"]["N04B-3"]["pairs"]
    assert set(pairs) == {"levodopa", "digoxin", "theophylline"}
    assert "16%" in pairs["levodopa"]["limits"]


def test_epirubicin_routes_and_shared_pasireotide_control():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    patch, index, review = product["locations"]("s62b")
    current = json.loads(patch.read_bytes())
    arm = current["evidence"]["BROMOCRIPTINE (MESYLATE)"]
    assert arm["pair_matches"]["octreotide"]["pmid"] == "8045964"
    assert set(arm["after"]) == {"metoclopramide", "octreotide", "erythromycin"}
    doc = json.loads(index.read_bytes())
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        import hashlib

        assert product["capture"](Path(cache), "s62b") == doc
        page = product["Page"]()
        page.feed((Path(cache) / "H01C-3-1.raw").read_text())
        page.close()
        assert (
            hashlib.sha256(" ".join(page.content["10"]).encode()).hexdigest()
            == json.loads((M["DATA"] / "s62-protocols.json").read_bytes())[
                "tfda_section10_sha256"
            ]
        )
    review_doc = json.loads(review.read_bytes())
    _, notes = product["extend_review"](review_doc, batch="s62b")
    labels = notes["seats"]
    for study in labels["L01D-2"]["route_screen"]["studies"].values():
        assert study["status"] == "depends_on_indication"
        assert study["route_status_by_indication"] == {
            "systemic_chemotherapy": "same_route",
            "bladder_instillation": "different_route",
        }
    screen = labels["H01C-3"]["route_screen"]
    assert screen["product_route"] == "subcutaneous"
    assert len(screen["studies"]["24461109"]["partners"]) == 4
    wrong = {
        **review_doc["route_screens"]["H01C-3"],
        "injection_routes": ["intravenous"],
    }
    with pytest.raises(ValueError, match="injection route"):
        product["screen_routes"](doc["records"]["H01C-3"], "injection", {}, wrong)


def test_topical_route_and_partial_ingredient():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    patch, index, review = product["locations"]("s66b")
    current = json.loads(patch.read_bytes())
    assert current["evidence"]["BETAMETHASONE (DIPROPIONATE)"]["after"] == {
        "calcipotriol": ["12444337", "27306589"]
    }
    assert set(current["evidence"]["CLINDAMYCIN (PHOSPHATE)"]["after"]) == {
        "adapalene",
        "benzoyl peroxide",
        "tretinoin",
    }
    cache = os.getenv("PHARMACY_ATC3_PK_LABELS")
    if cache:
        assert product["capture"](Path(cache), "s66b") == json.loads(index.read_bytes())
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s66b")
    assert len(notes["seats"]) == 288
    assert "D07A-2" not in notes["seats"]
    row = notes["seats"]["D10A-1"]
    assert not row["pairs"] and not row["name_match"]["clinical_transfer"]
    assert set(row["route_screen"]["studies"]) == {
        "17921613",
        "12182256",
        "9883434",
        "6219964",
    }
    assert len(product["study_delta"]("s66b")["changes"]) == 7


def test_glargine_does_not_inherit_trial_product_or_iv_route():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    patch, index, review = product["locations"]("s68b")
    doc = json.loads(index.read_bytes())
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s68b") == doc
    decisions = json.loads(review.read_bytes())
    _, notes = product["extend_review"](decisions, batch="s68b")
    row = notes["seats"]["A10A-3"]
    assert len(notes["seats"]) == 289 and not row["pairs"]
    screen = row["route_screen"]
    assert screen["product_route"] == "subcutaneous"
    assert screen["studies"]["21994424"]["status"] == "unknown"
    assert screen["studies"]["31050109"]["status"] == "same_route"
    wrong = dict(decisions["route_screens"]["A10A-3"], injection_routes=["intravenous"])
    with pytest.raises(ValueError, match="injection route"):
        product["screen_routes"](
            doc["records"]["A10A-3"],
            "injection",
            json.loads(patch.read_bytes())["evidence"]["INSULIN GLARGINE"]["after"],
            wrong,
        )


def test_factorial_arms_never_advance_the_product_queue():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    patch, index, review = product["locations"]("s70b")
    doc = json.loads(index.read_bytes())
    assert not doc["records"]
    if cache := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(cache), "s70b") == doc
    _, notes = product["extend_review"](json.loads(review.read_bytes()), batch="s70b")
    assert "A10A-2" not in notes["seats"]
    ledger = json.loads(patch.read_bytes())
    assert ledger["seats"]["A10A-2"]["after"] == 2
    assert set(ledger["evidence"]["INSULIN ASPART"]["after"]) == {
        "insulin detemir",
        "recombinant human hyaluronidase",
    }


def test_reused_studies_and_cisatracurium_dose_difference():
    import xml.etree.ElementTree as ET

    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    _, index, review = product["locations"]("s73b")
    read = product["read"]
    assert set(read(index)["records"]) == {"A02B-3"}
    _, notes = product["extend_review"](read(review), batch="s73b")
    assert "C01E-2" not in notes["seats"] and "M03A-2" not in notes["seats"]
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(folder), "s73b") == read(index)
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    report = read(M["DATA"] / "s73-preflight.json")
    for tag in ("s73a", "s73b"):
        batch = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for row in batch["decisions"]:
            gate["check_selection"](report, row)
        for pid, paper in batch["papers"].items():
            assert report["records"][pid]["abstract_sha256"] == paper["abstract_sha256"]
    if not (base := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    path = Path(base) / "review/PMC3384788.xml"
    source = ET.parse(path)
    sections = {
        s.findtext("title"): s.findall("p") for s in source.findall("./body/sec")
    }
    assert "0.15 mg/kg" in "".join(
        source.find("./front/article-meta/abstract").itertext()
    )
    for i in (3, 4):
        assert "cisatracurium 1.5 mg/kg" in "".join(
            sections["Materials and Methods"][i].itertext()
        )
    assert "101.5 (75-225) vs. 150 (93-240)" in "".join(
        sections["Results"][2].itertext()
    )
    xml_hash = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["xml_hash"]
    record = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s73a.json")
    assert (
        xml_hash(path, "22778886", "Results / p[1-3]")
        == record["papers"]["22778886"]["xml_sha256"]
    )
    for locator in ("RESULTS / p[1-3]", "Results / p[1-5]", "Discussion / p[1]"):
        with pytest.raises(ValueError):
            xml_hash(path, "22778886", locator)


def test_aspart_clamp_is_not_a_subcutaneous_dose():
    import xml.etree.ElementTree as ET

    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    _, index, review = product["locations"]("s75b")
    read = product["read"]
    doc = read(review)
    row = doc["route_screens"]["A10A-2"]
    assert {pid: x["route"] for pid, x in row["studies"].items()} == {
        "20504899": "unknown",
        "23043164": "subcutaneous",
        "34338413": "intravenous",
    }
    product["extend_review"](doc, batch="s75b")
    row["injection_routes"] = ["subcutaneous"]
    with pytest.raises(ValueError):
        product["extend_review"](doc, batch="s75b")
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(folder), "s75b") == read(index)
    base = os.getenv("PHARMACY_ATC3_CAPTURE_DIR")
    for batch, pre in (("s75a", "s74"), ("s75b", "s75")):
        path = M["DATA"] / f"{pre}-preflight.json"
        report = read(path)
        data = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{batch}.json")
        for decision in data["decisions"]:
            gate["check_selection"](report, decision)
        if base:
            assert gate["replay"](Path(base), path) == report
    if not base:
        return
    file = Path(base) / "review/PMC9292159.xml"
    xml_hash = runpy.run_path(str(ROOT / "scripts/ddi_update.py"))["xml_hash"]
    record = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s75a.json")
    locator = record["decisions"][0]["findings"][0]["locator"]
    assert (
        xml_hash(file, "34338413", locator)
        == record["papers"]["34338413"]["xml_sha256"]
    )
    for invalid in ("2-1", "1-3", "0-1"):
        with pytest.raises(ValueError):
            xml_hash(file, "34338413", locator.replace("1-2", invalid))
    source = ET.parse(file)
    sec = {s.findtext("title"): s for s in source.findall("./body/sec")}
    procedure = sec["MATERIALS AND METHODS"].findall("sec")[2]
    assert procedure.findtext("title") == "Study procedure"
    assert "insulin aspart" in "".join(procedure.findall("p")[2].itertext())
    assert "based on 14 patients" in "".join(sec["RESULTS"].find("p").itertext())
    p1, p2 = sec["RESULTS"].find("sec").findall("p")
    assert "8.0 ± 3.4 vs. 5.2 ± 1.6" in " ".join("".join(p1.itertext()).split())
    assert "3.2 ± 0.3 vs. 4.1 ± 0.4" in " ".join("".join(p2.itertext()).split())


def test_gh_conditions_and_labels_are_bound_to_their_own_sources():
    import xml.etree.ElementTree as ET

    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    read = product["read"]
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    doc = read(M["DATA"] / "s76b-labels.json")
    _, index, review = product["locations"]("s76b")
    assert not doc["credit"] and not doc["clinical_transfer"]
    assert (
        read(index)["records"]["A10A-1"]["retrieval_pending"]["receipt_sha256"]
        == doc["prior_timeout_sha256"]
    )
    product["extend_review"](read(review), batch="s76b")
    for key in ("s76a", "s76b"):
        batch = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{key}.json")
        for row in batch["decisions"]:
            gate["check_selection"](read(M["DATA"] / "s76-preflight.json"), row)
        if key == "s76a":
            assert batch["papers"]["23781325"]["xml_sha256"] == doc["source_sha256"]
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(folder), "s76b") == read(index)
    if not (folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR")):
        return
    base = Path(folder)
    for key, row in doc["ema"].items():
        file = base / f"s76-{key}.raw"
        assert gate["sha"](file) == row["sha256"]
        assert row["brand"] in file.read_text()
        assert row["ingredient"] in file.read_text()
    for key, row in doc["tw"].items():
        file = base / "s76tw" / f"{key}-1.raw"
        assert (
            product["extract"](
                file,
                row["permit"],
                row["source"]["source"],
                row["terms"],
                include_pk=True,
                record_stops=True,
            )
            == row["source"]
        )
    file = base / "review/PMC3682232.xml"
    assert gate["sha"](file) == doc["source_sha256"]
    xml = ET.parse(file)
    parts = {
        s.findtext("title"): " ".join("".join(s.itertext()).split())
        for s in xml.findall("body/sec")
    }
    methods = parts["Materials and methods"]
    assert (
        "Norditropin" in methods and "Actrapid" in methods and "5.0 mmol/l" in methods
    )
    assert "M value during hyperglycemia" in parts["Results"]
    fig = next(s for s in xml.findall(".//fig") if s.findtext("label") == "Figure 3")
    assert "during hyperinsulinemia" in "".join(fig.itertext())
    assert (
        xml.findtext(".//ref[@id='bib20']/element-citation/pub-id[@pub-id-type='pmid']")
        == doc["signal"]["reference_20"]
    )


def test_ergot_conflict_and_oxytocin_controls():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    load = product["read"]
    data = M["DATA"]
    patch, index, review = product["locations"]("s78b")
    evidence = load(patch)["evidence"]
    oxy = evidence["OXYTOCIN"]
    assert oxy["held"]["dinoprostone"] == ["11810086", "17506788", "19384121"]
    assert oxy["held"]["methylergonovine maleate"] == ["1033698", "26449959"]
    assert oxy["after"]["ergometrine maleate"] == ["18333937"]
    assert evidence["ERGONOVINE MALEATE"]["after"] == {
        "magnesium sulfate": ["1888691"],
        "nitroglycerin": ["3126638", "910712"],
        "oky-1581": ["3626009"],
    }
    raw = load(data / "s78b-labels.json")
    assert not raw["credit"] and not raw["clinical_transfer"]
    assert raw["records"]["G02A-1"]["registered"] == [
        "METHYLERGOMETRINE HYDROGEN MALEATE"
    ]
    assert (
        raw["records"]["G02A-1"]["source"]["sha256"]
        == load(index)["records"]["G02A-1"]["captures"][0]["sha256"]
    )
    result = product["lookup"]("AC29784100")
    assert not result["pairs"] and not result["clinical_transfer"]
    assert "甲基化差異" in result["next_step"]
    assert {s["route"] for s in result["route_screen"]["studies"].values()} == {
        "unknown"
    }
    for key in ("s78a", "s78b"):
        batch = load(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{key}.json")
        for decision in batch["decisions"]:
            gate["check_selection"](load(data / "s78-preflight.json"), decision)
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert product["capture"](Path(folder), "s78b") == load(index)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        for key, row in raw["records"].items():
            assert (
                product["extract"](
                    Path(folder) / "s78tw" / f"{key}-1.raw",
                    row["permit"],
                    row["source"]["source"],
                    ["oxytocin"],
                    include_pk=True,
                    record_stops=True,
                )
                == row["source"]
            )
        for pid, row in raw["fulltext"].items():
            path = Path(folder) / "review" / f"s78-full-{pid}.json"
            assert gate["sha"](path) == row["sha256"]
            assert load(path).get("content") in (
                "Not available for public API users.",
                None,
                "",
            )


def test_s80_routes_and_missing_permits_do_not_authorize_product_transfer():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    load = p["read"]
    patch, index, review = p["locations"]("s80b")
    evidence = load(patch)["evidence"]
    assert set(evidence["GRISEOFULVIN"]["after"]) == {
        "theophylline",
        "liraglutide",
        "clotrimazole",
    }
    assert evidence["CLOTRIMAZOLE"]["after"]["griseofulvin"] == ["688767"]
    assert len(evidence["CLOTRIMAZOLE"]["after"]) == 5
    assert len(evidence["CHENODEOXYCHOLIC ACID"]["after"]) == 3
    assert len(evidence["BACILLUS CALMETTE-GUERIN"]["after"]) == 3
    for tag, source in (("s80a", "s80-preflight"), ("s80b", "s80-archive-preflight")):
        packet = load(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](load(M["DATA"] / f"{source}.json"), decision)
    rows = p["lookup_many"](["AC26563500", "AC28054100", "X000214545", "X000231100"])
    for row in rows.values():
        assert (
            not row["pairs"]
            and not row["clinical_transfer"]
            and not row["approved_label_version"]
        )
    screen = rows["AC26563500"]["route_screen"]
    assert screen["product_route"] == "vaginal"
    for pid in ("20233179", "688767", "6383734"):
        assert screen["studies"][pid]["status"] == "different_route"
    assert screen["studies"]["16175131"]["status"] == "unknown"
    assert "028055" in rows["AC28054100"]["next_step"]
    for code in ("X000214545", "X000231100"):
        row = rows[code]
        assert row["route_screen"]["scope"] == "identity_unresolved"
        assert not row["sources"] and not row["permit"]
        assert all(
            s["status"] == "unknown" for s in row["route_screen"]["studies"].values()
        )
        key = row["seat"]
        raw = load(index)["records"][key]
        bad = load(review)["route_screens"][key] | {"identity_sha256": "0" * 64}
        with pytest.raises(ValueError, match="missing insert"):
            p["screen_routes"](
                raw, "identity_unresolved", evidence[raw["name"]]["after"], bad
            )
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert p["capture"](Path(folder), "s80b") == load(index)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), M["DATA"] / "s80-preflight.json")


def test_s82_different_schedules_and_procedural_limits():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    load = p["read"]
    patch, index, review = p["locations"]("s82b")
    evidence = load(patch)["evidence"]
    assert set(evidence["ACITRETIN"]["after"]) == {
        "gemfibrozil",
        "cyclosporine",
        "etanercept",
    }
    assert set(evidence["BETAMETHASONE (DIPROPIONATE)"]["after"]) == {
        "clotrimazole",
        "calcipotriol",
        "tazarotene",
    }
    assert "BOTULINUM TOXIN TYPE A" not in evidence
    remaining = load(M["DATA"] / "triage-114-s82b.json")["records"]
    assert remaining["BOTULINUM TOXIN TYPE A"]["needed"] == 3
    packet = load(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s82b.json")
    preflight = M["DATA"] / "s82-preflight.json"
    for decision in packet["decisions"]:
        gate["check_selection"](load(preflight), decision)
    assert "42164973" not in packet["papers"]
    rows = p["lookup_many"](["BC22118100", "AC49670343", "AC19616321"])
    for row in rows.values():
        assert not row["clinical_transfer"] and not row["approved_label_version"]
    assert all(
        s["status"] == "unknown"
        for s in rows["BC22118100"]["route_screen"]["studies"].values()
    )
    for code in ("AC49670343", "AC19616321"):
        assert (
            rows[code]["route_screen"]["studies"]["32346959"]["status"] == "same_route"
        )
    assert (
        rows["AC49670343"]["route_screen"]["studies"]["15244497"]["status"]
        == "different_route"
    )
    key = "D07A-2"
    row = load(index)["records"][key]
    row["permit"] = "衛署藥製字第000000號"
    with pytest.raises(ValueError, match="skin preparation"):
        p["screen_routes"](
            row,
            "topical",
            evidence[row["name"]]["after"],
            load(review)["route_screens"][key],
        )
    if folder := os.getenv("PHARMACY_ATC3_PK_LABELS"):
        assert p["capture"](Path(folder), "s82b") == load(index)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)


def test_s84_screened_arms_keep_an_unsettled_numerator():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    d = M["DATA"]
    patch, index, review = p["locations"]("s84b")
    evidence = read(patch)["evidence"]
    assert set(evidence["PREDNISOLONE ACETATE"]["after"]) == {"bromfenac", "nepafenac"}
    assert evidence["PREDNISOLONE ACETATE"]["held"] == {
        "ketorolac tromethamine": ["11054327"]
    }
    assert evidence["CHLORAMBUCIL"]["after"] == {"rituximab": ["28355112"]}
    assert evidence["ESTAZOLAM"]["after"]["remimazolam"] == ["39912572"]
    assert read(index)["records"] == {} and read(review)["seats"] == {}
    trail = read(d / "s84-follow-up.json")
    assert not trail["credit"] and not trail["clinical_transfer"]
    assert trail["identity_sha256"] == p["SHA"](d / "identity-114.json")
    raw = read(d / "identity-114.json")["exemplars"][trail["code"]]
    assert (raw["permit"], raw["form"]) == (trail["permit"], trail["form"])
    conflict = trail["unresolved"]
    assert conflict["overall"] == [16, 26]
    assert [sum(v) for v in zip(*conflict["arms"].values(), strict=True)] == [18, 26]
    assert trail["captures"][conflict["pmid"]][0]["state"] == "notice"
    for tag, source in (("s84a", "s84-preflight"), ("s84b", "s84-archive-preflight")):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](read(d / f"{source}.json"), decision)
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            gate["replay"](Path(folder), d / f"{source}.json")
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        assert (
            methods["cached_responses"](
                cache / "review",
                [
                    entry["file"]
                    for rows in trail["captures"].values()
                    for entry in rows
                ],
            )
            == trail["captures"]
        )
        assert (
            p["extract"](
                cache / "s84tw/S01B-3-1.raw",
                raw["permit"],
                p["ATC"]["links"](raw["inserts"])[0],
                ["ketorolac tromethamine", "bromfenac", "nepafenac"],
                include_pk=True,
                record_stops=True,
            )
            == trail["capture"]
        )


def test_s86_shared_route_does_not_match_inhaler_or_extrapolate_to_eye_drops():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    patch, index, review = p["locations"]("s86b")
    partners = read(patch)["evidence"]["FENOTEROL HBR"]["after"]
    assert len(partners) == 3
    screens = read(review)["route_screens"]
    row = read(index)["records"]["R03A-3"]
    screen = screens["R03A-3"]
    trials = p["screen_routes"](row, "inhaled", partners, screen)["studies"]
    for pid in ("2879458", "2974463", "1530836"):
        assert trials[pid]["status"] == "same_route"
        assert trials[pid]["device_status"] == "different_device"
        assert not trials[pid]["clinical_transfer"]
    assert trials["1530836"]["study_device"] == "dry_powder"
    assert (
        trials["3563116"]["device_status"] == trials["2105675"]["status"] == "unknown"
    )
    assert screens["S01G-1"]["studies"]["2105675"]["route"] == "unknown"
    with pytest.raises(ValueError, match="Unreviewed inhaler"):
        p["screen_routes"](dict(row, permit="other"), "inhaled", partners, screen)
    screen["studies"]["1530836"]["route"] = "oral"
    with pytest.raises(ValueError, match="Inconsistent inhalation"):
        p["screen_routes"](row, "inhaled", partners, screen)
    path = M["DATA"] / "s86-preflight.json"
    for tag in ("s86a", "s86b"):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](read(path), decision)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), path)


def test_s88_alfacalcidol_no_product_transfer_and_retractions_are_blocked():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    d = M["DATA"]
    patch, index, review = p["locations"]("s88b")
    evidence = read(patch)["evidence"]
    assert evidence["ALFACALCIDOL"]["after"] == {
        "menatetrenone": ["14712427"],
        "raloxifene": ["22130786"],
        "risedronate": ["17041001"],
    }
    assert evidence["RESERPINE"]["after"] == {"clopamid": ["9040452"]}
    assert evidence["ZINC GLUCONATE"]["after"] == {"ascorbic acid": ["33576820"]}
    assert read(index)["records"]["A11C-2"]["captures"][0]["hits"] == []
    reviews = read(review)
    assert reviews["seats"]["A11C-2"]["pairs"] == {}
    assert all(
        s["route"] == "unknown"
        for s in reviews["route_screens"]["A11C-2"]["studies"].values()
    )
    assert set(reviews["route_screens"]["A11G-1"]["studies"]) >= {
        "36204393",
        "33576820",
    }
    for path, tags in (
        (d / "s88-preflight.json", ("s88a",)),
        (d / "s88-archive-preflight.json", ("s88aa", "s88b")),
    ):
        for tag in tags:
            packet = read(
                ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json"
            )
            for decision in packet["decisions"]:
                gate["check_selection"](read(path), decision)
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            gate["replay"](Path(folder), path)
    report = read(d / "s88-preflight.json")
    for pid in ("15465502", "19718394"):
        item = report["records"][pid]
        assert "retracted" in item["holds"]
        with pytest.raises(ValueError, match="quarantined"):
            gate["check_selection"](
                report, {"searches": item["current"], "findings": [{"pmid": pid}]}
            )


def test_s90_product_limits_and_disputed_denominators():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    d = M["DATA"]
    patch, index, review = p["locations"]("s90b")
    evidence = read(patch)["evidence"]
    assert evidence["PREDNISOLONE ACETATE"]["after"] == {
        "bromfenac": ["32590482"],
        "nepafenac": ["31801388"],
        "diclofenac sodium": ["14609909"],
    }
    assert evidence["TINIDAZOLE"]["held"] == {"norfloxacin": ["29552066"]}
    assert evidence["PERMETHRIN"]["held"] == {"co-trimoxazole": ["11230611"]}
    assert set(evidence["PERMETHRIN"]["after"]) == {"albendazole", "ivermectin"}
    assert evidence["PILOCARPINE HCL"]["after"]["fentanyl"] == ["26706627"]
    eye = read(index)["records"]["S01B-3"]
    assert eye["form"] == "點眼懸液劑"
    assert (
        eye["captures"][0]["sha256"]
        == read(d / "s84-follow-up.json")["capture"]["sha256"]
    )
    assert read(review)["seats"]["S01B-3"]["pairs"] == {}
    assert read(index)["records"]["N01A-1"]["permit"] is None
    for path, tag in (
        (d / "s90-preflight.json", "s90a"),
        (d / "s90-archive-preflight.json", "s90b"),
    ):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](read(path), decision)
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            gate["replay"](Path(folder), path)


def test_s92_unverified_forms_do_not_inherit_an_ingredient_study():
    d = M["DATA"]
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    patch, index, review = p["locations"]("s92b")
    base = d / "progress-114.json"
    delta = read(patch)
    assert delta["prior_sha256"] == p["SHA"](base)
    frozen = read(base)
    evidence = frozen["evidence"] | delta["evidence"]
    current = frozen["seats"] | delta["seats"]
    assert evidence["FUSIDIC ACID"]["after"] == {"oxytetracycline": ["7880791"]}
    assert read(index)["records"] == {} and read(review)["seats"] == {}
    trail = read(d / "s92-follow-up.json")
    assert not trail["credit"] and not trail["clinical_transfer"]
    assert trail["identity_sha256"] == p["SHA"](d / "identity-114.json")
    seats = trail["seats"]
    assert seats["C02D-1"]["capture"]["hits"] == ["diazoxide"]
    assert {k for k, v in seats.items() if v["capture"]["scope"] == "pdf_no_text"} == {
        "J01D-3",
        "R01B-2",
    }
    assert trail["captures"]["28432691"][0]["pmc"] == "PMC5582369"
    preflight = d / "s92-preflight.json"
    report = read(preflight)
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s92b.json")
    for decision in packet["decisions"]:
        gate["check_selection"](report, decision)
    for pid in ("10553822", "16790652", "30740297"):
        assert "retracted" in report["records"][pid]["holds"]
        assert pid not in packet["papers"]
    assert {pid for r in seats.values() for pid in r["pmids"]} == packet[
        "papers"
    ].keys()
    identity = read(d / "identity-114.json")["exemplars"]
    for key, row in seats.items():
        actual = current[key]
        assert actual["example_code"] == row["code"]
        if key != "D06A-1":
            assert not evidence[actual["name"]]["after"]
        item = identity[row["code"]]
        assert (item["permit"], item["form"]) == (row["permit"], row["form"])
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert (
                p["extract"](
                    Path(folder) / row["path"],
                    item["permit"],
                    p["ATC"]["links"](item["inserts"])[0],
                    row["partners"],
                    include_pk=True,
                    record_stops=True,
                )
                == row["capture"]
            )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        files = [
            r["file"] for responses in trail["captures"].values() for r in responses
        ]
        assert (
            methods["cached_responses"](Path(folder) / "review", files)
            == trail["captures"]
        )


def test_s94_do_not_borrow_salts_or_add_on_arms():
    d = M["DATA"]
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = p["read"]
    delta = read(d / "progress-114-s94b.json")
    base = d / "progress-114.json"
    assert delta["prior_sha256"] == p["SHA"](base)
    frozen = read(base)
    current = frozen["seats"] | delta["seats"]
    evidence = frozen["evidence"] | delta["evidence"]
    trail = read(d / "s94-follow-up.json")
    assert not trail["credit"] and not trail["clinical_transfer"]
    assert trail["identity_sha256"] == p["SHA"](d / "identity-114.json")
    seats = trail["seats"]
    assert seats["C02C-2"]["capture"]["scope"] == "pdf_no_text"
    assert seats["A11D-1"]["capture"]["scope"] == "pdf_permit_unverified"
    identity = read(d / "identity-114.json")["exemplars"]
    preflight = d / "s94-preflight.json"
    report = read(preflight)
    studies = set()
    for tag in ("s94a", "s94b"):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](report, decision)
        studies.update(packet["papers"])
    assert len(studies) == 15
    assert {pid for row in seats.values() for pid in row["pmids"]} == studies
    for key, row in seats.items():
        seat = current[key]
        assert seat["example_code"] == row["code"]
        expected = 2 if key in ("A11D-1", "N07A-2") else 0
        assert len(evidence[seat["name"]]["after"]) == expected
        item = identity[row["code"]]
        assert (item["permit"], item["form"]) == (row["permit"], row["form"])
        if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
            assert (
                p["extract"](
                    Path(folder) / row["path"],
                    item["permit"],
                    p["ATC"]["links"](item["inserts"])[0],
                    row["partners"],
                    include_pk=True,
                    record_stops=True,
                )
                == row["capture"]
            )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        methods = runpy.run_path(str(ROOT / "scripts/atc3_methods.py"))
        files = [
            r["file"] for responses in trail["captures"].values() for r in responses
        ]
        assert (
            methods["cached_responses"](Path(folder) / "review", files)
            == trail["captures"]
        )


def test_s96_bound_visual_review_preserves_text_failure_and_unknown_routes():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    read = p["read"]
    d = M["DATA"]
    patch, index, review = map(read, p["locations"]("s96b"))
    row = index["records"]["A11D-1"]
    assert all(c["scope"] == "pdf_permit_unverified" for c in row["captures"])
    screen = review["route_screens"]["A11D-1"]
    partners = patch["evidence"]["THIAMINE"]["after"]
    result = p["screen_routes"](row, "injection", partners, screen)
    assert result["clinical_transfer"] is False
    assert result["studies"]["7318177"]["status"] == "unknown"
    assert result["studies"]["37151050"]["status"] == "different_route"
    for changes in (
        {"visual_pages": screen["visual_pages"][:1]},
        {"indication_routes": {"historical_label_only": ["intravenous"]}},
    ):
        with pytest.raises(ValueError):
            p["screen_routes"](row, "injection", partners, {**screen, **changes})
    with pytest.raises(ValueError):
        p["screen_routes"]({**row, "permit": "another"}, "injection", partners, screen)
    aza = index["records"]["D10A-3"]
    controls = review["route_screens"]["D10A-3"]
    arms = patch["evidence"]["AZELAIC ACID"]["after"]
    assert arms["clindamycin"] == ["21612319"]
    assert (
        p["screen_routes"](aza, "topical", arms, controls)["studies"]["21612319"][
            "status"
        ]
        == "same_route"
    )
    with pytest.raises(ValueError):
        p["screen_routes"](
            {**aza, "code": "another"}, "topical", arms, {**controls, "code": "another"}
        )
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    preflight = d / "s96-preflight.json"
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s96b.json")
    for decision in packet["decisions"]:
        gate["check_selection"](read(preflight), decision)
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        p["extend_review"](review, Path(folder) / "pklabels", "s96b")


def test_s98_partner_coverage_does_not_override_product_or_formulation():
    p = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    d = M["DATA"]
    preflight = d / "s98-preflight.json"
    read = gate["read"]
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s98b.json")
    for decision in packet["decisions"]:
        gate["check_selection"](read(preflight), decision)
    _, index, review = map(read, p["locations"]("s98b"))
    assert index["records"]["N06B-1"]["ingredient"] == "PIRACETAM 1200 MG"
    assert not review["seats"]["N06B-1"]["pairs"]
    studies = review["route_screens"]["N06B-1"]["studies"]
    assert set(studies) == {"3899033", "26248695", "3528889"}
    assert studies["3528889"]["route"] == "unknown"
    assert not review["route_screens"]["A16A-1"]["source_sha256s"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        p["extend_review"](review, Path(folder) / "pklabels", "s98b")


def test_s99b_old_page_can_add_a_partner_but_not_a_taiwan_permit():
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    d = M["DATA"]
    preflight = d / "s99-follow-preflight.json"
    read = gate["read"]
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-s99b.json")
    for decision in packet["decisions"]:
        gate["check_selection"](read(preflight), decision)
    _, index, review = map(read, product["locations"]("s99b"))
    row = index["records"]["N05C-2"]
    assert row["identity"] == "permit_not_unique" and row["permit"] is None
    screen = review["route_screens"]["N05C-2"]
    assert screen["studies"]["43552"]["route"] == "unknown"
    assert review["seats"]["N05C-2"]["route"] == "identity_unresolved"
    assert not read(d / "reading-changes-s99b.json")["sources_added"]
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        product["extend_review"](review, Path(folder) / "pklabels", "s99b")


def test_t01_ambroxol_routes_and_source_holds():
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    product = runpy.run_path(str(ROOT / "scripts/atc3_product_evidence.py"))
    data = M["DATA"]
    read = gate["read"]
    preflight = data / "t01all-preflight.json"
    check = read(preflight)
    packet = read(ROOT / "src/pharmacy_mcp/data/ddi_batches/20270101-t01b.json")
    for decision in packet["decisions"]:
        gate["check_selection"](check, decision)
    assert "version_conflict" in check["records"]["6897933"]["holds"]
    access = read(data / "t01-access.json")
    assert access["receipts_sha256"] == gate["sha"](data / "t01all-receipts.json")
    assert access["studies"]["17462615"]["access"] == "notice"
    assert access["studies"]["40355915"]["access"] == "preview"
    assert not {"39208656", "6897933", "18603398", "2901076"} & packet["papers"].keys()
    _, index, review = map(read, product["locations"]("t01b"))
    row = index["records"]["R05C-2"]
    assert row["code"] == "AB318961G0" and row["identity"] == "review"
    assert not review["seats"]["R05C-2"]["pairs"]
    studies = review["route_screens"]["R05C-2"]["studies"]
    assert studies["17462615"]["route"] == "oral"
    assert studies["40355915"]["route"] == "inhaled"
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        gate["replay"](Path(folder), preflight)
        product["extend_review"](review, Path(folder) / "pklabels", "t01b")
        for pid, item in access["studies"].items():
            assert (
                gate["sha"](Path(folder) / "review" / f"t01-full-{pid}.json")
                == item["response_sha256"]
            )


def test_t03_registry_terms_and_discordant_outcomes_replay():
    gate = runpy.run_path(str(ROOT / "scripts/atc3_preflight.py"))
    read = gate["read"]
    d = M["DATA"]
    preflight = d / "t03all-preflight.json"
    report = read(preflight)
    access = read(d / "t03-access.json")
    assert access["scope"] == "review_only"
    assert access["receipts_sha256"] == gate["sha"](d / "t03all-receipts.json")
    assert access["studies"]["30618488"]["access"] == "preview"
    assert access["studies"]["21931583"]["access"] == "unavailable"
    for tag in ("t03a", "t03b"):
        packet = read(ROOT / f"src/pharmacy_mcp/data/ddi_batches/20270101-{tag}.json")
        for decision in packet["decisions"]:
            gate["check_selection"](report, decision)
    data = read(d / "progress-114-t03b.json")["evidence"]
    assert not data["NYSTATIN"]["after"]
    assert set(data["NYSTATIN"]["held"]["warfarin"]) == {
        "27901310",
        "33176127",
        "21332566",
    }
    assert data["IRON (HYDROXIDE POLYMALTOSE COMPLEX)"]["after"] == {
        "tetracycline": ["17691587", "17691588"],
        "aluminum hydroxide": ["17691589"],
    }
    assert data["IRON (POLYSACCHARIDE COMPLEX)"]["after"] == {
        "mycophenolate mofetil": ["17723081"]
    }
    matches = [
        v["name_match"]
        for v in data.values()
        if v.get("name_match", {}).get("abstract_term")
    ]
    assert {v["pmid"] for v in matches} == {"7352851", "17691589", "17723081"}
    for link in matches:
        assert (
            report["records"][link["pmid"]]["abstract_sha256"]
            == link["abstract_sha256"]
        )
    if folder := os.getenv("PHARMACY_ATC3_CAPTURE_DIR"):
        cache = Path(folder)
        gate["replay"](cache, preflight)
        progress = runpy.run_path(str(ROOT / "scripts/atc3_progress.py"))
        receipts = read(d / "t03all-receipts.json")
        for link in matches:
            pid = link["pmid"]
            article = progress["abstract"](
                receipts, cache, report["records"][pid]["current"][0], pid
            )
            assert link["abstract_term"] in article["abstract"].casefold()
        for pid, row in access["studies"].items():
            assert (
                gate["sha"](cache / "review" / f"t03-full-{pid}.json")
                == row["response_sha256"]
            )
