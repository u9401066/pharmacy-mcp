"""Offline examples. Matching ingredients do not identify a product."""

import runpy
from pathlib import Path

import pytest

from pharmacy_mcp.domain.models.tw_graph import GraphFilters, check_composition
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

OPS = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/tw_antibiotic_handoff.py")
)


def test_decision_requires_active_exact_identity_and_minimal_ready_payload():
    known = {"amoxicillin", "clavulanate"}
    record = {
        "name": "amoxicillin/clavulanate",
        "active": True,
        "atc": "J01CR02",
        "sha256": "f" * 64,
    }
    payload = {
        "decision_status": "ready",
        "selected_drug_id": "demo",
        "selected_drug": "Amoxicillin/Clavulanate",
    }

    def handoff(row, decision):
        return OPS["handoff"]({"demo": row}, decision, known)

    got = handoff(record, payload)["lookup"]
    assert got == {
        "query": "J01CR02",
        "sources": ["tw-graph"],
        "context": {
            "scope": "listed",
            "system": "atc",
            "expected_ingredients": ["amoxicillin", "clavulanate"],
        },
        "limit": 10,
    }
    for change in [
        {"decision_status": "abstained"},
        {"decision_status": "simulated_ready"},
        {"selected_drug_id": "other"},
        {"selected_drug": "Amoxicillin"},
        {"patient_id": "excluded"},
    ]:
        with pytest.raises(ValueError):
            handoff(record, {**payload, **change})
    for change in [{"active": False}, {"atc": "J01CR"}, {"atc": "待確認"}]:
        with pytest.raises(ValueError):
            handoff({**record, **change}, payload)


def test_primary_atc_never_overrides_components_or_missing_quantity():
    a = "amoxicillin"
    b = "clavulanate"
    terms = {"1": ["AMOXICILLIN", a], "2": ["CLAVULANATE POTASSIUM", b]}

    def check(codes, expected, role="主", truncated=False, **changes):
        edges = [{"source": 41, "attributes": {"主或次項": role, "代碼": "J01CR02"}}]
        edges.extend(
            {
                "source": 43,
                "row": i,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": terms[code][0],
                    "含量": "1.00",
                    "含量單位": "MG",
                    "處方標示": "per tablet",
                    **changes,
                },
            }
            for i, code in enumerate(codes)
        )
        return check_composition(
            {"edges": edges, "edges_truncated": truncated}, "J01CR02", expected, terms
        )

    assert check("21", [a, b])["status"] == "ingredient_candidate"
    assert "different_composition" in check("12", [a])["reasons"]
    assert "not_unique_primary_atc" in check("12", [a, b], "次")["reasons"]
    assert "duplicate_ingredient" in check("1212", [a, b])["reasons"]
    assert "truncated" in check("12", [a, b], truncated=True)["reasons"]
    for fields in [
        {"含量": "0.0000"},
        {"處方標示": ""},
        {"成分代碼": "3"},
        {"成分名稱": "UNKNOWN"},
    ]:
        assert check("12", [a, b], **fields)["status"] == "stop"
    assert check("", [a])["status"] == "stop"


def test_reject_broad_or_duplicate_filters():
    for ctx in [
        {"system": "name", "scope": "listed"},
        {"system": "atc", "scope": "all"},
        {
            "system": "atc",
            "scope": "listed",
            "expected_ingredients": ["AmoXicillin", "amoxicillin"],
        },
    ]:
        with pytest.raises(ValueError):
            GraphFilters.model_validate(
                {"expected_ingredients": ["amoxicillin"], **ctx}
            )


def test_vial_requests_require_every_canonical_ingredient_and_integer_mg():
    options = {
        "system": "atc",
        "scope": "listed",
        "expected_ingredients": ["tazobactam", "piperacillin"],
    }
    for mg in [
        None,
        {},
        {"piperacillin": 2250},
        {"total": 2250},
        {"piperacillin": 2000, "tazobactam": 0},
        {"piperacillin": 2000, "tazobactam": True},
        {"piperacillin": 2000, "tazobactam": "250"},
        {"piperacillin": 2000, "tazobactam": 250.0},
    ]:
        with pytest.raises(ValueError):
            GraphFilters.model_validate({**options, "vial_mg": mg})
    with pytest.raises(ValueError):
        GraphFilters(system="atc", scope="listed", vial_mg={"piperacillin": 2000})
    context = GraphFilters.model_validate(
        {**options, "vial_mg": {"tazobactam": 250, "piperacillin": 2000}}
    )
    assert list(context.vial_mg) == ["piperacillin", "tazobactam"]


def test_vial_check_stops_on_conflict_including_other_strength():
    import hashlib
    import json
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_vials import VialCatalog

    permit = "衛署藥製字第000001號"
    url = "https://mcp.fda.gov.tw/exportpdf/" + permit
    terms = {"1": ["A", "aa"], "2": ["B", "bb"]}
    rows = [
        (
            i,
            {
                "成分代碼": code,
                "成分名稱": terms[code][0],
                "含量": amt,
                "含量單位": unit,
            },
        )
        for i, (code, amt, unit) in enumerate(
            [
                ("1", "2", "GM"),
                ("2", "250", "MG"),
                ("1", "4", "GM"),
                ("2", "0.5", "GM"),
            ],
            1,
        )
    ]
    digest = hashlib.sha256(
        json.dumps(
            rows, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()
    doc = {
        "url": url,
        "section": "1.1",
        "sha256": "1" * 64,
        "observed_at": "2026-01-01T00:00:00Z",
        "effective_on": None,
        "jurisdiction": "TW",
    }
    wanted = {"aa": 2000, "bb": 250}
    groups = [
        {"rows": {"aa": 1, "bb": 2}, "mg": wanted},
        {"rows": {"aa": 3, "bb": 4}, "mg": {"aa": 4000, "bb": 500}},
    ]
    source = {
        "atc": "J01CR05",
        "rows_sha256": digest,
        "document": doc,
        "groups": groups,
    }
    payload = {
        "schema_id": "tw-vials/1",
        "exports": dict.fromkeys(["39", "41", "43"], "2" * 64),
        "permits": {permit: source},
    }
    catalog = VialCatalog.model_validate(payload)
    links = {"source": 39, "attributes": {"insert_urls": [url]}}
    atc = {"source": 41, "attributes": {"主或次項": "主", "代碼": "J01CR05"}}
    record = {
        "permit": permit,
        "edges_truncated": False,
        "edges": [links, atc]
        + [{"source": 43, "row": n, "attributes": fields} for n, fields in rows],
    }

    def check(r):
        return catalog.check(r, "J01CR05", wanted, terms)

    assert check(record)["rows"] == {"aa": 1, "bb": 2}
    discovery = catalog.check(record, "J01CR05", None, terms)
    assert discovery["status"] == "label_presentations"
    assert [g["active_mg_per_vial"] for g in discovery["presentations"]] == [
        wanted,
        {"aa": 4000, "bb": 500},
    ]
    assert (
        catalog.check(record, "J01CR05", {"aa": 2000, "bb": 500}, terms)["status"]
        == "stop"
    )
    assert check({**record, "edges_truncated": True})["status"] == "stop"
    assert check({**record, "edges": record["edges"] + [atc]})["status"] == "stop"
    assert check({**record, "edges": record["edges"][1:]})["status"] == "stop"
    drift = deepcopy(record)
    drift["edges"][-1]["attributes"]["含量單位"] = "MG"
    assert check(drift)["status"] == "stop"
    assert catalog.check(drift, "J01CR05", None, terms)["status"] == "stop"
    groups[1]["mg"]["bb"] = 501
    catalog = VialCatalog.model_validate(payload)
    assert check(record)["reason"] == "vial_component_conflict"
    groups[1]["rows"]["bb"] = 2
    with pytest.raises(ValueError, match="Ambiguous"):
        VialCatalog.model_validate(payload)


def test_national_screen_is_explicit_and_does_not_override_conflict():
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import vocabulary

    known = {n for _, n in vocabulary()["terms"].values()}
    record = {"name": "cefixime", "atc": "", "active": True, "sha256": "b" * 64}
    decision = {
        "decision_status": "ready",
        "selected_drug_id": "example",
        "selected_drug": "cefixime",
    }

    def run(row, national=True):
        return OPS["handoff"]({"example": row}, decision, known, national)

    with pytest.raises(ValueError, match="missing_or_unverified"):
        run(record, False)
    screened = run(record)
    assert screened["catalog_atc"] == record["atc"] == ""
    assert screened["classification"]["code"] == "J01DD08"
    assert screened["lookup"]["context"] == {"system": "antibiotic", "scope": "listed"}
    for code in ["J01DD02", "J01DD", "J01DC (pending)", False]:
        with pytest.raises(ValueError, match="atc_conflict"):
            run({**record, "atc": code})
    for name in [
        "cefepime-taniborbactam",
        "ceftaroline",
        "tedizolid",
        "liposomal inhaled amikacin",
    ]:
        assert OPS["request_for"]({**record, "name": name}, known, True) == (
            "related_only",
            None,
        )
    for overrides in [
        {"scope": "all"},
        {"expected_ingredients": ["cefixime"]},
        {"vial_mg": {"cefixime": 100}},
    ]:
        with pytest.raises(ValueError):
            GraphFilters.model_validate({**screened["lookup"]["context"], **overrides})


def test_vocabulary_preserves_salts_prodrugs_and_existing_codes():
    import json

    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
        merge_names,
        reference,
        vocabulary,
    )

    source = read_batch("tw_antibiotic_names.json")
    ext = json.loads(read_batch("tw_antibiotic_names_20261214.json"))
    merged = vocabulary()
    assert len(merged["terms"]) == 140
    assert merged["terms"]["0812302320"] == [
        "STERILE CEFTAZIDIME (SODIUM CARBONATE)",
        "ceftazidime",
    ]
    assert merged["terms"]["0812000320"][1] == "colistimethate sodium"
    assert "0812000310" not in merged["terms"]
    assert merged["terms"]["9200042100"][1] == "tedizolid phosphate"
    assert merged["terms"]["0812601610"][1] != "penicillin g"
    assert reference("aztreonam-avibactam")["scope"] == "class_screen"
    assert reference("sulbactam-durlobactam")["code"] == "J01CG30"
    with pytest.raises(ValueError):
        reference("cefixime 100mg")
    for changes in [
        {"terms": {"0812100100": ["AMIKACIN", "ceftriaxone"]}},
        {"base_sha256": "0" * 64},
        {"tfda43_sha256": "0" * 64},
    ]:
        with pytest.raises(ValueError):
            merge_names(source, json.dumps({**ext, **changes}).encode())


def test_fixed_audit_rejects_permit_replacement_and_denominator_drift():
    from copy import deepcopy

    compare = runpy.run_path("scripts/tw_antibiotic_replay.py")["compare"]
    old = {
        "summary": {
            "records": 1,
            "status": {"candidate_only": 1},
            "catalog_sha256": "a",
            "nhi_sha256": "b",
        },
        "local_only": [
            {
                "catalog_row_sha256": "c",
                "status": "candidate_only",
                "results": [{"permit": "P", "status": "ingredient_candidate"}],
            }
        ],
    }
    new = deepcopy(old)
    new["local_only"][0]["results"][0]["permit"] = "Q"
    with pytest.raises(ValueError, match="Lost"):
        compare(old, new)
    new["local_only"][0]["catalog_row_sha256"] = "d"
    with pytest.raises(ValueError, match="Different"):
        compare(old, new)


def test_single_vial_salt_requires_a_declared_equivalent_and_all_documents():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials

    catalog, _ = load_vials()
    permit = "衛部藥輸字第029036號"
    item = catalog.permits[permit]
    terms = {
        "0812002400": ["AZTREONAM", "aztreonam"],
        "0805000000": ["Avibactam sodium", "avibactam"],
    }
    record = {
        "permit": permit,
        "edges_truncated": False,
        "edges": [
            {
                "source": 39,
                "attributes": {
                    "insert_urls": [item.document.url],
                    "box_urls": [item.package.url],
                },
            },
            {"source": 41, "attributes": {"主或次項": "主", "代碼": "J01DF51"}},
            {"source": 41, "attributes": {"主或次項": "次", "代碼": "J01DF01"}},
            *[
                {
                    "source": 43,
                    "row": row,
                    "attributes": {
                        "含量": amount,
                        "含量單位": "MG",
                        "成分代碼": code,
                        "成分名稱": terms[code][0],
                        "處方標示": "",
                        "含量描述": description,
                    },
                }
                for row, amount, code, description in [
                    (56563, "1500.000000", "0812002400", ""),
                    (
                        56564,
                        "542.000000",
                        "0805000000",
                        "( Equivalent to Avibactam) (500mg)",
                    ),
                ]
            ],
        ],
    }
    active = {"aztreonam": 1500, "avibactam": 500}
    match = catalog.check(record, "J01DF51", active, terms)
    assert match["active_mg_per_vial"] == active
    assert match["salt"]["registered_mg"] == 542
    assert match["reconstituted_mg_per_ml"]["avibactam"] == "43.7"
    assert (
        catalog.check(record, "J01DF51", {**active, "avibactam": 542}, terms)["reason"]
        == "no_exact_strength"
    )
    assert catalog.check(record, "J01DF01", active, terms)["status"] == "stop"
    for index, field, value in [
        (0, "box_urls", []),
        (-1, "含量描述", ""),
        (-1, "含量", "500.000000"),
    ]:
        drift = deepcopy(record)
        drift["edges"][index]["attributes"][field] = value
        assert catalog.check(drift, "J01DF51", active, terms)["status"] == "stop"


def test_compare_modes_uses_same_snapshot_and_counts_catalog_rows_once():
    import json
    from copy import deepcopy
    from hashlib import sha256

    compare_modes = runpy.run_path("scripts/tw_antibiotic_replay.py")["compare_modes"]
    strict = {
        "summary": {
            "mode": "catalog_atc",
            "graph": "r",
            "names_sha256": "v",
            "records": 1,
            "status": {"missing_or_unverified_atc": 1},
            "nhi_sha256": "n",
            "catalog_sha256": sha256(json.dumps(["c"]).encode()).hexdigest(),
            "candidate_pairs": 0,
            "stopped_pairs": 0,
            "scope": "discovery_only",
        },
        "local_only": [
            {
                "catalog_row_sha256": "c",
                "status": "missing_or_unverified_atc",
                "id": "private-catalog-id",
                "results": [],
            }
        ],
    }
    national = deepcopy(strict)
    national["summary"].update(
        mode="national", candidate_pairs=2, status={"candidate_only": 1}
    )
    item = national["local_only"][0]
    item.update(
        status="candidate_only",
        results=[{"permit": p, "status": "ingredient_candidate"} for p in ("P", "Q")],
    )
    report = compare_modes(strict, national)
    assert report["active"] == 1 and report["gained_pairs"] == 2
    assert report["transitions"] == [
        {"from": "missing_or_unverified_atc", "to": "candidate_only", "records": 1}
    ]
    assert "private-catalog-id" not in json.dumps(report)
    for key, value in [
        ("graph", "other"),
        ("names_sha256", "x"),
        ("candidate_pairs", 1),
        ("mode", "catalog_atc"),
    ]:
        bad = deepcopy(national)
        bad["summary"][key] = value
        with pytest.raises(ValueError):
            compare_modes(strict, bad)
    item["results"][1]["permit"] = "P"
    with pytest.raises(ValueError, match="Repeated"):
        compare_modes(strict, national)


def test_shared_label_does_not_share_permit_strength_or_repair_missing_basis():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_tablets import TabletCatalog, tablet_rows
    from pharmacy_mcp.infrastructure.storage.tw_graph import load_tablets

    catalog, _ = load_tablets()
    permit = "衛部藥輸字第028210號"
    t = catalog.permits[permit]
    other = catalog.permits["衛部藥輸字第026692號"]
    assert t.label_strengths_mg == other.label_strengths_mg == [20, 100]
    assert (t.active_mg, other.active_mg) == (20, 100)
    assert t.registered_mg == "24.180000" and other.registered_mg == "120.890000"
    exports = [{"id": int(i), "sha256": value} for i, value in catalog.exports.items()]
    links = {
        "insert_urls": [t.sources[0].url],
        "box_urls": [s.url for s in t.sources if s.kind == "package"],
    }
    row = {
        "成分名稱": t.registered_name,
        "含量單位": "MG",
        "含量": t.registered_mg,
        "含量描述": "(equivalent to Bedaquiline……...20 MG )",
        "處方標示": "",
    }
    product = {
        "permit": permit,
        "edges_truncated": False,
        "edges": [
            {"source": 37, "row": 1, "attributes": {"劑型": t.form}},
            {"source": 39, "row": 2, "attributes": links},
            {"source": 41, "row": 3, "attributes": {"代碼": t.atc, "主或次項": "主"}},
            {"source": 43, "row": t.ingredient_row, "attributes": row},
        ],
    }

    def check():
        copy = deepcopy(catalog)
        copy.permits[permit].rows_sha256 = tablet_rows(product)
        return copy.observe(product, exports)

    observation = check()
    assert observation["active_mg"] == 20 and observation["registry_basis"] is None
    assert catalog.observe(product, exports) == {
        "status": "stop",
        "reason": "tablet_rows_changed",
    }
    product["edges_truncated"] = True
    assert check()["reason"] == "tablet_rows_changed"
    product["edges_truncated"] = False
    exports[0]["retained_from"] = "old"
    assert check()["reason"] == "tablet_export_changed"
    exports[0].pop("retained_from")
    row["含量描述"] = "(equivalent to Bedaquiline......100 MG)"
    assert check()["reason"] == "tablet_amount_conflict"
    links["box_urls"] = [s.url for s in other.sources if s.kind == "package"]
    assert check()["reason"] == "tablet_identification_conflict"
    raw = catalog.model_dump(mode="json")
    raw["permits"][permit]["active_mg"] = 100
    with pytest.raises(ValueError, match="Inconsistent tablet"):
        TabletCatalog.model_validate(raw)


def test_tablet_replay_separates_strengths_and_rejects_changed_captures(
    monkeypatch, tmp_path
):
    scripts = Path(__file__).parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    replay = runpy.run_path(str(scripts / "tw_tablets_replay.py"))
    parse = replay["declarations"]
    twenty = "每顆SIRTURO®20毫克錠劑含有20毫克bedaquiline(相當於24.18毫克bedaquilinefumarate)。"
    hundred = "每顆SIRTURO®100毫克錠劑含有100毫克bedaquiline(相當於120.89毫克bedaquilinefumarate)。"
    assert parse(twenty + hundred) == ("bedaquiline", {20: "24.18", 100: "120.89"})
    for text in [twenty, twenty * 2, twenty.replace("含有20", "含有100") + hundred]:
        with pytest.raises(ValueError, match="Ambiguous"):
            parse(text)
    path = tmp_path / "first-025757-0.html"
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Source changed"):
        replay["read_capture"](path, "0" * 64)


def test_conflicting_registered_strength_cannot_be_confirmed_by_any_query():
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import vocabulary
    from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials

    catalog, _ = load_vials()
    terms = vocabulary()["terms"]
    permit = "衛署藥製字第041013號"
    entry = catalog.conflicts[permit]
    links = {"insert_urls": [entry.document.url], "box_urls": [entry.package.url]}
    row = {
        "成分代碼": "0812302320",
        "成分名稱": "STERILE CEFTAZIDIME (SODIUM CARBONATE)",
        "處方標示": "EACH VAIL CONTAINS:",
        "含量": "0.500000",
        "含量單位": "GM",
        "含量描述": "0.5",
    }
    product = {
        "permit": permit,
        "edges_truncated": False,
        "edges": [
            {"source": 39, "attributes": links},
            {"source": 41, "attributes": {"主或次項": "主", "代碼": "J01DD02"}},
            {"source": 43, "row": 19528, "attributes": row},
        ],
    }
    assert (
        check_composition(product, "J01DD02", ["ceftazidime"], terms)["status"]
        == "ingredient_candidate"
    )
    for wanted in (
        None,
        {"ceftazidime": 500},
        {"ceftazidime": 1000},
        {"ceftazidime": 2000},
    ):
        stop = catalog.check(product, "J01DD02", wanted, terms)
        assert stop["status"] == "stop" and stop["reason"] == "presentation_scope"
        assert not {"active_mg_per_vial", "presentations"} & stop.keys()
    links["box_urls"] = []
    assert (
        catalog.check(product, "J01DD02", None, terms)["reason"]
        == "vial_source_conflict"
    )


def test_label_only_is_never_added_to_ingredient_candidates():
    import json
    from copy import deepcopy
    from hashlib import sha256

    compare = runpy.run_path("scripts/tw_antibiotic_replay.py")["compare_release"]
    item = {
        "catalog_row_sha256": "c",
        "status": "all_stopped",
        "results": [{"permit": "P", "status": "stop"}],
    }
    previous = {
        "summary": {
            "mode": "national",
            "graph": "r",
            "index_sha256": "i",
            "records": 1,
            "status": {"all_stopped": 1},
            "nhi_sha256": "n",
            "catalog_sha256": sha256(json.dumps(["c"]).encode()).hexdigest(),
            "candidate_pairs": 0,
            "stopped_pairs": 1,
            "scope": "discovery_only",
        },
        "local_only": [item],
    }
    latest = deepcopy(previous)
    proof = {
        "permit": "P",
        "field": "vial_evidence",
        "status": "label_presentations",
        "catalog_sha256": "v",
    }
    latest["local_only"][0]["label_observations"] = [proof]
    delta = compare(previous, latest)
    assert delta["exclusive"] == {"label_only": 1} and not delta["gained_pairs"]
    proof.update(status="stop", reason="unit_conflict")
    assert compare(previous, latest)["exclusive"] == {"neither": 1}
    proof.update(permit="Q")
    with pytest.raises(ValueError, match="Unrelated"):
        compare(previous, latest)
    latest["summary"]["graph"] = "changed"
    with pytest.raises(ValueError, match="Incompatible"):
        compare(previous, latest)


def test_hydrate_registration_is_not_a_strength_or_shared_package():
    from pharmacy_mcp.domain.models.tw_vials import HydrateVial
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import vocabulary
    from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials

    permit = "衛部藥輸字第026737號"
    catalog, _ = load_vials()
    entry = catalog.permits[permit]
    terms = vocabulary()["terms"]
    edges = [
        {
            "source": 39,
            "attributes": {
                "insert_urls": [entry.document.url],
                "box_urls": [entry.package.url],
            },
        },
        {"source": 41, "attributes": {"主或次項": "主", "代碼": "J01DH02"}},
    ]
    for n, amount, active in [
        (110894, "570.000000", "500 mg"),
        (110895, "1140.000000", "1 g"),
    ]:
        edges.append(
            {
                "source": 43,
                "row": n,
                "attributes": {
                    "成分代碼": "0812010110",
                    "成分名稱": "MEROPENEM TRIHYDRATE",
                    "含量": amount,
                    "含量單位": "MG",
                    "含量描述": f"(corresponding to anhydrous Meropenem....{active})",
                    "處方標示": "Each vial contains:",
                },
            }
        )
    product = {"permit": permit, "edges_truncated": False, "edges": edges}

    def query(mg):
        return catalog.check(product, entry.atc, {"meropenem": mg}, terms)

    assert query(500)["registered_mg_per_vial"] == 570
    assert query(500)["package_match"] is None and "package" not in query(500)
    assert query(1000)["registered_mg_per_vial"] == 1140
    assert query(1000)["package"]["sha256"] == entry.package.sha256
    for mg in [570, 1140]:
        assert query(mg)["reason"] == "no_exact_strength"
    for key, value in [
        ("package_match", True),
        ("registered_mg", 500),
        ("declaration", "500 mg"),
    ]:
        data = entry.model_dump()
        data["groups"][0][key] = value
        with pytest.raises(ValueError):
            HydrateVial.model_validate(data)
    edges[-1]["attributes"]["含量描述"] = ""
    assert query(500)["status"] == "stop"


def test_panel_salt_scope_and_syringe_stops():
    from pharmacy_mcp.domain.models.tw_vials import PanelVial, Syringe
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import vocabulary
    from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials

    catalog, _ = load_vials()
    permit = "衛署藥輸字第020144號"
    panel = catalog.permits[permit]
    terms = vocabulary()["terms"]
    edges = [
        {
            "source": 39,
            "attributes": {
                "insert_urls": [panel.document.url],
                "box_urls": [b.url for b in panel.groups[1].packages],
            },
        },
        {"source": 41, "attributes": {"代碼": "J01CR01", "主或次項": "主"}},
    ]
    for n, code, amount, group in [
        (70360, "4410009510", "0.274000", "0.75G"),
        (70361, "0812600320", "0.532000", "0.75G"),
        (70362, "4410009510", "0.547000", "1.5G"),
        (70363, "0812600320", "1.063000", "1.5G"),
    ]:
        edges.append(
            {
                "source": 43,
                "row": n,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": terms[code][0],
                    "含量": amount,
                    "含量單位": "GM",
                    "處方標示": f"EACH VIAL ({group}) CONTAINS:",
                    "含量描述": "(STERILE)",
                },
            }
        )

    def lookup(s, a):
        return catalog.check(
            {"permit": permit, "edges": edges, "edges_truncated": False},
            panel.atc,
            {"sulbactam": s, "ampicillin": a},
            terms,
        )

    assert lookup(250, 500)["packages"] == []
    assert len(lookup(500, 1000)["packages"]) == 2
    for pair in [(274, 532), (547, 1063), (500, 500), (250, 1000)]:
        assert lookup(*pair)["reason"] == "no_exact_strength"
    edges[0]["attributes"]["box_urls"].reverse()
    assert lookup(250, 500)["reason"] == "vial_source_conflict"
    edges[0]["attributes"]["box_urls"].reverse()
    edges[-1]["attributes"]["處方標示"] = "EACH VIAL (0.75G) CONTAINS:"
    assert lookup(250, 500)["reason"] == "vial_source_conflict"

    data = panel.model_dump()
    data["groups"][0]["mg"]["sulbactam"] = 500
    with pytest.raises(ValueError, match="active amount"):
        PanelVial.model_validate(data)
    data = catalog.permits["衛署藥製字第039694號"].model_dump()
    data["groups"][0]["export_only_rows"]["piperacillin"] = 98189
    with pytest.raises(ValueError, match="Repeated registration"):
        PanelVial.model_validate(data)
    data = catalog.syringes["衛部藥輸字第026966號"].model_dump()
    data["presentations"][0]["nominal_units"] = 620100
    with pytest.raises(ValueError, match="syringe declaration"):
        Syringe.model_validate(data)


def test_changed_embedded_image_stops_replay(tmp_path):
    import hashlib

    from pharmacy_mcp.infrastructure.storage.tw_graph import load_vials

    verify = runpy.run_path(
        str(Path(__file__).parents[1] / "scripts/tw_vial_replay.py")
    )["verify_panel"]
    catalog, _ = load_vials()
    permit = "衛署藥製字第038854號"
    source = catalog.permits[permit]
    url = source.structure_images[0].url.removeprefix("https://mcp.fda.gov.tw")
    section = f'<img src="{url}">'
    entry = source.model_copy(
        update={"section_sha256": hashlib.sha256(section.encode()).hexdigest()}
    )
    payload = f">1.1</td>{section}<td>1.2</td>".encode()
    (tmp_path / "038854-i0.raw").write_bytes(b"changed")
    with pytest.raises(ValueError, match="structure image"):
        verify(tmp_path, permit, entry, payload)
    with pytest.raises(ValueError, match="Changed panel"):
        verify(tmp_path, permit, entry, payload.replace(b"img", b"span"))


def test_follow_up_is_separate_from_listed_composition_and_pinned_to_snapshot():
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
        followup_batch,
        matching_review,
    )

    batch = followup_batch()
    info = {
        "snapshot": batch["snapshot"],
        "sources": [{"id": int(k), "sha256": v} for k, v in batch["exports"].items()],
    }

    def lookup(name):
        return matching_review(info, "antibiotic", name, None, "listed")

    old = "衛署藥輸字第019396號"
    pod = lookup("cefpodoxime")
    assert pod["observations"]["atc_permits_listed"] == 0
    assert pod["observations"]["tfda43_substring_rows"] == {"cefpodoxime": 2}
    (label,) = pod["labels"]
    assert label["registry"]["registered"] == "CEFPODOXIME PROXETIL"
    assert label["registry"]["cancellation_on"] == "2007/03/28"
    assert label["active"] == "cefpodoxime" and label["activation"]
    assert matching_review(info, "permit", old, None, "listed") is None
    assert matching_review(info, "permit", old, None, "all")["labels"] == [label]
    assert matching_review(info, "permit", old.replace("0", "０"), None, "all") is None
    assert lookup("cefpodoxime proxetil") is None
    assert matching_review(info, "atc", "j01cr01", ["ampicillin"], "listed") is None
    assert lookup("dalbavancin")["labels"] == []
    assert lookup("meropenem-vaborbactam")["observations"]["tfda43_substring_rows"] == {
        "meropenem": 53,
        "vaborbactam": 0,
    }
    assert lookup("clofazimine")["observations"] == {
        "atc_permits_all": 0,
        "atc_permits_listed": 0,
        "nhi_history_codes_atc_only": 1,
        "tfda43_substring_rows": {},
    }
    info["sources"][0]["retained_from"] = "previous"
    assert lookup("cefpodoxime") is None
    del info["sources"][0]["retained_from"]
    info["snapshot"] = "changed"
    assert lookup("tedizolid") is None


def test_follow_up_keeps_shared_pdf_permit_specific_and_rejects_changes(tmp_path):
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
        followup_batch,
        matching_review,
    )

    batch = followup_batch()
    info = {
        "snapshot": batch["snapshot"],
        "sources": [{"id": int(k), "sha256": v} for k, v in batch["exports"].items()],
    }

    def permit(code):
        p = f"衛部藥輸字第{code}號"
        (item,) = matching_review(info, "permit", p, None, "all")["labels"]
        return item

    a, b = permit("027161"), permit("027162")
    assert a["document"]["sha256"] == b["document"]["sha256"]
    assert a["document"]["url"] != b["document"]["url"]
    assert a["registry"]["form"] == "膜衣錠" and b["registry"]["form"] == "凍晶注射劑"
    assert a["label_mg_per_unit"] == {"tedizolid phosphate": 200}
    verify = runpy.run_path("scripts/tw_antibiotic_followup.py")["verify_document"]
    (tmp_path / "衛部藥輸字第027161號.pdf").write_bytes(b"%PDF-changed")
    with pytest.raises(ValueError, match="Changed label"):
        verify(tmp_path, a)


def test_name_resolution_uses_only_exact_snapshot_routes():
    from pharmacy_mcp.infrastructure.storage.tw_antibiotic import (
        followup_batch,
        matching_review,
    )

    batch = followup_batch()
    info = {
        "snapshot": batch["snapshot"],
        "sources": [{"id": int(i), "sha256": v} for i, v in batch["exports"].items()],
    }

    def resolve(key, scope="listed"):
        return matching_review(info, "antibiotic", key, None, scope)

    expected = {
        "ampicillin-sulbactam": "J01CR01",
        "ceftazidime": "J01DD02",
        "ceftriaxone": "J01DD04",
        "meropenem": "J01DH02",
        "piperacillin/tazobactam": "J01CR05",
    }
    for name, atc in expected.items():
        result = resolve(name)
        assert result["atc"] == atc
        assert result["atc_query"] == batch["entries"][name]["query"]
        assert result["atc_query"]["system"] == "atc"
    assert resolve("ceftazidime")["atc_query"]["expected_ingredients"] == [
        "ceftazidime"
    ]
    assert resolve("ampicillin-sulbactam")["atc_query"]["expected_ingredients"] == [
        "ampicillin",
        "sulbactam",
    ]
    assert resolve("ceftazidim") is None and resolve("ceftazidime", "all") is None
    assert "atc_query" not in resolve("meropenem-vaborbactam")
    info["sources"][0]["retained_from"] = "previous"
    assert resolve("ceftazidime") is None
    info["sources"][0].pop("retained_from")
    info["snapshot"] = "different"
    assert resolve("ceftazidime") is None


def test_screen_is_a_projection_not_a_strength_decision():
    from pharmacy_mcp.domain.models.tw_graph import screening_page

    conflict = {
        "status": "stop",
        "reason": "presentation_scope",
        "detail": "different versions",
        "document": {"url": "example"},
    }
    raw = {
        "snapshot": "v1",
        "next_cursor": "next",
        "results": [
            {
                "permit": "P1",
                "edges_truncated": False,
                "edges": [{}],
                "composition_check": {
                    "status": "ingredient_candidate",
                    "reasons": [],
                    "rows": [1],
                },
                "vial_evidence": conflict,
            },
            {
                "permit": "P2",
                "edges_truncated": True,
                "edges": [],
                "composition_check": {
                    "status": "stop",
                    "reasons": ["truncated"],
                    "rows": [2],
                },
            },
        ],
    }
    screen = screening_page(raw)
    a, b = screen["results"]
    assert (
        a["composition"] == "ingredient_candidate"
        and a["vial_evidence"]["status"] == "stop"
    )
    assert (
        a["vial_evidence"]["reason"] == "presentation_scope"
        and a["vial_evidence"]["detail"] == "different versions"
    )
    assert b["edges_truncated"] and b["reasons"] == ["truncated"]
    assert (
        screen["next_cursor"] == "next"
        and screen["page"]["next_step"] == "continue_cursor"
    )
    assert screen["page"]["ingredient_candidates"] == 1
    assert "edges" not in a and "edges" in raw["results"][0]
    for context in (
        {"system": "permit"},
        {"system": "atc", "scope": "listed"},
        {"system": "antibiotic", "scope": "all"},
        {
            "system": "atc",
            "scope": "listed",
            "expected_ingredients": ["ceftazidime"],
            "vial_mg": {"ceftazidime": 500},
        },
    ):
        with pytest.raises(ValueError):
            GraphFilters.model_validate({**context, "view": "screen"})
