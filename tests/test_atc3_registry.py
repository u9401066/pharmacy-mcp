"""No promotion of candidate inserts or six-digit NHI links."""

import os
import runpy
from pathlib import Path

M = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/atc3_registry.py")
)
ROOT = M["ROOT"]
PRODUCT = M["PRODUCT"]


def test_gap_replay_preserves_the_original_and_label_denominators():
    baseline = M["read"](ROOT / "identity-114.json")["exemplars"]
    data = M["read"](ROOT / "registry-114-s13b.json")
    assert data["records"].keys() == {
        k for k, v in baseline.items() if not v.get("permit")
    }
    assert data["counts"] == {
        "unique_customs": 1,
        "field_review": 2,
        "title_lead": 11,
        "no_match": 5,
    }
    labels = data["labels"]["records"]
    assert len(labels) == 14 and sum(len(v["mentions"]) for v in labels.values()) == 17
    assert all(
        PRODUCT["registry_follow_up"](code)["next_step"] for code in data["records"]
    )
    if raw := os.getenv("PHARMACY_ATC3_TFDA"):
        current = M["candidates"](Path(os.environ["PHARMACY_ATC3_MASTER"]), Path(raw))
        assert current["records"] == data["records"]
        assert current["counts"] == data["counts"]
    if cache := os.getenv("PHARMACY_ATC3_REGISTRY_LABELS"):
        assert M["capture"](data, Path(cache), "s13b") == data["labels"]


def test_radionuclide_letter_required_and_six_digit_keys_are_not_padded():
    batch = PRODUCT["lookup_many"](["BR00091223", "X000214545"])
    row = batch["BR00091223"]
    assert row["registry_follow_up"] == PRODUCT["registry_follow_up"]("BR00091223")
    assert row["registry_follow_up"]["direct_permits"] == ["衛部藥輸字第R00091號"]
    assert row["registry_follow_up"]["status"] == "unique_customs"
    assert row["clinical_transfer"] is False and row["approved_label_version"] is None
    assert M["CUSTOMS"].fullmatch("DHA052R0009101")[1] == "52R00091"
    for value in ["DHA052R0009101X", "DHA052r0009101", "DHA000021401"]:
        assert not M["CUSTOMS"].fullmatch(value)
    uid = batch["X000214545"]["registry_follow_up"]
    assert uid["status"] == "no_match" and uid["locator"] is None
    assert not uid["label_review"]
    for direct, titles, flags, status in [
        ({"p"}, {"p", "q"}, [], "ambiguous"),
        ({"p"}, {"q"}, [], "ambiguous"),
        (set(), {"p"}, [], "title_lead"),
        ({"p"}, set(), [], "field_review"),
        ({"p"}, {"p"}, ["cancelled"], "field_review"),
    ]:
        assert M["decision"]("52R00091", direct, titles, flags)[0] == status


def test_per_ml_is_not_total_content_and_salt_is_not_base():
    matches = M["strength_matches"]
    assert matches(
        "Radium-223 chloride 1100 kBq/mL",
        {("RADIUM-223 CHLORIDE", "1100", "kBq", "EACH ML CONTAINS:")},
    )
    assert not matches(
        "Radium-223 chloride 1100 MBq/mL",
        {("RADIUM-223 CHLORIDE", "1100", "kBq", "EACH ML CONTAINS:")},
    )
    row = {("FENTANYL CITRATE", "0.079", "MG", "EACH ML CONTAINS:")}
    assert matches("FENTANYL CITRATE .079 MG/ML", row)
    for example in (
        "FENTANYL CITRATE .05 MG/ML",
        "FENTANYL CITRATE .079 MG",
        "FENTANYL .079 MG/ML",
    ):
        assert not matches(example, row)
    item = PRODUCT["registry_follow_up"]("AC44332229")
    assert item["warnings"] == ["strength_or_material"]
    assert "0.0785" in item["notes"]["context"]
    assert PRODUCT["registry_follow_up"]("BC211401G0")["warnings"] == ["packaging_text"]


def test_name_only_candidate_does_not_enter_verified_product_links():
    item = PRODUCT["lookup"]("BC26421100")
    assert not item["permit"] and not item["study_urls"] and not item["sources"]
    lead = item["registry_follow_up"]
    assert lead["status"] == "title_lead" and not lead["direct_permits"]
    assert lead["clinical_transfer"] is False
    assert lead["label_review"]["mentions"]["rifampin"]["pmids"] == ["19417618"]
    assert "rifampin" in lead["label_review"]["label"]["section_hits"]["11"]
    assert "86%" in lead["notes"]["mentions"]["rifampin"]
