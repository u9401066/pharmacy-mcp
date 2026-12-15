"""Local profiles stop when identity, product composition or evidence is missing."""

import csv
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pharmacy_mcp.application.harness import PharmacyHarness
from pharmacy_mcp.config import settings
from pharmacy_mcp.domain.models.tw_facts import LabelCandidate
from pharmacy_mcp.domain.models.tw_profile import Profiles
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.storage.tw_graph import SOURCES, build_graph
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch


@pytest.fixture
def profiles(tmp_path, monkeypatch):
    return make_profiles(tmp_path, monkeypatch, {})


def make_profiles(tmp_path, monkeypatch, extra):
    ingredients = {
        "A": [("9200094000", "Apixaban")],
        "B": [("2406003210", "ROSUVASTATIN CALCIUM")],
        "C": [("2406002900", "SIMVASTATIN")],
        "D": [("2012600220", "CLOPIDOGREL HYDROGEN SULPHATE")],
        "E": [
            ("9200088530", "SITAGLIPTIN PHOSPHATE(AS MONOHYDRATE PHOSPHATE SALT)"),
            ("6820400710", "METFORMIN HCL (EQ TO METFORMIN HYDROCHLORIDE)"),
        ],
        "F": [("9200094000", "wrong")],
        "G": [("2404100900", "DIGOXIN")],
    }
    ingredients.update(extra)
    ingredients["H"] = ingredients["D"] + [("0000", "unmapped")]
    ingredients["I"] = ingredients["E"][1:]
    ingredients["J"] = ingredients["A"] * 101
    for source, (_, _, keys) in SOURCES.items():
        with (tmp_path / f"tfda-{source}.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as out:
            w = csv.DictWriter(out, fieldnames=["許可證字號", *keys.split()])
            w.writeheader()
            for name, items in ingredients.items():
                row = {"許可證字號": name}
                if source in (36, 37):
                    w.writerow({**row, "劑型": "注射劑" if name == "G" else "膜衣錠"})
                elif source == 43:
                    for code, drug in items:
                        w.writerow({**row, "成分代碼": code, "成分名稱": drug})
                elif source == 39:
                    w.writerow(
                        {
                            **row,
                            "仿單圖檔連結": "https://mcp.fda.gov.tw/exportpdf/" + name,
                        }
                    )
                elif source == 34 and name == "D":
                    w.writerow({**row, "批號": "recall-1"})
                elif name == "A":
                    w.writerow(row)
    route = {
        "permit": "A",
        "url": "https://mcp.fda.gov.tw/exportpdf/A",
        "document_sha256": "c" * 64,
        "observed_at": "2026-12-13T01:00:00Z",
        "effective_on": None,
        "extractor": "fixture",
        "kind": "route",
        "section": "1",
        "paragraph": 3,
        "concept": "oral",
        "population": "unspecified",
        "assertion": "affirmed",
    }
    facts = tmp_path / "facts.jsonl"
    facts.write_text(json.dumps(route))
    with pytest.raises(ValidationError):
        LabelCandidate.model_validate_json(json.dumps({**route, "section": "7"}))
    path = tmp_path / "snapshot.db"
    build_graph(tmp_path, path, facts=facts)
    monkeypatch.setattr(settings, "tw_graph_path", str(path))
    return PharmacyHarness()


async def read(harness, permit, **ctx):
    result = await harness.query(permit, sources=["tw-profile"], context=ctx)
    assert result.status == "partial", result.errors
    return result.data["provider_results"]["tw-profile"]


@pytest.mark.asyncio
async def test_single_combination_and_role_boundaries(profiles):
    data = await read(profiles, "A", compare_permit="E", interactor="rifampin")
    assert data["source_dates"]["scope"] == "unverified"
    first, second = data["products"]
    assert (
        first["tw_route_candidate"] == "oral"
        and first["taiwan_candidates"][0]["effective_on"] is None
    )
    assert first["us_references"]["apixaban"]["route"] == "oral"
    assert data["labels"]["apixaban"]["jurisdiction"] == "US"
    assert set(second["mechanisms"]) == {"metformin", "sitagliptin"}
    assert second["us_references"]["metformin"]["composition"] == [
        "metformin",
        "sitagliptin",
    ]
    assert all(
        second["us_references"]["metformin"][k]
        for k in ("indication", "renal", "hepatic", "pediatric")
    )
    assert {r["target"] for r in data["comparison"]["components"]} == {
        "different",
        "unknown",
    }
    assert data["ddi"][0]["result"]["claims"][0]["direction"] == "decreased"
    for permit in ["G", "I"]:
        product = (await read(profiles, permit))["products"][0]
        assert product["mapping"] == "mapped" and not product["us_references"]
        assert product["tw_route_candidate"] is None


@pytest.mark.asyncio
async def test_prodrug_and_lifecycle_are_independent(profiles):
    data = await read(profiles, "D", interactor="esomeprazole")
    assert data["products"][0]["mechanisms"]["clopidogrel"]["prodrug"]
    assert any(
        e["attributes"].get("批號") == "recall-1"
        for e in data["products"][0]["lifecycle"]
    )
    assert data["ddi"][0]["result"]["uncertainty"] == "unresolved"
    report = await read(profiles, "B", compare_permit="C")
    row = report["comparison"]["components"][0]
    assert (
        row["target"] == "same"
        and row["same_target_action"]
        and row["prodrug_difference"]
    )
    assert report["comparison"]["therapeutic_equivalence"] == "not_assessed"


@pytest.mark.asyncio
async def test_profile_fail_closed(profiles):
    for permit, reason in [
        ("F", "unknown"),
        ("H", "incomplete"),
        ("missing", "unknown"),
        ("J", "truncated"),
    ]:
        data = await read(profiles, permit, compare_permit="A")
        product = data["products"][0]
        assert product["mapping"] == reason and not product["mechanisms"]
        assert data["comparison"] == {"status": "insufficient_mapping"}
    for ctx in [
        {"compare_permit": "A"},
        {"interactor": "apixaban"},
        {"dose": "10"},
        {"portion": "day"},
        {"portion": "both"},
        {"compare_portion": "night"},
        {"portion": "day", "compare_permit": "A", "compare_portion": "day"},
    ]:
        assert (
            await profiles.query("A", sources=["tw-profile"], context=ctx)
        ).status == "error"


def test_profiles_reject_label_drift():
    book = Profiles.model_validate_json(read_batch("tw_profiles.json"))
    book.references["metformin"].version = "bad"
    with pytest.raises(ValueError):
        book.check_sources(load_graph().reports["labels"])


def test_fixed_denominator_keeps_permit_changes_separate(profiles):
    import runpy
    from contextlib import closing

    from pharmacy_mcp.infrastructure.storage.tw_graph import connect

    cli = runpy.run_path(str(Path(__file__).parents[1] / "scripts/tw_profile_audit.py"))
    assert profiles
    with closing(connect(Path(settings.tw_graph_path))) as db:
        report = cli["compare"](db, db)
        assert report["before"] == report["after"]
        assert report["before"]["kinds"] == {"route": 1}
        assert report["fixed_listed"] == 10 and report["source_changes"] == []
        book = Profiles.model_validate_json(read_batch("tw_profiles.json"))
        assert cli["mapping_summary"](db, book)["incomplete"] == 1


@pytest.mark.asyncio
async def test_distinguish_unknown_codes_from_spelling_conflicts(profiles):
    mismatch = (await read(profiles, "F"))["products"][0]
    assert mismatch["components"][0]["mapping_status"] == "name_mismatch"
    incomplete = await read(profiles, "H", interactor="esomeprazole")
    product = incomplete["products"][0]
    assert [x["mapping_status"] for x in product["components"]] == [
        "matched",
        "uncurated_code",
    ]
    assert not product["mechanisms"] and not incomplete["ddi"]


def test_reconcile_rejects_wrong_tfda_source_and_preserves_gaps(profiles):
    import runpy
    from contextlib import closing

    from pharmacy_mcp.infrastructure.storage.tw_graph import connect

    assert profiles
    root = Path(__file__).parents[1]
    reconcile = runpy.run_path(str(root / "scripts/tw_profile_gaps.py"))["reconcile"]
    book = Profiles.model_validate_json(read_batch("tw_profiles.json"))
    path = Path(settings.tw_graph_path)
    with closing(connect(path)) as db:
        report = reconcile(db, path.parent / "tfda-43.csv", book, {"2012600220"})
        assert report["permits"] == 2 and report["mapping"] == {
            "incomplete": 1,
            "mapped": 1,
        }
        assert report["gaps"][0]["unresolved"][0]["code"] == "0000"
        with pytest.raises(ValueError, match="does not match"):
            reconcile(db, path.parent / "tfda-41.csv", book, {"2012600220"})


def test_mechanism_batch_preserves_baseline_and_rejects_drift():
    import hashlib

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch

    base = read_batch("tw_profiles.json")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261213.json")
    )
    original = Profiles.model_validate_json(base)
    digest = hashlib.sha256(base).hexdigest()
    current = original.extend(batch, digest)
    assert original.version == "tw-profile/1" and current.version == "tw-profile/2"
    assert len(original.ingredients) == 7 and len(current.ingredients) == 17
    assert current.ingredients["glyburide"].target is None
    with pytest.raises(ValueError, match="Mismatched"):
        original.extend(batch, "f" * 64)
    batch.entries["aspirin"].ingredient.names = {"2012600220": "ACETYLSALICYLIC ACID"}
    with pytest.raises(ValueError, match="Conflicting"):
        original.extend(batch, digest)


def test_mechanism_only_does_not_transfer_combination_labels():
    from pharmacy_mcp.application.tw_profile import build_profile
    from pharmacy_mcp.domain.models.tw_profile import ProfileFilters
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()

    def product(permit, *ingredients):
        edges = [{"source": 37, "row": 1, "attributes": {"劑型": "膜衣錠"}}]
        for idx, name in enumerate(ingredients, 2):
            code, spelling = next(iter(book.ingredients[name].names.items()))
            edges.append(
                {
                    "source": 43,
                    "row": idx,
                    "attributes": {"成分代碼": code, "成分名稱": spelling},
                }
            )
        return {
            "permit": permit,
            "edges": edges,
            "facts": [],
            "edges_truncated": False,
            "facts_truncated": False,
        }

    raw = [
        product("R", "metformin", "repaglinide"),
        product("V", "metformin", "vildagliptin"),
    ]
    result = build_profile(
        raw, book, load_graph(), ProfileFilters(interactor="clopidogrel"), 10
    )
    assert result["labels"]["vildagliptin"]["jurisdiction"] == "EU"
    assert result["labels"]["vildagliptin"]["effective_on"] is None
    assert result["products"][1]["mechanisms"]["vildagliptin"]["section"] == "5.1"
    assert not any(p["us_references"] for p in result["products"])
    assert any(
        "24971633" in d["result"]["research"]
        for d in result["ddi"]
        if d["query"] == "repaglinide"
    )
    assert all(
        c["prodrug_difference"] is None
        for c in result["comparison"]["components"]
        if c["left"] == "repaglinide"
    )
    raw[0]["edges"][-1]["attributes"]["成分名稱"] = "different"
    assert book.resolve(raw[0])["mechanisms"] == {}


def test_label_verification_rejects_changed_content():
    import runpy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    verify = runpy.run_path(
        str(Path(__file__).parents[1] / "scripts/tw_profile_verify.py")
    )["verify"]
    book, _ = load_profiles()
    with pytest.raises(ValueError, match="document changed"):
        verify(book.mechanism_sources["vildagliptin"], b"unverified")
    src = book.mechanism_sources["repaglinide"]
    payload = {
        "id": src.id,
        "version": src.version,
        "effective_time": "20250116",
        "mechanism_of_action": ["changed"],
    }
    with pytest.raises(ValueError, match="Changed source field"):
        verify(src, json.dumps({"results": [payload]}).encode())


@pytest.mark.asyncio
async def test_profile_v3_salts_activation_and_uncertain_targets(tmp_path, monkeypatch):
    profiles = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("2406003150", "ATORVASTATIN CALCIUM TRIHYDRATE")],
            "L": [("2406003320", "Pitavastatin Calcium Hydrate")],
            "M": [("C10AX15000", "Bempedoic Acid")],
            "N": [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)"),
                ("2820000400", "CAFFEINE"),
            ],
            "O": [("2406003110", "ATORVASTATIN CALCIUM TRIHYDRATE")],
            "P": [
                ("2406003110", "ATORVASTATIN CALCIUM"),
                ("2406003150", "ATORVASTATIN CALCIUM TRIHYDRATE"),
            ],
        },
    )
    data = await read(profiles, "K", compare_permit="L", interactor="warfarin")
    assert data["schema"] == "tw-profile/94"
    assert data["comparison"]["components"][0]["target"] == "same"
    assert data["comparison"]["therapeutic_equivalence"] == "not_assessed"
    assert [
        d["query"] for d in data["ddi"] if "32533893" in d["result"]["research"]
    ] == ["atorvastatin"]
    assert not any(p["us_references"] for p in data["products"])
    activated = await read(profiles, "M", compare_permit="K")
    acl = activated["products"][0]["mechanisms"]["bempedoic acid"]
    assert acl["prodrug"] and "ETC-1002-CoA" in acl["active_entity"]
    assert activated["comparison"]["components"][0]["target"] == "different"
    unknown = await read(profiles, "N", compare_permit="K")
    assert all(r["target"] == "unknown" for r in unknown["comparison"]["components"])
    for permit, status in [("O", "unknown"), ("P", "ambiguous")]:
        stopped = await read(profiles, permit, interactor="warfarin")
        assert stopped["products"][0]["mapping"] == status
        assert not stopped["ddi"]


def test_v3_fixed_and_expanded_cohorts_are_separate(monkeypatch):
    import hashlib

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    root = Path(__file__).parents[1] / "docs/architecture/audits"
    before = (root / "tw-profile-expanded-r4-v2.json").read_bytes()
    fixed = json.loads((root / "tw-profile-gaps-r4-v3.json").read_bytes())
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from tw_gap_history import read_report

    expanded = json.loads(read_report(root, "tw-profile-expanded-r4-v3.json"))
    assert fixed["delta"]["baseline_sha256"] == hashlib.sha256(before).hexdigest()
    assert fixed["cohort_sha256"] == json.loads(before)["cohort_sha256"]
    assert len(fixed["delta"]["resolved"]) == 15 and not fixed["delta"]["regressed"]
    assert fixed["mapping"] == {"mapped": 372} and not fixed["gaps"]
    assert expanded["permits"] == 1402 and len(expanded["gaps"]) == 809
    assert all(g["stop_reasons"] for g in expanded["gaps"])
    assert (
        fixed["profile_sha256"]
        == expanded["profile_sha256"]
        == load_profiles("20261214")[1]
    )


@pytest.mark.asyncio
async def test_profile_preserves_open_endpoint_despite_linked_study(profiles):
    data = await read(profiles, "A", interactor="heparin")
    pair = data["ddi"][0]["result"]
    assert "38803134" in pair["research"]
    assert pair["open_questions"][0]["scope"] == "endpoint"
    assert "出血" in pair["open_questions"][0]["reason"]


@pytest.mark.asyncio
async def test_phase3_matching_retains_raw_form_and_fails_on_duplicate(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [
                ("2820000450", "CAFFEINE ANHYDROUS"),
                ("0400000810", "CHLORPHENIRAMINE MALEATE"),
            ],
            "L": [("2820000450", "CAFFEINE ANHYDROUS"), ("2820000400", "CAFFEINE")],
            "M": [("2820000450", "CAFFEINE")],
            "N": [("2808800110", "CODEINE PHOSPHATE")],
        },
    )
    data = await read(harness, "K")
    item = data["products"][0]
    assert item["components"][0]["raw"]["成分名稱"] == "CAFFEINE ANHYDROUS"
    assert set(item["mechanisms"]) == {"chlorpheniramine", "caffeine"}
    assert item["mechanisms"]["caffeine"]["target"] is None
    pet = item["mechanisms"]["caffeine"]["receptor_studies"]
    assert pet["clinical_target"] is None and pet["product_effect"] == "not_established"
    a, b = pet["studies"]
    assert a["displacement_percent_range"] == [5, 44] and not a["coffee_groups"]
    assert (
        b["displacement_percent_range"] is None
        and b["coffee_groups"][1]["mean_occupancy_percent"] == 65.1
    )
    assert "receptor_studies" not in item["mechanisms"]["chlorpheniramine"]
    assert not item["us_references"]
    assert (await read(harness, "L"))["products"][0]["mapping"] == "ambiguous"
    assert (await read(harness, "M"))["products"][0]["mapping"] == "unknown"
    assert set((await read(harness, "N"))["products"][0]["mechanisms"]) == {"codeine"}
    old, digest = load_profiles("20261214")
    assert "2820000450" not in old.ingredients["caffeine"].names
    root = Path(__file__).parents[1]
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214b.json")
    )
    batch.additional_names["caffeine"] = {"2808000100": "CAFFEINE"}
    with pytest.raises(ValueError, match="alias"):
        old.extend(batch, digest)
    monkeypatch.syspath_prepend(str(root / "scripts"))
    from tw_gap_history import read_report

    report = json.loads(
        read_report(root / "docs/architecture/audits", "tw-profile-gaps-r4-v4.json")
    )
    assert load_profiles("20261214b")[1] == report["profile_sha256"]


@pytest.mark.asyncio
async def test_phase4_does_not_transfer_foreign_form_or_guess_missing_targets(
    tmp_path, monkeypatch
):
    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("1212002310", "PHENYLEPHRINE HCL")],
            "L": [("1220000300", "CARISOPRODOL")],
            "M": [
                ("2820009460", "CAFFEINE (HYDRATE)"),
                ("2820009450", "CAFFEINE (ANHYDROUS)"),
            ],
            "N": [("1212002310", "PSEUDOEPHEDRINE HCL")],
            "O": [
                ("2412402210", "AMLODIPINE BESYLATE"),
                ("1220000400", "UNVERIFIED SALT"),
            ],
        },
    )
    data = await read(harness, "K", compare_permit="L")
    assert data["products"][0]["mechanisms"]["phenylephrine"]["action"] == "agonism"
    assert not data["products"][0]["us_references"]
    assert data["comparison"]["components"][0]["target"] == "unknown"
    for p, s in [("M", "ambiguous"), ("N", "unknown"), ("O", "incomplete")]:
        out = await read(harness, p, interactor="warfarin")
        assert out["products"][0]["mapping"] == s
        assert not out["ddi"] and not out["products"][0]["mechanisms"]


@pytest.mark.asyncio
async def test_japanese_labels_retain_form_and_target_uncertainty(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.domain.models.tw_profile import MechanismSource
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()

    def pair(code):
        return next(
            (code, item.names[code])
            for item in book.ingredients.values()
            if code in item.names
        )

    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [pair("2808600900"), pair("2824000300")],
            "L": [pair("0400000813")],
            "M": [pair("0400000811")],
            "N": [pair("0400000813"), pair("0400000810")],
            "O": [pair("1212001813")],
            "P": [("1212001813", "L-METHYLEPHEDRINE HCL")],
            "Q": [
                pair(c)
                for c in [
                    "2808600900",
                    "2824000300",
                    "1212001813",
                    "4800001420",
                    "2808601400",
                ]
            ],
        },
    )
    out = await h.query("K", sources=["tw-profile"], context={"compare_permit": "O"})
    data = out.data["provider_results"]["tw-profile"]
    item = data["products"][0]
    assert not item["us_references"] and item["mapping"] == "mapped"
    assert data["labels"]["bromovalerylurea"]["section"] == "18.1.4, 19.6"
    assert data["labels"]["bromovalerylurea"]["effective_on"] is None
    assert all(row["target"] == "unknown" for row in data["comparison"]["components"])
    assert item["mechanisms"]["ethenzamide"]["contrast"]["pmid"] == "32147623"
    assert any("32147623" in str(s.uri) for s in out.sources)
    forms = await read(h, "L", compare_permit="M")
    assert not forms["comparison"]["components"][0]["same_ingredient"]
    assert forms["products"][0]["components"][0]["form_evidence"]["id"] == "00054833"
    for permit in ["N", "P", "Q"]:
        stopped = await read(h, permit, interactor="warfarin")
        assert not stopped["products"][0]["mechanisms"] and not stopped["ddi"]
    source = book.mechanism_sources["ethenzamide"].model_dump()
    for change in [
        {"url": source["url"] + "?v=1"},
        {"id": "00000000"},
        {"sha256": "f" * 64},
        {"effective_on": "2024-10-01"},
    ]:
        with pytest.raises(ValueError, match="JAPIC"):
            MechanismSource.model_validate({**source, **change})


@pytest.mark.asyncio
async def test_pubchem_synonyms_require_exact_code_and_abstain_on_duplicates(
    tmp_path, monkeypatch
):
    import runpy
    from hashlib import sha256

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    names = book.ingredients["guaifenesin"].names
    evidence = book.alias_sources["4800001430"]
    assert evidence.supports("guaifenesin", names["4800001430"])
    assert not evidence.supports("guaifenesin", "GUAIACOL GLYCOLATE")
    assert not evidence.supports("guaiacol", names["4800001430"])
    verify = runpy.run_path(
        str(Path(__file__).parents[1] / "scripts/tw_profile_verify.py")
    )["verify"]
    record = {"CID": 3516, "Synonym": [evidence.term, evidence.canonical]}
    for records in [
        [record],
        [record, record],
        [{**record, "CID": 1}],
        [{**record, "Synonym": [evidence.canonical]}],
    ]:
        raw = json.dumps({"InformationList": {"Information": records}}).encode()
        src = evidence.model_copy(
            update={"version": "sha256:" + sha256(raw).hexdigest()}
        )
        if records == [record]:
            assert verify(src, raw) == "synonym"
            with pytest.raises(ValueError, match="PubChem"):
                verify(src, raw + b" ")
        else:
            with pytest.raises(ValueError, match="PubChem"):
                verify(src, raw)
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("4800001430", names["4800001430"])],
            "L": [("4800001430", "GUAIACOL GLYCOLATE")],
            "M": list(names.items()),
        },
    )
    out = await h.query("K", sources=["tw-profile"])
    assert any(str(s.uri) == evidence.url for s in out.sources)
    for permit, reason in [("L", "unknown"), ("M", "ambiguous")]:
        data = await read(h, permit, interactor="warfarin")
        assert data["products"][0]["mapping"] == reason and not data["ddi"]


@pytest.mark.asyncio
async def test_parallel_tw_observations_cannot_identify_a_single_target(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.domain.models.tw_profile import MechanismSource

    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("2816801000", "MEPHENOXALONE")],
            "L": [("2816801000", "MEPHENOXALONE 200 MG")],
        },
    )
    output = await h.query("K", sources=["tw-profile"])
    data = output.data["provider_results"]["tw-profile"]
    mechanism = data["products"][0]["mechanisms"]["mephenoxalone"]
    assert mechanism["target"] is None
    first = data["labels"]["mephenoxalone"]
    second = mechanism["additional_source"]
    assert first["id"] != second["id"]
    assert {first["url"], second["url"]} <= {str(s.uri) for s in output.sources}
    for change in [
        {"id": second["id"]},
        {"section": "2"},
        {"effective_on": "2026-01-01"},
    ]:
        with pytest.raises(ValueError, match="TFDA"):
            MechanismSource.model_validate({**first, **change})
    assert (await read(h, "L"))["products"][0]["mapping"] == "unknown"


@pytest.mark.asyncio
async def test_antibiotic_handoff_preserves_digoxin_signals_and_label_scope(
    tmp_path, monkeypatch
):
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("0812509600", "CLARITHROMYCIN")],
            "L": [("9200042000", "LINEZOLID")],
            "M": [("0812509600", "AZITHROMYCIN")],
            "N": [("0812500200", "ERYTHROMYCIN")],
            "O": [("0812509600", "CLARITHROMYCIN")] * 2,
            "P": [("0812500420", "AZITHROMYCIN")],
            "Q": [("0812500420", "AZITHROMYCIN DIHYDRATE")],
        },
    )
    data = await read(h, "K", compare_permit="L", interactor="digoxin")
    row = data["comparison"]["components"][0]
    assert row["target"] == "same" and row["same_target_action"] is False
    assert data["comparison"]["therapeutic_equivalence"] == "not_assessed"
    for item in (data, await read(h, "N", interactor="digoxin")):
        result = item["ddi"][0]["result"]
        assert result["research"] and result["uncertainty"] == "unresolved"
        assert any(q["scope"] == "signal" for q in result["open_questions"])
        assert not item["products"][0]["us_references"]
    for bad in ["M", "O", "P"]:
        stopped = await read(h, bad, interactor="digoxin")
        assert not stopped["ddi"] and not stopped["products"][0]["mechanisms"]
    assert (await read(h, "Q"))["labels"]["azithromycin"][
        "id"
    ] == "衛署藥製字第057842號"


def test_v10_salt_proof_and_separate_antibiotic_actions():
    from pharmacy_mcp.domain.models.tw_profile import SynonymSource
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    proof = book.alias_sources["0400001310"]
    assert isinstance(proof, SynonymSource)
    assert proof.supports("d-chlorpheniramine", "DEXCHLORPHENIRAMINE MALEATE")
    assert not proof.supports("chlorpheniramine", "DEXCHLORPHENIRAMINE MALEATE")
    assert not proof.supports("d-chlorpheniramine", "DEXCHLORPHENIRAMINE")
    with pytest.raises(ValueError, match="maleate"):
        SynonymSource.model_validate(
            {**proof.model_dump(), "salt_term": "d-Chlorpheniramine HCl"}
        )
    assert book.ingredients["meclizine"].target is None
    assert book.ingredients["tazobactam"].target == "class A beta-lactamases"
    assert book.ingredients["piperacillin"].target is None
    assert (
        book.mechanism_sources["piperacillin"].id
        == book.mechanism_sources["tazobactam"].id
    )


@pytest.mark.asyncio
async def test_manufacturer_role_cannot_imply_target_or_other_salt(
    tmp_path, monkeypatch
):
    import runpy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214-formulas")
    book, _ = load_profiles()
    assert "noscapine" not in old.ingredients
    raw = read_batch("tw_profile_mechanisms_20261214i.json")
    batch = MechanismBatch.model_validate_json(raw)
    assert old.extend(batch, digest) == load_profiles("20261214i")[0]
    source = book.mechanism_sources["noscapine"]
    verify = runpy.run_path("scripts/tw_profile_verify.py")["verify"]
    with pytest.raises(ValueError, match="manufacturer"):
        verify(source, b"wrong")
    for field, value in [("target", "H1"), ("names", {"4800002410": "NOSCAPINE HCL"})]:
        altered = batch.model_copy(deep=True)
        setattr(altered.entries["noscapine"].ingredient, field, value)
        with pytest.raises(ValueError, match="manufacturer"):
            old.extend(altered, digest)
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("4800002400", "NOSCAPINE")],
            "L": [("4800002400", "NOSCAPINE HCL")],
            "M": [("4800002800", "POTASSIUM GUAIACOLSULFONATE")],
        },
    )
    out = await h.query("K", sources=["tw-profile"], context={"compare_permit": "M"})
    data = out.data["provider_results"]["tw-profile"]
    m = data["products"][0]["mechanisms"]["noscapine"]
    assert m["target"] is None and m["evidence_scope"] == "manufacturer_component_role"
    assert data["comparison"]["components"][0]["target"] == "unknown"
    assert any("原廠" in w for w in out.warnings)
    assert not (await read(h, "L", interactor="digoxin"))["ddi"]


@pytest.mark.asyncio
async def test_biochemical_role_is_not_product_identity_or_target(
    tmp_path, monkeypatch
):
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [
                ("8810101001", "THIAMINE MONONITRATE"),
                ("8810200400", "RIBOFLAVIN (VIT B2)"),
            ],
            "L": [("8810101001", "THIAMINE HYDROCHLORIDE")],
            "M": [
                ("8810100900", "THIAMINE HYDROCHLORIDE"),
                ("8810101000", "THIAMINE NITRATE"),
            ],
            "N": [("0400004110", "TRIPROLIDINE HCL")],
            "O": [("5622000400", "DIMENHYDRINATE")],
        },
    )
    out = await h.query("K", sources=["tw-profile"], context={"compare_permit": "N"})
    data = out.data["provider_results"]["tw-profile"]
    product, other = data["products"]
    assert not product["us_references"]
    assert data["labels"]["riboflavin"]["title"] == "Pyridoxine Hydrochloride"
    assert product["components"][0]["form_evidence"]["id"] == "10762"
    assert any("生化角色" in w for w in out.warnings)
    assert (
        len([s for s in out.sources if "pubchem.ncbi.nlm.nih.gov" in str(s.uri)]) == 3
    )
    for m in product["mechanisms"].values():
        assert m["evidence_scope"] == "biochemical_role" and m["target"] is None
    assert other["mechanisms"]["triprolidine"]["target"] == "histamine H1 receptor"
    assert all(c["target"] == "unknown" for c in data["comparison"]["components"])
    for key in ["L", "M"]:
        assert not (await read(h, key))["products"][0]["mechanisms"]
    assert (await read(h, "O"))["products"][0]["mechanisms"]["dimenhydrinate"][
        "target"
    ] is None


def test_nitrate_proof_and_biochemical_scope_are_mandatory():
    import runpy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214c-formulas")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214j.json")
    )
    assert old.extend(batch, digest) == load_profiles("20261214j")[0]
    entry = batch.entries["thiamine"]
    verify = runpy.run_path("scripts/tw_profile_verify.py")["verify_nitrate"]
    with pytest.raises(ValueError, match="PubChem"):
        verify(entry.salt_identity, b"wrong", b"wrong", b"wrong")
    with pytest.raises(ValidationError):
        MechanismBatch.model_validate_json(
            batch.model_dump_json().replace("cid/10762/", "cid/1130/")
        )
    entry.ingredient.target = "unfounded"
    with pytest.raises(ValueError, match="biochemical"):
        old.extend(batch, digest)
    entry.ingredient.target = None
    entry.salt_identity = None
    with pytest.raises(ValueError, match="thiamine"):
        old.extend(batch, digest)


def test_salt_requires_component_and_parent_and_retains_conflict():
    import runpy
    from hashlib import sha256

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214g-formulas")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214l.json")
    )
    book = old.extend(batch, digest)
    assert book == load_profiles("20261214l")[0]
    assert book.ingredients["pantothenic acid"].target is None
    proof = batch.salt_forms["4800001020"]
    verify = runpy.run_path("scripts/tw_profile_verify.py")["verify_salt"]
    synonyms = b'{"InformationList":{"Information":[{"CID":5483943,"Synonym":["Dextromethorphan HCl"]}]}}'
    parent = b'{"IdentifierList":{"CID":[5360696]}}'
    wrong = b'{"IdentifierList":{"CID":[5360696,5360696]}}'
    for doc, raw in (
        (proof, synonyms),
        (proof.components, wrong),
        (proof.moiety, parent),
    ):
        doc.version = "sha256:" + sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="Unverified"):
        verify(proof, synonyms, wrong, parent)
    with pytest.raises(ValidationError):
        MechanismBatch.model_validate_json(
            batch.model_dump_json().replace("cid/5483943/", "cid/5360696/")
        )
    permit = "衛署藥製字第039645號"
    item = book.salt_conflicts[permit]
    names = {
        code: name
        for ingredient in book.ingredients.values()
        for code, name in ingredient.names.items()
    }
    edges = [
        {"source": 37, "attributes": {"劑型": "糖漿劑"}},
        {"source": 39, "attributes": {"insert_urls": [item.url]}},
    ]
    for i, (code, amount) in enumerate(
        [
            ("2808000100", "21.667000"),
            ("1212002610", "2.000000"),
            ("0400000810", "0.133000"),
            ("4800001020", "1.000000"),
        ]
    ):
        edges.append(
            {
                "source": 43,
                "row": i,
                "attributes": {
                    "含量": amount,
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": code,
                    "成分名稱": names[code],
                    "處方標示": "EACH 1ML CONTAINS:",
                },
            }
        )
    record = {
        "permit": permit,
        "facts": [],
        "edges_truncated": False,
        "facts_truncated": False,
        "edges": edges,
        "formula_exports": book.formulas.exports[0],
    }
    result = book.resolve(record)
    assert result["mapping"] == "ambiguous" and not result["mechanisms"]
    assert result["salt_conflict"]["labeled"] == "Dextromethorphan Hydrobromide"
    edges[-1]["attributes"]["含量"] = "2.000000"
    changed = book.resolve(record)
    assert changed["mapping"] == "ambiguous" and "salt_conflict" not in changed
    batch.salt_conflicts.clear()
    with pytest.raises(ValueError, match="discrepancy"):
        old.extend(batch, digest)


def test_cough_labels_do_not_establish_a_single_target_or_other_salt():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214m-formulas")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214m.json")
    )
    current = prior.extend(batch, digest)
    assert current.additional_sources["pentoxyverine"].jurisdiction == "TW"
    assert current.mechanism_sources["pentoxyverine"].jurisdiction == "JP"
    for field, value in [
        ("target", "single"),
        ("prodrug", False),
        ("names", {"4800003320": "TIPEPIDINE CITRATE"}),
    ]:
        wrong = batch.model_copy(deep=True)
        setattr(wrong.entries["tipepidine"].ingredient, field, value)
        with pytest.raises(ValueError, match="Unverified cough"):
            prior.extend(wrong, digest)
    batch.entries["pentoxyverine"].additional_source = None
    with pytest.raises(ValueError, match="Unverified cough"):
        prior.extend(batch, digest)


@pytest.mark.asyncio
async def test_digoxin_source_conflict_reaches_the_permit_query(profiles):
    answer = await profiles.query(
        "G", sources=["tw-profile"], context={"interactor": "rabeprazole"}
    )
    assert answer.status == "partial"
    result = answer.data["provider_results"]["tw-profile"]["ddi"][0]["result"]
    assert (
        result["open_questions"][0]["regulatory_update"]["stop"] == "do_not_infer_dose"
    )
    history = result["regulatory_reviews"][0]["dose_conflict"]["history"]
    assert len([s for s in answer.sources if "Aciphex · 12.3" in s.title]) == 2
    refs = {(s.uri, s.version) for s in answer.sources}
    assert (history["index_url"], history["index_sha256"]) in refs
    for row in history["labels"]:
        if letter := row.get("approval_letter"):
            assert (letter["url"], letter["sha256"]) in refs
    assert all((r["url"], r["sha256"]) in refs for r in history["labels"])
    assert any("維持量不一致" in w for w in answer.warnings)


@pytest.mark.asyncio
async def test_macrolide_pk_stays_with_route_and_denominator(tmp_path, monkeypatch):
    h = make_profiles(tmp_path, monkeypatch, {"K": [("0812509600", "CLARITHROMYCIN")]})
    answer = await h.query(
        "K", sources=["tw-profile"], context={"interactor": "digoxin"}
    )
    page = answer.data["provider_results"]["tw-profile"]["ddi"][0]["result"]
    assert page["uncertainty"] == "unresolved"
    (row,) = page["pk_tables"]["rows"]
    oral, iv, renal, non_glomerular = row["endpoints"]
    assert [r["n"] for r in row["endpoints"]] == [12, 3, 10, 10]
    assert oral["route"] == "oral" and oral["difference_ci95"] == [7, 12]
    assert iv["route"] == "iv" and iv["p_value"] is iv["difference_ci95"] is None
    assert renal["p_value"] == 0.09 and non_glomerular["p_value"] == 0.03
    assert non_glomerular["difference_ci95"] == [-45, -7.2]
    assert any("提前停止" in w for w in answer.warnings)
    assert any("PMC1884337" in s.uri for s in answer.sources)


def test_edoxaban_tablet_uses_permit_strength_and_stops_on_changed_evidence():
    from copy import deepcopy

    from pharmacy_mcp.application.tw_profile import build_profile
    from pharmacy_mcp.domain.models.tw_profile import ProfileFilters
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles("20261214n")
    previous, _ = load_profiles("20261214u-formulas")
    series = book.strengths
    records = []
    for permit, tablet in series.permits.items():
        record = {
            "permit": permit,
            "edges_truncated": False,
            "facts": [],
            "facts_truncated": False,
            "formula_exports": series.exports[1],
            "edges": [
                {
                    "source": 37,
                    "row": 1,
                    "attributes": {"中文品名": tablet.source.title, "劑型": "膜衣錠"},
                },
                {
                    "source": 39,
                    "row": 2,
                    "attributes": {"insert_urls": [tablet.source.url]},
                },
                {
                    "source": 43,
                    "row": 3,
                    "attributes": {
                        "含量": tablet.salt_mg,
                        "含量單位": "MG",
                        "含量描述": f"(as edoxaban free base.........{tablet.free_base_mg} MG)",
                        "成分代碼": "9200081910",
                        "成分名稱": "Edoxaban Tosilate",
                        "處方標示": "Each tablets contains:",
                    },
                },
            ],
        }
        records.append(record)
        assert previous.resolve(record)["mapping"] == "unknown"
        product = book.resolve(record)
        assert product["mechanisms"]["edoxaban"]["target"] == "factor Xa"
        assert product["tablet_strength"]["free_base_mg"] == tablet.free_base_mg
        assert not product["us_references"]
    a, b, c = records
    data = build_profile(
        [a, b],
        book,
        load_graph(),
        ProfileFilters(interactor="itraconazole", compare_permit=b["permit"]),
        5,
    )
    assert sorted(data["labels"]) == [a["permit"], b["permit"]]
    assert data["comparison"]["therapeutic_equivalence"] == "not_assessed"
    assert all(q["result"]["pk_tables"]["rows"][0]["discrepancy"] for q in data["ddi"])
    for mutation in [
        {"permit": "衛部藥輸字第999999號"},
        {"permit": b["permit"]},
        {"formula_exports": {}},
        {
            "facts": [
                {"kind": "indication", "origin": "label", "document_sha256": "0" * 64}
            ]
        },
        {"edges": [*a["edges"], a["edges"][-1]]},
        {"edges": [a["edges"][0], c["edges"][1], a["edges"][2]]},
        {"edges": [*a["edges"][:2], b["edges"][2]]},
    ]:
        stopped = book.resolve({**a, **mutation})
        assert (
            stopped["mapping"] != "mapped"
            and not stopped["mechanisms"]
            and "tablet_strength" not in stopped
        )
    changed = deepcopy(a)
    changed["edges"][2]["attributes"]["含量描述"] = (
        "(as edoxaban free base.........30 MG)"
    )
    assert book.resolve(changed)["formulation_stop"] == "tablet_strength"


def test_repeated_strength_keeps_rows_without_inventing_variant_membership():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214n")
    book, _ = load_profiles("20261214-repeats")
    p = "衛署藥製字第015346號"
    item = book.repeats.permits[p]
    edges = [
        {"source": 37, "row": 1, "attributes": {"劑型": "錠劑"}},
        {
            "source": 39,
            "row": 2,
            "attributes": {"insert_urls": [item.url], "box_urls": [item.package_url]},
        },
    ]
    edges.extend(
        {
            "source": 43,
            "row": n,
            "attributes": {
                "含量": "500.000000",
                "含量單位": "MG",
                "含量描述": "",
                "成分代碼": "2808000100",
                "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                "處方標示": "EACH TABLET CONTAINS:",
            },
        }
        for n in range(3, 7)
    )
    record = {
        "permit": p,
        "edges": edges,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": book.strengths.exports[1],
    }
    old = before.resolve(record)
    result = book.resolve(record)
    assert (
        result["mapping"] == "mapped"
        and result["prior_repeat_stop"] == old["page_stop"]
    )
    assert (
        result["shared_tablet"]["mg_per_tablet"] == 500
        and "紫紅色" in item.conflict_or_limit
    )
    assert (
        result["shared_tablet"]["row_assignment"] == "unknown"
        and "variant_rows" not in result
    )
    assert not result["us_references"] and len(result["components"]) == 4
    assert len(result["interaction_queries"]) == 1
    for change in (
        {"edges": edges[:3]},
        {"edges": edges[:-1]},
        {"edges": edges + [edges[-1]]},
        {"formula_exports": {}},
        {"edges_truncated": True},
        {"facts_truncated": True},
        {"edges": [edges[0], *edges[2:]]},
    ):
        stopped = book.resolve({**record, **change})
        assert (
            stopped["mapping"] != "mapped"
            and "shared_tablet" not in stopped
            and not stopped["interaction_queries"]
        )
    for field in ("含量", "處方標示", "成分代碼"):
        altered = deepcopy(record)
        altered["edges"][2]["attributes"][field] = "changed"
        assert not book.resolve(altered)["mechanisms"]
    altered = deepcopy(record)
    altered["edges"][1]["attributes"]["box_urls"] = []
    assert book.resolve(altered)["formulation_stop"] == "repeat_evidence_mismatch"


def test_approved_unit_does_not_spread_to_sibling_strength_or_another_insert():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles("20261214o")
    p = "衛署藥輸字第025647號"
    unit = book.units[p]
    record = {
        "permit": p,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": book.strengths.exports[1],
        "edges": [
            {
                "source": 37,
                "row": 1,
                "attributes": {"中文品名": "拜瑞妥膜衣錠20毫克", "劑型": "膜衣錠"},
            },
            {"source": 39, "row": 2, "attributes": {"insert_urls": [unit.source.url]}},
            {
                "source": 43,
                "row": 3,
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200099500",
                    "成分名稱": "RIVAROXABAN",
                    "處方標示": "Each tablet contains :",
                },
            },
        ],
    }
    product = book.resolve(record)
    assert product["oral_unit"]["unit_mg"] == "20"
    assert product["mechanisms"]["rivaroxaban"]["target"] == "factor Xa"
    for index, field, value in [
        (0, "劑型", "膠囊劑"),
        (0, "中文品名", "拜瑞妥膜衣錠10毫克"),
        (1, "insert_urls", [book.units["衛署藥輸字第025129號"].source.url]),
        (2, "含量", "10.000000"),
    ]:
        wrong = deepcopy(record)
        wrong["edges"][index]["attributes"][field] = value
        stopped = book.resolve(wrong)
        assert not stopped["interaction_queries"] and "oral_unit" not in stopped
    for mutation in (
        {"permit": "衛署藥輸字第025129號"},
        {"permit": "衛署藥輸字第999999號"},
        {"formula_exports": {}},
        {"facts_truncated": True},
    ):
        assert not book.resolve({**record, **mutation})["mechanisms"]
    block = book.unit_stops["衛署藥製字第050204號"]
    assert [doc.printed_permit for doc in block.documents] == [
        "衛署藥製字第046283號",
        "衛署藥製字第050204號",
    ]
    record["permit"] = "衛署藥製字第050204號"
    record["edges"][0]["attributes"] = {
        "劑型": "膠囊劑",
        "中文品名": "“惠勝”安去黴膠囊 100 毫克",
    }
    record["edges"][1]["attributes"]["insert_urls"] = [d.url for d in block.documents]
    record["edges"][2]["attributes"] = {
        "含量": "100.000000",
        "含量單位": "MG",
        "含量描述": "",
        "成分代碼": "0812203500",
        "成分名稱": "ITRACONAZOLE",
        "處方標示": "Each Capsule contains：",
    }
    unresolved = book.resolve(record)
    assert (
        unresolved["unit_stop"]["reason"] == "different_permit"
        and not unresolved["mechanisms"]
    )
    record["edges"][1]["attributes"]["insert_urls"].pop()
    assert book.resolve(record)["formulation_stop"] == "source_version"


def test_shared_per_ml_strength_does_not_pool_flavors_or_infer_a_molecule():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    permit = "衛署藥製字第025784號"
    item = book.shared_liquids.permits[permit]
    edges = [
        {
            "source": 37,
            "row": 1,
            "attributes": {
                "中文品名": "感熱痛液",
                "英文品名": "KANZETON SOLUTION",
                "劑型": "內服液劑",
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
        },
        {
            "source": 39,
            "row": 2,
            "attributes": {
                "insert_urls": [item.url],
                "box_urls": [b.url for b in item.boxes],
            },
        },
    ]
    amounts = [
        ("0400000810", "CHLORPHENIRAMINE MALEATE", "0.12"),
        ("1212001813", "DL-METHYLEPHEDRINE HCL", "0.495"),
        ("2820000450", "CAFFEINE ANHYDROUS", "1.5"),
        ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "15"),
        ("4800001420", "GUAIACOL GLYCERYL ETHER (EQ TO GUAIFENESIN)", "2.49"),
        ("9200004401", "GLYCYRRHIZA EXTRACT", "6"),
    ]
    for mark in ("EACH ML CONTAINS :", "EACH ML CONTAINS :", "草莓口味"):
        for code, name, mg in amounts:
            edges.append(
                {
                    "source": 43,
                    "row": len(edges) + 1,
                    "attributes": {
                        "成分代碼": code,
                        "成分名稱": name,
                        "處方標示": mark,
                        "含量描述": mg,
                        "含量單位": "MG",
                        "含量": format(Decimal(mg), ".6f"),
                    },
                }
            )
    record = {
        "permit": permit,
        "edges": edges,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": book.strengths.exports[0],
    }
    before, _ = load_profiles("20261214o")
    current = book.resolve(record)
    assert current["prior_repeat_stop"] == before.resolve(record)["page_stop"]
    assert current["mapping"] == "mapped" and len(current["components"]) == 18
    assert current["shared_liquid"]["mg_by_code"] == {
        code: mg for code, _, mg in amounts
    }
    assert (
        current["shared_liquid"]["row_assignment"] == "unknown"
        and "variant_rows" not in current
    )
    material = current["materials"]["glycyrrhiza extract"]
    assert material["extract_mg"] == "6" and material["glycyrrhizin_mg"] is None
    assert len(current["interaction_queries"]) == 5
    assert {q["query"] for q in current["interaction_queries"]} == {
        "chlorpheniramine",
        "dl-methylephedrine",
        "caffeine",
        "acetaminophen",
        "guaifenesin",
    }
    for i, field, value in [
        (0, "中文品名", "異動"),
        (1, "box_urls", []),
        (1, "insert_urls", ["changed"]),
        (-1, "含量", "6.100000"),
        (-1, "處方標示", "杏仁口味"),
    ]:
        altered = deepcopy(record)
        altered["edges"][i]["attributes"][field] = value
        assert not book.resolve(altered)["mechanisms"]
    for change in (
        {"edges": edges[:3]},
        {"edges": edges[:-1]},
        {"edges": edges + edges[-1:]},
        {"facts_truncated": True},
        {"edges_truncated": True},
        {"formula_exports": {}},
    ):
        stopped = book.resolve({**record, **change})
        assert stopped["mapping"] != "mapped" and "shared_liquid" not in stopped
        assert not stopped["interaction_queries"] and not stopped["mechanisms"]


def test_permit_refinements_isolate_stereochemistry_and_shell_conflicts():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    prior, _ = load_profiles("20261214b-repeats")
    cases = {
        "衛署藥製字第047884號": (
            {
                "中文品名": "妥痛膠囊",
                "劑型": "膠囊劑",
                "英文品名": "Tolton Capsules",
                "藥品類別": "須由醫師處方使用",
                "許可證種類": "製\u3000劑",
            },
            [
                (
                    "1220000300",
                    "CARISOPRODOL",
                    "175.000000",
                    "",
                    "Each cpasule contains:",
                ),
                (
                    "2808000100",
                    "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "350.000000",
                    "",
                    "Each cpasule contains:",
                ),
                (
                    "9600012700",
                    "GELATIN",
                    "85.510000",
                    "",
                    "廣得利膠囊(衛署藥製字第033670號)",
                ),
                (
                    "9600012700",
                    "GELATIN",
                    "101.980000",
                    "",
                    "大豐膠囊(衛署藥製字第026824號)",
                ),
            ],
        ),
        "衛署藥製字第035949號": (
            {
                "中文品名": "治感冒液",
                "劑型": "內服液劑",
                "英文品名": "CHIN COMMON COLD SOLUTION",
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
            [
                (
                    "2808000100",
                    "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "15.000000",
                    "15",
                    "EACH ML CONTAINS:",
                ),
                (
                    "0400000810",
                    "CHLORPHENIRAMINE MALEATE",
                    "0.210000",
                    "0.21",
                    "EACH ML CONTAINS:",
                ),
                (
                    "4800000510",
                    "CARBETAPENTANE CITRATE (eq to Pentoxyverine Citrate)",
                    "0.480000",
                    "0.48",
                    "EACH ML CONTAINS:",
                ),
                (
                    "1212001810",
                    "METHYLEPHEDRINE HCL",
                    "0.480000",
                    "0.48",
                    "EACH ML CONTAINS:",
                ),
                (
                    "4800002800",
                    "POTASSIUM GUAIACOLSULFONATE",
                    "3.000000",
                    "3",
                    "EACH ML CONTAINS:",
                ),
                (
                    "2820009450",
                    "CAFFEINE (ANHYDROUS)",
                    "1.800000",
                    "1.8",
                    "EACH ML CONTAINS:",
                ),
            ],
        ),
        "衛署藥輸字第024045號": (
            {
                "中文品名": "熱龍綜合感冒膠囊",
                "劑型": "膠囊劑",
                "英文品名": "NEW KAZEWAN ACE A CAPSULE",
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
            [
                (
                    "2808000100",
                    "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "100.000000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "2808600900",
                    "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "83.330000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "0400000810",
                    "CHLORPHENIRAMINE MALEATE",
                    "1.250000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "4800003310",
                    "TIPEPIDINE CITRATE (ASTRAZAN)",
                    "6.670000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "1212001810",
                    "METHYLEPHEDRINE HCL",
                    "6.670000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "2820000450",
                    "CAFFEINE ANHYDROUS",
                    "16.670000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
                (
                    "8810200400",
                    "RIBOFLAVIN (VIT B2)",
                    "1.000000",
                    "",
                    "EACH CAPSULE CONTAINS：",
                ),
            ],
        ),
    }
    for p, (product, items) in cases.items():
        review = book.reviews.permits[p]
        urls = list(dict.fromkeys(d.url for d in review.documents if d.permit == p))
        edges = [
            {"source": 37, "row": 1, "attributes": product},
            {
                "source": 39,
                "row": 2,
                "attributes": {"insert_urls": urls[:1], "box_urls": urls[1:]},
            },
        ]
        for code, name, mg, detail, mark in items:
            edges.append(
                {
                    "source": 43,
                    "row": len(edges) + 1,
                    "attributes": {
                        "成分代碼": code,
                        "成分名稱": name,
                        "含量": mg,
                        "含量單位": "MG",
                        "含量描述": detail,
                        "處方標示": mark,
                    },
                }
            )
        record = {
            "permit": p,
            "edges": edges,
            "edges_truncated": False,
            "facts": [],
            "facts_truncated": False,
            "formula_exports": book.strengths.exports[0],
        }
        old = prior.resolve(record)
        result = book.resolve(record)
        assert old["mapping"] == "incomplete"
        assert result["product_review"]["review"] == "unreviewed"
        if review.shells:
            assert result["prior_product_check"] == old["product_check"]
            shell = result["product_review"]["shells"]["衛署藥製字第033670號"]
            assert (shell["product_row_mg"], shell["empty_shell_mg"]) == (
                "85.51",
                "101.98",
            )
            assert result["formulation_stop"] == "shell_conflict"
        elif review.stop:
            assert result["formulation_stop"] == "alias"
            assert [
                r["raw"]["成分代碼"]
                for r in result["components"]
                if not r["ingredient"]
            ] == ["4800003310"]
        else:
            assert result["mapping"] == "mapped"
            assert result["product_review"]["mg_by_code"]["1212001810"] == "0.48"
            assert (
                "dl-methylephedrine" in result["mechanisms"]
                and len(result["interaction_queries"]) == 6
            )
        if review.stop:
            assert (
                result["mapping"] == "incomplete"
                and not result["interaction_queries"]
                and not result["mechanisms"]
            )
        for change in (
            {"edges": edges[:3]},
            {"edges": edges + edges[-1:]},
            {"facts_truncated": True},
            {"formula_exports": {}},
            {
                "facts": [
                    {
                        "kind": "indication",
                        "origin": "label",
                        "document_sha256": "stale",
                        "url": urls[0],
                    }
                ]
            },
        ):
            changed = book.resolve({**record, **change})
            assert (
                "product_review" not in changed and not changed["interaction_queries"]
            )
        for i, k, value in (
            (0, "中文品名", "異動"),
            (1, "box_urls", []),
            (-1, "含量", "0.123000"),
        ):
            altered = deepcopy(record)
            altered["edges"][i]["attributes"][k] = value
            changed = book.resolve(altered)
            assert "product_review" not in changed and not changed["mechanisms"]
        unrelated = book.resolve({**record, "permit": "衛署藥製字第999999號"})
        assert not unrelated["mechanisms"] and all(
            c["ingredient"] != "dl-methylephedrine" for c in unrelated["components"]
        )


def test_package_basis_refinement_retains_the_original_typo_and_excludes_extract():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214v-formulas")
    book, _ = load_profiles()
    p = "衛署藥製字第018526號"
    entry = book.packages.permits[p]
    insert, box = entry.documents
    edges = [
        {
            "source": 37,
            "row": 1,
            "attributes": {
                "中文品名": "感冒液",
                "劑型": "內服液劑",
                "英文品名": 'ANTICOLD SOLUTION "M.T."',
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
        },
        {
            "source": 39,
            "row": 2,
            "attributes": {"insert_urls": [insert.url], "box_urls": [box.url]},
        },
    ]
    for code, name, mg in [
        ("0400000810", "CHLORPHENIRAMINE MALEATE", "0.12"),
        ("1212001813", "DL-METHYLEPHEDRINE HCL", "0.495"),
        ("2820000450", "CAFFEINE ANHYDROUS", "1.5"),
        ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "15"),
        ("4800001420", "GUAIACOL GLYCERYL ETHER (EQ TO GUAIFENESIN)", "2.49"),
        ("9200004401", "GLYCYRRHIZA EXTRACT", "0.7"),
    ]:
        edges.append(
            {
                "source": 43,
                "row": len(edges) + 1,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": name,
                    "含量": format(Decimal(mg), ".6f"),
                    "含量單位": "MG",
                    "含量描述": mg,
                    "處方標示": "EAHC ML CONTAINS:",
                },
            }
        )
    record = {
        "permit": p,
        "edges": edges,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": book.packages.exports[0],
    }
    product = book.resolve(record)
    assert (
        product["mapping"] == "mapped"
        and product["prior_package_stop"] == before.resolve(record)["page_stop"]
    )
    assert product["package_review"]["basis"] == "mL"
    assert product["components"][-1]["raw"]["處方標示"] == "EAHC ML CONTAINS:"
    material = product["materials"]["glycyrrhiza extract"]
    assert material["extract_mg"] == "0.7" and material["glycyrrhizin_mg"] is None
    assert (
        product["materials"]
        .keys()
        .isdisjoint(book.packages.permits["衛署藥製字第032987號"].material())
    )
    assert {q["query"] for q in product["interaction_queries"]} == {
        "acetaminophen",
        "guaifenesin",
        "chlorpheniramine",
        "caffeine",
        "dl-methylephedrine",
    }
    for i, field, value in [
        (0, "中文品名", "異動"),
        (1, "box_urls", []),
        (1, "insert_urls", []),
        (-1, "含量", "7.000000"),
        (-1, "處方標示", "EACH ML CONTAINS:"),
        (-1, "成分代碼", "9200004405"),
    ]:
        altered = deepcopy(record)
        altered["edges"][i]["attributes"][field] = value
        result = book.resolve(altered)
        assert (
            result["mapping"] != "mapped"
            and not result["mechanisms"]
            and "package_review" not in result
        )
    for change in (
        {"edges": edges[:3]},
        {"edges": edges + edges[-1:]},
        {"facts_truncated": True},
        {"formula_exports": {}},
    ):
        result = book.resolve({**record, **change})
        assert result["mapping"] != "mapped" and not result["interaction_queries"]


def test_pack_requires_the_documented_mass_and_all_six_per_gram_rows():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214w-formulas")
    book, _ = load_profiles()
    p = "衛署藥製字第049630號"
    item = book.unit_reviews[0].permits[p]
    first, latest, *boxes = item.documents
    assert first.section_sha256 == latest.section_sha256
    edges = [
        {
            "source": 37,
            "row": 1,
            "attributes": {
                "中文品名": "感冒靈綜合感冒熱飲顆粒",
                "劑型": "內服顆粒劑",
                "英文品名": "Coldenin Remedy Granules",
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
        },
        {
            "source": 39,
            "row": 2,
            "attributes": {
                "insert_urls": [first.url],
                "box_urls": [box.url for box in boxes],
            },
        },
    ]
    for code, name, mg in [
        ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "65"),
        ("2820000450", "CAFFEINE ANHYDROUS", "7.5"),
        ("1212002310", "PHENYLEPHRINE HCL", "1"),
        ("4800001010", "DEXTROMETHORPHAN HBR", "3"),
        ("8816000100", "ASCORBIC ACID (VIT C)", "25"),
        ("0400000810", "CHLORPHENIRAMINE MALEATE", "0.4"),
    ]:
        edges.append(
            {
                "source": 43,
                "row": len(edges) + 1,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": name,
                    "含量": format(Decimal(mg), ".6f"),
                    "含量單位": "MG",
                    "含量描述": "",
                    "處方標示": "Each gm contains：",
                },
            }
        )
    record = {
        "permit": p,
        "edges": edges,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
        "formula_exports": book.unit_reviews[0].exports[0],
    }
    old = before.resolve(record)
    product = book.resolve(record)
    assert old["formulation_stop"] == "basis_mismatch"
    assert product["mapping"] == "mapped" and len(product["interaction_queries"]) == 6
    assert product["prior_package_stop"] == old["page_stop"]
    assert product["components"][0]["raw"]["含量"] == "65.000000"
    assert product["package_review"]["mg_by_code"]["2808000100"] == "325"
    assert "materials" not in product
    for change in (
        {"weight_box": None},
        {"basis_boxes": [first.document_sha256]},
        {"pack_g": None},
        {"mg_by_code": {**item.mg_by_code, "1212002310": "1"}},
    ):
        assert not item.model_copy(update=change).matches(
            record, old, book.unit_reviews[0].exports
        )
    for index, key, value in [
        (1, "box_urls", [boxes[0].url]),
        (-1, "含量單位", ""),
        (2, "含量", "325.000000"),
        (3, "處方標示", ""),
    ]:
        altered = deepcopy(record)
        altered["edges"][index]["attributes"][key] = value
        blocked = book.resolve(altered)
        assert blocked["mapping"] != "mapped" and not blocked["interaction_queries"]


def test_flavor_groups_require_each_panel_and_each_ingredient_once():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    batch = book.unit_reviews[1]
    permit = "衛署藥製字第050211號"
    item = batch.permits[permit]
    first, latest, *boxes = item.documents
    assert first.section_sha256 == latest.section_sha256
    links = {"insert_urls": [first.url], "box_urls": [d.url for d in boxes]}
    rows = [
        {
            "mapping_status": "matched",
            "ingredient": code,
            "raw": {
                "成分代碼": code,
                "含量": amount,
                "含量單位": "MG",
                "含量描述": "",
                "處方標示": mark,
            },
        }
        for mark in item.shared.marks
        for code, amount in item.mg_by_code.items()
    ]
    assert len(rows) == 30 and item.matches_unit(links, rows)
    assert not item.matches_unit(links, rows[:-1])
    changed = deepcopy(rows)
    changed[0]["raw"]["處方標示"] = item.shared.marks[-1]
    assert not item.matches_unit(links, changed)
    changed = deepcopy(rows)
    changed[-1]["raw"]["含量"] = "99"
    assert not item.matches_unit(links, changed)
    unbound = item.model_copy(deep=True)
    del unbound.shared.flavor_boxes["香檳口味"]
    assert not unbound.matches_unit(links, rows)
    assert not item.matches_unit(
        {"insert_urls": [first.url], "box_urls": [boxes[0].url]}, rows
    )


def test_equivalence_is_a_declaration_and_strength_conflicts_remain_open():
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    cases = book.unit_reviews[1].permits
    liquid = cases["衛署藥製字第031492號"]
    eq = liquid.declared_equivalent
    assert liquid.mg_by_code[eq.code] == eq.registered_mg == "1.37"
    assert eq.equivalent_mg == "1.5"
    powder = cases["衛署藥製字第050169號"]
    assert powder.stop == "strength_conflict" and powder.mg_by_code is None
    assert powder.difference["insert_mg_per_g"] == "20"
    assert powder.difference["box_mg_per_g"] == "30"
    pack = cases["衛署藥製字第024082號"]
    assert pack.stop == "package_mass" and pack.mg_by_code is None
    assert pack.difference["registered_pack_g"] == "1.2"
    assert pack.difference["box_pack_g"] == "1.4"


def test_microcaps_need_both_rows_distinct_panels_and_declared_strength():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214y-formulas")
    book, _ = load_profiles()
    batch = book.unit_reviews[2]
    permit = "衛署藥製字第042650號"
    item = batch.permits[permit]
    first, latest, *boxes = item.documents
    assert first.section_sha256 == latest.section_sha256
    edges = [
        {
            "source": 37,
            "row": 1,
            "attributes": {
                "中文品名": '"汎生"小兒普挪痛顆粒160毫克/公克(乙醯胺酚)',
                "劑型": "內服顆粒劑",
                "英文品名": 'CHILDREN\'S PANATOL GRANULE 160MG/G (ACETAMINOPHEN) "PANBIOTIC"',
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
        },
        {
            "source": 39,
            "row": 2,
            "attributes": {
                "insert_urls": [first.url],
                "box_urls": [box.url for box in boxes],
            },
        },
    ]
    for mg, description in [("86", "(93%)"), ("80", "")]:
        edges.append(
            {
                "source": 43,
                "row": len(edges) + 1,
                "attributes": {
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "含量": mg + ".000000",
                    "含量描述": description,
                    "含量單位": "MG",
                    "處方標示": "EACH GM CONTAINS:",
                },
            }
        )
    record = {
        "permit": permit,
        "edges": edges,
        "facts": [],
        "edges_truncated": False,
        "facts_truncated": False,
        "formula_exports": batch.exports[0],
    }
    old = before.resolve(record)
    product = book.resolve(record)
    assert old["formulation_stop"] == "preparation"
    assert (
        product["mapping"] == "mapped"
        and product["prior_package_stop"] == old["page_stop"]
    )
    assert product["preparation_rows"] == {"microcaps": 3, "separate_active": 4}
    assert product["package_review"]["mg_by_code"] == {"2808000100": "160"}
    assert [q["query"] for q in product["interaction_queries"]] == ["acetaminophen"]
    for change in (
        {"microcaps": None},
        {"basis": "pack"},
        {"basis_boxes": [boxes[0].document_sha256] * 2},
        {"mg_by_code": {"2808000100": "166"}},
        {"documents": [first, *boxes]},
    ):
        assert not item.model_copy(update=change).matches(record, old, batch.exports)
    for index, key, value in [
        (0, "中文品名", "166毫克/公克"),
        (2, "含量描述", ""),
        (2, "含量", "80.000000"),
        (3, "含量單位", "G"),
    ]:
        changed = deepcopy(record)
        changed["edges"][index]["attributes"][key] = value
        result = book.resolve(changed)
        assert result["mapping"] != "mapped" and not result["interaction_queries"]
    for changed_edges in (edges[:-1], edges + edges[-1:]):
        assert not book.resolve({**record, "edges": changed_edges})[
            "interaction_queries"
        ]
    stopped = batch.permits["衛署藥製字第022117號"]
    assert stopped.stop == "preparation" and stopped.microcaps is None
    assert stopped.difference["registered_description"] == "(90% 560MG)"


def test_daily_total_needs_eight_rows_and_seven_panels_without_a_material_ddi():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214z-formulas")
    book, _ = load_profiles()
    batch = book.unit_reviews[3]
    permit = "衛部藥輸字第027129號"
    item = batch.permits[permit]
    first, latest, *boxes = item.documents
    assert first.section_sha256 == latest.section_sha256
    edges = [
        {
            "source": 37,
            "row": 1,
            "attributes": {
                "中文品名": "日方綜合感冒糖衣錠",
                "英文品名": "KAZEWAN K TABLET",
                "劑型": "糖衣錠",
                "藥品類別": "醫師藥師藥劑生指示藥品",
                "許可證種類": "製\u3000劑",
            },
        },
        {
            "source": 39,
            "row": 2,
            "attributes": {
                "insert_urls": [first.url],
                "box_urls": [d.url for d in boxes],
            },
        },
    ]
    for code, name, amount in [
        ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "900"),
        ("0400000810", "CHLORPHENIRAMINE MALEATE", "7.5"),
        ("4800003320", "TIPEPIDINE HIBENZATE", "50"),
        ("1212001813", "DL-METHYLEPHEDRINE HCL", "40"),
        ("2820000450", "CAFFEINE ANHYDROUS", "100"),
        ("8810100800", "THIAMINE DISULFIDE", "10"),
        ("8810200400", "RIBOFLAVIN (VIT B2)", "3"),
        ("2824000210", "BEZOAR BOVIS", "3"),
    ]:
        edges.append(
            {
                "source": 43,
                "row": len(edges) + 1,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": name,
                    "含量": format(Decimal(amount), ".6f"),
                    "含量描述": "",
                    "含量單位": "MG",
                    "處方標示": "CONTAIN DOSAGE A DAY (6 TABLETS)：",
                },
            }
        )
    record = {
        "permit": permit,
        "edges": edges,
        "facts": [],
        "edges_truncated": False,
        "facts_truncated": False,
        "formula_exports": batch.exports[0],
    }
    old = before.resolve(record)
    result = book.resolve(record)
    assert old["mapping"] == "incomplete" and result["mapping"] == "mapped"
    panel = result["package_review"]
    assert (
        panel["basis"] == "six_tablets_per_day"
        and panel["mg_by_code"]["2808000100"] == "900"
    )
    material = result["materials"]["bezoar bovis"]
    assert material["target"] is None and material["product_unii"] is None
    assert material["declared_mg"] == "3" and material["ddi_status"] == "not_assessed"
    queries = {q["query"] for q in result["interaction_queries"]}
    assert len(queries) == 7 and "bezoar bovis" not in queries
    assert not result["us_references"]
    for change in (
        {"basis": "tablet"},
        {"basis_boxes": [d.document_sha256 for d in boxes[:7]]},
        {"mg_by_code": {**item.mg_by_code, "2808000100": "150"}},
        {"documents": [first, *boxes]},
    ):
        assert not item.model_copy(update=change).matches(record, old, batch.exports)
    for index, attr, value in [
        (2, "處方標示", "EACH TABLET CONTAINS:"),
        (2, "含量", "150.000000"),
        (-1, "成分名稱", "BEZOAR"),
    ]:
        changed = deepcopy(record)
        changed["edges"][index]["attributes"][attr] = value
        stopped = book.resolve(changed)
        assert stopped["mapping"] != "mapped" and not stopped["interaction_queries"]
    for rows in [edges[:-1], edges + edges[-1:]]:
        assert not book.resolve({**record, "edges": rows})["interaction_queries"]


def test_neusilin_panel_precision_is_preserved_without_rounding():
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    cases = book.unit_reviews[3].permits
    tablet = cases["衛署藥製字第033442號"]
    assert tablet.stop == "strength_conflict" and tablet.mg_by_code is None
    assert sorted(tablet.box_mg.values()) == ["33.33"] * 2 + ["33.334"] * 5
    assert set(tablet.box_mg) == {d.document_sha256 for d in tablet.documents[2:]}
    for number, printed in (
        ("041729", "Caffeine Dehydrated"),
        ("029941", "Caffeine Dehydrate"),
    ):
        case = cases[f"衛署藥製字第{number}號"]
        assert case.stop == "hydration" and case.difference["printed"] == printed


def test_voriconazole_requires_exact_product_strength_and_form():
    from copy import deepcopy

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, _ = load_profiles("20261214aa-formulas")
    book, _ = load_profiles()
    permit = "衛署藥輸字第023646號"
    unit = book.units[permit]
    record = {
        "permit": permit,
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
        "formula_exports": book.strengths.exports[1],
        "edges": [
            {
                "source": 37,
                "row": 1,
                "attributes": {"中文品名": "黴飛膜衣錠200毫克", "劑型": "膜衣錠"},
            },
            {"source": 39, "row": 2, "attributes": {"insert_urls": [unit.source.url]}},
            {
                "source": 43,
                "row": 3,
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0812204300",
                    "成分名稱": "VORICONAZOLE",
                    "處方標示": "EACH FILM-COATED TABLET CONTAINS:",
                },
            },
        ],
    }
    assert not prior.resolve(record)["mechanisms"]
    product = book.resolve(record)
    assert product["oral_unit"]["unit_mg"] == "200" and "vial_unit" not in product
    assert product["mechanisms"]["voriconazole"]["target"] is None
    assert [q["query"] for q in product["interaction_queries"]] == ["voriconazole"]
    for index, key, value in (
        (0, "劑型", "凍晶注射劑"),
        (0, "中文品名", "黴飛膜衣錠50毫克"),
        (1, "insert_urls", [book.units["衛署藥輸字第023647號"].source.url]),
        (2, "含量", "50.000000"),
    ):
        other = deepcopy(record)
        other["edges"][index]["attributes"][key] = value
        result = book.resolve(other)
        assert not result["mechanisms"] and not result["interaction_queries"]
    vial = "衛署藥輸字第023648號"
    record["permit"] = vial
    record["edges"][0]["attributes"] = {
        "中文品名": "黴飛凍晶注射液200毫克",
        "劑型": "凍晶注射劑",
    }
    record["edges"][1]["attributes"] = {
        "insert_urls": [book.unit_stops[vial].documents[0].url]
    }
    record["edges"][2]["attributes"].update(
        {"含量": "211.300000", "處方標示": "EACH VIAL CONTAINS:"}
    )
    result = book.resolve(record)
    assert not result["mechanisms"] and not result["interaction_queries"]
    assert (
        result["unit_stop"]["registered_mg"] == "211.3"
        and result["unit_stop"]["label_mg"] == "200"
    )
    record["edges"][2]["attributes"]["含量"] = "200.000000"
    assert book.resolve(record)["formulation_stop"] == "source_version"
    assert "vial_unit" not in book.resolve(record)
    assert book.unit_stops["衛署藥製字第050185號"].reason == "unresolved_version"


def test_pack_composition_cannot_promote_experimental_binding_to_product_evidence():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_experimental import ACID, GRANULE, POWDER
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214p")
    book, _ = load_profiles("20261214q")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214q.json")
    )
    assert before.extend(batch, digest) == book
    panel = book.pack_checks[GRANULE]
    rows = [
        {"source": 37, "attributes": {"中文品名": panel.title, "劑型": "內服顆粒劑"}},
        {"source": 39, "attributes": {"insert_urls": [panel.url]}},
    ]
    for i, (code, term, mg) in enumerate(
        [
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "300"),
            ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)", "500"),
            ("2820000450", "CAFFEINE ANHYDROUS", "100"),
            ("9200004600", book.ingredients[ACID].names["9200004600"], "50"),
        ],
        1,
    ):
        rows.append(
            {
                "source": 43,
                "row": i,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": term,
                    "含量": mg + ".000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "處方標示": "EACH 2.QGRAM/BAG CONTAINS:",
                },
            }
        )
    record = {
        "permit": GRANULE,
        "edges": rows,
        "formula_exports": book.product_checks.exports[0],
        "facts": [],
        "facts_truncated": False,
        "edges_truncated": False,
    }
    assert before.resolve(record)["formulation_stop"] == "mechanism"
    result = book.resolve(record)
    assert (
        result["mapping"] == "mapped"
        and result["prior_product_check"]["stop"] == "mechanism"
    )
    assert result["pack_check"]["label_pack_g"] == "2.0"
    item = result["mechanisms"][ACID]
    assert (
        item["target"] is None
        and item["experimental_evidence"]["clinical_target"] is None
    )
    assert item["experimental_evidence"]["experimental_target"] == "HMGB1"
    for index, field, value in [
        (0, "中文品名", "其他"),
        (1, "insert_urls", []),
        (-1, "成分名稱", "GLYCYRRHIZA EXTRACT"),
        (-1, "處方標示", "EACH 2.0GRAM/BAG CONTAINS:"),
        (-1, "含量", "5.000000"),
    ]:
        changed = deepcopy(record)
        changed["edges"][index]["attributes"][field] = value
        stopped = book.resolve(changed)
        assert (
            not stopped["mechanisms"]
            and not stopped["interaction_queries"]
            and "pack_check" not in stopped
        )
    assert not book.resolve({**record, "permit": "衛署藥製字第999999號"})["mechanisms"]
    conflict = book.pack_checks[POWDER]
    assert conflict.label_mg_per_pack["Caffeine Anhydrous"] == "50"
    assert (
        len(conflict.registered_codes) == 4
        and conflict.stop == "extra_label_ingredient"
    )
    changed = deepcopy(batch)
    changed.pack_checks[POWDER].stop = None
    with pytest.raises(ValueError, match="package evidence"):
        before.extend(changed, digest)
    batch.entries[ACID].ingredient.target = "HMGB1"
    with pytest.raises(ValueError, match="experimental binding"):
        before.extend(batch, digest)


def test_preparation_mass_requires_the_same_permit_rows_insert_and_boxes():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_preparation import CAPSULE, DRINK
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214q")
    book, _ = load_profiles("20261214r")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214r.json")
    )
    assert before.extend(batch, digest) == book
    prep = book.preparations[CAPSULE]
    edges = [
        {"source": 37, "attributes": {"中文品名": prep.title, "劑型": "膠囊劑"}},
        {
            "source": 39,
            "attributes": {
                "insert_urls": [prep.insert.url],
                "box_urls": [doc.url for doc in prep.packages],
            },
        },
    ]
    for n, (code, term, amount, description) in enumerate(
        [
            (
                "2808000150",
                "PARACETAMOL DC",
                "209.910000",
                "paracetamol...200.0 mg\ngelatin....9.91 mg",
            ),
            (
                "8816000130",
                "ASCORBIC ACID FC",
                "157.560000",
                "ascorbic acid....150 mg\nglycerol tristearate....7.56 mg",
            ),
            ("2820000400", "CAFFEINE", "25.000000", ""),
            ("0400000810", "CHLORPHENIRAMINE MALEATE", "2.500000", ""),
        ],
        1,
    ):
        edges.append(
            {
                "source": 43,
                "row": n,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": term,
                    "含量": amount,
                    "含量單位": "MG",
                    "含量描述": description,
                    "處方標示": "Each capsule contains：",
                },
            }
        )
    record = {
        "permit": CAPSULE,
        "formula_exports": book.product_checks.exports[0],
        "edges": edges,
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
    }
    assert before.resolve(record)["formulation_stop"] == "equivalent_mass"
    product = book.resolve(record)
    assert product["mapping"] == "mapped"
    assert set(product["mechanisms"]) == {
        "acetaminophen",
        "ascorbic acid",
        "caffeine",
        "chlorpheniramine",
    }
    assert product["preparation_check"]["parts"]["2808000150"]["declared_mg"] == "200"
    for index, key, value in [
        (0, "劑型", "散劑"),
        (1, "box_urls", []),
        (1, "insert_urls", []),
        (2, "含量", "200.000000"),
        (3, "含量描述", ""),
        (4, "含量單位", "G"),
    ]:
        altered = deepcopy(record)
        altered["edges"][index]["attributes"][key] = value
        result = book.resolve(altered)
        assert not result["interaction_queries"] and "preparation_check" not in result
    for changed in [
        {"permit": "衛署藥輸字第999999號"},
        {"formula_exports": {}},
        {"facts_truncated": True},
        {"edges": edges + [edges[-1]]},
    ]:
        result = book.resolve({**record, **changed})
        assert not result["mechanisms"] and "preparation_check" not in result
    powder = batch.preparations[DRINK]
    assert (
        powder.parts["8816000620"].declared_mg == "9.75"
        and powder.stop == "equivalent_mass"
    )
    powder.stop = None
    with pytest.raises(ValueError, match="preparation evidence"):
        before.extend(batch, digest)


def test_capsule_shell_is_never_selected_by_code_alone():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.domain.models.tw_composition import RELECOLD, TMAO
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214r")
    book, _ = load_profiles("20261214s")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214s.json")
    )
    assert before.extend(batch, digest) == book

    def record(permit, items):
        panel = book.compositions[permit]
        edges = [
            {"source": n, "attributes": {"中文品名": panel.title, "劑型": panel.form}}
            for n in (36, 37)
        ]
        edges.append(
            {
                "source": 39,
                "attributes": {
                    "insert_urls": [panel.earlier.url],
                    "box_urls": [d.url for d in panel.documents[1:]],
                },
            }
        )
        for i, (code, term, mg) in enumerate(items):
            mark = (
                "Each Caplet contains："
                if permit == TMAO
                else "EACH CAPSULE CONTAINS:"
                if mg
                else "capsule shell"
            )
            edges.append(
                {
                    "source": 43,
                    "row": i,
                    "attributes": {
                        "成分代碼": code,
                        "成分名稱": term,
                        "含量": f"{Decimal(mg):.6f}" if mg else "",
                        "含量描述": mg if permit == RELECOLD else "",
                        "含量單位": "MG" if mg else "",
                        "處方標示": mark,
                    },
                }
            )
        return {
            "permit": permit,
            "edges": edges,
            "formula_exports": book.product_checks.exports[0],
            "facts": [],
            "facts_truncated": False,
            "edges_truncated": False,
        }

    original = record(
        RELECOLD,
        [
            ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)", "166"),
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "200"),
            ("2820000450", "CAFFEINE ANHYDROUS", "30"),
            ("1212001813", "DL-METHYLEPHEDRINE HCL", "8"),
            ("4800001010", "DEXTROMETHORPHAN HBR", "10"),
            ("0400000810", "CHLORPHENIRAMINE MALEATE", "2.5"),
            ("9600012700", "GELATIN", ""),
            ("8420000600", "SODIUM LAURYL SULFATE", ""),
            ("9602040205", "BRILLIANT BLUE FCF", ""),
            ("9602040301", "NEW COCCINE", ""),
            ("9602020800", "TITANIUM DIOXIDE (EQ TO TITANIUM OXIDE)", ""),
        ],
    )
    assert before.resolve(original)["mapping"] == "incomplete"
    product = book.resolve(original)
    assert product["mapping"] == "mapped"
    assert [c["mapping_status"] for c in product["components"]] == ["matched"] * 6 + [
        "shell_excipient"
    ] * 5
    assert {i["query"] for i in product["interaction_queries"]} == {
        "acetaminophen",
        "ethenzamide",
        "caffeine",
        "dl-methylephedrine",
        "dextromethorphan",
        "chlorpheniramine",
    }
    for i, key, value in [
        (0, "中文品名", "不同產品"),
        (1, "劑型", "錠劑"),
        (2, "box_urls", []),
        (3, "含量", "160.000000"),
        (-1, "處方標示", "EACH CAPSULE CONTAINS:"),
        (-2, "成分名稱", "RED"),
    ]:
        changed = deepcopy(original)
        changed["edges"][i]["attributes"][key] = value
        blocked = book.resolve(changed)
        assert "composition_check" not in blocked and not blocked["interaction_queries"]
    for change in [
        {"edges": original["edges"][:7]},
        {"permit": "衛署藥製字第999999號"},
        {"facts": [{"kind": "other", "origin": "label", "url": "new"}]},
        {"formula_exports": {}},
        {"edges_truncated": True},
    ]:
        blocked = book.resolve({**original, **change})
        assert blocked["mapping"] != "mapped" and not blocked["mechanisms"]
    conflict = record(
        TMAO,
        [
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "120"),
            ("8816000102", "ASCORBIC ACID", "63.33"),
            ("1212002310", "PHENYLEPHRINE HCL", "10"),
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "380"),
            ("2820000450", "CAFFEINE ANHYDROUS", "25"),
            ("4800002400", "NOSCAPINE", "15"),
            ("4800003250", "TERPIN HYDRATE", "33.33"),
        ],
    )
    held = book.resolve(conflict)
    assert (
        held["formulation_stop"] == "amount_conflict"
        and not held["interaction_queries"]
    )
    assert held["composition_check"]["conflict"]["label_mg"] == "66.33"
    batch.compositions[TMAO].stop = None
    with pytest.raises(ValueError, match="composition evidence"):
        before.extend(batch, digest)


def test_powder_evidence_cannot_supply_molecular_amounts_or_merge_site_roles():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.domain.models.tw_composition import GRANULES, TABLETS
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch, compare_profiles
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214s")
    book, _ = load_profiles("20261214t")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214t.json")
    )
    assert old.extend(batch, digest) == book
    panel = book.botanicals[TABLETS]
    title = {
        "中文品名": "改源感冒錠",
        "英文品名": "Kaigen Tablets (Film-Coated Tablets)",
        "劑型": "膜衣錠",
    }
    attrs = {
        36: {
            **title,
            "有效日期": "2027/01/05",
            "異動日期": "2026/09/10",
            "舊證字號": "",
            "註銷日期": "",
            "註銷狀態": "",
            "註銷理由": "",
        },
        37: {**title, "藥品類別": "醫師藥師藥劑生指示藥品", "許可證種類": "製　劑"},
    }
    edges = [{"source": n, "attributes": attrs[n].copy()} for n in (36, 36, 37, 37)]
    edges.append(
        {
            "source": 39,
            "attributes": {
                "insert_urls": [panel.earlier.url],
                "box_urls": [d.url for d in panel.documents[1:]],
            },
        }
    )
    for i, (code, name, description) in enumerate(
        [
            ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", ""),
            ("1212001813", "DL-METHYLEPHEDRINE HCL", ""),
            ("2820000450", "CAFFEINE ANHYDROUS", "Anhydrous Caffeine"),
            ("9200004404", "POWDERED GLYCYRRHIZA", ""),
            ("5610000107", "CINNAMON BARK POWDER ( EQ TO POWDERED CINNAMON BARK )", ""),
            ("5610000401", "GINGER POWDER", "Powdered Ginger"),
        ]
    ):
        edges.append(
            {
                "source": 43,
                "row": i,
                "attributes": {
                    "成分代碼": code,
                    "成分名稱": name,
                    "含量描述": description,
                    "含量": f"{Decimal(panel.unit_mg[code]):.6f}",
                    "含量單位": "MG",
                    "處方標示": "Each Tablet contains:",
                },
            }
        )
    exports = next(
        e for e in book.product_checks.exports if e["37"].startswith("5bf6ae1b")
    )
    record = {
        "permit": TABLETS,
        "edges": edges,
        "formula_exports": exports,
        "edges_truncated": False,
        "facts": [],
        "facts_truncated": False,
    }
    assert old.resolve(record)["mapping"] == "incomplete"
    product = book.resolve(record)
    check = product["botanical_check"]
    assert check["site_role_stop"] == "inconsistent_process_field"
    assert check["conversion_stop"] == "nonadditive_columns"
    assert check["nonadditive_codes"] == ["2820000450", "5610000107", "5610000401"]
    assert (
        check["unit_mg"]["2820000450"] == "8.33"
        and check["daily_mg"]["2820000450"] == "75"
    )
    assert (
        set(product["mechanisms"])
        == {q["query"] for q in product["interaction_queries"]}
        == {"acetaminophen", "dl-methylephedrine", "caffeine"}
    )
    assert not product["us_references"]
    for material in product["materials"].values():
        assert material["ddi_status"] == "not_assessed"
        assert material["molecular_identity"] is material["pure_ingredient_mg"] is None
    other = {**product, "materials": book.botanicals[GRANULES].materials()}
    compared = compare_profiles(product, other)
    assert {
        x["name"] for x in compared["materials"] if x["same_registered_material"]
    } == {"powdered glycyrrhiza", "powdered cinnamon bark"}
    assert all(x["same_molecular_composition"] is None for x in compared["materials"])
    for idx, key, value in [
        (0, "異動日期", ""),
        (1, "製程", "二級包裝廠"),
        (4, "box_urls", []),
        (-1, "處方標示", "Each gram contains:"),
        (-2, "含量", "200"),
        (-3, "成分名稱", "Glycyrrhizic acid"),
    ]:
        changed = deepcopy(record)
        changed["edges"][idx]["attributes"][key] = value
        result = book.resolve(changed)
        assert result["formulation_stop"] == "botanical_version"
        assert not result["interaction_queries"] and "materials" not in result
    batch.botanicals[TABLETS].attachment = None
    with pytest.raises(ValueError, match="botanical evidence"):
        old.extend(batch, digest)


def test_mixtures_require_same_dimension_spelling_and_extract_ratio():
    from copy import deepcopy
    from decimal import Decimal

    from pharmacy_mcp.domain.models.tw_mixture import ANTICOL, CHINTENG, YULUAN
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214t")
    book, _ = load_profiles("20261214u")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214u.json")
    )
    assert before.extend(batch, digest) == book
    exports = next(
        e for e in book.product_checks.exports if e["37"].startswith("5bf6ae1b")
    )
    cases = {
        "衛署藥製字第032102號": (
            {
                36: {
                    "中文品名": "克傷風感冒液",
                    "劑型": "液劑",
                    "有效日期": "2027/05/25",
                    "異動日期": "2022/07/07",
                    "舊證字號": "",
                    "英文品名": "ANTICOL LIQUID",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
                37: {
                    "中文品名": "克傷風感冒液",
                    "劑型": "液劑",
                    "英文品名": "ANTICOL LIQUID",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "許可證種類": "製\u3000劑",
                },
            },
            [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", ""),
                ("0400000810", "CHLORPHENIRAMINE MALEATE", ""),
                ("2820000450", "CAFFEINE ANHYDROUS", ""),
                ("5610000101", "CINNAMON EXTRACT", ""),
                ("9200004412", "GLYCYRRHIZA RADIX EXTRACT", ""),
            ],
            "EACH ML CONTAINS:",
        ),
        "衛署藥製字第045968號": (
            {
                36: {
                    "中文品名": "三支雨傘友露安克感熱飲顆粒",
                    "劑型": "內服顆粒劑",
                    "有效日期": "2028/12/04",
                    "異動日期": "2023/08/23",
                    "舊證字號": "",
                    "英文品名": "YuLuAn COLD, COUGH & FLU RELIEF HOT REMEDY GRANULES",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
                37: {
                    "中文品名": "三支雨傘友露安克感熱飲顆粒",
                    "劑型": "內服顆粒劑",
                    "英文品名": "YuLuAn COLD, COUGH & FLU RELIEF HOT REMEDY GRANULES",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "許可證種類": "製\u3000劑",
                },
            },
            [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", ""),
                ("9200004410", "GLYCYRRHIZA RADIX", ""),
                ("1212003611", "EPHEDRA HERBA EXTRACT", ""),
                ("4800002400", "NOSCAPINE", ""),
                ("0400000810", "CHLORPHENIRAMINE MALEATE", ""),
                ("2820000450", "CAFFEINE ANHYDROUS", ""),
                ("9200032102", "PUERARIAE RADIX EXTRACT", ""),
                ("9200036101", "ZIZYPHI FRUCTUS EXTRACT", ""),
                ("9200028110", "PAEONIAE RADIX", ""),
                ("5610000103", "CINNAMON POWDER (CINNAMON CORTEX POWDER)", ""),
                ("9200015013", "ZINGIBERIS RHIZOMA EXTRACT", ""),
            ],
            "EACH GM CONTAINS：",
        ),
        "衛署藥製字第048194號": (
            {
                36: {
                    "中文品名": '"井田" 複方感冒顆粒熱飲',
                    "劑型": "內服顆粒劑",
                    "有效日期": "2031/09/01",
                    "異動日期": "2026/04/14",
                    "舊證字號": "",
                    "英文品名": 'Anti Cold & Flu Hot Remedy Granules "Chinteng"',
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
                37: {
                    "中文品名": '"井田" 複方感冒顆粒熱飲',
                    "劑型": "內服顆粒劑",
                    "英文品名": 'Anti Cold & Flu Hot Remedy Granules "Chinteng"',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "許可證種類": "製\u3000劑",
                },
            },
            [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", ""),
                ("1212003611", "EPHEDRA HERBA EXTRACT", "(3.75:1)"),
                ("9200028110", "PAEONIAE RADIX", ""),
                ("5610009110", "CINNAMOMI CORTEX", ""),
                ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)", ""),
                ("4800002410", "NOSCAPINE HCL", "(eq. to NOSCAPINE 2.67MG)"),
                ("9200004415", "GLYCYRRHIZAE RADIX", ""),
                ("0400000810", "CHLORPHENIRAMINE MALEATE", ""),
                ("2820000450", "CAFFEINE ANHYDROUS", ""),
                ("9200032100", "PUERARIAE RADIX", "(5:1)"),
                ("9200095200", "ZIZYPHI FRUCTUS", "(5:1)"),
                ("9200015013", "ZINGIBERIS RHIZOMA EXTRACT", "(5:1)"),
            ],
            "Each gm contains:",
        ),
    }
    for permit, (anchors, items, mark) in cases.items():
        mixture = book.mixtures[permit]
        edges = [{"source": n, "attributes": attrs} for n, attrs in anchors.items()]
        edges.append(
            {
                "source": 39,
                "attributes": {
                    "insert_urls": [
                        d.url for d in mixture.documents if d.role == "insert"
                    ],
                    "box_urls": [
                        d.url for d in mixture.documents if d.role != "insert"
                    ],
                },
            }
        )
        for i, (code, name, desc) in enumerate(items):
            edges.append(
                {
                    "source": 43,
                    "row": i,
                    "attributes": {
                        "成分代碼": code,
                        "成分名稱": name,
                        "處方標示": mark,
                        "含量描述": desc,
                        "含量": f"{Decimal(mixture.label_mg[code]):.6f}",
                        "含量單位": "ML" if code == "5610000101" else "MG",
                    },
                }
            )
        record = {
            "permit": permit,
            "edges": edges,
            "formula_exports": exports,
            "facts": [],
            "facts_truncated": False,
            "edges_truncated": False,
        }
        assert before.resolve(record)["mapping"] == "incomplete"
        product = book.resolve(record)
        if permit == CHINTENG:
            assert product["mapping"] == "mapped"
            assert product["mixture_check"]["declared_noscapine_mg"] == "2.67"
            assert product["mixture_check"]["label_mg"]["4800002410"] == "3.02"
            assert len(product["materials"]) == 7
            assert (
                product["materials"]["ephedra herba extract"]["extract_ratio"]
                == "3.75:1"
            )
            assert all(
                x["ddi_status"] == "not_assessed" and x["pure_ingredient_mg"] is None
                for x in product["materials"].values()
            )
            assert sorted(q["query"] for q in product["interaction_queries"]) == [
                "acetaminophen",
                "caffeine",
                "chlorpheniramine",
                "ethenzamide",
                "noscapine",
            ]
        else:
            assert (
                product["formulation_stop"]
                == {ANTICOL: "unit_conflict", YULUAN: "herb_spelling"}[permit]
            )
            assert not product["interaction_queries"] and "materials" not in product
        altered = deepcopy(record)
        altered["edges"][2]["attributes"]["box_urls"].clear()
        assert book.resolve(altered)["formulation_stop"] == "mixture_version"
        for key, value in [
            ("含量描述", "(3:1)"),
            ("含量單位", "G"),
            ("成分名稱", "other"),
        ]:
            changed = deepcopy(record)
            changed["edges"][4]["attributes"][key] = value
            result = book.resolve(changed)
            assert result["formulation_stop"] == "mixture_version"
            assert not result["mechanisms"] and not result["interaction_queries"]
    for permit in (ANTICOL, YULUAN):
        invalid = batch.model_copy(deep=True)
        invalid.mixtures[permit].stop = None
        with pytest.raises(ValueError, match="mixture evidence"):
            before.extend(invalid, digest)
    batch.mixtures[CHINTENG].herbs["1212003611"].ratio = "5:1"
    with pytest.raises(ValueError, match="mixture evidence"):
        before.extend(batch, digest)


def test_extract_inputs_do_not_add_to_sachet_or_authorize_a_daily_conversion():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_mixture import KAZERYU, NETSURYU
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch, compare_profiles
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214u")
    book, _ = load_profiles("20261214v")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214v.json")
    )
    assert before.extend(batch, digest) == book
    exports = next(
        e for e in book.product_checks.exports if e["37"].startswith("5bf6ae1b")
    )
    cases = {
        "衛署藥輸字第025057號": (
            {
                36: {
                    "中文品名": "熱龍漢方綜合感冒顆粒",
                    "劑型": "顆粒劑",
                    "有效日期": "2029/07/23",
                    "異動日期": "2025/02/10",
                    "舊證字號": "",
                    "英文品名": "NETSURYU GRANULE",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
                37: {
                    "中文品名": "熱龍漢方綜合感冒顆粒",
                    "劑型": "顆粒劑",
                    "英文品名": "NETSURYU GRANULE",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "許可證種類": "製\u3000劑",
                },
            },
            [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "100.000000", "MG"),
                ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)", "166.670000", "MG"),
                ("0400000810", "CHLORPHENIRAMINE MALEATE", "2.330000", "MG"),
                ("4800002400", "NOSCAPINE", "10.000000", "MG"),
                ("2820000450", "CAFFEINE ANHYDROUS", "33.330000", "MG"),
                ("9200033901", "KAKKONTOO EXTRACT", "500.000000", "MG"),
                ("9200032110", "PUERARIA ROOT", "0.800000", "GM"),
                ("5610000109", "CINNAMON BARK", "0.300000", "GM"),
                ("5610000400", "GINGER", "0.100000", "GM"),
                ("1212003620", "EPHEDRAE HERBA", "0.400000", "GM"),
                ("9200004400", "GLYCYRRHIZA (LIQUORICE)", "0.200000", "GM"),
                ("8412001502", "PEONY ROOT", "0.300000", "GM"),
                ("9200024810", "JUJUBE", "0.400000", "GM"),
            ],
            "EACH SACHET CONTAINS：",
        ),
        "衛署藥輸字第025415號": (
            {
                36: {
                    "中文品名": "風龍綜合感冒顆粒",
                    "劑型": "顆粒劑",
                    "有效日期": "2031/05/12",
                    "異動日期": "2026/09/21",
                    "舊證字號": "",
                    "英文品名": "Kazeryu DX Granule",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
                37: {
                    "中文品名": "風龍綜合感冒顆粒",
                    "劑型": "顆粒劑",
                    "英文品名": "Kazeryu DX Granule",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "許可證種類": "製\u3000劑",
                },
            },
            [
                ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)", "100.000000", "MG"),
                ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)", "150.000000", "MG"),
                ("0400000810", "CHLORPHENIRAMINE MALEATE", "2.330000", "MG"),
                ("4800003320", "TIPEPIDINE HIBENZATE", "20.000000", "MG"),
                ("2820000450", "CAFFEINE ANHYDROUS", "33.330000", "MG"),
                ("9200033901", "KAKKONTOO EXTRACT", "500.000000", "MG"),
                ("9200032110", "PUERARIA ROOT", "0.800000", "GM"),
                ("1212003620", "EPHEDRAE HERBA", "0.400000", "GM"),
                ("9200024810", "JUJUBE", "0.400000", "GM"),
                ("5610000109", "CINNAMON BARK", "0.300000", "GM"),
                ("8412001502", "PEONY ROOT", "0.300000", "GM"),
                ("9200004400", "GLYCYRRHIZA (LIQUORICE)", "0.200000", "GM"),
                ("5610000400", "GINGER", "0.100000", "GM"),
            ],
            "each sachet contains:",
        ),
    }
    products = {}
    for p, (anchors, items, mark) in cases.items():
        check = book.mixtures[p]
        edges = [{"source": n, "attributes": a} for n, a in anchors.items()]
        edges.append(
            {
                "source": 39,
                "attributes": {
                    "insert_urls": [check.documents[0].url],
                    "box_urls": [d.url for d in check.documents[1:]],
                },
            }
        )
        for i, (code, name, qty, unit) in enumerate(items):
            edges.append(
                {
                    "source": 43,
                    "row": i,
                    "attributes": {
                        "成分代碼": code,
                        "成分名稱": name,
                        "含量": qty,
                        "含量單位": unit,
                        "含量描述": "",
                        "處方標示": mark if unit == "MG" else "",
                    },
                }
            )
        record = {
            "permit": p,
            "edges": edges,
            "formula_exports": exports,
            "facts": [
                {
                    "origin": "label",
                    "kind": "indication",
                    "url": check.documents[0].url,
                    "document_sha256": check.prior_sha256,
                }
            ],
            "edges_truncated": False,
            "facts_truncated": False,
        }
        assert before.resolve(record)["mapping"] == "incomplete"
        products[p] = book.resolve(record)
        for attr, value in [
            ("含量", "800.000000"),
            ("含量單位", "MG"),
            ("處方標示", mark),
            ("成分代碼", "9200033901"),
        ]:
            changed = deepcopy(record)
            changed["edges"][9]["attributes"][attr] = value
            result = book.resolve(changed)
            assert result["formulation_stop"] == "mixture_version"
            assert not result["interaction_queries"] and not result["mechanisms"]
        record["facts"][0]["document_sha256"] = "0" * 64
        assert book.resolve(record)["formulation_stop"] == "mixture_version"
    product = products[NETSURYU]
    assert product["mapping"] == "mapped"
    panel = product["mixture_check"]
    assert panel["per_sachet_mg"]["2808600900"] == "166.67"
    assert panel["three_sachets_mg"]["2808600900"] == "500"
    assert panel["conversion_stop"] == "nonadditive_columns"
    materials = product["materials"]
    assert materials["kakkontoo extract"]["declared_mg"] == "500"
    children = [m for m in materials.values() if m["scope"] == "extract_input"]
    assert len(children) == 7 and materials["pueraria root"]["input_g"] == "0.8"
    assert all(
        m["parent_code"] == "9200033901"
        and not m["add_to_product_mass"]
        and m["ddi_status"] == "not_assessed"
        and m["pure_ingredient_mg"] is None
        for m in children
    )
    assert sorted(q["query"] for q in product["interaction_queries"]) == [
        "acetaminophen",
        "caffeine",
        "chlorpheniramine",
        "ethenzamide",
        "noscapine",
    ]
    held = products[KAZERYU]
    assert held["formulation_stop"] == "missing_sachet_panel"
    assert held["mixture_check"]["per_sachet_mg"] is None
    assert not held["mechanisms"] and not held["interaction_queries"]
    assert compare_profiles(product, held) == {"status": "insufficient_mapping"}
    for permit, key, value in [
        (KAZERYU, "stop", None),
        (NETSURYU, "nonadditive_codes", []),
    ]:
        altered = batch.model_copy(deep=True)
        setattr(altered.mixtures[permit], key, value)
        with pytest.raises(ValueError, match="mixture evidence"):
            before.extend(altered, digest)


def test_receptor_and_borneol_evidence_do_not_override_missing_identity():
    from pharmacy_mcp.domain.models.tw_mixture import CHISO, LONGCOSO
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214v")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214w.json")
    )
    new = old.extend(batch, digest)
    assert new == load_profiles("20261214w")[0]
    assert (
        old.caffeine_pet is None
        and new.ingredients["caffeine"] == old.ingredients["caffeine"]
    )
    assert new.mixtures[LONGCOSO].product_isomer is None
    assert new.mixtures[CHISO].label_mg["Moschus"] == "0.1"
    assert new.mixtures[LONGCOSO].stop == "stereochemistry"
    assert new.mixtures[CHISO].stop == "extra_label_ingredient"
    for p in (LONGCOSO, CHISO):
        assert not new.mixtures[p].materials()
        edited = batch.model_copy(deep=True)
        edited.mixtures[p].stop = None
        with pytest.raises(ValueError, match="mixture evidence"):
            old.extend(edited, digest)
    altered = batch.model_copy(deep=True)
    altered.caffeine_pet.studies[1].displacement_percent_range = (5, 44)
    with pytest.raises(ValueError, match="PET evidence"):
        old.extend(altered, digest)
    altered = batch.model_copy(deep=True)
    altered.caffeine_pet.studies[1].coffee_groups[0].n = 5
    with pytest.raises(ValueError, match="PET evidence"):
        old.extend(altered, digest)


def test_capsule_mixed_units_and_scoped_studies():
    from pharmacy_mcp.domain.models.tw_mixture import SUPERMON
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    old, version = load_profiles("20261214w")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214x.json")
    )
    new = old.extend(batch, version)
    assert "dl-methionine" not in old.ingredients
    assert new == load_profiles("20261214x")[0]
    mix = batch.mixtures[SUPERMON]
    assert mix.label_mcg == {"8811200300": "10"}
    assert new.ingredients["cyanocobalamin"].target is None
    bad = batch.model_copy(deep=True)
    bad.mixtures[SUPERMON].label_mg.update(bad.mixtures[SUPERMON].label_mcg)
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.entries["dl-methionine"].ingredient.active_entity = "l-methionine"
    with pytest.raises(ValueError, match="capsule scope"):
        old.extend(bad, version)
    record = {
        "permit": "衛署藥製字第001343號",
        "edges": [
            {
                "source": 36,
                "row": 64841,
                "attributes": {
                    "中文品名": "〝漁人〞補力蒙膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2030/05/24",
                    "申請商名稱": "漁人製藥股份有限公司",
                    "申請商統一編號": "83648834",
                    "異動日期": "2025/01/17",
                    "發證日期": "1972/07/14",
                    "舊證字號": "",
                    "英文品名": 'SUPERMON CAPSULES "F.M."',
                    "製程": "",
                    "製造商名稱": "臺灣派頓化學製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 25108,
                "attributes": {
                    "中文品名": "〝漁人〞補力蒙膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "漁人製藥股份有限公司",
                    "申請商統一編號": "83648834",
                    "異動日期": "2025/01/17",
                    "發證日期": "1972/07/14",
                    "英文品名": 'SUPERMON CAPSULES "F.M."',
                    "藥品類別": "須由醫師處方使用",
                    "製程": "",
                    "製造商名稱": "臺灣派頓化學製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 1508,
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/8df33fea-9635-44ed-8ce3-69d0c22b06f1_3?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_7e01bd1a-ef81-4f8e-bb8c-cc0c9fe4e8cd?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 80296,
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "20",
                    "成分代碼": "6808001300",
                    "成分名稱": "METHYLTESTOSTERONE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80297,
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "20",
                    "成分代碼": "8810100900",
                    "成分名稱": "THIAMINE HYDROCHLORIDE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80298,
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "2",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80299,
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "2",
                    "成分代碼": "8810600300",
                    "成分名稱": "PYRIDOXINE HCL",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80300,
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "20",
                    "成分代碼": "8810000300",
                    "成分名稱": "NIACINAMIDE (NICOTINAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80301,
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "200",
                    "成分代碼": "4020101503",
                    "成分名稱": "METHIONINE DL-",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80302,
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "30",
                    "成分代碼": "2820000400",
                    "成分名稱": "CAFFEINE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80303,
                "attributes": {
                    "含量": "50.000000",
                    "含量單位": "MG",
                    "含量描述": "50",
                    "成分代碼": "9200000900",
                    "成分名稱": "TAURINE (EQ TO 2-AMINOETHANE SULFONIC ACID)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 80304,
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MCG",
                    "含量描述": "10",
                    "成分代碼": "8811200300",
                    "成分名稱": "CYANOCOBALAMIN (VIT B12)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
    }
    assert old.resolve(record)["mapping"] == "incomplete"
    assert len(new.resolve(record)["mechanisms"]) == 9
    assert (
        new.resolve({**record, "permit": "衛署藥製字第999999號"})["mapping"]
        == "incomplete"
    )
    for key, value in [
        ("含量單位", "MG"),
        ("含量", "0.010000"),
        ("處方標示", "EACH TABLET CONTAINS:"),
    ]:
        changed = json.loads(json.dumps(record))
        (target,) = [
            e["attributes"]
            for e in changed["edges"]
            if e["attributes"].get("成分代碼") == "8811200300"
        ]
        target[key] = value
        product = new.resolve(changed)
        assert product["formulation_stop"] == "mixture_version"
        assert not product["mechanisms"] and not product["interaction_queries"]


def test_granule_panel_and_form_comparison_are_permit_specific():
    from pharmacy_mcp.domain.models.tw_mixture import ETHYLCARBONATE, YCOLE
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    old, version = load_profiles("20261214x")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214y.json")
    )
    new = old.extend(batch, version)
    assert ETHYLCARBONATE not in old.ingredients
    assert new == load_profiles("20261214y")[0]
    for key, value in [
        ("prodrug", True),
        ("active_entity", "quinine"),
        ("target", "A1"),
    ]:
        bad = batch.model_copy(deep=True)
        setattr(bad.entries[ETHYLCARBONATE].ingredient, key, value)
        with pytest.raises(ValueError, match="form comparison"):
            old.extend(bad, version)
    for permit, field, value in [
        ("內衛成製字第000141號", "stop", None),
        ("衛署藥製字第010648號", "registry", []),
        ("內衛藥製字第010317號", "stop", None),
        ("衛部藥輸字第028248號", "printed_basis", "per_pack"),
        ("衛部藥輸字第028248號", "nonadditive_codes", []),
        ("衛部藥輸字第028248號", "attachments", []),
    ]:
        bad = batch.model_copy(deep=True)
        setattr(bad.mixtures[permit], field, value)
        with pytest.raises(ValueError, match="mixture evidence"):
            old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures[YCOLE].panels[0].printed_mg = "0.15"
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    record = {
        "permit": "內衛藥製字第000050號",
        "edges": [
            {
                "source": 36,
                "row": 63435,
                "attributes": {
                    "中文品名": "益風顆粒",
                    "劑型": "內服顆粒劑",
                    "有效日期": "2029/06/30",
                    "申請商名稱": "永信藥品工業股份有限公司",
                    "申請商統一編號": "56065601",
                    "異動日期": "2024/01/02",
                    "發證日期": "1969/05/30",
                    "舊證字號": "",
                    "英文品名": "YCOLE GRANULES",
                    "製程": "",
                    "製造商名稱": "永信藥品工業股份有限公司台中幼獅廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 22771,
                "attributes": {
                    "中文品名": "益風顆粒",
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "永信藥品工業股份有限公司",
                    "申請商統一編號": "56065601",
                    "異動日期": "2024/01/02",
                    "發證日期": "1969/05/30",
                    "英文品名": "YCOLE GRANULES",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "永信藥品工業股份有限公司台中幼獅廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 990,
                "attributes": {
                    "box_urls": [],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_13a0cf7b-b255-4e50-a822-f41069ef1508?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 29708,
                "attributes": {
                    "含量": "150.000000",
                    "含量單位": "MG",
                    "含量描述": "150",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29709,
                "attributes": {
                    "含量": "40.000000",
                    "含量單位": "MG",
                    "含量描述": "40",
                    "成分代碼": "0820000620",
                    "成分名稱": "QUININE ETHYLCARBONATE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29710,
                "attributes": {
                    "含量": "3.000000",
                    "含量單位": "MG",
                    "含量描述": "3",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29711,
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "2",
                    "成分代碼": "2820000400",
                    "成分名稱": "CAFFEINE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29712,
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "8",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29713,
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "1",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 29714,
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "2",
                    "成分代碼": "8810101001",
                    "成分名稱": "THIAMINE MONONITRATE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
    }
    assert old.resolve(record)["mapping"] == "incomplete"
    good = new.resolve(record)
    assert good["mapping"] == "mapped" and len(good["mechanisms"]) == 7
    form = good["mechanisms"][ETHYLCARBONATE]
    assert (
        form["active_entity"] == ETHYLCARBONATE
        and form["target"] is form["prodrug"] is None
    )
    assert form["experimental_evidence"]["studies"][0]["pmid"] == "3358888"
    assert (
        new.resolve({**record, "permit": "內衛藥製字第999999號"})["mapping"]
        == "incomplete"
    )
    for key, value in [
        ("含量單位", "MCG"),
        ("含量", "39"),
        ("成分名稱", "QUININE"),
        ("處方標示", "EACH TABLET CONTAINS:"),
        ("document_sha256", "0" * 64),
    ]:
        changed = json.loads(json.dumps(record))
        if key == "document_sha256":
            changed["facts"] = [
                {
                    "origin": "label",
                    "kind": "indication",
                    "url": batch.mixtures[YCOLE].documents[0].url,
                    key: value,
                }
            ]
        else:
            (target,) = [
                e["attributes"]
                for e in changed["edges"]
                if e["attributes"].get("成分代碼") == "0820000620"
            ]
            target[key] = value
        result = new.resolve(changed)
        assert result["formulation_stop"] == "mixture_version"
        assert not result["mechanisms"] and not result["interaction_queries"]


def test_edition_checks_keep_salt_mass_and_unresolved_product_differences():
    from pharmacy_mcp.domain.models.tw_mixture import GRIPPETIN, TEIRIA, VIKEN
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles
    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    old, version = load_profiles("20261214y")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214z.json")
    )
    new = old.extend(batch, version)
    assert new == load_profiles("20261214z")[0]
    for p in (GRIPPETIN, VIKEN, "衛署藥製字第035004號"):
        bad = batch.model_copy(deep=True)
        bad.mixtures[p].stop = None
        with pytest.raises(ValueError, match="mixture evidence"):
            old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures[VIKEN].prior_at = bad.mixtures[VIKEN].documents[0].rechecked_at
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures[GRIPPETIN].printings.reverse()
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures["衛署藥製字第035004號"].printings[0].potency = None
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures[TEIRIA].printings[1].amounts["Aspirin Aluminum"] = "60"
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures[TEIRIA].salt_sources.clear()
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    record = {
        "permit": "衛署藥製字第032024號",
        "edges": [
            {
                "source": 36,
                "row": 62473,
                "attributes": {
                    "中文品名": "替你痛顆粒",
                    "劑型": "內服顆粒劑",
                    "有效日期": "2029/12/23",
                    "申請商名稱": "五洲製藥股份有限公司",
                    "申請商統一編號": "18560031",
                    "異動日期": "2024/10/08",
                    "發證日期": "1989/12/23",
                    "舊證字號": "",
                    "英文品名": "TEIRIA GRANULE",
                    "製程": "",
                    "製造商名稱": "五洲製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 13722,
                "attributes": {
                    "中文品名": "替你痛顆粒",
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "五洲製藥股份有限公司",
                    "申請商統一編號": "18560031",
                    "異動日期": "2024/10/08",
                    "發證日期": "1989/12/23",
                    "英文品名": "TEIRIA GRANULE",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "五洲製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 18566,
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/9723c65b-b9ef-409a-842f-26c8efcebbb3_2?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_94009a2c-77f2-47d4-8928-e751924c8b60?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 26237,
                "attributes": {
                    "含量": "600.000000",
                    "含量單位": "MG",
                    "含量描述": "600",
                    "成分代碼": "2808600200",
                    "成分名稱": "ALUMINUM BIS(ACETYLSALICYLATE)(ALUMINUM ACETYLSALICYLA",
                    "處方標示": "EACH PACKAGE (1.4GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26238,
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "200",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH PACKAGE (1.4GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26239,
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "100",
                    "成分代碼": "2824000300",
                    "成分名稱": "BROMISOVALUM ( EQ TO BROMOVALERYLUREA) ( EQ TO BROMVALETONE)",
                    "處方標示": "EACH PACKAGE (1.4GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26240,
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "30",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH PACKAGE (1.4GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26241,
                "attributes": {
                    "含量": "250.000000",
                    "含量單位": "MG",
                    "含量描述": "250",
                    "成分代碼": "5604000202",
                    "成分名稱": "ALUMINUM HYDROXIDE DRIED GEL",
                    "處方標示": "EACH PACKAGE (1.4GM) CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
    }
    assert old.resolve(record)["mapping"] == "incomplete"
    result = new.resolve(record)
    assert result["mapping"] == "mapped"
    assert {x["query"] for x in result["interaction_queries"]} == {
        "acetaminophen",
        "caffeine",
        "bromovalerylurea",
    }
    salt = result["materials"]["aspirin aluminum"]
    gel = result["materials"]["dried aluminum hydroxide gel"]
    assert salt["salt_mg"] == "600" and salt["aspirin_equivalent_mg"] is None
    assert gel["declared_mg"] == "250" and gel["pure_ingredient_mg"] is None
    assert (
        new.resolve({**record, "permit": "衛署藥製字第999999號"})["mapping"]
        == "incomplete"
    )
    for key, value in [
        ("含量", "25"),
        ("含量單位", "GM"),
        ("成分名稱", "ALUMINUM HYDROXIDE"),
        ("處方標示", "EACH GM CONTAINS:"),
        ("box_urls", []),
    ]:
        changed = json.loads(json.dumps(record))
        (target,) = [
            e["attributes"]
            for e in changed["edges"]
            if (
                e["source"] == 39
                if key == "box_urls"
                else e["attributes"].get("成分代碼") == "5604000202"
            )
        ]
        target[key] = value
        rejected = new.resolve(changed)
        assert rejected["formulation_stop"] == "mixture_version"
        assert (
            not rejected["mechanisms"]
            and not rejected["interaction_queries"]
            and not rejected.get("materials")
        )


def test_shared_flavor_evidence_does_not_authorize_pooled_or_mislabeled_rows():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_mixture import (
        CHEN_TA,
        SAUHONRO,
        SOURIREE,
        SUFENG,
    )
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214z")
    book, _ = load_profiles()
    mix = book.mixtures[SUFENG]
    data = {
        "permit": "衛部藥製字第060432號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 52126,
                "attributes": {
                    "中文品名": '"長安"速風中樂液',
                    "劑型": "內服液劑",
                    "有效日期": "2030/11/16",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2025/08/05",
                    "發證日期": "2020/02/07",
                    "舊證字號": "01041483",
                    "英文品名": 'Sufeng Solution "C.A."',
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 22494,
                "attributes": {
                    "中文品名": '"長安"速風中樂液',
                    "劑型": "內服液劑",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2025/08/05",
                    "發證日期": "2020/02/07",
                    "英文品名": 'Sufeng Solution "C.A."',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
        ],
    }
    data["edges"].append(
        {
            "source": 39,
            "row": 29142,
            "attributes": {
                "insert_urls": [d.url for d in mix.documents[:6]],
                "box_urls": [d.url for d in mix.documents[6:]],
            },
        }
    )
    recipe = [
        {
            "含量": "15.000000",
            "含量單位": "MG",
            "含量描述": "",
            "成分代碼": "2808000100",
            "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
            "處方標示": "Each ml contains: (桂皮口味)",
        },
        {
            "含量": "0.100000",
            "含量單位": "MG",
            "含量描述": "",
            "成分代碼": "0400000810",
            "成分名稱": "CHLORPHENIRAMINE MALEATE",
            "處方標示": "Each ml contains: (桂皮口味)",
        },
        {
            "含量": "1.670000",
            "含量單位": "MG",
            "含量描述": "",
            "成分代碼": "2820000450",
            "成分名稱": "CAFFEINE ANHYDROUS",
            "處方標示": "Each ml contains: (桂皮口味)",
        },
        {
            "含量": "0.010000",
            "含量單位": "ML",
            "含量描述": "",
            "成分代碼": "5610000171",
            "成分名稱": "CASSIA LIQUID EXTRACT",
            "處方標示": "Each ml contains: (桂皮口味)",
        },
    ]
    for i, flavor in enumerate(("桂皮", "梅子", "草莓", "香蕉", "菠蘿", "葡萄")):
        for j, row in enumerate(recipe):
            data["edges"].append(
                {
                    "source": 43,
                    "row": 64501 + i * 4 + j,
                    "attributes": {
                        **row,
                        "處方標示": f"Each ml contains: ({flavor}口味)",
                    },
                }
            )
    assert before.resolve(data)["mapping"] == "incomplete"
    out = book.resolve(data)
    assert out["mapping"] == "mapped"
    assert [len(group) for group in out["variant_rows"].values()] == [4] * 6
    assert len(out["interaction_queries"]) == 3
    extract = out["materials"]["cassia liquid extract"]
    assert extract["mass_mg"] is None and extract["declared_ml"] == "0.01"
    assert extract["ddi_status"] == "not_assessed"
    for field, value in [
        ("含量單位", "MG"),
        ("處方標示", recipe[0]["處方標示"]),
        ("含量", "0.100000"),
    ]:
        changed = deepcopy(data)
        changed["edges"][-1]["attributes"][field] = value
        assert book.resolve(changed)["formulation_stop"] == "mixture_version"
        assert not book.resolve(changed)["interaction_queries"]
    data["edges"][2]["attributes"]["box_urls"].pop()
    assert book.resolve(data)["formulation_stop"] == "mixture_version"
    for permit, field, value in [
        (SUFENG, "flavors", mix.flavors[::-1]),
        (CHEN_TA, "printed_permit", CHEN_TA),
        (CHEN_TA, "prior_stop", None),
        (SAUHONRO, "stop", None),
        (SOURIREE, "glucuronic_acid", ["excipient"] * 3),
    ]:
        assert not book.mixtures[permit].model_copy(update={field: value}).bound(permit)


def test_common_strength_requires_every_panel_without_assigning_rows():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_mixture import FONANLIN, TSZ_TUNG
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, _ = load_profiles("20261214aa")
    book, _ = load_profiles()
    mix = book.mixtures[TSZ_TUNG]
    data = {
        "permit": "衛署藥製字第033026號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 53301,
                "attributes": {
                    "中文品名": "賜通感冒液",
                    "劑型": "內服液劑",
                    "有效日期": "2030/09/15",
                    "申請商名稱": "台灣陽生製藥工業股份有限公司",
                    "申請商統一編號": "90250035",
                    "異動日期": "2025/10/27",
                    "發證日期": "1990/09/15",
                    "舊證字號": "",
                    "英文品名": "Tsz Tung Cold Solution",
                    "製程": "",
                    "製造商名稱": "台灣陽生製藥工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 16345,
                "attributes": {
                    "中文品名": "賜通感冒液",
                    "劑型": "內服液劑",
                    "申請商名稱": "台灣陽生製藥工業股份有限公司",
                    "申請商統一編號": "90250035",
                    "異動日期": "2025/10/27",
                    "發證日期": "1990/09/15",
                    "英文品名": "Tsz Tung Cold Solution",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "台灣陽生製藥工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
        ],
    }
    data["edges"].append(
        {
            "source": 39,
            "row": 24116,
            "attributes": {
                "insert_urls": [d.url for d in mix.documents[:3]],
                "box_urls": [d.url for d in mix.documents[3:]],
            },
        }
    )
    recipe = [
        {
            "含量": "10.000000",
            "含量單位": "MG",
            "含量描述": "10",
            "成分代碼": "2808000100",
            "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
            "處方標示": "EACH ML CONTAINS:",
        },
        {
            "含量": "0.333000",
            "含量單位": "MG",
            "含量描述": "0.333",
            "成分代碼": "1212001813",
            "成分名稱": "DL-METHYLEPHEDRINE HCL",
            "處方標示": "EACH ML CONTAINS:",
        },
        {
            "含量": "0.333000",
            "含量單位": "MG",
            "含量描述": "0.333",
            "成分代碼": "4800000510",
            "成分名稱": "CARBETAPENTANE CITRATE (eq to Pentoxyverine Citrate)",
            "處方標示": "EACH ML CONTAINS:",
        },
        {
            "含量": "0.083000",
            "含量單位": "MG",
            "含量描述": "0.083",
            "成分代碼": "0400000810",
            "成分名稱": "CHLORPHENIRAMINE MALEATE",
            "處方標示": "EACH ML CONTAINS:",
        },
        {
            "含量": "0.833000",
            "含量單位": "MG",
            "含量描述": "0.833",
            "成分代碼": "2820000450",
            "成分名稱": "CAFFEINE ANHYDROUS",
            "處方標示": "EACH ML CONTAINS:",
        },
    ]
    for i, row in enumerate(recipe * 2):
        data["edges"].append({"source": 43, "row": 66981 + i, "attributes": row.copy()})
    assert before.resolve(data)["formulation_stop"] == "repeated_rows"
    out = book.resolve(data)
    assert out["mapping"] == "mapped"
    assert out["prior_printing_stop"]["reason"] == "repeated_rows"
    assert len(out["components"]) == 10 and len(out["interaction_queries"]) == 5
    assert (
        out["mixture_check"]["row_assignment"] == "unknown"
        and "variant_rows" not in out
    )
    for field, value in [
        ("含量", "1.666000"),
        ("含量單位", "ML"),
        ("處方標示", "草莓味"),
    ]:
        changed = deepcopy(data)
        changed["edges"][-1]["attributes"][field] = value
        assert book.resolve(changed)["formulation_stop"] == "mixture_version"
        assert not book.resolve(changed)["interaction_queries"]
    changed = deepcopy(data)
    changed["edges"][-1]["row"] = changed["edges"][-6]["row"]
    assert book.resolve(changed)["formulation_stop"] == "mixture_version"
    data["edges"][2]["attributes"]["box_urls"].pop()
    assert book.resolve(data)["formulation_stop"] == "mixture_version"
    assert not mix.model_copy(update={"box_flavors": ["草莓"] * 8}).bound(TSZ_TUNG)
    unclear = book.mixtures[FONANLIN]
    for updates in (
        {"stop": None},
        {"unclear_indices": [0]},
        {"scope": "shared_active_composition"},
    ):
        assert not unclear.model_copy(update=updates).bound(FONANLIN)


def test_single_flavor_and_incomplete_panel_sets_cannot_unlock_shared_actives():
    from pharmacy_mcp.domain.models.tw_mixture import SUTUNANHOW, WUNZUCUN
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ab")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ac.json")
    )
    new = old.extend(batch, version)
    assert new == load_profiles("20261214ac")[0]
    assert new.mixtures[WUNZUCUN].row_assignment == "unknown"
    assert new.mixtures[SUTUNANHOW].stop == "single_flavor_only"
    for permit, field, change in [
        (SUTUNANHOW, "stop", None),
        (SUTUNANHOW, "scope", "shared_active_composition"),
        (WUNZUCUN, "box_flavors", ["玉桂"] * 8),
        (WUNZUCUN, "documents", batch.mixtures[WUNZUCUN].documents[:-1]),
        (
            WUNZUCUN,
            "registered_mg",
            {**batch.mixtures[WUNZUCUN].registered_mg, "2820000450": "3.30"},
        ),
    ]:
        bad = batch.model_copy(deep=True)
        setattr(bad.mixtures[permit], field, change)
        with pytest.raises(ValueError, match="mixture evidence"):
            old.extend(bad, version)


def test_tannate_registry_link_does_not_transfer_dose_or_interactions():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ac")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ad.json")
    )
    book = old.extend(batch, version)
    assert book == load_profiles("20261214ad")[0]
    data = {
        "permit": "衛署藥製字第019401號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 58433,
                "attributes": {
                    "中文品名": "咳熱愛兒康顆粒",
                    "劑型": "內服顆粒劑",
                    "有效日期": "2029/05/25",
                    "申請商名稱": "明通化學製藥股份有限公司第二廠",
                    "申請商統一編號": "51390804",
                    "異動日期": "2024/01/22",
                    "發證日期": "1979/11/15",
                    "舊證字號": "12014444",
                    "英文品名": "ANTICOLD AIZICON GRANULES",
                    "製程": "",
                    "製造商名稱": "明通化學製藥股份有限公司第二廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 18538,
                "attributes": {
                    "中文品名": "咳熱愛兒康顆粒",
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "明通化學製藥股份有限公司第二廠",
                    "申請商統一編號": "51390804",
                    "異動日期": "2024/01/22",
                    "發證日期": "1979/11/15",
                    "英文品名": "ANTICOLD AIZICON GRANULES",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "明通化學製藥股份有限公司第二廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 10504,
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/50fec160-0fb5-476a-8eb2-c17419edcc26_0?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_1db94b63-fbe8-4fd6-bba4-3343817a279e?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 57585,
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 57586,
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400001650",
                    "成分名稱": "DIPHENHYDRAMINE TANNATE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 57587,
                "attributes": {
                    "含量": "4.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8832000200",
                    "成分名稱": "HESPERIDIN (VIT P)",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 57588,
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
        ],
    }
    previous = old.resolve(data)
    assert previous["formulation_stop"] == "tannate"
    out = book.resolve(data)
    assert out["prior_product_check"] == previous["product_check"]
    assert out["mapping"] == "mapped"
    assert set(out["mechanisms"]) == {"acetaminophen", "caffeine"}
    assert {q["query"] for q in out["interaction_queries"]} == set(out["mechanisms"])
    salt = out["materials"]["diphenhydramine tannate"]
    assert salt["declared_mg"] == "8" and salt["free_base_mg"] is None
    assert salt["moiety_unii"] == "8GTS82S83M" and salt["product_unii"] is None
    assert out["materials"]["hesperidin"]["ddi_status"] == "not_assessed"
    assert out["mixture_check"]["hesperidin_study"]["pmid"] == "21068346"
    for idx, k, v in [
        (4, "成分名稱", "DIPHENHYDRAMINE HCL"),
        (5, "成分名稱", "HESPERIDINE"),
        (2, "box_urls", []),
    ]:
        changed = deepcopy(data)
        changed["edges"][idx]["attributes"][k] = v
        result = book.resolve(changed)
        assert result["mapping"] != "mapped" and not result["interaction_queries"]
    bad = batch.model_copy(deep=True)
    bad.mixtures[data["permit"]].hesperidin_study.finding = "product effect"
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures["衛署藥製字第055050號"].stop = None
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)


def test_per_ml_names_do_not_merge_extract_codes_or_free_lysine():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ad")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ae.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第041470號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 62604,
                "attributes": {
                    "中文品名": "補給液",
                    "劑型": "內服液劑",
                    "有效日期": "2029/04/25",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2024/06/12",
                    "發證日期": "1997/09/18",
                    "舊證字號": "",
                    "英文品名": "BUGEI SOLUTION",
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 2410,
                "attributes": {
                    "中文品名": "補給液",
                    "劑型": "內服液劑",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2024/06/12",
                    "發證日期": "1997/09/18",
                    "英文品名": "BUGEI SOLUTION",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 7840,
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/fb7a2595-76b9-43df-9bf6-3d0f3feb747c_0?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_92b069ec-1fd5-43ae-b656-4b055e73e4f0?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 34563,
                "attributes": {
                    "含量": "0.150000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810000300",
                    "成分名稱": "NIACINAMIDE (NICOTINAMIDE)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34564,
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000400",
                    "成分名稱": "CAFFEINE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34565,
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200000900",
                    "成分名稱": "TAURINE (EQ TO 2-AMINOETHANE SULFONIC ACID)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34566,
                "attributes": {
                    "含量": "0.050000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200004012",
                    "成分名稱": "GINSENG RADIX EXTRACT",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34567,
                "attributes": {
                    "含量": "0.020000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200024911",
                    "成分名稱": "CNIDIUM RHIZOMA EXTRACT",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34568,
                "attributes": {
                    "含量": "0.100000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810100900",
                    "成分名稱": "THIAMINE HYDROCHLORIDE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34569,
                "attributes": {
                    "含量": "0.020000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34570,
                "attributes": {
                    "含量": "0.010000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810600300",
                    "成分名稱": "PYRIDOXINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34571,
                "attributes": {
                    "含量": "0.100000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200017911",
                    "成分名稱": "ANGELICA RADIX EXTRACT",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34572,
                "attributes": {
                    "含量": "0.050000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8812300200",
                    "成分名稱": "PANTOTHENATE CALCIUM",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 34573,
                "attributes": {
                    "含量": "0.200000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4020101312",
                    "成分名稱": "LYSINE L- HCL ( EQ TO L-LYSINE HCL)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
        ],
    }
    assert old.resolve(data)["mapping"] == "incomplete"
    out = book.resolve(data)
    assert out["mapping"] == "mapped"
    assert len(out["components"]) == 11 and len(out["mechanisms"]) == 7
    herb = out["materials"]["cnidium rhizoma extract"]
    assert (herb["label_name"], herb["code"], herb["declared_mg"]) == (
        "Cnidii Rhizoma Extract",
        "9200024911",
        "0.02",
    )
    assert out["materials"]["l-lysine hydrochloride"]["pure_ingredient_mg"] is None
    assert {q["query"] for q in out["interaction_queries"]} == set(out["mechanisms"])
    for key, value in [
        ("成分代碼", "9200024950"),
        ("含量單位", "ML"),
        ("含量", "0.2"),
        ("處方標示", "EACH 100ML CONTAINS:"),
    ]:
        changed = deepcopy(data)
        row = next(
            e["attributes"]
            for e in changed["edges"]
            if e["attributes"].get("成分代碼") == "9200024911"
        )
        row[key] = value
        result = book.resolve(changed)
        assert result["mapping"] != "mapped" and not result["interaction_queries"]
    bad = batch.model_copy(deep=True)
    bad.mixtures[data["permit"]].printed_mg_per_ml[
        "9200024911"
    ].printed = "Cnidium Extract"
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)
    bad = batch.model_copy(deep=True)
    bad.mixtures["內衛藥製字第013446號"].stop = None
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(bad, version)


def test_printed_columns_never_assign_unmarked_rows_or_clinical_effects():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ae")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214af.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第055022號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 58680,
                "attributes": {
                    "中文品名": "舒冒日夜熱飲",
                    "劑型": "內服顆粒劑",
                    "有效日期": "2030/06/09",
                    "申請商名稱": "榮民製藥股份有限公司",
                    "申請商統一編號": "28059706",
                    "異動日期": "2025/04/18",
                    "發證日期": "2010/06/09",
                    "舊證字號": "",
                    "英文品名": "Cold-Out Day ＆ Night Granules",
                    "製程": "",
                    "製造商名稱": "榮民製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 7783,
                "attributes": {
                    "中文品名": "舒冒日夜熱飲",
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "榮民製藥股份有限公司",
                    "申請商統一編號": "28059706",
                    "異動日期": "2025/04/18",
                    "發證日期": "2010/06/09",
                    "英文品名": "Cold-Out Day ＆ Night Granules",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "榮民製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 27688,
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/38b21346-3cf7-432b-b2fc-de416e4f3201_3?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/38b21346-3cf7-432b-b2fc-de416e4f3201_5?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/38b21346-3cf7-432b-b2fc-de416e4f3201_6?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/38b21346-3cf7-432b-b2fc-de416e4f3201_9?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_654da9b4-14ea-4071-9c5e-f12ea3ff22a9?c=2",
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_fbdbb3e2-8f70-42a7-a895-090dbe7fc171?c=2",
                    ],
                },
            },
            {
                "source": 43,
                "row": 44117,
                "attributes": {
                    "含量": "40.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each g contains：",
                },
            },
            {
                "source": 43,
                "row": 44118,
                "attributes": {
                    "含量": "0.615000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002310",
                    "成分名稱": "PHENYLEPHRINE HCL",
                    "處方標示": "Each g contains：",
                },
            },
            {
                "source": 43,
                "row": 44119,
                "attributes": {
                    "含量": "40.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each g contains：",
                },
            },
            {
                "source": 43,
                "row": 44120,
                "attributes": {
                    "含量": "1.231000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400003010",
                    "成分名稱": "PHENIRAMINE MALEATE",
                    "處方標示": "Each g contains：",
                },
            },
            {
                "source": 43,
                "row": 44121,
                "attributes": {
                    "含量": "0.615000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002310",
                    "成分名稱": "PHENYLEPHRINE HCL",
                    "處方標示": "Each g contains：",
                },
            },
        ],
    }
    permit = data["permit"]
    assert "column_evidence" not in old.resolve(data)
    for part in (None, "day", "night"):
        v = book.resolve(data, portion=part)
        assert (
            v["mapping"] == "incomplete"
            and v["formulation_stop"] == "unresolved_day_night"
        )
        assert (
            not v["interaction_queries"] and not v["mechanisms"] and "portion" not in v
        )
        check = v["column_evidence"]
        assert check["common_mg"] == {
            "acetaminophen": "500",
            "phenylephrine HCl": "7.7",
        }
        assert check["night_only_mg"] == {"pheniramine maleate": "15.4"}
        assert not check["day_only_mg"] and not check["different_mg"]
        assert (
            check["identity"]["equivalent_mg"] is None
            and check["identity"]["moiety"] == "Pheniramine"
        )
        assert check["experimental"]["clinical_target"] is None
        assert check["experimental"]["studies"][0]["pmid"] == "10326962"
    for source, key in [
        (39, "box_urls"),
        (39, "insert_urls"),
        (37, "中文品名"),
        (43, "含量"),
    ]:
        changed = deepcopy(data)
        row = next(e["attributes"] for e in changed["edges"] if e["source"] == source)
        row[key] = [] if source == 39 else "changed"
        result = book.resolve(changed)
        assert "column_evidence" not in result and not result["interaction_queries"]
    bad = batch.model_copy(deep=True)
    bad.column_checks[permit].identity.moiety = "Chlorpheniramine"
    with pytest.raises(ValueError, match="printed columns"):
        old.extend(bad, version)
    raw = batch.model_dump(mode="json")
    raw["column_checks"]["衛署藥製字第057301號"]["identity"]["equivalent_mg"] = "120"
    with pytest.raises(ValueError, match="equivalent_mg"):
        MechanismBatch.model_validate(raw)


def test_cancelled_material_permits_support_only_the_named_salt():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214af")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ag.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第051525號",
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "edges_truncated": False,
        "facts_truncated": False,
        "facts": [],
        "edges": [
            {
                "source": 36,
                "row": 58665,
                "attributes": {
                    "中文品名": "“新喜”感平膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2029/08/27",
                    "申請商名稱": "新喜國際企業股份有限公司",
                    "申請商統一編號": "72175181",
                    "異動日期": "2024/04/22",
                    "發證日期": "2009/10/07",
                    "舊證字號": "",
                    "英文品名": "Caspin Capsules“N.C.P”",
                    "製程": "",
                    "製造商名稱": "新喜國際企業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 15622,
                "attributes": {
                    "中文品名": "“新喜”感平膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "新喜國際企業股份有限公司",
                    "申請商統一編號": "72175181",
                    "異動日期": "2024/04/22",
                    "發證日期": "2009/10/07",
                    "英文品名": "Caspin Capsules“N.C.P”",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "新喜國際企業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 2302,
                "attributes": {
                    "box_urls": [],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_37a63f84-2a18-423e-9192-0a4d7808f86c?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 35213,
                "attributes": {
                    "含量": "300.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808601400",
                    "成分名稱": "SALICYLAMIDE",
                    "處方標示": "Each Capsule contains:",
                },
            },
            {
                "source": 43,
                "row": 35214,
                "attributes": {
                    "含量": "180.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each Capsule contains:",
                },
            },
            {
                "source": 43,
                "row": 35215,
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "Each Capsule contains:",
                },
            },
            {
                "source": 43,
                "row": 35216,
                "attributes": {
                    "含量": "13.500000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400003330",
                    "成分名稱": "PROMETHAZINE METHYLENDISALICYLATE",
                    "處方標示": "Each Capsule contains:",
                },
            },
        ],
    }
    permit = data["permit"]
    prior = old.resolve(data)
    assert prior["formulation_stop"] == "salt_spelling"
    v = book.resolve(data)
    assert (
        v["mapping"] == "mapped" and v["prior_product_check"] == prior["product_check"]
    )
    assert {q["query"] for q in v["interaction_queries"]} == {
        "salicylamide",
        "acetaminophen",
        "caffeine",
    }
    assert len(v["components"]) == 4
    salt = v["materials"]["promethazine methylenedisalicylate"]
    assert salt["declared_mg"] == "13.5" and salt["basis"] == "per_capsule"
    assert salt["moiety_unii"] == "FF28EJQ494" and salt["ddi_status"] == "not_assessed"
    assert salt["product_unii"] is salt["target"] is salt["free_base_mg"] is None
    assert {r["cancelled_on"] for r in v["mixture_check"]["material_records"]} == {
        "1985/08/27",
        "2013/12/05",
    }
    assert v["lifecycle"] == prior["lifecycle"]
    for k, value in [
        ("成分代碼", "0400083330"),
        ("成分名稱", "PROMETHAZINE HCL"),
        ("含量", "13.0"),
        ("含量單位", "MCG"),
    ]:
        bad = deepcopy(data)
        row = next(
            e["attributes"]
            for e in bad["edges"]
            if e["attributes"].get("成分代碼") == "0400003330"
        )
        row[k] = value
        changed = book.resolve(bad)
        assert changed["mapping"] != "mapped" and not changed["interaction_queries"]
    changed_batch = batch.model_copy(deep=True)
    changed_batch.mixtures[permit].material_records[
        0
    ].english_title = "PROMETHAZINE HCL"
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(changed_batch, version)
    changed_batch = batch.model_copy(deep=True)
    changed_batch.mixtures[permit].material_records.pop()
    with pytest.raises(ValueError, match="mixture evidence"):
        old.extend(changed_batch, version)


def test_citrate_registration_does_not_resolve_an_alias_or_another_salt():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ag")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ah.json")
    )
    book = old.extend(batch, version)
    capsule = {
        "permit": "衛署藥輸字第024045號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 51031,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "熱龍綜合感冒膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2029/08/12",
                    "申請商名稱": "優德貿易有限公司",
                    "申請商統一編號": "22164934",
                    "異動日期": "2025/09/01",
                    "發證日期": "2004/08/12",
                    "舊證字號": "",
                    "英文品名": "NEW KAZEWAN ACE A CAPSULE",
                    "製程": "",
                    "製造商名稱": "SHISEIDO PHARMACEUTICAL INC.",
                    "製造廠國別": "JP",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 18002,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "熱龍綜合感冒膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "優德貿易有限公司",
                    "申請商統一編號": "22164934",
                    "異動日期": "2025/09/01",
                    "發證日期": "2004/08/12",
                    "英文品名": "NEW KAZEWAN ACE A CAPSULE",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "SHISEIDO PHARMACEUTICAL INC.",
                    "製造廠國別": "JP",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 5333,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/5064012a-3c79-4979-94b5-5e5484f804f0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/ed5d8c0d-3531-42a1-93bd-68a2badfd426?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024045號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 117772,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117773,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "83.330000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117774,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.250000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117775,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "6.670000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800003310",
                    "成分名稱": "TIPEPIDINE CITRATE (ASTRAZAN)",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117776,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "6.670000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001810",
                    "成分名稱": "METHYLEPHEDRINE HCL",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117777,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "16.670000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
            {
                "source": 43,
                "row": 117778,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH CAPSULE CONTAINS：",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    liquid = {
        "permit": "衛署藥製字第036501號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 59460,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "天仙感冒液",
                    "劑型": "液劑",
                    "有效日期": "2028/06/22",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2023/06/21",
                    "發證日期": "1993/06/22",
                    "舊證字號": "",
                    "英文品名": "TIEN HSIEN ANTICOLD SOLUTION",
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 11531,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "天仙感冒液",
                    "劑型": "液劑",
                    "申請商名稱": "長安化學工業股份有限公司",
                    "申請商統一編號": "59212326",
                    "異動日期": "2023/06/21",
                    "發證日期": "1993/06/22",
                    "英文品名": "TIEN HSIEN ANTICOLD SOLUTION",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "長安化學工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 15476,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/3d0a2d3f-c116-4f8a-82b8-0b70423b5591_1?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_711df308-38fa-474b-818e-6c31460e01ab?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 97979,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "15",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 97980,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.125000",
                    "含量單位": "MG",
                    "含量描述": "0.125",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 97981,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "0.5",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 97982,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "1",
                    "成分代碼": "4800003310",
                    "成分名稱": "TIPEPIDINE CITRATE (ASTRAZAN)",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 97983,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 97984,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "4.000000",
                    "含量單位": "MG",
                    "含量描述": "4",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    prior = old.resolve(capsule)
    current = book.resolve(capsule)
    assert prior["formulation_stop"] == "alias"
    assert current["prior_product_review"] == prior["product_review"]
    assert current["alias_check"] == prior["alias_check"]
    assert current["mapping"] == "mapped" and "formulation_stop" not in current
    assert len(current["components"]) == 7 and all(
        c["mapping_status"] == "matched" for c in current["components"]
    )
    assert len(current["interaction_queries"]) == 6
    assert "tipepidine citrate" not in current["mechanisms"]
    assert not current["citrate_check"]["global_alias_confirmed"]
    salt = current["materials"]["tipepidine citrate"]
    assert salt["declared_mg"] == "6.67" and salt["basis"] == "per_capsule"
    assert salt["pure_ingredient_mg"] is salt["product_unii"] is salt["target"] is None
    assert salt["ddi_status"] == "not_assessed"
    blocked = book.resolve(liquid)
    assert blocked["formulation_stop"] == "ingredient_name_conflict"
    assert (
        blocked["citrate_check"]["declared_mg"] == "1"
        and blocked["citrate_check"]["basis"] == "per_ml"
    )
    assert not blocked["interaction_queries"] and not blocked.get("materials")
    assert blocked["page_stop"] == old.resolve(liquid)["page_stop"]
    for field, value in [
        ("成分名稱", "TIPEPIDINE HIBENZATE"),
        ("含量", "1.000000"),
        ("成分代碼", "4800003311"),
    ]:
        bad = deepcopy(capsule)
        row = next(
            e["attributes"]
            for e in bad["edges"]
            if e["attributes"].get("成分代碼") == "4800003310"
        )
        row[field] = value
        rejected = book.resolve(bad)
        assert (
            rejected["mapping"] != "mapped"
            and not rejected.get("citrate_check")
            and not rejected["interaction_queries"]
        )
    for source in (36, 37, 39, 43):
        changed = deepcopy(capsule)
        changed["edges"] = [e for e in changed["edges"] if e["source"] != source]
        assert not book.resolve(changed).get("citrate_check")
    for bad in (
        dict(capsule, facts_truncated=True),
        dict(capsule, edges_truncated=True),
        dict(capsule, edges=capsule["edges"] + [capsule["edges"][-1]]),
    ):
        assert not book.resolve(bad)["interaction_queries"]
    modified = batch.model_copy(deep=True)
    modified.citrate.material_records.pop()
    with pytest.raises(ValueError, match="citrate evidence"):
        old.extend(modified, version)
    modified = batch.model_copy(deep=True)
    modified.citrate.products[liquid["permit"]].stop = None
    with pytest.raises(ValueError, match="citrate evidence"):
        old.extend(modified, version)


def test_printed_salt_requires_bound_capsule_and_prior_spelling_stop():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ah")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ai.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第052586號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 58678,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "“龍杏”維生素綜合感冒膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2030/04/02",
                    "申請商名稱": "龍杏生技製藥股份有限公司",
                    "申請商統一編號": "51652905",
                    "異動日期": "2025/02/19",
                    "發證日期": "2010/04/02",
                    "舊證字號": "",
                    "英文品名": "Vitamin Anticold Capsules“L.S.”",
                    "製程": "",
                    "製造商名稱": "龍杏生技製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 7720,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "“龍杏”維生素綜合感冒膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "龍杏生技製藥股份有限公司",
                    "申請商統一編號": "51652905",
                    "異動日期": "2025/02/19",
                    "發證日期": "2010/04/02",
                    "英文品名": "Vitamin Anticold Capsules“L.S.”",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "龍杏生技製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 2424,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/a486f142-4c82-432b-902e-4e7f862be97f_1?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第052586號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 44014,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "60.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44015,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "300.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44016,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44017,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44018,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44019,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44020,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "4.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 44021,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810191010",
                    "成分名稱": "VITAMIN B1 (THIAMINE HCL)",
                    "處方標示": "Each capsule contains：",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    permit = data["permit"]
    before = old.resolve(data)
    assert before["formulation_stop"] == "spelling"
    after = book.resolve(data)
    assert after["prior_page_stop"] == before["page_stop"]
    assert after["mapping"] == "mapped" and len(after["interaction_queries"]) == 8
    assert not after["us_references"] and "formulation_stop" not in after
    evidence = after["spelling_check"]
    assert (
        evidence["insert_text"] == "Thiamine HC1"
        and evidence["packaging_text"] == "Thiamine HCl"
    )
    assert evidence["printed_mg"]["8810191010"] == "8"
    assert (
        len(evidence["history"]) == 2
        and "廠商自行上傳" in evidence["history"][1]["filename"]
    )
    for key, value in [
        ("含量", "0.800000"),
        ("含量單位", "MCG"),
        ("成分名稱", "THIAMINE HC1"),
    ]:
        bad = deepcopy(data)
        next(
            e["attributes"]
            for e in bad["edges"]
            if e["attributes"].get("成分代碼") == "8810191010"
        )[key] = value
        assert not book.resolve(bad)["interaction_queries"]
    for source in (36, 37, 39, 43):
        changed = deepcopy(data)
        changed["edges"] = [e for e in changed["edges"] if e["source"] != source]
        assert not book.resolve(changed)["interaction_queries"]
    for bad in (
        dict(data, facts_truncated=True),
        dict(data, edges_truncated=True),
        dict(data, edges=data["edges"] + [data["edges"][-1]]),
    ):
        assert not book.resolve(bad)["interaction_queries"]
    for k in ("017127", "031494", "018361"):
        panel = book.spellings[f"衛署藥製字第{k}號"]
        assert panel.stop == "spelling" and panel.insert_text != panel.packaging_text
    for k in ("005127", "013908", "015469"):
        panel = book.spellings[f"衛署藥製字第{k}號"]
        assert panel.stop == "spelling" and panel.insert_text == panel.packaging_text
    for mutate in ("drop", "rename", "override"):
        changed_batch = batch.model_copy(deep=True)
        panel = changed_batch.spellings[permit]
        if mutate == "drop":
            panel.history.pop()
        elif mutate == "rename":
            panel.history[0].printed = "Thiamine nitrate"
        else:
            changed_batch.spellings["衛署藥製字第017127號"].stop = None
        with pytest.raises(ValueError, match="spelling evidence"):
            old.extend(changed_batch, version)


def test_two_capsule_shells_keep_six_shared_actives_and_do_not_pool_rows():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ai")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214aj.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第042079號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 52555,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "力克感膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2026/08/29",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2025/10/01",
                    "發證日期": "1998/04/02",
                    "舊證字號": "01034291",
                    "英文品名": "RECUKAN CAPSULES",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 5201,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "力克感膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2025/10/01",
                    "發證日期": "1998/04/02",
                    "英文品名": "RECUKAN CAPSULES",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 23201,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/9c31b690-ada7-4e9e-9f5b-554025f975a8_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/9c31b690-ada7-4e9e-9f5b-554025f975a8_1?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/9c31b690-ada7-4e9e-9f5b-554025f975a8_2?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第042079號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 59574,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.250000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59575,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "6.670000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59576,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59577,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "83.330000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59578,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "3.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808800110",
                    "成分名稱": "CODEINE PHOSPHATE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59579,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 59580,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.250000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
            {
                "source": 43,
                "row": 59581,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "6.670000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
            {
                "source": 43,
                "row": 59582,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
            {
                "source": 43,
                "row": 59583,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "83.330000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
            {
                "source": 43,
                "row": 59584,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "3.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808800110",
                    "成分名稱": "CODEINE PHOSPHATE",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
            {
                "source": 43,
                "row": 59585,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "20.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "衛署藥製026824號膠囊殼",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    before = old.resolve(data)
    assert before["formulation_stop"] == "missing_basis"
    after = book.resolve(data)
    assert after["prior_package_stop"] == before["page_stop"]
    assert after["prior_package_review"] == before["package_review"]
    assert "formulation_stop" not in after and "package_review" not in after
    assert after["mapping"] == "mapped"
    assert len(after["components"]) == 12
    assert list(map(len, after["variant_rows"].values())) == [6, 6]
    evidence = after["capsule_variants"]
    assert evidence["mg_by_code"]["2808800110"] == "3"
    assert evidence["selected_shell"] is None and not evidence["additive"]
    assert (
        len(after["interaction_queries"]) == 6 and "gelatin" not in after["mechanisms"]
    )
    for key, value in [
        ("含量", "6.000000"),
        ("處方標示", "衛署藥製033670號膠囊殼"),
        ("含量單位", "MCG"),
    ]:
        changed = deepcopy(data)
        next(
            e["attributes"]
            for e in changed["edges"]
            if e["source"] == 43
            and e["attributes"]["成分代碼"] == "2808800110"
            and "膠囊殼" in e["attributes"]["處方標示"]
        )[key] = value
        assert not book.resolve(changed)["interaction_queries"]
    for source in (36, 37, 39, 43):
        bad = deepcopy(data)
        bad["edges"].remove(next(e for e in bad["edges"] if e["source"] == source))
        assert not book.resolve(bad)["interaction_queries"]
    assert not book.resolve(dict(data, edges_truncated=True))["interaction_queries"]
    assert not book.resolve(dict(data, facts_truncated=True))["interaction_queries"]
    batch.capsule_variants[data["permit"]].mg_by_code["2808800110"] = "6"
    with pytest.raises(ValueError, match="capsule evidence"):
        old.extend(batch, version)


def test_bilingual_granules_bind_rows_without_assuming_extract_potency():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214aj")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ak.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第038624號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 49949,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": '"明通"治傷風顆粒',
                    "劑型": "內服顆粒劑",
                    "有效日期": "2029/05/25",
                    "申請商名稱": "明通化學製藥股份有限公司第二廠",
                    "申請商統一編號": "51390804",
                    "異動日期": "2024/12/25",
                    "發證日期": "1995/03/02",
                    "舊證字號": "12013812",
                    "英文品名": 'CHISIONHON GRANULES "M.T"',
                    "製程": "",
                    "製造商名稱": "明通化學製藥股份有限公司第二廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 25400,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": '"明通"治傷風顆粒',
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "明通化學製藥股份有限公司第二廠",
                    "申請商統一編號": "51390804",
                    "異動日期": "2024/12/25",
                    "發證日期": "1995/03/02",
                    "英文品名": 'CHISIONHON GRANULES "M.T"',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "明通化學製藥股份有限公司第二廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 29793,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/477a2df9-7af9-4512-a5d3-8aad3b601eba?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/d920e9d2-7121-4ddd-99c8-d034f33dfc1b_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/d920e9d2-7121-4ddd-99c8-d034f33dfc1b_1?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/d920e9d2-7121-4ddd-99c8-d034f33dfc1b_2?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/d920e9d2-7121-4ddd-99c8-d034f33dfc1b_3?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第038624號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 51204,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "25",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51205,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "12.000000",
                    "含量單位": "MG",
                    "含量描述": "12",
                    "成分代碼": "9200004405",
                    "成分名稱": "GLYCYRRHIZAE EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51206,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.250000",
                    "含量單位": "MG",
                    "含量描述": "1.25",
                    "成分代碼": "9200015013",
                    "成分名稱": "ZINGIBERIS RHIZOMA EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51207,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "22.250000",
                    "含量單位": "MG",
                    "含量描述": "22.25",
                    "成分代碼": "9200036101",
                    "成分名稱": "ZIZYPHI FRUCTUS EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51208,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "1",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51209,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "120.000000",
                    "含量單位": "MG",
                    "含量描述": "120",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51210,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "5.000000",
                    "含量單位": "MG",
                    "含量描述": "5",
                    "成分代碼": "4800002410",
                    "成分名稱": "NOSCAPINE HCL",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51211,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "9200004004",
                    "成分名稱": "GINSENG POWDER",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51212,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "19.000000",
                    "含量單位": "MG",
                    "含量描述": "19",
                    "成分代碼": "9200032102",
                    "成分名稱": "PUERARIAE RADIX EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51213,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "12.500000",
                    "含量單位": "MG",
                    "含量描述": "eq to EPHEDRAE HERBA EXTRACT 12.5mg",
                    "成分代碼": "1212003611",
                    "成分名稱": "EPHEDRA HERBA EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51214,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.500000",
                    "含量單位": "MG",
                    "含量描述": "eq to CINNAMONI RAMULUS EXTRACT 1.5mg",
                    "成分代碼": "5610000106",
                    "成分名稱": "CINNAMOMI RAMULUS EXTARCT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 51215,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "6.500000",
                    "含量單位": "MG",
                    "含量描述": "6.5",
                    "成分代碼": "9200028111",
                    "成分名稱": "PAEONIAE RADIX EXTRACT",
                    "處方標示": "EACH GM CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "comparator": None,
                "concept": "common_cold_symptom_relief",
                "direction": None,
                "document_sha256": "001227c815d5e3bcabd54772531da170826f3d371e85377edefae73f290b0f64",
                "effective_on": None,
                "exposure": None,
                "extractor": "tw-section2-v2",
                "kind": "indication",
                "observed_at": "2026-12-14T02:57:56.762908Z",
                "origin": "label",
                "paragraph": 1,
                "permit": "衛署藥製字第038624號",
                "population": "unspecified",
                "review": "unreviewed",
                "row": 29793,
                "section": "2",
                "source": 39,
                "url": "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第038624號",
            },
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第038624號",
                "review": "unreviewed",
                "row": 25400,
                "source": 37,
            },
        ],
        "facts_truncated": False,
    }
    assert old.resolve(data)["mapping"] == "incomplete"
    after = book.resolve(data)
    assert after["mapping"] == "mapped" and len(after["components"]) == 12
    assert len(after["materials"]) == 8
    assert {q["query"] for q in after["interaction_queries"]} == {
        "acetaminophen",
        "caffeine",
        "chlorpheniramine",
        "noscapine",
    }
    herb = after["materials"]["cinnamomi ramulus extract"]
    assert (
        herb["local_name"] == "桂枝浸膏"
        and herb["declared_mg"] == "1.5"
        and herb["basis"] == "per_gram"
    )
    assert all(
        m["ddi_status"] == "not_assessed"
        and m["target"] is None
        and m["pure_ingredient_mg"] is None
        and m["extract_ratio"] is None
        for m in after["materials"].values()
    )
    assert after["mixture_check"]["global_alias_confirmed"] is False
    assert "5610000106" not in {c for x in book.ingredients.values() for c in x.names}
    for key, value in [
        ("含量", "15.000000"),
        ("成分名稱", "CINNAMOMI RAMULUS EXTRACT"),
        ("含量描述", ""),
        ("處方標示", "EACH PACK CONTAINS:"),
    ]:
        changed = deepcopy(data)
        next(
            e["attributes"]
            for e in changed["edges"]
            if e["source"] == 43 and e["attributes"]["成分代碼"] == "5610000106"
        )[key] = value
        assert not book.resolve(changed)["interaction_queries"]
    changed = deepcopy(data)
    changed["facts"][0]["document_sha256"] = "0" * 64
    assert book.resolve(changed)["formulation_stop"] == "mixture_version"
    duplicate = deepcopy(data)
    duplicate["edges"].append(next(e for e in duplicate["edges"] if e["source"] == 43))
    for bad in [
        duplicate,
        dict(data, edges_truncated=True),
        dict(data, facts_truncated=True),
    ]:
        assert not book.resolve(bad)["interaction_queries"]
    batch.mixtures[data["permit"]].herbs["1212003611"].ratio = "5:1"
    with pytest.raises(ValueError, match="Unbound mixture"):
        old.extend(batch, version)


def test_printed_permit_binds_maker_both_pdfs_and_every_amount():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ak")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214al.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第037172號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 60233,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "國安愛爾感冒液",
                    "劑型": "內服液劑",
                    "有效日期": "2029/01/17",
                    "申請商名稱": "三洋藥品工業股份有限公司大發廠",
                    "申請商統一編號": "75031602",
                    "異動日期": "2023/08/28",
                    "發證日期": "1994/01/17",
                    "舊證字號": "",
                    "英文品名": "*",
                    "製程": "",
                    "製造商名稱": "三洋藥品工業股份有限公司大發廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 13848,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "國安愛爾感冒液",
                    "劑型": "內服液劑",
                    "申請商名稱": "三洋藥品工業股份有限公司大發廠",
                    "申請商統一編號": "75031602",
                    "異動日期": "2023/08/28",
                    "發證日期": "1994/01/17",
                    "英文品名": "*",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "三洋藥品工業股份有限公司大發廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 18743,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/165516a4-af53-4ebc-aaa8-33ca7e1b6102_1?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_5c252e2e-3fa2-47fe-b9c4-2b25151435d9?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 114156,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.040000",
                    "含量單位": "MG",
                    "含量描述": "0.04",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 114157,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.250000",
                    "含量單位": "MG",
                    "含量描述": "0.25",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 114158,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.340000",
                    "含量單位": "MG",
                    "含量描述": "0.34",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 114159,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.420000",
                    "含量單位": "MG",
                    "含量描述": "0.42",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 114160,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "5.000000",
                    "含量單位": "MG",
                    "含量描述": "5",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第037172號",
                "review": "unreviewed",
                "row": 13848,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    before = old.resolve(data)
    assert before["formulation_stop"] == "no_permit"
    after = book.resolve(data)
    assert (
        after["mapping"] == "mapped" and after["prior_page_stop"] == before["page_stop"]
    )
    assert after["permit_imprint"]["printed_mg"]["1212001813"] == "0.34"
    assert {q["query"] for q in after["interaction_queries"]} == {
        "acetaminophen",
        "caffeine",
        "chlorpheniramine",
        "dextromethorphan",
        "dl-methylephedrine",
    }
    for source, key, value in [
        (43, "含量", "5.000000"),
        (37, "製造商名稱", "變更"),
        (39, "box_urls", []),
        (43, "處方標示", "EACH PACKAGE CONTAINS:"),
    ]:
        changed = deepcopy(data)
        next(e["attributes"] for e in changed["edges"] if e["source"] == source)[
            key
        ] = value
        assert not book.resolve(changed)["interaction_queries"]
    single = deepcopy(data)
    single["edges"] = [
        e
        for e in single["edges"]
        if e["source"] != 43 or e["attributes"]["成分代碼"] == "2808000100"
    ]
    duplicate = deepcopy(data)
    duplicate["edges"].append(next(e for e in duplicate["edges"] if e["source"] == 43))
    for bad in [
        single,
        duplicate,
        dict(data, edges_truncated=True),
        dict(data, facts_truncated=True),
    ]:
        assert not book.resolve(bad)["interaction_queries"]
    held = batch.imprints["衛署藥製字第031698號"]
    assert held.documents[0].document_sha256 == held.documents[1].document_sha256
    assert held.registered_manufacturer != held.printed_manufacturer
    held.stop = None
    with pytest.raises(ValueError, match="Changed permit imprint"):
        old.extend(batch, version)


def test_maleate_names_do_not_bridge_single_enantiomer_or_incomplete_extract():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214al")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214am.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第031056號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 64327,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "永信風咳液",
                    "劑型": "內服液劑",
                    "有效日期": "2028/09/13",
                    "申請商名稱": "永信藥品工業股份有限公司",
                    "申請商統一編號": "56065601",
                    "異動日期": "2023/05/29",
                    "發證日期": "1988/09/13",
                    "舊證字號": "",
                    "英文品名": 'UCOLE SOLUTION "YUNG SHIN"',
                    "製程": "",
                    "製造商名稱": "永信藥品工業股份有限公司台中幼獅廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 5144,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "永信風咳液",
                    "劑型": "內服液劑",
                    "申請商名稱": "永信藥品工業股份有限公司",
                    "申請商統一編號": "56065601",
                    "異動日期": "2023/05/29",
                    "發證日期": "1988/09/13",
                    "英文品名": 'UCOLE SOLUTION "YUNG SHIN"',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "永信藥品工業股份有限公司台中幼獅廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 15256,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_4ddec808-679f-439f-b699-665ee9b6c7ed?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 3887,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3888,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.083000",
                    "含量單位": "MG",
                    "含量描述": "0.083",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3889,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.330000",
                    "含量單位": "MG",
                    "含量描述": "0.33",
                    "成分代碼": "4800002410",
                    "成分名稱": "NOSCAPINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3890,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.330000",
                    "含量單位": "MG",
                    "含量描述": "0.33",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3891,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "3.330000",
                    "含量單位": "MG",
                    "含量描述": "3.33",
                    "成分代碼": "4800001420",
                    "成分名稱": "GUAIACOL GLYCERYL ETHER (EQ TO GUAIFENESIN)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3892,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.000000",
                    "含量單位": "MG",
                    "含量描述": "1",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第031056號",
                "review": "unreviewed",
                "row": 5144,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    prior = old.resolve(data)
    assert prior["formulation_stop"] == "stereochemistry"
    result = book.resolve(data)
    assert (
        result["mapping"] == "mapped"
        and result["prior_page_stop"] == prior["page_stop"]
    )
    assert result["maleate_check"]["product_unii"] is None
    assert result["maleate_check"]["printed_mg"]["0400000810"] == "0.083"
    assert {q["query"] for q in result["interaction_queries"]} == {
        "acetaminophen",
        "chlorpheniramine",
        "dl-methylephedrine",
        "noscapine",
        "guaifenesin",
        "caffeine",
    }
    for key, value in (
        ("成分名稱", "DEXCHLORPHENIRAMINE MALEATE"),
        ("成分代碼", "0400000813"),
        ("含量", "0.830000"),
        ("處方標示", "EACH GRAM CONTAINS:"),
    ):
        changed = deepcopy(data)
        next(
            e["attributes"]
            for e in changed["edges"]
            if e["source"] == 43 and e["attributes"]["成分代碼"] == "0400000810"
        )[key] = value
        assert not book.resolve(changed)["interaction_queries"]
    single = deepcopy(data)
    single["edges"] = [
        e
        for e in single["edges"]
        if e["source"] != 43 or e["attributes"]["成分代碼"] == "0400000810"
    ]
    for bad in (
        single,
        dict(data, edges_truncated=True),
        dict(data, facts_truncated=True),
    ):
        assert not book.resolve(bad)["interaction_queries"]
    for permit, field, value in [
        ("031056", "printed_name", "d-Chlorpheniramine maleate"),
        ("011879", "stop", None),
    ]:
        changed_batch = batch.model_copy(deep=True)
        setattr(changed_batch.maleate.products[f"衛署藥製字第{permit}號"], field, value)
        with pytest.raises(ValueError, match="Changed maleate"):
            old.extend(changed_batch, version)


def test_printed_permit_needs_independent_box_and_agreeing_manufacturer():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214am")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214an.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第017425號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 54896,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "上讚感冒液",
                    "劑型": "內服液劑",
                    "有效日期": "2028/05/25",
                    "申請商名稱": "仙台藥品工業股份有限公司",
                    "申請商統一編號": "71078598",
                    "異動日期": "2022/12/13",
                    "發證日期": "1979/05/11",
                    "舊證字號": "",
                    "英文品名": "SHIANG CHAN CALD SOLUTION",
                    "製程": "",
                    "製造商名稱": "仙台藥品工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 3354,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "上讚感冒液",
                    "劑型": "內服液劑",
                    "申請商名稱": "仙台藥品工業股份有限公司",
                    "申請商統一編號": "71078598",
                    "異動日期": "2022/12/13",
                    "發證日期": "1979/05/11",
                    "英文品名": "SHIANG CHAN CALD SOLUTION",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "仙台藥品工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 7443,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/f7efa561-fa2c-4729-b6ba-905758937a13_0?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_51ab0c22-3b72-41db-b7be-fce47abd27d4?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 3012,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3013,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "0.5",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3014,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.125000",
                    "含量單位": "MG",
                    "含量描述": "0.125",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3015,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "0.5",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3016,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.830000",
                    "含量單位": "MG",
                    "含量描述": "2.83",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 3017,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.500000",
                    "含量單位": "MG",
                    "含量描述": "1.5",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第017425號",
                "review": "unreviewed",
                "row": 3354,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    prior = old.resolve(data)
    assert prior["formulation_stop"] == "permit_spelling"
    assert data["permit"] not in old.imprints
    result = book.resolve(data)
    assert (
        result["mapping"] == "mapped"
        and result["prior_page_stop"] == prior["page_stop"]
    )
    evidence = result["permit_imprint"]
    assert evidence["insert_permits"] == ["衛屬藥製字第17425號"]
    assert evidence["label_permit"] == "衛署藥製字第17425號"
    assert evidence["printed_mg"]["4800002800"] == "2.83"
    assert len(result["interaction_queries"]) == 6
    for source, key, value in (
        (37, "製造商名稱", "其他廠"),
        (39, "box_urls", []),
        (43, "含量", "0.000000"),
        (43, "處方標示", "EACH 30ML CONTAINS:"),
    ):
        changed = deepcopy(data)
        next(e["attributes"] for e in changed["edges"] if e["source"] == source)[
            key
        ] = value
        assert not book.resolve(changed)["interaction_queries"]
    for bad in (dict(data, edges_truncated=True), dict(data, facts_truncated=True)):
        assert not book.resolve(bad)["interaction_queries"]
    split = {
        "permit": "內衛藥製字第009495號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 49455,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "免風寧液",
                    "劑型": "內服液劑",
                    "有效日期": "2027/01/26",
                    "申請商名稱": "惠生藥業股份有限公司",
                    "申請商統一編號": "51628005",
                    "異動日期": "2021/12/27",
                    "發證日期": "1970/09/07",
                    "舊證字號": "",
                    "英文品名": "BAN COLDENIN SOLUTION",
                    "製程": "",
                    "製造商名稱": "詠大製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 2701,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "免風寧液",
                    "劑型": "內服液劑",
                    "申請商名稱": "惠生藥業股份有限公司",
                    "申請商統一編號": "51628005",
                    "異動日期": "2021/12/27",
                    "發證日期": "1970/09/07",
                    "英文品名": "BAN COLDENIN SOLUTION",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "詠大製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 8346,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/f9c7b849-9ff8-4958-9d72-a1390463795d_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/f9c7b849-9ff8-4958-9d72-a1390463795d_3?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/f9c7b849-9ff8-4958-9d72-a1390463795d_4?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_02a725a6-077b-4736-917c-e7b28cc6397a?c=2",
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_797d53a8-c3a7-46e1-8111-841c80e3c940?c=2",
                    ],
                },
            },
            {
                "source": 43,
                "row": 505,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 506,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "50.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000400",
                    "成分名稱": "CAFFEINE",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 507,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 508,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 509,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8816000100",
                    "成分名稱": "ASCORBIC ACID (VIT C)",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 510,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "100.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "9200000900",
                    "成分名稱": "TAURINE (EQ TO 2-AMINOETHANE SULFONIC ACID)",
                    "處方標示": "EACH 30ML CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "內衛藥製字第009495號",
                "review": "unreviewed",
                "row": 2701,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    stopped = book.resolve(split)
    conflict = stopped["permit_imprint"]
    assert stopped["formulation_stop"] == "active_boundary"
    assert (
        conflict["stop"] == "manufacturer_conflict" and conflict["basis"] == "per_30ml"
    )
    assert len(set(conflict["insert_manufacturers"])) == 2
    assert len(conflict["excipients_in_split_panel"]) == 8
    assert not stopped["interaction_queries"] and not stopped["mechanisms"]
    for permit, field, value in [
        (data["permit"], "label_permit", "衛屬藥製字第17425號"),
        (split["permit"], "stop", None),
    ]:
        changed_batch = batch.model_copy(deep=True)
        setattr(changed_batch.imprints[permit], field, value)
        with pytest.raises(ValueError, match="Changed cross-checked"):
            old.extend(changed_batch, version)


@pytest.mark.asyncio
async def test_am404_keeps_ingredient_label_and_separates_human_animal_and_cell_observations(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214an")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ao.json")
    )
    after = before.extend(batch, digest)
    assert before.am404 is None
    assert before.ingredients["acetaminophen"] == after.ingredients["acetaminophen"]
    for field, value in (
        ("detected", 26),
        ("dose_mg", 1),
    ):
        changed = batch.model_copy(deep=True)
        setattr(changed.am404.studies[0], field, value)
        with pytest.raises(ValueError, match="Changed AM404"):
            before.extend(changed, digest)
    for idx, field, value in (
        (0, "analgesic_endpoint", "established"),
        (3, "concentration_operator", "="),
    ):
        altered = json.loads(read_batch("tw_profile_mechanisms_20261214ao.json"))
        altered["am404"]["studies"][idx][field] = value
        with pytest.raises(ValidationError):
            MechanismBatch.model_validate(altered)
    a = ("2808000100", "ACETAMINOPHEN (EQ TO PARACETAMOL)")
    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [a],
            "L": [a, ("2820000450", "CAFFEINE ANHYDROUS")],
            "M": [a, ("0000", "unknown")],
            "N": [a, a],
        },
    )
    response = await harness.query(
        "K",
        sources=["tw-profile"],
        context={"compare_permit": "L", "interactor": "ciprofloxacin"},
    )
    data = response.data["provider_results"]["tw-profile"]
    assert data["labels"]["acetaminophen"] == before.mechanism_sources[
        "acetaminophen"
    ].model_dump(mode="json")
    for product in data["products"]:
        ingredient = product["mechanisms"]["acetaminophen"]
        assert ingredient["target"] is None
        evidence = ingredient["metabolite_evidence"]
        assert (
            evidence["clinical_target"] is None
            and evidence["product_effect"] == "not_established"
        )
        human, mouse, rat, cell = evidence["studies"]
        assert (
            human["detected"],
            human["evaluable"],
            human["concentration_nmol_per_l"],
        ) == (17, 26, [5, 40])
        assert (
            human["analgesic_endpoint"] is None and human["receptor_occupancy"] is None
        )
        assert (mouse["species"], rat["species"]) == ("mouse", "rat")
        assert (
            cell["concentration_operator"] == ">"
            and cell["concentration_umol_per_l"] == 1
        )
        assert any(evidence["limitation"] in w for w in response.warnings)
        assert all(
            any(
                s.uri.endswith("/" + r["pmid"] + "/")
                and s.version == r["abstract_sha256"]
                for s in response.sources
            )
            for r in evidence["studies"]
        )
    assert all(x["target"] == "unknown" for x in data["comparison"]["components"])
    assert "metabolite_evidence" not in data["products"][1]["mechanisms"]["caffeine"]
    assert {x["query"] for x in data["ddi"]} == {"acetaminophen", "caffeine"}
    for permit in ("M", "N"):
        stopped = (await read(harness, permit))["products"][0]
        assert not stopped["mechanisms"] and not stopped["interaction_queries"]


@pytest.mark.asyncio
async def test_metformin_keeps_competing_egp_results_separate_from_gut_and_shared_label(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214ao")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ap.json")
    )
    new = old.extend(batch, digest)
    assert (
        old.glucose is None
        and old.ingredients["metformin"] == new.ingredients["metformin"]
    )
    for i, field, value in (
        (0, "egp_change_percent", 24),
        (1, "approximate", False),
        (2, "egp_change_percent", 0),
        (3, "glucagon_subgroup_above_pg_per_ml", 140),
        (4, "participants", 12),
        (5, "participants", 244),
        (6, "participants", 48),
    ):
        altered = batch.model_copy(deep=True)
        setattr(altered.glucose.studies[i], field, value)
        with pytest.raises(ValueError, match="Changed glucose evidence"):
            old.extend(altered, digest)
    ingredient = ("6820400710", "METFORMIN HCL (EQ TO METFORMIN HYDROCHLORIDE)")
    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [
                ("9200088530", "SITAGLIPTIN PHOSPHATE(AS MONOHYDRATE PHOSPHATE SALT)")
            ],
            "L": [ingredient, ("0000", "unknown")],
        },
    )
    response = await harness.query(
        "I",
        sources=["tw-profile"],
        context={"compare_permit": "E", "interactor": "warfarin"},
    )
    data = response.data["provider_results"]["tw-profile"]
    assert data["labels"]["metformin"]["id"] == old.references["metformin"].label_id
    single, combination = data["products"]
    assert "glucose_evidence" not in combination["mechanisms"]["sitagliptin"]
    evidence = single["mechanisms"]["metformin"]["glucose_evidence"]
    assert evidence == combination["mechanisms"]["metformin"]["glucose_evidence"]
    assert (
        evidence["egp_status"] == "unresolved" and evidence["clinical_target"] is None
    )
    assert not single["us_references"] and combination["us_references"]["metformin"]
    studies = evidence["studies"]
    assert [s["egp_change_percent"] for s in studies[:4]] == [-24, 30, None, None]
    assert (
        studies[1]["approximate"]
        and studies[2]["glucose_clearance_change_percent"] == 24
    )
    assert all("egp_direction" not in s for s in studies[4:])
    assert all(
        any(
            s.uri.endswith("/" + r["pmid"] + "/") and s.version == r["abstract_sha256"]
            for s in response.sources
        )
        for r in studies
    )
    assert not {s["pmid"] for s in studies}.intersection(
        pmid for d in data["ddi"] for pmid in d["result"]["research"]
    )
    other = (await read(harness, "K"))["products"][0]["mechanisms"]["sitagliptin"]
    assert other["label"] == "metformin" and "glucose_evidence" not in other
    assert not (await read(harness, "L"))["products"][0]["mechanisms"]


def test_b6_hydrochloride_requires_exact_product_and_registered_salt():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ap")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214aq.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "內衛藥製字第003159號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 64067,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "奧林比克荷爾蒙膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2030/05/02",
                    "申請商名稱": "天下生物科技股份有限公司",
                    "申請商統一編號": "28059641",
                    "異動日期": "2026/10/22",
                    "發證日期": "1970/05/02",
                    "舊證字號": "",
                    "英文品名": "OLYMPIC HORMONE CAPSULES",
                    "製程": "",
                    "製造商名稱": "井田國際醫藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 4376,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "奧林比克荷爾蒙膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "天下生物科技股份有限公司",
                    "申請商統一編號": "28059641",
                    "異動日期": "2026/10/22",
                    "發證日期": "1970/05/02",
                    "英文品名": "OLYMPIC HORMONE CAPSULES",
                    "藥品類別": "須由醫師處方使用",
                    "製程": "",
                    "製造商名稱": "井田國際醫藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 4139,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/ec218f82-0e0f-4311-9404-15056fcbda81_0?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/內衛藥製字第003159號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 101786,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "6808001300",
                    "成分名稱": "METHYLTESTOSTERONE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 101787,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810100900",
                    "成分名稱": "THIAMINE HYDROCHLORIDE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 101788,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 101789,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810609300",
                    "成分名稱": "VITAMIN B6 (HCL)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 101790,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "50.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810000300",
                    "成分名稱": "NIACINAMIDE (NICOTINAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 101791,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000400",
                    "成分名稱": "CAFFEINE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    prior = old.resolve(data)
    assert prior["formulation_stop"] == "spelling" and not prior["mechanisms"]
    result = book.resolve(data)
    assert (
        result["mapping"] == "mapped"
        and result["prior_page_stop"] == prior["page_stop"]
    )
    evidence = result["registered_salt"]
    assert (
        evidence["insert_text"] == "Vitmin B6(HCL)"
        and evidence["packaging_text"] == "Vitamin B6"
    )
    assert (
        evidence["product_unii"] is None
        and "8810609300" not in book.ingredients["pyridoxine"].names
    )
    assert (
        "pyridoxine" in result["mechanisms"] and len(result["interaction_queries"]) == 6
    )
    for key, value in (
        ("成分名稱", "VITAMIN B6"),
        ("成分名稱", "PYRIDOXAL HCL"),
        ("含量", "3.000000"),
        ("含量單位", ""),
    ):
        bad = deepcopy(data)
        next(
            e["attributes"]
            for e in bad["edges"]
            if e["source"] == 43 and e["attributes"]["成分代碼"] == "8810609300"
        )[key] = value
        assert not book.resolve(bad)["interaction_queries"]
    for bad in (
        dict(data, edges_truncated=True),
        dict(data, facts_truncated=True),
        dict(data, permit="衛署藥製字第040707號"),
    ):
        assert not book.resolve(bad)["mechanisms"]
    batch.registered_salt.references["6019"].document_sha256 = "0" * 64
    with pytest.raises(ValueError, match="Changed registered salt"):
        old.extend(batch, version)


def test_unit_basis_is_not_a_package_and_night_rows_cannot_leak_to_day():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214aq")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ar.json")
    )
    book = old.extend(batch, version)
    gram = {
        "permit": "衛署藥製字第020125號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 60004,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": '"華興"貝適可顆粒',
                    "劑型": "內服顆粒劑",
                    "有效日期": "2029/12/31",
                    "申請商名稱": "華興化學製藥廠股份有限公司",
                    "申請商統一編號": "59117998",
                    "異動日期": "2024/11/25",
                    "發證日期": "1980/01/07",
                    "舊證字號": "",
                    "英文品名": 'COLD GRANULE "H.H."',
                    "製程": "",
                    "製造商名稱": "華興化學製藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 23693,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": '"華興"貝適可顆粒',
                    "劑型": "內服顆粒劑",
                    "申請商名稱": "華興化學製藥廠股份有限公司",
                    "申請商統一編號": "59117998",
                    "異動日期": "2024/11/25",
                    "發證日期": "1980/01/07",
                    "英文品名": 'COLD GRANULE "H.H."',
                    "藥品類別": "須由醫師處方使用",
                    "製程": "",
                    "製造商名稱": "華興化學製藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 12050,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_8a8bf025-27dd-4713-9b7e-50e517b2ddf5?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 81103,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "4.800000",
                    "含量單位": "MG",
                    "含量描述": "4.8",
                    "成分代碼": "2808800110",
                    "成分名稱": "CODEINE PHOSPHATE",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81104,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "200",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81105,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "150.000000",
                    "含量單位": "MG",
                    "含量描述": "150.0",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81106,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "30.0",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81107,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10.0",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81108,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "69.000000",
                    "含量單位": "MG",
                    "含量描述": "69.0",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81109,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81110,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "8.0",
                    "成分代碼": "8810100800",
                    "成分名稱": "THIAMINE DISULFIDE",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 81111,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "4.000000",
                    "含量單位": "MG",
                    "含量描述": "4.0",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "EACH PAKAGE (1GM) CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第020125號",
                "review": "unreviewed",
                "row": 23693,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    prior = old.resolve(gram)
    assert prior["formulation_stop"] == "basis_typo" and not prior["mechanisms"]
    product = book.resolve(gram)
    assert product["prior_page_stop"] == prior["page_stop"]
    assert len(product["interaction_queries"]) == 9
    check = product["basis_check"]
    assert check["basis"] == "per_gram" and check["package_mg"] is None
    assert check["bottle_g"] == [100, 500, 1000] and check["can_g"] == [1000]
    assert check["printed_mg"]["2808800110"] == "4.8"
    for field, value in (
        ("處方標示", "EACH PACKAGE (1GM) CONTAINS:"),
        ("含量單位", "GM"),
        ("含量", "5.000000"),
    ):
        modified = deepcopy(gram)
        next(e["attributes"] for e in modified["edges"] if e["source"] == 43)[field] = (
            value
        )
        assert not book.resolve(modified)["mechanisms"]
    tablet = {
        "permit": "衛署藥製字第049524號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 57798,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": '"中美" 全日通日夜錠',
                    "劑型": "錠劑",
                    "有效日期": "2028/06/24",
                    "申請商名稱": "中美兄弟製藥股份有限公司",
                    "申請商統一編號": "58090015",
                    "異動日期": "2023/05/02",
                    "發證日期": "2008/06/24",
                    "舊證字號": "",
                    "英文品名": 'Chenton Day & Night Tablets "C.M."',
                    "製程": "",
                    "製造商名稱": "中美兄弟製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 21845,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": '"中美" 全日通日夜錠',
                    "劑型": "錠劑",
                    "申請商名稱": "中美兄弟製藥股份有限公司",
                    "申請商統一編號": "58090015",
                    "異動日期": "2023/05/02",
                    "發證日期": "2008/06/24",
                    "英文品名": 'Chenton Day & Night Tablets "C.M."',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "中美兄弟製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 23770,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/6c8ab930-8a9f-4790-a90b-d200977f70d4_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/6c8ab930-8a9f-4790-a90b-d200977f70d4_1?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/6c8ab930-8a9f-4790-a90b-d200977f70d4_2?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_6b88a7b6-c70d-4952-b68f-e881e804d4e1?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 5261,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002610",
                    "成分名稱": "PSEUDOEPHEDRINE HCL",
                    "處方標示": "Each Day tablet contains",
                },
            },
            {
                "source": 43,
                "row": 5262,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "500.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each Day tablet contains",
                },
            },
            {
                "source": 43,
                "row": 5263,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "Each Night Tablet contains?G",
                },
            },
            {
                "source": 43,
                "row": 5264,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002610",
                    "成分名稱": "PSEUDOEPHEDRINE HCL",
                    "處方標示": "Each Night Tablet contains?G",
                },
            },
            {
                "source": 43,
                "row": 5265,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "500.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each Night Tablet contains?G",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第049524號",
                "review": "unreviewed",
                "row": 21845,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    assert not old.resolve(tablet, "night")["interaction_queries"]
    whole = book.resolve(tablet)
    assert whole["timed_label"]["selectable"] and whole["mapping"] == "ambiguous"
    assert whole["prior_page_stop"] == old.resolve(tablet)["page_stop"]
    assert not whole["mechanisms"] and not whole["interaction_queries"]
    day = book.resolve(tablet, "day")
    night = book.resolve(tablet, "night")
    assert set(day["mechanisms"]) == {"acetaminophen", "pseudoephedrine"}
    assert set(night["mechanisms"]) == set(day["mechanisms"]) | {"chlorpheniramine"}
    assert all(
        c["raw"]["處方標示"] == "Each Night Tablet contains?G"
        for c in night["components"]
    )
    assert not old.resolve(tablet, "day")["mechanisms"]
    for source, key, value in (
        (39, "box_urls", []),
        (37, "劑型", "膜衣錠"),
        (43, "含量", "13.000000"),
        (43, "處方標示", "Each Night Tablet contains"),
    ):
        bad = deepcopy(tablet)
        next(
            e["attributes"]
            for e in bad["edges"]
            if e["source"] == source
            and (source != 43 or e["attributes"]["處方標示"].endswith("?G"))
        )[key] = value
        for part in ("day", "night"):
            assert not book.resolve(bad, part)["interaction_queries"]
    batch.basis_checks[tablet["permit"]].marks = ("day", "night")
    with pytest.raises(ValueError, match="Changed unit evidence"):
        old.extend(batch, version)


def test_aggregate_pin_preserves_each_original_sha256_and_order(monkeypatch):
    from hashlib import sha256

    from pharmacy_mcp.infrastructure.providers import tw_profile as provider

    original = {
        "20261214o": "454f62d76a55fbd36ff08d3b85f3cf8665d6a1b598087d361ce52185044d6bc2",
        "20261214p": "b19bb2c37b478e41801613aad327d84c460016ab629c55a73b14fc36944aff2d",
        "20261214q": "2a92aab4f69b40634c8ae964725fb3ae6996bf9eb96e4c192d6679c119874776",
        "20261214r": "dfe1a7a146ab494766291187cdb580eabb50f78fd163107253608e7b3ebdf408",
        "20261214s": "6f8be3378159304d94aaa91898ff20a917df04fb0ebf3f3f2d98aeed4f6e179b",
        "20261214t": "73cb9ce4515235a5e57e26b5b9b2af24682592c58ac67e1aacee853cb6fa5778",
        "20261214u": "be0e1533ce23e82df848350bcaeff08450f258c87322c8e72a94f84d969286ee",
        "20261214v": "b4b3ab06691d7f2f5da1f5297ab1ecce2fbade9390a05d2337eaf1d534478191",
        "20261214w": "f706c0413d7f03a6c9256942700c05495a0bc89ae745373202dcae12a092d97a",
        "20261214x": "2538c55030e9dd7307e5f72561def23f37bce4daee3c3e4d9ece5408d643a3dd",
        "20261214y": "568708b0d0643c6c211d922e47e9b208143b1488195d3efaded70979cb9229b7",
        "20261214z": "98197389037fa4a8420a9d1c85d28895ebcb0f09c1f6a5cdc0c648ccaab66cbf",
        "20261214aa": "12dcaf3d980faeb753c220eab5259202dce14775ee5307aadb211b798a4961ef",
        "20261214ab": "9ed5fc1d9c9dc64e96cb56e3cb345838a41e52062b6ab6e67833239b029c2a82",
        "20261214ac": "2b6799147cfcd02b7a8550090380a15e5116f761c3528c668b1e0431ed633033",
        "20261214ad": "d98dd116b3bdd9eb8864b794a9d8f27eae574134af1666fb771ad77e32f9d8e1",
        "20261214ae": "1d1216d7c5fe20a702f527e91719a35c2435d83c81dac7934822f66fedda49cb",
        "20261214af": "bb9f035326718f9077250372d3d359b3f7cdf11fc9051da770a9582f6b18e0fd",
        "20261214ag": "e5e5571c87bedb084a1d3c3f9a77239f76ad1c7e1f6c8964cf88f44499560b2c",
        "20261214ah": "91c35f91a1e5fdb6bfc5f69d5b596e2b3c1dc6f472c7fd8ee2c8006d93299a2a",
        "20261214ai": "d7f33d218c707d5ce064cc139bd530c6c6b254ccc0efbd6b1829a9b715fabb3f",
        "20261214aj": "cb29dffa95e9eb968c238d1571ac84d8b1239077f1e16106d9117ec60a85b6f2",
        "20261214ak": "3c6b340c83e31bdcbf3379f32f7a0d2bf2be950d5e7eeffad8b17c093807c842",
        "20261214al": "d00b97c7c8485c8e483aa05ca17a220936b88343d0c1fa7313640f76eaed6dfa",
        "20261214am": "db8915459dd4896652c55989ddf131108a909800c5844b2bb0ed41fd906a11c0",
        "20261214an": "4dddf6bbcdd8df79ac6760f1f85073b16042f12a65c44014062c5d21850f8fe6",
        "20261214ao": "edfb054ae7979681f67ded3de0808609630c5331842f1a3ad95759c492c7766a",
        "20261214ap": "6de721ee6a465c3e0cbb832375219ff3b424e7a2202be3731ed65bdd1732acad",
        "20261214aq": "ae83a6825cba379f661d8d8fcad635f2c78cd5353e111fa923b9991657504199",
        "20261214ar": "f0cc000d4618952ea9f1f2e9924ae5770f14912a33d4ced22f0fa19389c98ec5",
        "20261214as": "6ee58dc29910710f316f9925641d5dc2ebb033bd24562bb0c0c74489ed96756b",
        "20261214at": "51fb8ca65aed9c3e2717bd3ac2b844b65bcf262ff8555a93ae0e8946868234b1",
        "20261214au": "111a83f30f1216966a11d01307f2fc418c7776a6f4384e85bfc95c228abbe6ff",
        "20261214av": "5e453eef2d995260e652df11299f3b308d04f98f5b87abf2a1203ec5f5bcbcfd",
    }
    batches = provider._pinned_mechanisms()
    assert tuple(batches)[: len(original)] == tuple(original)
    for key, expected in original.items():
        assert sha256(batches[key]).hexdigest() == expected, key
    monkeypatch.setattr(provider, "_MECHANISMS", tuple(reversed(provider._MECHANISMS)))
    with pytest.raises(ValueError, match="Changed mechanism source set"):
        provider.load_profiles.__wrapped__("20261214o")


@pytest.mark.parametrize("key", ["20261214o", "20261214p", "20261214ar", "20261214av"])
def test_pinned_mechanisms_detect_byte_drift_even_for_old_queries(monkeypatch, key):
    from pharmacy_mcp.infrastructure.providers import tw_profile as provider

    def changed(name):
        raw = read_batch(name)
        return raw + b" " if name == f"tw_profile_mechanisms_{key}.json" else raw

    monkeypatch.setattr(provider, "read_batch", changed)
    with pytest.raises(ValueError, match="Changed mechanism source set"):
        provider.load_profiles.__wrapped__(key)
    with pytest.raises(ValueError, match="Changed mechanism source set"):
        provider.load_profiles.__wrapped__("20261214o")


def test_payment_salt_mismatch_does_not_resolve_a_stopped_permit():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ar")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214as.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第034818號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 68109,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "為您好感冒膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2027/01/17",
                    "申請商名稱": "永勝藥品工業股份有限公司",
                    "申請商統一編號": "30853589",
                    "異動日期": "2024/11/18",
                    "發證日期": "1992/01/17",
                    "舊證字號": "",
                    "英文品名": "GOOD FOR YOU ANTI-COLD CAPSULES",
                    "製程": "",
                    "製造商名稱": "永勝藥品工業股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 23245,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "為您好感冒膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "永勝藥品工業股份有限公司",
                    "申請商統一編號": "30853589",
                    "異動日期": "2024/11/18",
                    "發證日期": "1992/01/17",
                    "英文品名": "GOOD FOR YOU ANTI-COLD CAPSULES",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "永勝藥品工業股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 3503,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/50de4764-ff40-4cf6-926e-364938591f5a?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第034818號"
                    ],
                },
            },
            {
                "source": 42,
                "row": 2693,
                "relation": "appearance",
                "attributes": {
                    "刻痕": "無",
                    "外觀圖檔連結": "https://mcp.fda.gov.tw/insert/shapeImg/493b34a0-2ccb-4efb-b0b2-6f691db66ea2?c=o",
                    "外觀尺寸": "21",
                    "形狀": "膠囊",
                    "標註一": "ANTICOLD",
                    "標註二": "",
                    "顏色": "紅;;;透明",
                },
            },
            {
                "source": 43,
                "row": 26385,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "200.000000",
                    "含量單位": "MG",
                    "含量描述": "200",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26386,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "166.000000",
                    "含量單位": "MG",
                    "含量描述": "166",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26387,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26388,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "8",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26389,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26390,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "25",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第034818號",
                "review": "unreviewed",
                "row": 23245,
                "source": 37,
            },
            {
                "assertion": "affirmed",
                "comparator": None,
                "concept": "common_cold_symptom_relief",
                "direction": None,
                "document_sha256": "60ad882436cc2c622354affd14da0c7bed72f688f870518d6d14ee03bd018add",
                "effective_on": None,
                "exposure": None,
                "extractor": "tw-section2-v1",
                "kind": "indication",
                "observed_at": "2026-12-14T02:39:13.896016Z",
                "origin": "label",
                "paragraph": 1,
                "permit": "衛署藥製字第034818號",
                "population": "unspecified",
                "review": "unreviewed",
                "row": 3503,
                "section": "2",
                "source": 39,
                "url": "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第034818號",
            },
        ],
        "facts_truncated": False,
    }
    before = old.resolve(data)
    after = book.resolve(data)
    panel = after.pop("panel_comparison")
    assert after == before and after["mapping"] == "ambiguous"
    assert after["formulation_stop"] == "missing_basis"
    assert not after["mechanisms"] and not after["interaction_queries"]
    assert panel["stop"] == "payment_salt_conflict"
    pay = panel["payment"]
    assert pay["tfda_name"] == "DEXTROMETHORPHAN HBR"
    assert pay["payment_component"] == "DEXTROMETHORPHAN HCL 10 MG"
    assert len(pay["periods"]) == 5
    for bad in (dict(data, edges_truncated=True), dict(data, facts_truncated=True)):
        assert "panel_comparison" not in book.resolve(bad)
    for source, key, value in [
        (39, "box_urls", []),
        (37, "劑型", "錠劑"),
        (43, "成分名稱", "DEXTROMETHORPHAN HCL"),
    ]:
        changed = deepcopy(data)
        next(
            e["attributes"]
            for e in changed["edges"]
            if e["source"] == source
            and (source != 43 or e["attributes"]["成分代碼"] == pay["tfda_code"])
        )[key] = value
        stopped = book.resolve(changed)
        assert not stopped["interaction_queries"] and "panel_comparison" not in stopped
    batch.comparisons[data["permit"]].payment.periods.pop()
    with pytest.raises(ValueError, match="Changed comparison evidence"):
        old.extend(batch, version)


def test_payment_discrepancy_preserves_blank_amount_and_stops_on_drift():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214as")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214at.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第033209號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 53331,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": '"井田 " 感樂感冒液',
                    "劑型": "內服液劑",
                    "有效日期": "2030/11/15",
                    "申請商名稱": "井田國際醫藥廠股份有限公司",
                    "申請商統一編號": "24430803",
                    "異動日期": "2025/06/25",
                    "發證日期": "1990/11/15",
                    "舊證字號": "",
                    "英文品名": 'CONLO COLD SOLUTION "CHIN TERG"',
                    "製程": "",
                    "製造商名稱": "井田國際醫藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 16400,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": '"井田 " 感樂感冒液',
                    "劑型": "內服液劑",
                    "申請商名稱": "井田國際醫藥廠股份有限公司",
                    "申請商統一編號": "24430803",
                    "異動日期": "2025/06/25",
                    "發證日期": "1990/11/15",
                    "英文品名": 'CONLO COLD SOLUTION "CHIN TERG"',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "井田國際醫藥廠股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 22419,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/insert/pdfcasefile/i_5b4c4d0b-25fb-472b-bdb8-2081643f8a2e?c=2"
                    ],
                },
            },
            {
                "source": 43,
                "row": 75239,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "",
                    "含量單位": "MG",
                    "含量描述": "(10MG)",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 75240,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "",
                    "含量單位": "MG",
                    "含量描述": "(0.5MG)",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 75241,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "",
                    "含量單位": "MG",
                    "含量描述": "(0.3MG)",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 75242,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "",
                    "含量單位": "MG",
                    "含量描述": "(2.66MG)",
                    "成分代碼": "4800001420",
                    "成分名稱": "GUAIACOL GLYCERYL ETHER (EQ TO GUAIFENESIN)",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
            {
                "source": 43,
                "row": 75243,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "",
                    "含量單位": "MG",
                    "含量描述": "(0.08MG)",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS;",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    before = old.resolve(data)
    after = book.resolve(data)
    panel = after.pop("panel_comparison")
    assert after == before and after["formulation_stop"] == "missing_amount"
    assert not after["mechanisms"] and not after["interaction_queries"]
    assert panel["printed_mg_by_document"] == ["2.66"]
    assert panel["payment"]["components"][-1].endswith("2.67 MG/ML")
    assert len(panel["payment"]["periods"]) == 3
    for bad in (dict(data, edges_truncated=True), dict(data, facts_truncated=True)):
        assert "panel_comparison" not in book.resolve(bad)
    for source, key, value in [(39, "insert_urls", []), (43, "含量", "2.67")]:
        changed = deepcopy(data)
        next(
            e["attributes"]
            for e in changed["edges"]
            if e["source"] == source
            and (source != 43 or e["attributes"]["成分代碼"] == panel["tfda_code"])
        )[key] = value
        stopped = book.resolve(changed)
        assert not stopped["interaction_queries"] and "panel_comparison" not in stopped
    for item in batch.payment_checks.values():
        assert (
            len(item.documents)
            == len(item.printed_mg_by_document)
            == len(item.role_by_document)
        )
    batch.payment_checks[data["permit"]].payment.periods.pop()
    with pytest.raises(ValueError, match="Changed payment evidence"):
        old.extend(batch, version)


def test_registered_prescription_requires_both_versions_and_all_five_rows():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214at")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214au.json")
    )
    book = old.extend(batch, version)
    data = {
        "permit": "衛署藥製字第017299號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 34,
                "row": 129,
                "relation": "recall_notice",
                "attributes": {
                    "原因": "外盒之用法用量與查驗登記記載不符",
                    "回收分級": "第二級",
                    "批號": "00501",
                    "文號": "FDA風字第1010068552號函",
                    "日期": "2012/10/18",
                    "許可證持有者": "富生化學製藥股份有限公司",
                },
            },
            {
                "source": 34,
                "row": 1255,
                "relation": "recall_notice",
                "attributes": {
                    "原因": "食品廠接受委託進行鋁箔壓包（PTP）分裝",
                    "回收分級": "第二級",
                    "批號": "",
                    "文號": "",
                    "日期": "2012/11/16",
                    "許可證持有者": "富生化學製藥股份有限公司",
                },
            },
            {
                "source": 36,
                "row": 63612,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": '"嘉林"感冒效膠囊',
                    "劑型": "膠囊劑",
                    "有效日期": "2029/12/25",
                    "申請商名稱": "嘉林藥品有限公司",
                    "申請商統一編號": "13120345",
                    "異動日期": "2025/01/14",
                    "發證日期": "1990/07/11",
                    "舊證字號": "01017299",
                    "英文品名": 'Comakin Capsules "C.L."',
                    "製程": "",
                    "製造商名稱": "國嘉製藥工業股份有限公司幼獅三廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 23615,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": '"嘉林"感冒效膠囊',
                    "劑型": "膠囊劑",
                    "申請商名稱": "嘉林藥品有限公司",
                    "申請商統一編號": "13120345",
                    "異動日期": "2025/01/14",
                    "發證日期": "1990/07/11",
                    "英文品名": 'Comakin Capsules "C.L."',
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "國嘉製藥工業股份有限公司幼獅三廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 6208,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/0d004887-0d9f-4f5e-8656-5254079cfde6?c=2"
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第017299號"
                    ],
                },
            },
            {
                "source": 42,
                "row": 126,
                "relation": "appearance",
                "attributes": {
                    "刻痕": "無",
                    "外觀圖檔連結": "https://mcp.fda.gov.tw/insert/shapeImg/5a2e6798-cb67-40b7-8050-02e33dbb10c2?c=o",
                    "外觀尺寸": "21",
                    "形狀": "膠囊",
                    "標註一": "FS C09",
                    "標註二": "",
                    "顏色": "紅;;;透明",
                },
            },
            {
                "source": 43,
                "row": 2861,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "210.000000",
                    "含量單位": "MG",
                    "含量描述": "210",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 2862,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "150.000000",
                    "含量單位": "MG",
                    "含量描述": "150",
                    "成分代碼": "2808600900",
                    "成分名稱": "ETHENZAMIDE (ETHOXYBENZAMIDE)",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 2863,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 2864,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 2865,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "25",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH CAPSULE CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [
            {
                "assertion": "affirmed",
                "concept": "common_cold_symptom_relief",
                "extractor": "exact-field-v2",
                "field": "適應症",
                "kind": "indication",
                "origin": "permit_field",
                "permit": "衛署藥製字第017299號",
                "review": "unreviewed",
                "row": 23615,
                "source": 37,
            }
        ],
        "facts_truncated": False,
    }
    before, after = old.resolve(data), book.resolve(data)
    assert after["mapping"] == "mapped" and before["mapping"] == "ambiguous"
    assert after["prior_page_stop"] == before["page_stop"]
    assert after["components"] == before["components"]
    assert set(after["mechanisms"]) == {c["ingredient"] for c in before["components"]}
    rx = after["prescription_check"]
    assert rx["insert_text"] == rx["history"][0]["printed"] == "dI-Methylephedrine HCI"
    assert rx["history"][1]["printed"] == "dl-Methylephedrine HCl"
    assert rx["names"][rx["code"]] == "DL-METHYLEPHEDRINE HCL"
    assert rx["scope"] == "registered_formula_only"
    assert len(rx["payment"]["periods"]) == 4
    for bad in (
        dict(data, permit="衛署藥製字第032043號"),
        dict(data, edges_truncated=True),
        dict(data, facts_truncated=True),
    ):
        assert "prescription_check" not in book.resolve(bad)
    for key, value in [
        ("成分名稱", "dI-Methylephedrine HCI"),
        ("含量", "1"),
        ("含量單位", "G"),
        ("處方標示", ""),
        (None, None),
    ]:
        changed = deepcopy(data)
        row = next(
            e
            for e in changed["edges"]
            if e["source"] == 43 and e["attributes"]["成分代碼"] == rx["code"]
        )
        if key:
            row["attributes"][key] = value
        else:
            changed["edges"].remove(row)
        rejected = book.resolve(changed)
        assert rejected["mapping"] != "mapped" and "prescription_check" not in rejected
        assert not rejected["interaction_queries"] and not rejected["mechanisms"]
    batch.prescription.history[0].printed = rx["pdf_text"]
    with pytest.raises(ValueError, match="Changed detailed prescription"):
        old.extend(batch, version)


def test_conflicting_labels_are_additive_and_never_overwrite_earlier_panels():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214au")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214av.json")
    )
    before = set(old.comparisons)
    book = old.extend(batch, version)
    assert set(old.comparisons) == before
    assert set(book.comparisons) == before | set(batch.comparisons)
    unit = book.comparisons["衛署藥製字第027096號"]
    maker = book.comparisons["衛署藥製字第046615號"]
    assert unit.prior_stop == "name_conflict" and unit.basis_by_document == [
        None,
        "per_tablet",
    ]
    assert maker.prior_stop == "missing_basis" and maker.basis_by_document == [
        "per_tablet",
        None,
    ]
    for panel in (unit, maker):
        record = {
            "formula_exports": {"37": next(iter(panel.signatures))},
            "edges": [],
            "edges_truncated": False,
            "facts_truncated": False,
        }
        assert not panel.matches(
            record, {"formulation_stop": panel.prior_stop, "mapping": "ambiguous"}
        )
    batch.comparisons["衛署藥製字第027096號"].basis_by_document[1] = "per_capsule"
    with pytest.raises(ValueError, match="Changed comparison evidence"):
        old.extend(batch, version)


@pytest.mark.parametrize("iv", [False, True])
def test_azole_solution_requires_exact_strength_and_separate_evidence(iv):
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214av")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214aw.json")
    )
    book = old.extend(batch, version)
    p = "衛署藥製字第050129號" if iv else "衛署藥製字第047443號"
    title = {
        "中文品名": "宜克黴落靜脈注射液 10 毫克/毫升"
        if iv
        else '"黃氏" 速克黴內服液劑',
        "劑型": "注射劑" if iv else "內服液劑",
    }
    record = {
        "permit": p,
        "facts": [],
        "edges_truncated": False,
        "facts_truncated": False,
        "formula_exports": book.strengths.exports[1],
        "edges": [
            {"source": 36, "row": 1, "attributes": title.copy()},
            {"source": 37, "row": 1, "attributes": title},
            {
                "source": 39,
                "row": 2,
                "attributes": {
                    "insert_urls": ["https://mcp.fda.gov.tw/exportpdf/" + p]
                },
            },
            {
                "source": 43,
                "row": 3,
                "attributes": {
                    "成分代碼": "0812203500",
                    "成分名稱": "ITRACONAZOLE",
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "處方標示": "Each ml contains：" if iv else "EACH ML CONTAINS:",
                },
            },
        ],
    }
    assert old.resolve(record)["unit_stop"]["reason"] == "mechanism_unavailable"
    result = book.resolve(record)
    unit = result["solution_unit"]
    assert unit["basis"] == ("concentrate_ml" if iv else "oral_ml")
    assert unit["mixed_mg_per_ml"] == ("3.33" if iv else None)
    assert (
        unit["unit_mg"] == "10"
        and result["mechanisms"]["itraconazole"]["section"] == "10.2"
    )
    assert not result["us_references"] and "oral_unit" not in result
    for i, k, v in [
        (0, "劑型", "膠囊劑"),
        (1, "中文品名", "別品"),
        (2, "insert_urls", []),
        (3, "含量", "3.330000"),
        (3, "處方標示", "Each Capsule contains："),
    ]:
        bad = deepcopy(record)
        bad["edges"][i]["attributes"][k] = v
        stopped = book.resolve(bad)
        assert (
            "solution_unit" not in stopped
            and not stopped["mechanisms"]
            and not stopped["interaction_queries"]
        )
    for changed in (
        {"edges_truncated": True},
        {"facts_truncated": True},
        {"formula_exports": {}},
        {"edges": record["edges"][1:]},
        {
            "facts": [
                {
                    "origin": "label",
                    "kind": "route",
                    "concept": "oral",
                    "assertion": "affirmed",
                    "url": unit["source"]["url"],
                    "document_sha256": "0" * 64,
                }
            ]
        },
    ):
        assert not book.resolve(record | changed)["interaction_queries"]
    batch.units[p].mixed_mg_per_ml = None if iv else "3.33"
    with pytest.raises(ValueError, match="Changed solution evidence"):
        old.extend(batch, version)


def test_stopped_history_requires_the_same_snapshot_permit_and_unaltered_stop(
    monkeypatch,
):
    from pharmacy_mcp.infrastructure.providers import tw_profile as provider

    snapshot = "824cb66134a8e8fa4a614faa4b79fe3b8646cdf78adea113552355115a43f0c3"
    permit = "衛部藥輸字第026698號"
    printed = "衛部藥輸字第026308號"
    book, _ = provider.load_profiles("20261214aw")
    stop = book.unit_stops[permit].public_record()
    read = provider.unit_history
    history = read(snapshot, permit, stop)
    assert history and history["effective_on"] is None
    *html, pdf = history["documents"]
    assert len(html) == 6 and all(
        d["label_vial_mg"] == "200" and d["displayed_table_mg"] == "211.3" for d in html
    )
    assert html[1]["listed_update"] == "2026-08-11"
    assert pdf["identity"] == "different_permit" and pdf["printed_permits"] == [printed]
    assert pdf["usable_for_mapping"] is False
    panel = history["package_panel"]
    assert panel["permit_digits"] == "026698" and panel["displayed_mg"] == "200"
    assert panel["usable_for_mapping"] is False
    assert (
        len(panel["observations"]) == 2
        and panel["observations"][0]["sha256"] == panel["observations"][1]["sha256"]
    )
    other = history["other_registrations"][printed]
    assert other["劑型"] == "膜衣錠" and other["註銷日期"] == "2022/04/01"
    assert history["registry"]["劑型"] == "凍晶注射劑"
    assert (
        read(snapshot, printed, stop) is None and read("0" * 64, permit, stop) is None
    )
    with pytest.raises(ValueError, match="Changed azole stop"):
        read(snapshot, "衛署藥輸字第023648號", stop)
    monkeypatch.setattr(provider, "read_batch", lambda _: b"{}")
    with pytest.raises(ValueError, match="Changed azole history"):
        read(snapshot, permit, stop)


def test_azole_history_never_attaches_a_date_by_position_alone(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_azole_history import updates

    page = '<div data_popup="popup-history"><tr><td data-label="仿單更新時間">115/01/02</td><td><a href="/a">檢視</a></td></tr><a data-popup_close="popup-history"></a></div>'.encode()
    link = {"url": "https://mcp.fda.gov.tw/a", "filename": None}
    assert updates(page, [link]) == {link["url"]: "2026-01-02"}
    with pytest.raises(ValueError, match="Unbound"):
        updates(page.replace(b"/a", b"/b"), [link])
    with pytest.raises(ValueError):
        updates(page.replace(b"01/02", b"02/30"), [link])


def test_changed_package_image_requires_new_review(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import tw_azole_history as history

    record = {
        "edges": [{"source": 39, "attributes": {"insert_urls": [], "box_urls": ["a"]}}]
    }
    monkeypatch.setattr(history, "paired", lambda *_: ([], [b"changed", b"changed"]))
    with pytest.raises(ValueError, match="Review changed"):
        history.panel(tmp_path, history.TYFEND, record)


def test_group_basis_does_not_fill_export_rows_or_survive_drift():
    from copy import deepcopy

    from pharmacy_mcp.application.tw_profile import build_profile
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch, ProfileFilters
    from pharmacy_mcp.infrastructure.providers.ddi import load_graph
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    # r12 TFDA 36/37/39/43 projection, retaining original row ids and blank markers.
    record = {
        "permit": "衛署藥製字第049170號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 66302,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "服舒感朗膠囊",
                    "劑型": "膠囊劑",
                    "有效日期": "2027/11/23",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2023/03/16",
                    "發證日期": "2007/11/23",
                    "舊證字號": "",
                    "英文品名": "Fusukenron Capsules",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 21841,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "服舒感朗膠囊",
                    "劑型": "膠囊劑",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2023/03/16",
                    "發證日期": "2007/11/23",
                    "英文品名": "Fusukenron Capsules",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 23283,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/198f4fe9-2aa9-4ed6-9f80-817cc35633d4?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/53534911-8255-413c-9c53-98a51356735a_11?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/53534911-8255-413c-9c53-98a51356735a_1?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/53534911-8255-413c-9c53-98a51356735a_4?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/53534911-8255-413c-9c53-98a51356735a_7?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第049170號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 106569,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "8.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810101000",
                    "成分名稱": "THIAMINE NITRATE",
                    "處方標示": "Each capsule contains：",
                },
            },
            {
                "source": 43,
                "row": 106570,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106571,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106572,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "30.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106573,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106574,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "3.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "8810200400",
                    "成分名稱": "RIBOFLAVIN (VIT B2)",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106575,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "300.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "",
                },
            },
            {
                "source": 43,
                "row": 106576,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "60.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    old, version = load_profiles("20261214aw")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ax.json")
    )
    book = old.extend(batch, version)
    before = old.resolve(record)
    assert before["formulation_stop"] == "missing_basis" and not before["mechanisms"]
    product = book.resolve(record)
    assert product["mapping"] == "mapped" and len(product["interaction_queries"]) == 8
    assert product["prior_package_review"] == before["package_review"]
    assert product["prior_package_stop"] == before["page_stop"]
    group = product["grouped_prescription"]
    assert group["scope"] == "label_formula_only" and group["basis"] == "per_capsule"
    assert group["printed_mg"]["2808000100"] == "300"
    assert sum(not c["raw"]["處方標示"] for c in product["components"]) == 7
    assert product["components"] == before["components"]
    # This product has a per-capsule strength only. Keep the study arms separate.
    data = build_profile(
        [record], book, load_graph(), ProfileFilters(interactor="warfarin"), 10
    )
    lookups = {item["query"]: item for item in data["ddi"]}
    assert len(lookups) == 8
    assert {name for name, item in lookups.items() if item["result"]["claims"]} == {
        "acetaminophen"
    }
    scope = lookups["acetaminophen"]["study_scope"]
    assert len(scope["study_daily_mg"]) == 4
    assert scope["label_daily_mg"] is None and scope["same_daily_amount"] is None
    assert scope["product_effect"] == "not_established"
    for key, value in [
        ("處方標示", "Each capsule contains："),
        ("含量", "60.1"),
        ("含量單位", "G"),
        ("成分代碼", "2808000100"),
    ]:
        changed = deepcopy(record)
        changed["edges"][-1]["attributes"][key] = value
        result = book.resolve(changed)
        assert "grouped_prescription" not in result and not result["mechanisms"]
    for flag in ("edges_truncated", "facts_truncated"):
        result = book.resolve({**record, flag: True})
        assert (
            not result["interaction_queries"] and "grouped_prescription" not in result
        )
    batch.grouped_prescription.printed_mg["4800002800"] = "61"
    with pytest.raises(ValueError, match="Changed grouped"):
        old.extend(batch, version)


def test_grouped_table_rejects_duplicate_or_partially_specified_groups(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_profile_verify import grouped_rows

    cols = ["成分類別", "成分代碼", "成分名稱", "含量描述", "含量", "單位"]
    header = "".join(f'<th scope="col">{k}</th>' for k in cols)
    body = ""
    for n in range(8):
        cells = ["主成分", str(1000000000 + n), "example", "1.000000", "", "MG"]
        body += (
            "<tr>"
            + "".join(
                f'<td data-label="{k}">{v}</td>'
                for k, v in zip(cols, cells, strict=True)
            )
            + "</tr>"
        )
    heading = '<table class="table"><thead><tr><th scope="col">處方標示</th><td>Each capsule contains：</td></tr></thead></table>'
    block = f'<div data_popup="popup-element">{heading}<table class="table"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table><a data-popup_close="popup-element"></a></div>'
    assert len(grouped_rows(block)[0]) == 8
    for bad in (
        block.replace(heading, heading * 2),
        block.replace("capsule", "tablet"),
        block.replace("1000000001", "1000000000"),
        block.replace(">MG<", "><", 1),
        block.replace(">主成分<", ">賦形劑<", 1),
    ):
        with pytest.raises(ValueError):
            grouped_rows(bad)


@pytest.mark.asyncio
async def test_isomer_evidence_compares_pet_arms_without_transfer(
    tmp_path, monkeypatch
):
    lhs, rhs = "dl-methylephedrine", "pseudoephedrine"
    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [("1212001813", "DL-METHYLEPHEDRINE HCL")],
            "L": [("1212002610", "PSEUDOEPHEDRINE HCL")],
            "M": [("1212001813", "D-METHYLEPHEDRINE HCL")],
        },
    )
    data = await read(harness, "K", compare_permit="L")
    assert not data["ddi"]
    a, b = data["products"]
    studies = a["mechanisms"][lhs]["isomer_evidence"]["studies"]
    assert len(studies) == 5
    assert [s["direction"] for s in studies[1]["responses"]] == ["decrease", "increase"]
    assert studies[3]["participants"] == 9 and studies[4]["participants"] is None
    assert b["mechanisms"][rhs]["isomer_evidence"]["studies"] == studies[-1:]
    assert set(data["labels"]) == {lhs, rhs}
    (row,) = data["comparison"]["components"]
    assert row["target"] == "unknown" and row["same_target_action"] is None
    pet = row["shared_pet"]
    assert pet["region"] == "striatum" and pet["pmid"] == "39242643"
    assert pet["direct_p_value"] is None and pet["product_effect"] == "not_established"
    assert pet["reference"]["occupancy_percent"] == 6.2
    assert pet["left"]["p_vs_placebo"] == 0.92 and pet["right"]["p_vs_placebo"] == 0.009
    reverse = await read(harness, "L", compare_permit="K")
    assert reverse["comparison"]["components"][0]["shared_pet"] == {
        **pet,
        "left": pet["right"],
        "right": pet["left"],
    }
    mismatch = await read(harness, "M", compare_permit="L")
    assert not mismatch["products"][0]["mechanisms"]
    assert mismatch["comparison"] == {"status": "insufficient_mapping"}
    other = await read(harness, "L", compare_permit="A")
    assert "shared_pet" not in other["comparison"]["components"][0]


def test_changed_placebo_reference_cannot_be_loaded():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ax")
    assert old.isomer_evidence is None
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ay.json")
    )
    batch.isomer_evidence.studies[-1].regions[0].arms[0].occupancy_percent = 6.1
    with pytest.raises(ValueError, match="Changed isomer evidence"):
        old.extend(batch, version)


@pytest.mark.asyncio
async def test_cough_challenges_keep_separate_endpoints_controls_and_subgroups(
    tmp_path, monkeypatch
):
    dxm = ("4800001010", "DEXTROMETHORPHAN HBR")
    gua = ("4800001420", "GUAIACOL GLYCERYL ETHER (EQ TO GUAIFENESIN)")
    etz = ("2808600900", "ETHENZAMIDE (ETHOXYBENZAMIDE)")
    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "K": [dxm],
            "L": [gua],
            "M": [dxm, gua],
            "N": [etz],
            "O": [gua, ("0000", "unknown")],
        },
    )
    data = await read(harness, "K", compare_permit="L")
    assert not data["ddi"]
    (row,) = data["comparison"]["components"]
    comp = row["capsaicin_comparison"]
    assert not comp["head_to_head"] and comp["relative_efficacy"] is None
    assert row["target"] == "unknown" and row["same_target_action"] is None
    assert [r["pmid"] for r in comp["left"]] == ["24995954"]
    assert {r["pmid"] for r in comp["right"]} == {"14665498", "19121573"}
    assert {r["stratum"] for r in comp["right"]} == {"acute_viral_URI", "healthy", None}
    rev = await read(harness, "L", compare_permit="K")
    assert rev["comparison"]["components"][0]["capsaicin_comparison"] == {
        **comp,
        "left": comp["right"],
        "right": comp["left"],
    }
    combo = await read(harness, "M")
    assert not combo["comparison"] and not combo["ddi"]
    studies = {
        k: {s["pmid"]: s for s in v["endpoint_evidence"]["studies"]}
        for k, v in combo["products"][0]["mechanisms"].items()
    }
    d, g = studies["dextromethorphan"], studies["guaifenesin"]
    assert len(d) == 4 and len(g) == 5 and not d.keys() & g.keys()
    assert d["8680708"]["model"] == "cultured_cells"
    assert d["24995954"]["count_basis"] == "completed"
    pressure, frequency, severity = d["11045895"]["observations"]
    assert (
        pressure["p_value"] == 0.019
        and pressure["result"] == "difference_direction_unspecified"
    )
    assert frequency["result"] == severity["result"] == "no_significant_difference"
    assert (
        g["24003241"]["participants"] == 378
        and g["24003241"]["count_basis"] == "enrolled"
    )
    assert g["26462765"]["observations"][-1]["stratum"] == "expectorating_subset"
    rat = await read(harness, "N", compare_permit="L")
    item = rat["products"][0]["mechanisms"]["ethenzamide"]
    assert (
        item["contrast"]["pmid"] == "32147623"
        and item["contrast"]["status"] == "unresolved"
    )
    assert item["endpoint_evidence"]["studies"][0]["pmid"] == "33342935"
    assert (
        item["target"] is None
        and "capsaicin_comparison" not in rat["comparison"]["components"][0]
    )
    incomplete = await read(harness, "O", compare_permit="K")
    assert not incomplete["products"][0]["mechanisms"] and incomplete["comparison"] == {
        "status": "insufficient_mapping"
    }


def test_cannot_reassign_cough_sound_result_to_cough_frequency():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, version = load_profiles("20261214ay")
    assert not old.endpoint_evidence
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214az.json")
    )
    study = batch.endpoint_evidence["dextromethorphan"].studies[-1]
    study.observations[1].p_value = study.observations[0].p_value
    with pytest.raises(ValueError, match="Changed endpoint evidence"):
        old.extend(batch, version)


@pytest.mark.asyncio
async def test_probe_measurements_are_not_warfarin_exposure_or_chemical_identity(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()

    def codes(name):
        return list(book.ingredients[name].names.items())[:1]

    raw = "potassium guaiacolsulfonate"
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "N": codes("noscapine"),
            "P": codes(raw),
            "U": codes("bromovalerylurea"),
            "Z": codes("noscapine") + [("0000", "unknown")],
        },
    )
    case = await read(h, "N", interactor="losartan")
    (link,) = case["ddi"]
    assert set(link["result"]["research"]) == {"20668444"}
    group = case["products"][0]["mechanisms"]["noscapine"]["endpoint_evidence"]
    studies = {s["pmid"]: s for s in group["studies"]}
    assert studies["527635"]["observations"][0]["result"] == "superiority_not_shown"
    assert studies["16109080"]["participants"] == 21
    for pmid in ("20233183", "24046330"):
        assert studies[pmid]["model"] == "in_vitro_model"
        assert studies[pmid]["observations"][-1]["result"] == "predicted_increase"
    no_direct = await read(h, "N", interactor="warfarin")
    assert not no_direct["ddi"][0]["result"]["claims"]
    identity = (await read(h, "P"))["products"][0]["mechanisms"][raw]
    assert identity["identity_evidence"]["studies"][0]["pmid"] == "6491940"
    assert identity["target"] is None
    (rat,) = identity["endpoint_evidence"]["studies"]
    assert rat["pmid"] == "20321635" and rat["model"] == "animal"
    assert "abstract_sha256" not in rat and rat["participants"] is None
    assert rat["human_expectorant_effect"] is None
    assert rat["observations"][0]["result"] == "no_effect_observed"
    assert [p["page"] for p in rat["pages"]] == [220, 221, 222, 223]
    (trial,) = identity["regimen_evidence"]["studies"]
    assert (
        trial["exposed"] == 98
        and trial["comparator"] == 108
        and trial["isolated_effect"] is None
    )
    assert trial["cointerventions"] == ["intravenous ribavirin"]
    sedation = (await read(h, "U"))["products"][0]["mechanisms"]["bromovalerylurea"][
        "endpoint_evidence"
    ]
    assert [s["pmid"] for s in sedation["studies"] if s["model"] == "human"] == [
        "8422741"
    ]
    stopped = await read(h, "Z", interactor="losartan")
    assert not stopped["products"][0]["mechanisms"] and not stopped["ddi"]


def test_reject_promotion_of_model_to_observed_effect():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214az")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214ba.json")
    )
    batch.endpoint_evidence["noscapine"].studies[-1].observations[0].result = "increase"
    with pytest.raises(ValueError, match="ingredient study scope"):
        prior.extend(batch, digest)


@pytest.mark.asyncio
async def test_disposition_cannot_merge_vitamin_derivatives_or_age_groups(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()

    def first(name):
        return next(iter(book.ingredients[name].names.items()))

    harness = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "A": [first("thiamine")],
            "B": [first("thiamine disulfide")],
            "C": [first("chlormezanone")],
            "D": [first("chlorzoxazone"), ("0000", "unknown")],
        },
    )
    a = await read(harness, "A", interactor="trimethoprim")
    b = await read(harness, "B", interactor="trimethoprim")
    c = await read(harness, "C")
    d = await read(harness, "D", interactor="midazolam")
    assert a["ddi"][0]["result"]["claims"][0]["affected"] == "thiamine"
    assert not b["ddi"][0]["result"]["claims"]
    group = b["products"][0]["mechanisms"]["thiamine disulfide"]["endpoint_evidence"]
    assert {s["model"] for s in group["studies"]} == {"animal", "in_vitro"}
    assert (
        group["product_effect"] == "not_established"
        and group["clinical_target"] is None
    )
    group = c["products"][0]["mechanisms"]["chlormezanone"]["endpoint_evidence"]
    age, repeat = group["studies"]
    assert age["participants"] == 13 and repeat["participants"] is None
    assert "7 of 10" in repeat["observations"][0]["stratum"]
    assert not d["products"][0]["mechanisms"] and not d["ddi"]


def test_endpoint_absent_doi_still_requires_pinned_pubmed_abstract():
    from pharmacy_mcp.domain.models.tw_experimental import Abstract, EndpointStudy
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214bb")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bc.json")
    )
    group = batch.endpoint_evidence["carbinoxamine"]
    dog, human = group.studies
    assert dog.model == "animal" and human.model == "human"
    assert human.pmid == "7488301" and human.doi is None
    fields = human.model_dump()
    for key in ("doi", "abstract_sha256", "pmid"):
        with pytest.raises(ValueError):
            EndpointStudy.model_validate({k: v for k, v in fields.items() if k != key})
    with pytest.raises(ValueError):
        Abstract.model_validate({key: fields[key] for key in Abstract.model_fields})
    human.doi = "10.0000/unverified"
    with pytest.raises(ValueError, match="Changed disposition"):
        prior.extend(batch, digest)


@pytest.mark.asyncio
async def test_parent_metabolite_and_subjective_endpoints_remain_distinct(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()

    def first(name):
        return next(iter(book.ingredients[name].names.items()))

    h = make_profiles(
        tmp_path,
        monkeypatch,
        {
            "A": [first("tramadol")],
            "B": [first("diphenhydramine")],
            "C": [first("tramadol"), ("0000", "unknown")],
        },
    )
    a = await read(h, "A", interactor="paroxetine")
    group = a["products"][0]["mechanisms"]["tramadol"]["endpoint_evidence"]
    par, esc, phenotype = group["studies"]
    assert [v["result"] for v in par["observations"]] == [
        "increase",
        "decrease",
        "decrease",
        "no_significant_difference",
    ]
    assert [v["result"] for v in esc["observations"]] == [
        "decrease",
        "no_significant_difference",
    ]
    assert esc["participants"] == 15 and esc["count_basis"] == "completed"
    assert phenotype["participants"] == 20 and group["clinical_target"] is None
    assert set(a["ddi"][0]["result"]["research"]) == {"15903129"}
    b = await read(h, "B")
    studies = b["products"][0]["mechanisms"]["diphenhydramine"]["endpoint_evidence"][
        "studies"
    ]
    assert studies[-1]["observations"][-1]["result"] == "no_significant_difference"
    c = await read(h, "C", interactor="paroxetine")
    assert not c["products"][0]["mechanisms"] and not c["ddi"]


def test_regimen_does_not_establish_isolated_effect_or_change_denominator():
    from pharmacy_mcp.domain.models.tw_experimental import RegimenStudy
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214bc")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bd.json")
    )
    (trial,) = batch.regimen_evidence["potassium guaiacolsulfonate"].studies
    for override in (
        {"exposed": 206},
        {"isolated_effect": "improved"},
        {"cointerventions": []},
        {"comparator_regimen": trial.cointerventions},
    ):
        with pytest.raises(ValueError):
            RegimenStudy.model_validate({**trial.model_dump(), **override})
    trial.exposed, trial.comparator = trial.comparator, trial.exposed
    with pytest.raises(ValueError, match="regimen evidence"):
        prior.extend(batch, digest)


@pytest.mark.asyncio
async def test_predicted_exposure_is_not_a_measured_interaction(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    row = next(iter(book.ingredients["tipepidine"].names.items()))
    h = make_profiles(
        tmp_path, monkeypatch, {"T": [row], "U": [row, ("0000", "unknown")]}
    )
    result = await read(h, "T", interactor="quinidine")
    group = result["products"][0]["mechanisms"]["tipepidine"]["endpoint_evidence"]
    observed, mouse, model = group["studies"]
    assert observed["model"] == "human" and observed["participants"] is None
    assert (
        mouse["model"] == "animal" and mouse["observations"][0]["result"] == "increase"
    )
    assert (
        model["model"] == "pbpk_model"
        and model["observations"][0]["result"] == "predicted_increase"
    )
    assert not result["ddi"][0]["result"]["claims"]
    stopped = await read(h, "U", interactor="quinidine")
    assert not stopped["ddi"] and not stopped["products"][0]["mechanisms"]


def test_scanned_potassium_paragraph_rejects_other_arms_and_missing_pages():
    from pharmacy_mcp.domain.models.tw_experimental import RatWaterStudy
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    salt = "potassium guaiacolsulfonate"
    before, digest = load_profiles("20261214bd")
    assert salt not in before.endpoint_evidence
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214be.json")
    )
    (study,) = batch.endpoint_evidence[salt].studies
    for override in (
        {"participants": 141},
        {"participants": 72},
        {"model": "human"},
        {"effect_size": 0},
        {"human_expectorant_effect": "ineffective"},
        {"pages": study.pages[:-1]},
        {"pages": list(reversed(study.pages))},
        {"pages": [study.pages[0], *study.pages[1:3], study.pages[0]]},
        {"observations": [dict(study.observations[0].model_dump(), p_value=0.9)]},
        {"observations": [dict(study.observations[0].model_dump(), result="increase")]},
    ):
        with pytest.raises(ValueError):
            RatWaterStudy.model_validate({**study.model_dump(), **override})
    study.pages[-1].sha256 = "0" * 64
    with pytest.raises(ValueError, match="potassium salt"):
        before.extend(batch, digest)


@pytest.mark.asyncio
async def test_apronalide_keeps_signal_separate_from_clinical_evidence(
    tmp_path, monkeypatch
):
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    book, _ = load_profiles()
    ingredient = next(iter(book.ingredients["apronalide"].names.items()))
    h = make_profiles(
        tmp_path,
        monkeypatch,
        {"A": [ingredient], "U": [ingredient, ("000", "unknown")]},
    )
    product = (await read(h, "A"))["products"][0]
    item = product["mechanisms"]["apronalide"]
    signal = item["reporting_evidence"]
    assert signal["pmid"] == "28966270" and len(signal["strata"]) == 10
    assert (
        signal["ingredient_ror"]
        is signal["patient_incidence"]
        is signal["causality"]
        is None
    )
    skin = signal["strata"][1]
    assert skin["with_aiau"]["event"] == 132 and skin["without_aiau"]["event"] == 137
    assert skin["reported_relative_risk"] == 1.9 and skin["pearson_p"] == "<0.001"
    assert [s["pmid"] for s in item["endpoint_evidence"]["studies"]] == ["1213998"]
    assert not (await read(h, "U"))["products"][0]["mechanisms"]


def test_jader_rejects_borrowed_denominators_and_effects():
    from pharmacy_mcp.domain.models.tw_experimental import ReportingEvidence
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214be")
    assert not before.reporting_evidence
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bf.json")
    )
    signal = batch.reporting_evidence["apronalide"]
    for key, value in [
        ("causality", True),
        ("patient_incidence", 0.537),
        ("ingredient_ror", 7.58),
        ("reports_with_ingredient_data", 724),
    ]:
        with pytest.raises(ValueError):
            ReportingEvidence.model_validate({**signal.model_dump(), key: value})
    for key, value in [("other", 113), ("total", 609), ("percent", 37.1)]:
        data = signal.model_dump()
        data["strata"][1]["with_aiau"][key] = value
        with pytest.raises(ValueError):
            ReportingEvidence.model_validate(data)
    signal.strata[1].reported_relative_risk = 7.58
    with pytest.raises(ValueError, match="JADER"):
        before.extend(batch, digest)


def test_precaution_panel_preserves_heading_and_whole_permit_boundary():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch, PrecautionPanel
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    before, digest = load_profiles("20261214bf")
    assert not before.precautions
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bg.json")
    )
    panels = batch.precautions
    assert len(panels) == 43 and sum(len(p.items) for p in panels.values()) == 518
    permit = "衛署藥製字第048766號"
    panel = panels[permit]
    sections = panel.public()["sections"]
    assert "抗凝血劑" in sections["3.1"]["items"][2]["topic"]
    assert (
        "抗凝血劑"
        in panels["衛署藥製字第015461號"].public()["sections"]["3.2"]["items"][0][
            "topic"
        ]
    )
    assert "衛署藥製字第033580號" not in panels
    assert "MA0I" in panels["衛署藥製字第015280號"].items[1].topic
    record = {
        "permit": permit,
        "edges_truncated": False,
        "facts_truncated": False,
        "formula_exports": {"43": "v"},
        "edges": [{"source": 43, "row": 1}],
    }
    key, rows = panel.fingerprints(record)
    synthetic = panel.model_copy(update={"snapshot_rows": {key: rows}})
    assert synthetic.matches(record)
    for change in (
        {"permit": "衛署藥製字第015461號"},
        {"edges": []},
        {"edges_truncated": True},
        {"facts_truncated": True},
        {"formula_exports": {"43": "changed"}},
    ):
        assert not synthetic.matches({**record, **change})
    for change in (
        {"url": panels["衛署藥製字第015461號"].url},
        {"items": panel.items[1:]},
        {"captures": panel.captures[::-1]},
    ):
        with pytest.raises(ValueError):
            PrecautionPanel.model_validate({**panel.model_dump(), **change})
    panel.items[2].topic = "安全"
    with pytest.raises(ValueError, match="precaution"):
        before.extend(batch, digest)


def test_precaution_parser_stops_on_unknown_headings_and_mixed_rows(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from tw_profile_precautions import HEADINGS, extract

    body = '<input id="txtPdrNo" value="A">' + "".join(
        f'<td class="title-name">3.{i}</td><td class="title-name">{title}</td><ol><li>example</li></ol>'
        for i, title in enumerate((*HEADINGS, "其他"), 1)
    )
    assert len(extract("A", body.encode())) == 3
    assert not extract("A", body.replace(HEADINGS[0], "用法用量").encode())
    with pytest.raises(ValueError):
        extract("A", body.replace("<ol>", "extra<ol>").encode())
    with pytest.raises(ValueError):
        extract("B", body.encode())


def test_other_layouts_preserve_absent_unknown_conflicting_and_night_scope():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch, OtherPrecautions
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    prior, digest = load_profiles("20261214bg")
    assert len(prior.precautions) == 43 and not prior.other_precautions
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bh.json")
    )
    panels = batch.other_precautions
    assert len(panels) == 6 and not panels.keys() & prior.precautions.keys()
    assert sum(len(p.sections) for p in panels.values()) == 23
    panel = panels["衛署藥製字第047884號"]
    assert (
        panel.sections["7"].status == "no_information_stated"
        and "6" not in panel.sections
    )
    assert any("加成" in i.topic for i in panel.sections["5"].items)
    assert {d.kind for d in panel.differences} == {
        "information_elsewhere",
        "unresolved",
        "trial_source_unknown",
    }
    assert (
        panel.sections["4"].status == "reported"
        and panels["衛署藥製字第033580號"].sections["4"].status
        == "no_information_stated"
    )
    (night,) = [
        i
        for i in panels["衛署藥製字第047807號"].sections["unnumbered"].items
        if i.scope == "night"
    ]
    assert "嗜睡" in night.topic
    for change in ("n", "section", "status", "analyte"):
        obj = panel.model_dump()
        if change == "n":
            obj["disposition"]["cmax"][1]["n"] = 13
        if change == "analyte":
            obj["disposition"]["cmax"][0]["substance"] = "meprobamate"
        if change == "section":
            del obj["sections"]["5"]
        if change == "status":
            obj["sections"]["7"]["status"] = "reported"
        with pytest.raises(ValueError):
            OtherPrecautions.model_validate(obj)
    panel.sections["5"].items[0].topic = "沒有風險"
    with pytest.raises(ValueError, match="alternate label"):
        prior.extend(batch, digest)


def test_liquid_spelling_is_per_permit_and_never_repairs_registration():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214bh")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bi.json")
    )
    book = old.extend(batch, digest)
    record = {
        "permit": "衛署藥製字第032043號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 62477,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "中美風熱嗽感冒液(無糖)",
                    "劑型": "內服液劑",
                    "有效日期": "2030/01/04",
                    "申請商名稱": "中美兄弟製藥股份有限公司",
                    "申請商統一編號": "58090015",
                    "異動日期": "2025/04/11",
                    "發證日期": "1990/01/04",
                    "舊證字號": "",
                    "英文品名": "ANTI-COLD COLD LIQUID（SUGAR FREE）",
                    "製程": "",
                    "製造商名稱": "中美兄弟製藥股份有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 13728,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "中美風熱嗽感冒液(無糖)",
                    "劑型": "內服液劑",
                    "申請商名稱": "中美兄弟製藥股份有限公司",
                    "申請商統一編號": "58090015",
                    "異動日期": "2025/04/11",
                    "發證日期": "1990/01/04",
                    "英文品名": "ANTI-COLD COLD LIQUID（SUGAR FREE）",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "中美兄弟製藥股份有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 26878,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/212f6b27-c13f-432a-bff1-23f006551f99_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/212f6b27-c13f-432a-bff1-23f006551f99_2?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/212f6b27-c13f-432a-bff1-23f006551f99_5?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/212f6b27-c13f-432a-bff1-23f006551f99_7?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第032043號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 26266,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "10",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26267,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "1.250000",
                    "含量單位": "MG",
                    "含量描述": "1.25",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26268,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26269,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "0.5",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
            {
                "source": 43,
                "row": 26270,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.100000",
                    "含量單位": "MG",
                    "含量描述": "0.1",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS:",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    permit = record["permit"]
    result = book.resolve(record)
    panel = result.pop("spelling_check")
    assert result == old.resolve(record)
    assert not result["interaction_queries"] and not result["mechanisms"]
    assert result["mapping"] == "ambiguous" and result["formulation_stop"] == "spelling"
    assert panel["web_page"]["permit"] == permit
    assert panel["web_page"]["listed_mg"]["Acetaminophe"] == "10"
    assert panel["web_page"]["listed_mg"]["DL-Methylephedrine Hcl"] == "0.5"
    assert panel["insert_text"] == "DL-Methylephedrine HCI"
    assert book.spellings["衛署藥製字第035036號"].web_page is None
    for changed in (
        dict(record, facts_truncated=True),
        dict(record, edges_truncated=True),
        dict(record, edges=record["edges"][:-1]),
    ):
        assert "spelling_check" not in book.resolve(changed)
    changed = deepcopy(record)
    changed["edges"][-1]["attributes"]["含量"] = "0.333"
    assert "spelling_check" not in book.resolve(changed)
    for key, value in (("stop", None), ("web_page", None), ("history", [])):
        bad = batch.model_copy(deep=True)
        setattr(bad.spellings[permit], key, value)
        with pytest.raises(ValueError, match="liquid spelling"):
            old.extend(bad, digest)


def test_flavor_conflict_is_local_to_the_printed_document():
    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214bi")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bj.json")
    )
    book = old.extend(batch, digest)
    record = {
        "permit": "衛署藥製字第036594號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 59477,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "安安感冒加強液",
                    "劑型": "內服液劑",
                    "有效日期": "2028/07/28",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2024/08/28",
                    "發證日期": "1993/07/28",
                    "舊證字號": "",
                    "英文品名": "AN AN ANTICOLD INTENSE SOLUTION",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 12704,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "安安感冒加強液",
                    "劑型": "內服液劑",
                    "申請商名稱": "美西製藥有限公司",
                    "申請商統一編號": "85610030",
                    "異動日期": "2024/08/28",
                    "發證日期": "1993/07/28",
                    "英文品名": "AN AN ANTICOLD INTENSE SOLUTION",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "美西製藥有限公司",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 28451,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_11?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_12?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_14?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_1?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_2?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_4?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_7?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_8?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/66d6fed8-b6e5-4c10-a0e8-b9c22b55f553_9?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第036594號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 105652,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "4.000000",
                    "含量單位": "MG",
                    "含量描述": "4",
                    "成分代碼": "4800002800",
                    "成分名稱": "POTASSIUM GUAIACOLSULFONATE",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
            {
                "source": 43,
                "row": 105653,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "15",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
            {
                "source": 43,
                "row": 105654,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.500000",
                    "含量單位": "MG",
                    "含量描述": "0.5",
                    "成分代碼": "1212001813",
                    "成分名稱": "DL-METHYLEPHEDRINE HCL",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
            {
                "source": 43,
                "row": 105655,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "2.500000",
                    "含量單位": "MG",
                    "含量描述": "2.5",
                    "成分代碼": "2820000450",
                    "成分名稱": "CAFFEINE ANHYDROUS",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
            {
                "source": 43,
                "row": 105656,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.125000",
                    "含量單位": "MG",
                    "含量描述": "0.125",
                    "成分代碼": "0400000810",
                    "成分名稱": "CHLORPHENIRAMINE MALEATE",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
            {
                "source": 43,
                "row": 105657,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "0.750000",
                    "含量單位": "MG",
                    "含量描述": "0.75",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "EACH ML CONTAINS:(當歸口味)",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    result = book.resolve(record)
    panel = result.pop("flavor_evidence")
    assert result == old.resolve(record)
    assert not result["interaction_queries"] and not result["mechanisms"]
    assert panel["selected_version"] is panel["selected_lot"] is None
    assert len(panel["registry_rows_by_mark"]["EACH ML CONTAINS:(當歸口味)"]) == 6
    boxes = [doc for doc in panel["documents"] if doc["role"] == "box"]
    assert [d["tfda39_position"] for d in boxes if d["comparison"] == "conflict"] == [4]
    assert boxes[2]["comparison"] == "selected_markers_agree"
    assert boxes[2]["flavor"] == boxes[3]["flavor"] == "柑橘"
    assert boxes[1]["flavor"] is None and boxes[1]["comparison"] == "no_excipient_panel"
    for changed in (
        dict(record, facts_truncated=True),
        dict(record, edges_truncated=True),
        dict(record, edges=record["edges"][:-1]),
        dict(record, formula_exports={}),
    ):
        assert "flavor_evidence" not in book.resolve(changed)
    item = book.flavor_evidence[record["permit"]]
    assert not item.matches(dict(record, permit="衛署藥製字第028219號"), result)
    assert not item.matches(record, dict(result, formulation_stop="flavor_scope"))
    bad = batch.model_copy(deep=True)
    bad.flavor_evidence[record["permit"]].documents[
        5
    ].comparison = "selected_markers_agree"
    with pytest.raises(ValueError, match="flavor comparison"):
        MechanismBatch.model_validate_json(bad.model_dump_json())
    with pytest.raises(ValueError, match="flavor evidence"):
        old.extend(bad, digest)
    powder = batch.flavor_evidence["衛署藥製字第051595號"]
    assert powder.documents[0].draft and powder.documents[0].flavor is None
    assert powder.documents[1].flavor == "藍莓果香"
    powder.box_amounts.per_packet_mg["Acetaminophen"] = "100"
    with pytest.raises(ValueError, match="packet amounts"):
        MechanismBatch.model_validate_json(batch.model_dump_json())


def test_one_portal_heading_does_not_merge_day_night_rows():
    from copy import deepcopy

    from pharmacy_mcp.domain.models.tw_profile import MechanismBatch
    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    old, digest = load_profiles("20261214bj")
    batch = MechanismBatch.model_validate_json(
        read_batch("tw_profile_mechanisms_20261214bk.json")
    )
    book = old.extend(batch, digest)
    record = {
        "permit": "衛署藥製字第048683號",
        "edges_truncated": False,
        "edges": [
            {
                "source": 36,
                "row": 57755,
                "relation": "permit_record",
                "attributes": {
                    "中文品名": "普拿疼伏冒日夜膜衣錠",
                    "劑型": "膜衣錠",
                    "有效日期": "2027/04/23",
                    "申請商名稱": "英商赫力昂股份有限公司台灣分公司",
                    "申請商統一編號": "54396492",
                    "異動日期": "2023/12/08",
                    "發證日期": "2007/04/23",
                    "舊證字號": "",
                    "英文品名": "Panadol Day & Night Cough, Cold & Flu F.C. Caplets",
                    "製程": "",
                    "製造商名稱": "赫力昂生技股份有限公司新竹廠",
                    "製造廠國別": "TW",
                    "註銷日期": "",
                    "註銷狀態": "",
                    "註銷理由": "",
                },
            },
            {
                "source": 37,
                "row": 9148,
                "relation": "listed_in_uncancelled_file",
                "attributes": {
                    "中文品名": "普拿疼伏冒日夜膜衣錠",
                    "劑型": "膜衣錠",
                    "申請商名稱": "英商赫力昂股份有限公司台灣分公司",
                    "申請商統一編號": "54396492",
                    "異動日期": "2023/12/08",
                    "發證日期": "2007/04/23",
                    "英文品名": "Panadol Day & Night Cough, Cold & Flu F.C. Caplets",
                    "藥品類別": "醫師藥師藥劑生指示藥品",
                    "製程": "",
                    "製造商名稱": "赫力昂生技股份有限公司新竹廠",
                    "製造廠國別": "TW",
                    "許可證種類": "製\u3000劑",
                },
            },
            {
                "source": 39,
                "row": 26149,
                "relation": "document_links",
                "attributes": {
                    "box_urls": [
                        "https://mcp.fda.gov.tw/insert/lablefiles/4560ea9a-0b34-48e2-b022-4c736d9c358a_0?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/4560ea9a-0b34-48e2-b022-4c736d9c358a_4?c=2",
                        "https://mcp.fda.gov.tw/insert/lablefiles/a56e713e-4050-48d9-a29d-017bea14eb0e?c=2",
                    ],
                    "insert_urls": [
                        "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第048683號"
                    ],
                },
            },
            {
                "source": 43,
                "row": 91717,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "500.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each Day caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91718,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "Each Day caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91719,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002310",
                    "成分名稱": "PHENYLEPHRINE HCL",
                    "處方標示": "Each Day caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91720,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "500.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "2808000100",
                    "成分名稱": "ACETAMINOPHEN (EQ TO PARACETAMOL)",
                    "處方標示": "Each Night caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91721,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "15.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "4800001010",
                    "成分名稱": "DEXTROMETHORPHAN HBR",
                    "處方標示": "Each Night caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91722,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "10.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "1212002310",
                    "成分名稱": "PHENYLEPHRINE HCL",
                    "處方標示": "Each Night caplet contains：",
                },
            },
            {
                "source": 43,
                "row": 91723,
                "relation": "lists_ingredient",
                "attributes": {
                    "含量": "25.000000",
                    "含量單位": "MG",
                    "含量描述": "",
                    "成分代碼": "0400001610",
                    "成分名稱": "DIPHENHYDRAMINE HCL",
                    "處方標示": "Each Night caplet contains：",
                },
            },
        ],
        "formula_exports": {
            "37": "539b516f5a75800a1badb727db8390e4af5f27716f9202d357077f642373f087",
            "39": "6d02da8b2f4821ae8c2b5beb2d584c15e99ad13dc3a456064a30e0e0ebfcfd2d",
            "43": "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
        },
        "facts": [],
        "facts_truncated": False,
    }
    result = book.resolve(record)
    panel = result.pop("prescription_table")
    assert result == old.resolve(record)
    assert not result["interaction_queries"] and not result["mechanisms"]
    assert panel["multiple_registry_marks"] and panel["nonunique_display_rows"] == 6
    assert panel["displayed_heading"] == "Each Day caplet contains："
    assert panel["registry_rows_by_mark"]["Each Night caplet contains："] == [
        91720,
        91721,
        91722,
        91723,
    ]
    assert panel["registry_candidates_by_display_row"] == [
        [91717, 91720],
        [91717, 91720],
        [91718, 91721],
        [91718, 91721],
        [91719, 91722],
        [91719, 91722],
        [91723],
    ]
    for changed in (
        dict(record, facts_truncated=True),
        dict(record, edges_truncated=True),
        dict(record, formula_exports={}),
        dict(record, edges=record["edges"][:-1]),
    ):
        assert "prescription_table" not in book.resolve(changed)
    wrong = deepcopy(record)
    wrong["edges"][-1]["attributes"]["含量單位"] = ""
    assert "prescription_table" not in book.resolve(wrong)
    p = record["permit"]
    table = batch.prescription_tables[p]
    table.row_keys = (*table.row_keys[:-1], table.row_keys[0])
    assert table.public(record, book.precautions[p]) is None
    with pytest.raises(ValueError, match="table coverage"):
        old.extend(batch, digest)


def test_field_evidence_stops_on_new_snapshot_changed_unit_and_missing_capture(
    monkeypatch,
):
    from pharmacy_mcp.domain.models.tw_formulation import rows_digest
    from pharmacy_mcp.infrastructure.providers import tw_fields

    dates = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "docs/architecture/audits/tw-20261215-source-dates.json"
        ).read_bytes()
    )
    info = {
        "snapshot": dates["snapshot"],
        "sources": [
            {"id": s["id"], "sha256": s["csv_sha256"]} for s in dates["exports"]
        ],
    }
    catalog = tw_fields.load_fields(info)
    assert {k: v for k, v in catalog.items() if k != "permits"} == dates
    assert tw_fields.load_fields({**info, "snapshot": "earlier"}) is None
    for change in ({"retained_from": "older"}, {"sha256": "different"}):
        assert (
            tw_fields.load_fields(
                {
                    **info,
                    "sources": [{**info["sources"][0], **change}, *info["sources"][1:]],
                }
            )
            is None
        )
    assert len(catalog["permits"]) == 4
    assert sum(len(x["registry_gaps"]) for x in catalog["permits"].values()) == 5
    day = catalog["permits"]["衛署藥輸字第024438號"]
    assert day["observed_in_each_label"][1]["kind"] == "dash"
    assert day["registry_gaps"][0]["含量"] == ""
    potency = catalog["permits"]["衛署藥製字第034273號"]
    assert (
        potency["observed_in_each_label"][0]["kind"] == "potency"
        and potency["stop"] == "salt_conflict"
    )
    p = "衛署藥製字第029862號"
    row = catalog["permits"][p]
    assert not row["excipient_name_check"]["electronic_listed"]
    assert row["excipient_name_check"]["history_listed"]
    table = {"test": "synthetic"}
    row["registry_table_sha256"] = rows_digest([table])
    product = {
        "permit": p,
        "prescription_table": table,
        "label_precautions": row["electronic"],
        "formulation_stop": "missing_unit",
    }
    gap = row["registry_gaps"][0].copy()
    record = {
        "permit": p,
        "edges": [{"source": 43, "row": gap.pop("row"), "attributes": gap}],
    }
    check = tw_fields.field_evidence
    assert check(catalog, product, record)["stop"] == "missing_unit"
    for change in (
        {"label_precautions": {}},
        {"prescription_table": {"new": "version"}},
        {"formulation_stop": None},
        {"permit": "other"},
    ):
        assert check(catalog, {**product, **change}, record) is None
    gap["含量單位"] = "MG"
    assert check(catalog, product, record) is None
    assert (
        tw_fields.load_fields(info)["permits"][p]["registry_table_sha256"]
        != row["registry_table_sha256"]
    )
    monkeypatch.setattr(tw_fields, "read_batch", lambda _name: b"{}")
    with pytest.raises(ValueError, match="Changed TFDA"):
        tw_fields.load_fields(info)


def test_registry_names_do_not_supply_a_missing_label_or_inherit_an_old_permit(
    monkeypatch,
):
    import runpy

    from pharmacy_mcp.infrastructure.providers import tw_fields

    root = Path(__file__).resolve().parents[1]
    tools = runpy.run_path(str(root / "scripts/tw_registration.py"))
    trace = tools["trace"]
    records = {"a": (1, {"舊證字號": "01000002"}), "b": (2, {"舊證字號": "01000001"})}
    assert trace("a", records, {"01000002": ["a"]}) == ([], "self_reference")
    assert trace("a", records, {"01000002": ["a", "b"]}) == ([], "ambiguous_key")
    assert trace("a", records, {"01000002": ["b"], "01000001": ["a"]}) == (
        ["b"],
        "cycle",
    )
    assert tools["customs_key"]("DHY00101269909") == "01012699"
    assert tools["customs_key"]("DHY00101269909x") is None
    compare = tools["comparison"]
    code = (1, {"成分代碼": "001"})
    assert compare([code, code], [code])["only_in_referencing_row"] == ["001"]
    assert compare([code], []) == {"status": "incomplete_codes"}
    raw = read_batch("tw_registration_20261215.json")
    data = json.loads(raw)
    entries = data["permits"]
    assert (
        len(entries) == 26
        and sum(len(r["ingredients"]) for r in entries.values()) == 167
    )
    assert len(entries["衛署藥製字第036463號"]["candidate_history"]) == 3
    assert entries["衛署藥製字第011298號"]["trace_stop"] == "self_reference"
    redirects = json.loads(
        (root / "docs/architecture/audits/tw-20261215-redirects.json").read_bytes()
    )
    assert redirects["observations"].keys() == entries.keys()
    assert all(
        set(v) == {"im_detail_1", "exportpdf", "opendata"}
        for v in redirects["observations"].values()
    )
    p = "衛署藥製字第034864號"
    delta = entries[p]["candidate_history"][0]["code_comparison"]
    assert delta["only_in_candidate"] == ["2820009450"] and delta[
        "only_in_referencing_row"
    ] == ["2820000450"]
    record = {"permit": p, "edges": [], "edges_truncated": False}
    fn = tw_fields.registration_evidence
    assert fn(data["snapshot"], record) is None
    entries[p]["binding"] = tw_fields.rows_digest([])
    fake = json.dumps(data).encode()
    monkeypatch.setattr(tw_fields, "read_batch", lambda _name: fake)
    with pytest.raises(ValueError, match="Changed registration"):
        fn(data["snapshot"], record)
    monkeypatch.setattr(
        tw_fields, "REGISTRATION_SHA256", tw_fields.hashlib.sha256(fake).hexdigest()
    )
    assert fn(data["snapshot"], record)["scope"] == "registry_names_only"
    assert fn("old", record) is None
    assert fn(data["snapshot"], {**record, "edges_truncated": True}) is None
    assert fn(data["snapshot"], {**record, "edges": [{"source": 39}]}) is None


def test_material_comparison_does_not_join_name_or_code_alone():
    from pharmacy_mcp.domain.models.tw_profile_followup import (
        compare_materials,
        material_review,
    )

    a = {"code": "2808600200", "scope": "registered_salt_only"}
    b = dict(a, code="2808600320")
    for left, right in [(a, b), (b, a)]:
        (row,) = compare_materials(
            {"aspirin aluminum": left}, {"aspirin aluminum": right}
        )
        assert row["registration_match"] == "different_codes"
        assert (
            row["same_registered_material"] is row["same_molecular_composition"] is None
        )
        assert material_review("aspirin aluminum", left)["reason"] == "salt_composition"
    x = {"code": "1212003611", "scope": "registered_material_only"}
    rows = compare_materials(
        {"ephedra herba extract": x}, {"ephedrae herba extract": x}
    )
    assert len(rows) == 2 and all(
        r["registration_match"] == "code_only"
        and r["other_names_for_code"]
        and r["same_registered_material"] is None
        for r in rows
    )
    for left, right, status in (
        (x, dict(x, scope="extract_input"), "different_scopes"),
        (x, dict(x, code=""), "missing_key"),
        (dict(x, scope="extract_input"), dict(x, scope="extract_input"), "input_only"),
    ):
        (row,) = compare_materials({"X": left}, {"X": right})
        assert (
            row["registration_match"] == status
            and row["same_registered_material"] is None
        )
    assert (
        material_review("X", dict(x, scope="extract_input"))["reason"] == "input_only"
    )
