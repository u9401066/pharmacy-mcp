"""Offline formulary and renal reference lookups."""

import json

import pytest

from pharmacy_mcp.infrastructure.knowledge.formulary import FormularyKnowledge
from pharmacy_mcp.infrastructure.knowledge.renal_dosing import RenalDosingKnowledge


class TestFormularyKnowledge:
    """院內藥品檔知識庫測試"""

    def test_get_existing_item(self):
        """測試取得存在的藥品"""
        formulary = FormularyKnowledge()
        item = formulary.get_item("GENTA-INJ")

        assert item is not None
        assert item.drug_code == "GENTA-INJ"
        assert "IV" in item.available_routes

    def test_get_nonexistent_item(self):
        """測試取得不存在的藥品"""
        formulary = FormularyKnowledge()
        item = formulary.get_item("NONEXISTENT")
        assert item is None

    def test_search_formulary(self):
        """測試搜尋藥品"""
        formulary = FormularyKnowledge()
        results = formulary.search("genta")

        assert len(results) >= 1
        assert any(r.drug_code == "GENTA-INJ" for r in results)

    def test_list_all(self):
        """測試列出所有藥品"""
        formulary = FormularyKnowledge()
        items = formulary.all_items

        assert len(items) >= 10
        codes = [i.drug_code for i in items]
        assert "GENTA-INJ" in codes
        assert "VANCO-INJ" in codes


class TestRenalDosingKnowledge:
    def test_without_authorized_data_cannot_suggest_no_adjustment(self):
        renal = RenalDosingKnowledge()
        assert renal.count == 0
        with pytest.raises(LookupError):
            renal.get_adjustment("GENTA-INJ", 15)
        with pytest.raises(LookupError):
            renal.is_contraindicated("unknown", 30)

    def test_explicit_synthetic_reference(self, tmp_path):
        path = tmp_path / "synthetic.json"
        path.write_text(
            json.dumps(
                {
                    "adjustments": {
                        "fixture": {
                            "normal_dose": "unit A",
                            "ranges": [
                                {
                                    "crcl_min": 0,
                                    "crcl_max": 10,
                                    "dose_adjustment": 0.5,
                                    "recommendation": "synthetic",
                                },
                                {"crcl_min": 11, "crcl_max": 20, "frequency": "B"},
                                {"crcl_min": 21, "crcl_max": 30, "frequency": "A"},
                            ],
                        }
                    }
                }
            )
        )
        renal = RenalDosingKnowledge(path)
        assert renal.get_adjustment("fixture", 5).needs_adjustment
        assert renal.get_adjustment("fixture", 5).recommendation == "synthetic"
        changed = renal.get_adjustment("fixture", 15)
        assert changed.needs_adjustment and changed.suggested_frequency == "B"
        assert not renal.get_adjustment("fixture", 25).needs_adjustment
        with pytest.raises(LookupError):
            renal.get_adjustment("fixture", 40)
        with pytest.raises(LookupError):
            renal.get_adjustment("other", 15)
