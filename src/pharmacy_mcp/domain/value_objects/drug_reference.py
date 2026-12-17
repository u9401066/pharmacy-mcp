"""Read-only bundled drug reference records."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FormularyItem:
    """院內藥品項目

    不可變的值物件，表示院內藥品檔中的一筆藥品。

    Attributes:
        drug_code: 藥品代碼
        drug_name: 藥品名稱
        generic_name: 學名
        strength: 規格/含量
        unit: 單位
        dosage_form: 劑型
        available_routes: 可用給藥途徑
        min_dose: 最小劑量
        max_dose: 最大劑量
        default_frequency: 預設頻率
        nhi_code: 健保代碼
        atc_code: ATC 代碼
        requires_renal_adjustment: 是否需腎功能調整
        high_alert: 是否為高警訊藥品
    """

    drug_code: str
    drug_name: str
    generic_name: str
    strength: str
    unit: str
    dosage_form: str
    available_routes: tuple[str, ...]
    min_dose: float
    max_dose: float
    default_frequency: str
    nhi_code: str | None = None
    atc_code: str | None = None
    requires_renal_adjustment: bool = False
    high_alert: bool = False

    def to_dict(self) -> dict[str, Any]:
        """轉換為字典"""
        return {
            "drug_code": self.drug_code,
            "drug_name": self.drug_name,
            "generic_name": self.generic_name,
            "strength": self.strength,
            "unit": self.unit,
            "dosage_form": self.dosage_form,
            "available_routes": list(self.available_routes),
            "min_dose": self.min_dose,
            "max_dose": self.max_dose,
            "default_frequency": self.default_frequency,
            "nhi_code": self.nhi_code,
            "atc_code": self.atc_code,
            "requires_renal_adjustment": self.requires_renal_adjustment,
            "high_alert": self.high_alert,
        }


@dataclass(frozen=True)
class RenalAdjustment:
    """腎功能劑量調整

    不可變的值物件，表示特定 CrCl 下的劑量調整建議。

    Attributes:
        drug_code: 藥品代碼
        crcl_range: CrCl 範圍描述
        needs_adjustment: 是否需要調整
        recommendation: 調整建議文字
        suggested_dose: 建議劑量
        suggested_frequency: 建議頻率
        contraindicated: 是否禁忌使用
    """

    drug_code: str
    crcl_range: str
    needs_adjustment: bool
    recommendation: str
    suggested_dose: float | None = None
    suggested_frequency: str | None = None
    contraindicated: bool = False

    def to_dict(self) -> dict[str, Any]:
        """轉換為字典"""
        return {
            "drug_code": self.drug_code,
            "crcl_range": self.crcl_range,
            "needs_adjustment": self.needs_adjustment,
            "recommendation": self.recommendation,
            "suggested_dose": self.suggested_dose,
            "suggested_frequency": self.suggested_frequency,
            "contraindicated": self.contraindicated,
        }
