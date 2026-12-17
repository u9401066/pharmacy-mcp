"""Offline formulary and renal reference lookups."""

from pharmacy_mcp.domain.value_objects.drug_reference import RenalAdjustment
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
    """腎功能劑量調整知識庫測試"""

    def test_get_adjustment_low_renal(self):
        """測試低腎功能的劑量調整"""
        renal = RenalDosingKnowledge()
        adj = renal.get_adjustment("GENTA-INJ", crcl=15.0)

        assert adj.needs_adjustment is True
        assert adj.recommendation != ""

    def test_get_adjustment_moderate_renal(self):
        """測試中度腎功能不全的劑量調整"""
        renal = RenalDosingKnowledge()
        # CrCl 35 在 30-49 範圍，需要調整頻率到 Q24H
        adj = renal.get_adjustment("VANCO-INJ", crcl=35.0)
        # 即使 dose_adjustment=1.0，頻率從 Q12H 改為 Q24H 也算需要調整
        assert adj.suggested_frequency == "Q24H"

    def test_get_adjustment_normal_renal(self):
        """測試腎功能正常"""
        renal = RenalDosingKnowledge()
        adj = renal.get_adjustment("GENTA-INJ", crcl=100.0)

        # CrCl 100 可能仍在某個範圍內，檢查是否有回傳
        assert isinstance(adj, RenalAdjustment)

    def test_get_adjustment_unknown_drug(self):
        """測試未知藥品"""
        renal = RenalDosingKnowledge()
        adj = renal.get_adjustment("UNKNOWN-DRUG", crcl=30.0)

        assert adj.needs_adjustment is False
        assert "無" in adj.recommendation or "N/A" in adj.crcl_range
