"""Offline evidence graph shared by Python, CLI and the MCP plugin."""

import hashlib
import json
from collections.abc import Iterator
from functools import lru_cache
from typing import Any
from urllib.parse import quote

from pydantic import TypeAdapter

from pharmacy_mcp.domain.models.ddi import DDIFilters, DDIGraph, StudyGroup
from pharmacy_mcp.domain.models.ddi_batch import EvidenceBatch, apply_batch
from pharmacy_mcp.domain.models.ddi_case import CaseReports, RegistrySignal
from pharmacy_mcp.domain.models.ddi_pk import PKTables, StatinTable
from pharmacy_mcp.domain.models.ddi_regulatory import (
    RegulatoryAddition,
    RegulatoryEvidence,
)
from pharmacy_mcp.domain.models.ddi_trials import TrialReviews
from pharmacy_mcp.domain.models.provider import ProviderQuery, ProviderResult
from pharmacy_mcp.domain.models.response import (
    ErrorDetail,
    ResponseStatus,
    SourceReference,
)
from pharmacy_mcp.infrastructure.providers.catalog import get_provider_descriptor
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import (
    DDI_DIR,
    ddi_batch_names,
    read_batch,
)

LAYER_BATCH = "20261214-revisit"


COQ_STUDIES = frozenset(
    {
        "30157357",
        "41509099",
        "9621803",
        "12772396",
        "12732401",
        "18487480",
        "41261512",
        "10220205",
        "17950797",
        "9816194",
    }
)


@lru_cache(maxsize=3)
def load_graph(through: str | None = None, *, with_layers: bool = False) -> DDIGraph:
    """Bind the frozen supplemental layers to the exact prefix they audited."""
    if with_layers and through != LAYER_BATCH:
        raise ValueError("Historical layers require the reviewed DDI prefix")
    reports = read_batch("ddi_evidence.json")
    table = read_batch("ddi_roles.json")
    merged = json.loads(reports)
    digest = hashlib.sha256(reports + table)
    comparisons = read_batch("ddi_comparisons.json")
    layer_snapshot = None
    signals = None
    case_snapshot = None
    registry = None
    registry_sha256 = None
    case_sha256 = None
    if through is None:
        raw_registry = read_batch("ddi_registry.json")
        registry_sha256 = hashlib.sha256(raw_registry).hexdigest()
        if (
            registry_sha256
            != "910fba5faca893f06f11a010fd8e9abf4cba3b73bc5866b577b08fb2d9741374"
        ):
            raise ValueError("Changed registry evidence")
        registry = [
            s.model_dump(mode="json")
            for s in TypeAdapter(list[RegistrySignal]).validate_json(raw_registry)
        ]
        case_raw = read_batch("ddi_case_reports.json")
        case_sha256 = hashlib.sha256(case_raw).hexdigest()
        if (
            case_sha256
            != "f41a5657e22bdc3ab96cd7402fccea7b29e49f2e70806d862c85a9f4019d2794"
        ):
            raise ValueError("Changed case evidence")
        signals = CaseReports.model_validate_json(case_raw)
    for name in ddi_batch_names():
        raw = read_batch(name)
        batch = EvidenceBatch.model_validate_json(raw)
        if name != f"{DDI_DIR}/{batch.batch_id}.json":
            raise ValueError("Unexpected DDI batch filename")
        apply_batch(merged, batch)
        digest.update(raw)
        if signals and batch.batch_id == signals.through:
            case_snapshot = digest.copy()
            case_snapshot.update(comparisons)
        if batch.batch_id == LAYER_BATCH:
            prefix = digest.copy()
            prefix.update(comparisons)
            layer_snapshot = prefix.hexdigest()
        if through == batch.batch_id:
            break
    else:
        if through is not None:
            raise ValueError("Unknown batch")
    digest.update(comparisons)
    reviews = None
    pk_tables = None
    version = None
    if through is None or with_layers:
        if not layer_snapshot:
            raise ValueError("Missing DDI supplement baseline")
        pk_tables = PKTables(read_batch("ddi_pk_tables.json"), layer_snapshot, merged)
        raw = read_batch("ddi_regulatory.json")
        reviews = RegulatoryEvidence.model_validate_json(raw).bind(
            layer_snapshot, merged["claims"]
        )
        addition = read_batch("ddi_regulatory_20261214.json")
        reviews = RegulatoryAddition.model_validate_json(addition).extend(
            reviews,
            hashlib.sha256(raw).hexdigest(),
            layer_snapshot,
            merged["claims"],
        )
        history = read_batch("ddi_aciphex.json") if through is None else b""
        version = hashlib.sha256(raw + addition + history).hexdigest()
        if through is None:
            if (
                version
                != "c262a4b1b614fca9fbe67bd0d4bb371e11b712a52a332d1b76606a1c46d84c8a"
            ):
                raise ValueError("Changed US label history")
            record = reviews[("digoxin", "rabeprazole")]
            timeline = json.loads(history)
            record["dose_conflict"]["history"] = timeline
            record["next_step"] = timeline["next_step"]
    trials = None
    trial_sha256 = None
    if through is None:
        content = read_batch("ddi_regulatory_20270101.json")
        trial_sha256 = hashlib.sha256(content).hexdigest()
        if (
            trial_sha256
            != "55fe266c4ec73c91035ffbc36f91e395c52fb0a394dbcdf5e49423e81df43504"
        ):
            raise ValueError("Changed FDA trial reviews")
        trials = TrialReviews.model_validate_json(content).index()
        supplement = read_batch("ddi_regulatory_20270101_wakix.json")
        if (
            hashlib.sha256(supplement).hexdigest()
            != "2a4fdf18a18c0567528ca6284ac1de8d53418198bf4e474b6ab0185247558255"
        ):
            raise ValueError("Changed WAKIX trial reviews")
        added = TrialReviews.model_validate_json(supplement).index()
        if trials.keys() & added.keys():
            raise ValueError("Overlapping FDA trial batches")
        trials.update(added)
        trial_sha256 = hashlib.sha256(content + supplement).hexdigest()
    posted_raw = read_batch("ddi_posted.json") if through is None else None
    posted_sha256 = (
        hashlib.sha256(posted_raw).hexdigest() if posted_raw is not None else None
    )
    if (
        posted_sha256
        and posted_sha256
        != "d59477f68595605b5ea675ca7fe2dc2a1859d712f8bb4306510eef86b68b77d1"
    ):
        raise ValueError("Changed posted trial results")
    exposure = read_batch("ddi_exposure_20270102.json") if through is None else None
    exposure_sha = (
        hashlib.sha256(exposure).hexdigest() if exposure is not None else None
    )
    if (
        exposure_sha
        and exposure_sha
        != "0a3163ac6a125d00cb899e65c5668d3e48874a834f4cc5cd60234029fc260e94"
    ):
        raise ValueError("Changed trial exposure")
    journal_raw = read_batch("ddi_jstage_20270102.json") if through is None else None
    if (
        journal_raw is not None
        and hashlib.sha256(journal_raw).hexdigest()
        != "f15680e57732e03a39db1585ae9e03d55bc3fc6593f7e128eaf7c947fd77e5e9"
    ):
        raise ValueError("Changed J-STAGE evidence")
    publisher = read_batch("ddi_publisher_20270102.json") if through is None else None
    if (
        publisher is not None
        and hashlib.sha256(publisher).hexdigest()
        != "efd71e068837bd0d053a08fc8f2582123d1883f048e5f5464c13cecdb29ff1b9"
    ):
        raise ValueError("Changed publisher abstract")
    deposit = read_batch("ddi_deposit_20270102.json") if through is None else None
    if (
        deposit is not None
        and hashlib.sha256(deposit).hexdigest()
        != "c8ab2cdde68955bca4296cec951d0e11305f9902012b25323b85086019fedadc"
    ):
        raise ValueError("Changed deposited abstract")
    overlap = read_batch("ddi_overlap_20270102.json") if through is None else None
    if (
        overlap is not None
        and hashlib.sha256(overlap).hexdigest()
        != "28e52fdd01f8b7f94553baf2cc44b58d4ab3219ed56a8b609ad235f213c55961"
    ):
        raise ValueError("Changed report overlap review")
    return DDIGraph(
        merged,
        json.loads(table),
        digest.hexdigest(),
        [StudyGroup.model_validate(g) for g in json.loads(comparisons)],
        reviews,
        version,
        pk_tables,
        signals.bind(case_snapshot.hexdigest() if case_snapshot else None, merged)
        if signals
        else None,
        case_sha256,
        read_batch("ddi_scope.json") if through is None else None,
        registry,
        registry_sha256,
        StatinTable(
            read_batch("ddi_statin_table_20261215.json"),
            read_batch("ddi_batches/20261215-azole-statin.json"),
            merged,
        )
        if through is None
        else None,
        trial_reviews=trials,
        trial_sha256=trial_sha256,
        posted_results=json.loads(posted_raw) if posted_raw is not None else None,
        posted_sha256=posted_sha256,
        exposure_reviews=json.loads(exposure) if exposure is not None else None,
        exposure_sha256=exposure_sha,
        journal_raw=journal_raw,
        overlap_raw=overlap,
        publisher_raw=publisher,
        deposit_raw=deposit,
        through=through,
        include_ubidecarenone_stop=through is None or through >= "20270101-t07b",
    )


UNKNOWN_WARNING = (
    "本次條件未命中圖譜，不能排除交互作用。請核對成分、查詢條件與原始資料。"
)
CONFLICT_WARNING = "FDA 試驗與 Aciphex 仿單所列 digoxin 維持量不一致。兩個網站呈現同一份仿單。禁止用這些研究數值推定用藥劑量或採樣時點。"


# A direct measurement can still have unresolved study-specific limits.
STUDY_LIMITS = {
    "24401022": "CLL11 第一階段兩項比較共用 118 名對照者。原刊與較長追蹤的登錄估計值不同，不得覆蓋或合計。",
    "25882396": "COMPLEMENT 1 的原刊與登錄分別列 p＜0.0001、p＜0.001。兩者為上界，不能視為確切機率或不同試驗。",
    "40761046": "全文報告隨機選取，未確認隨機分派。加用組的治癒比例與總有效率是不同終點，不能推定協同或安全。",
    "1486070": "摘要分派 30 人，癒合分母合計 28 人，餘兩人去向待查。Betnesol 鹽型待核。",
    "359890": "反射性心臟刺激是血流動力終點，不能解決其他試驗的藥動差異。",
    "3031717": "泌乳素與生長激素是不同終點，兩篇受試者可能重疊。不可合計樣本或推定臨床療效。",
    "3031716": "健康男性靜脈激發試驗，不能外推至長期口服治療，也不能由未達顯著推定等效。",
    "1671008": "p＝0.465 比較自主神經阻斷前後的劑量比，不能用來否定 prazosin 的阻斷作用。",
    "21798674": "methadone 維持治療下的睡眠試驗，無 trazodone 單用組，未核實鹽型。不能推斷無交互作用。",
    "705227": "加藥順序相反的研究不可合併。體液容積為加用 prazosin 前後比較，未隔離雙藥效應。",
    "3560617": "42 人是全研究人數，接受加用 propranolol 的分母不明。",
    "10584978": "清除率是 antipyrine 的結果，不能當成 levomethadone 濃度。徵象無分組人數，不適用於台灣代表品 AC49339321 乳膏。",
    "2016843": "四例只有第三例涉及 fucidic acid（PubMed 標引 Fusidic Acid）。不可合計暴露、推算發生率或調量。",
    "38763761": "配對後急性腎損傷 OR 的 95% CI 為 0.503–9.043，不能排除風險或分拆複方。",
    "6286317": "消旋鹽酸鹽的兩種主動前處理比較，不能單獨歸因於碳酸氫鈉，亦不可推及左旋單方。",
    "28355112": "IELSG-19 勘誤 PMID 28679103 將圖一隨機分派總數 452 更正為 454、合用 B 組 151 更正為 152，灰框 A 改為 C。流程圖人數不能當成生存分析分母。勘誤未列存活率更動。",
    "950089": "單次 neomycin 的 D-xylose 吸收試驗未單列製劑、對照與分母，不能借用 digoxin 組的劑量。PMID 7809530 為肝硬化病人十天療程，鹽型未明，不能合併或推定安全。",
    "7809530": "十天療程摘要的總數 38 與分組合計 36 不一致，劑量文字及鹽型待核。不能與 PMID 950089 的單次吸收試驗合併，也不能用發酵推論吸收。",
    "19121573": "同一篇 30 名成人的誘發咳嗽研究，每人只接受四種條件中的三種。辣椒素是試驗刺激物。不可將三項比較當成三次驗證，或從 log C5 推定自發性咳嗽療效、協同作用與安全性。",
    "37223287": "剖腹產試驗的 ketamine 組 oxytocin 用量在摘要與正文為 34.61，表 2 卻為 36.61 單位。不得合併、換算或據此推定出血量降低。",
    "34778037": "低風險 MDS 加用研究的摘要列 35 人，正文納入 40 人後對照組退出 5 人。早期血小板反應不能分離 stanozolol 的交互作用。",
    "29445356": "回溯 IVF 研究的調整分析列 P＜0.000，無法解讀。GH 與 DHEA 療程由病人和醫師選擇，不能證明協同或等效。",
    "15168391": "長期腎移植 10 人的硫酸亞鐵研究未核釋放形式。其他口服鐵研究結果不一（PMID 11180021、16995871、14742982），族群、製劑及採樣窗不同，不合併估計或指定間隔。",
    "23972320": "中耳積液試驗的耳鏡與鼓室圖組間結果不同。組內文字稱顯著，卻列 P＞0.05，未解前不得修正。",
    "39622689": "PMC11621474 的日間總分在完整分析集 147 人與依計畫分析集 117 人的 P 值為 0.0905、0.1113，鼻塞分項為 0.0341、0.0882。不能用分項取代總分，缺 levocetirizine 單方。",
    "24906174": "PMC4166043 表三的診間與居家分母為 1025、854。居家 −13.2 mmHg 是各 20 mg 合用組，不可回填 26630216 的合併估計。",
    "16331117": "兩組均有 enalapril，lercanidipine 和 hydrochlorothiazide 分屬不同組。未達顯著不等於等效。",
    "35852267": "NCT03904446 額外用藥欄兩組皆 80，張力標為不滿意，摘要報滿意。勿反轉事件或併入 methylergonovine maleate。",
    "20203244": "NCT00487032 明列 prazosin hydrochloride。首日區間逆序，第 14 日單位和符號待核。勿自行補負號。",
    "26630216": "居家收縮壓摘要稱下降卻列 11.6 mmHg。依方案碼比對 EudraCT 2009-015988-13，跨國登錄的成分及強度不一致。勿與另一試驗的動態血壓合併。",
    "26164786": "NCT01928628 登錄 449 人，摘要分派 497 人。無 valsartan 單用組，未確認 lercanidipine 鹽型。",
    "28219917": "NCT01516346 的 24 週反射幅度分母 13、14、15，PMC5523746 表二末次為 7、5、10，正文六個月為 7、9、11。不可互換分析集。僅有加用對照，未核 hydralazine 鹽型。",
    "28794253": "NCT02308124 隨機分派 87 人，三個月血壓終點 65 人。組內改善不能證明合用較佳或等效。未核 midodrine 鹽型。",
    "27614145": "NCT02173288 四組說明各 15 人，實收共 50 人。一個月與三個月的比較對象不同。未核 midodrine 鹽型。",
    "26144908": "DATA-Switch 換藥研究。摘要 20 mg 與 PMC4620731 方法及 NCT00926380 的 20 μg 不一致，禁止據此決定劑量。",
    "26964731": "DATA 骨微結構屬同一試驗的不同終點，不代表獨立重複驗證或骨折風險。",
    "23295789": "IELSG-19 的早期兩臂比較，與後續三臂及次分析重疊，不重複計算參與者。",
    "33439748": "E2905 與摘要 NCT02048813（E1912）不符。NCT00843882 是待核對的 E2905 登錄，勿合併兩試驗。",
    "33773580": "NCT02483611 登錄三組 48 人，論文四組 64 人。分析集未解，平均數與中位數分開，未核 cisatracurium 鹽型。",
    "29517695": "NCT02495038 的 S 組起效 230.1 秒與摘要 230.7 秒不同。三組均合用，不推論單藥協同或鹽型。",
    "21120481": "摘要的 chlorambucil 單位前後不一致（mg/m² 與 mg/m³），不可選用任一數值作為給藥依據。",
    "30768493": "對照組的滿意度百分比合計 105%，須核對原表及各項分母。",
    "9453690": "開放研究允許換用或合用，34 人不代表每臂都完成 34 人。",
    "1981126": "各組背景不同，先單用再合用，不能分離時間效應。",
    "41128757": "骨內膜 BFR/BS 的組內區間跨零但正文列 P<0.001，待核檢定方法。不得與鬆質骨、組間差或 CTX 合併。",
    "42823542": "六個月為分組界線，兩組均合用。全髖的 P 值比較對象待核，不能推定骨折風險。",
    "23533796": "血糖達門檻的勝算比不是酮酸中毒發生率。表頭含等號，正文用 above，基線與硫酸鎂合用仍待分層。",
    "3541613": "母體代謝指標相似不代表等效，也不能推定新生兒安全。另查 ritodrine 與 magnesium sulfate 可見未確認鹽型的母體暴露與新生兒觀察。",
    "18679011": "23 人涵蓋三種治療，沒有 ritodrine hydrochloride 單用組。不能隔離 verapamil 效果。",
    "26510662": "禁食與靜脈控糖條件下的回溯結果，不可換算個人胰島素劑量。",
    "6846409": "不能用一組顯著、另一組不顯著代替組間比較。研究鹽型待核。",
    "32385354": "新生兒觀察資料未確認個別鹽型，與母體代謝試驗不可合併。",
    "19624547": "組織胺是試驗刺激，不可外推慢性搔癢療效。",
    "19538183": "乙醯膽鹼是外加試驗刺激。汗率與皮膚血流終點不同，兩方案人數不可直接加總。",
    "17194546": "辣椒素是試驗刺激。不同部位的疼痛、紅暈結果不一致，不能合併推論。",
    "19004549": "同一摘要的熱痛閾值方向有矛盾，需查原表。",
    "24851237": "麩胺酸是內源量測，不能算為合用夥伴。",
    "12495257": "分派方法與 FR 組別待核，不能把 IFR、IFA 兩組間的差異推給合用組。",
    "1590670": "鐵-58 是示蹤物。未測得吸收改變不能推論治療性鐵劑或等效。",
    "795022": "66 人為整體樣本。摘要未列分組人數、交互項或鋅鹽。不能由類風濕性關節炎結果推論 Wilson 病或特定產品。",
    "6367750": "未報組間效應值或顯著性，不能判定拮抗。Hydroxychloroquine 鹽型未核實。",
    "19242403": "同一批十人分期比較。Trazodone 暴露與鎮靜增加，zolpidem 未達顯著。未核實鹽型，不推論等效或替代。",
    "33040841": "健康人空腹單次藥動比較，未核實 trazodone 鹽型及比值區間。不可沿用 NCT03202979 的口服液身分。",
    "32936427": "NCT03202979 與 EudraCT 2016-002772-27 登錄為 6% 鹽酸鹽口服液。142 人隨機，141 人納入 ITT。另案 2018-000133-12 為固定複方，摘要與正文分母不一致。各組均有 gabapentin，無法分離交互作用。另有未核實鹽型的健康人藥動試驗 PMID 33040841。",
    "38914876": "摘要稱 m-ITT 240 人，正文與 EudraCT 2018-000133-12 均列安全性 240 人、m-ITT 236 人。登錄複方列 trazodone hydrochloride，不推定其他試驗鹽型。第六週訊號不能取代第八週主要終點。",
    "6388897": "25 人中 11 人因不良反應無法持續 niacin。合用僅 14 人，不能與飲食對照混用。Neomycin 鹽型未核。",
    "2935163": "與 6388897 的合用人數與劑量相同，是否重疊待查，不加總分母或推定心血管獲益。",
    "387820": "原文第 1490 頁表三合用期糞便類固醇均值為 2583 mg/日，酸性與中性均值相加為 2602 mg/日。差 19 mg/日，分母及重複採集權重待核，不可自行校正或推定鹽型。",
    "7134802": "總膽固醇降幅與 387820 相同，受試者是否重疊未核實。Neomycin 鹽型待查。",
    "3887883": "額外降低的總膽固醇來自 HDL 下降，不能推定 LDL 額外下降。",
    "32084431": "研究二為分子終點，是否與 32945898 的人群重疊未核實。不得據此化解胰島素敏感性差異。",
    "9440482": "合用 REE 的 P +/- .05 符號待核。短期觀察，未證實協同。GH 製劑未核。",
    "8796136": "總 cortisol 降低，推算游離 cortisol 未見顯著差異。不能據以推算補充量。GH 製劑未核。",
    "14616886": "測量 cortisone acetate 的代謝物 cortisol。與 hydrocortisone 比較來自同一組 10 人。GH 製劑未核。",
    "15827107": "兩個單方對照分屬兩項交叉研究。P=0.07 比較 GH 單用，P<0.01 比較 testosterone enanthate 單用。GH 製劑未核。",
    "21239519": "口服與經皮 testosterone 的全身 leucine 周轉，不能套用台灣代表品項肌注 cypionate。GH 製劑未核。",
    "7350294": "六位女孩的線性生長。作者稱協同，摘要未列交互項估計。未核 GH 製劑及最終身高。",
    "3537249": "這是 methionyl human growth hormone 試驗。不可套用 somatropin。追蹤報告有轉組與劑量變化，不合計人數。",
    "21929764": "六小時調量是次要終點。論文共用生理食鹽水安慰劑，NCT00995839 登錄第三組為 terlipressin 單次注射，待查版本與分派。舌下微循環未見組間差異，不代表生存獲益。",
    "14715833": "僅七人配對顯像，不能將病灶數當成人數。未核實 rhTSH 製劑。",
    "11976802": "攝取變化受組織及選區影響，兩次顯像平均相隔 9.3 週。",
    "16317054": "24 小時間隔的升幅不能套用至 72 小時。實測碘 123，並非碘 131 治療效果。未核實 rhTSH 製劑。",
    "11232037": "給予碘化物後的相對增幅，不是絕對攝取率。不能由兩組百分比還原全組估計。",
    "17581601": "75 人隨機，原報告 62 人完成四期有效監測。重分析 66 人門檻為至少三期，不能相加或移用另一研究的商品名。鹽型未核。",
    "11714064": "角質層濃度來自人數未列的健康組。45 位病人的症狀和健康組局部濃度分開，不可推定全身暴露。",
    "352088": "眼用合劑和兩單方交叉比較，副作用較嚴重。單方濃度與 guanethidine 鹽型待核。",
    "1336784": "先給 vinorelbine，一小時後才給 cisplatin。AUC 不含首小時，鹽型待核，不能判定等效。",
    "19033449": "S、R 兩型 lercanidipine 暴露均下降。反向的 fluvastatin 各型分開判讀，鹽型待核。",
    "31353479": "合用時僅腎病組 R 型 carvedilol 暴露上升。S 型腎功能組間差異不是合用效應，鹽型未核，勿換算劑量。",
    "11949773": "酒精僅在各期第五日給予。口服 emedastine 影響駕駛，不得據此推定眼用效果或安全駕駛。",
    "17554106": "只取 12 人的 phenylpropanolamine 試驗。摘要用語待核，作者仍提醒避免合用，勿與 pseudoephedrine 混讀。",
    "2971498": "30 名健康男性只追蹤短期肌注耐受性。未檢出耳毒性不能推定安全，合用組逐藥劑量未核。",
    "43132324": "移植後回溯資料中，靜脈和口服各對照未使用期間。SBE-β-CD 結合機制來自體外及動物研究，人體游離暴露未明。",
    "17479164": "第 40 週 CT 測量與洗除 3–4 週後的胰島素抑制試驗分開。合用對雙安慰劑差值不能代替交互項。",
    "43121410": "摘要概述與 AA 誘發聚集須分讀。合用期缺 aspirin 單用對照，不能推論血栓預防或 ESA 效應修飾。",
    "29669803": "兩年生長速度為描述性次要終點。提前停藥，近成人身高不能正式比較。隨機分組與安全性分母不同。",
    "10510145": "手背局部靜脈反應。僅核對 bitartrate 鹽名，含水狀態不明。150 mg 的效應不能套用至 75 mg 或全身升壓。",
    "8703648": "手背局部靜脈反應。僅核對 bitartrate 鹽名，不能把刺激劑量比解釋為臨床劑量換算。",
    "9517371": "手背局部靜脈反應。nadolol 比較的區間跨零。另一臂 bisoprolol 的收縮反應與 log ED50 區間須分開核對。",
    "19549737": "P=0.004 在正文指整體補鹽比較，摘要置於低鹽層。降幅合併有無利尿劑兩期，不能移用至其他鈉劑途徑。",
    "22251436": "藥動組 16 人，與 110 人療效組分開。AUC 僅涵蓋四小時，沒有比值區間，不推定等效或安全。",
    "31621054": "背景劑量未隨機分派。谷濃度差異是關聯，BCRP 競爭仍待證實。",
    "38552276": "跌倒率比分母是人時。合用與雙安慰劑的比較並非交互作用係數，不能外推肌注酯劑。",
    "26764413": "兩個刺激共用同一批受試者。負荷時心率與收縮壓敏感度分開解讀，ivabradine 鹽型未核。",
    "37789351": "摘要顯著性與正文分母待核。漱口液間歇期用法不同，不能外推至眼用製劑。",
    "34240455": "表四每隊列八人，方法列六人活性藥與兩人安慰劑。不能當作純活性藥比較。",
    "10848718": "同七人兩種探針，metoprolol 暴露上升，dextromethorphan 代謝比整體未顯著改變但一人表型轉換。摘要未核鹽型。",
    "19878101": "只見游離比例短暫升高，穩定劑同步出現，未分離成因。勿外推至其他白蛋白製劑。",
    "40415064": "86 人中分析 80 人，背景用量未固定肌鬆深度，手術時間單位待核。未顯著不代表等效。",
    "37732030": "按需追加，背景用量下降未分離肌鬆效應。表列 P=0.000 不代表零機率。",
    "1497051": "三臂整體未達顯著。未報酯化雌激素等量兩臂的單獨差值，不能推定等效或套用台灣單方錠。",
    "12589354": "三個抗組織胺臂共用 16 人。PC20 上升表示需要更高的 AMP 刺激濃度，不能推定合用或等效。",
    "2972549": "12 名女性交叉比較兩種抗組織胺，無安慰劑差值。勿視為兩藥合用。",
    "19501409": "培養陽性不等於眼內炎。273 是預計注射次數，未提供兩時點的交互作用檢定。",
    "19969216": "兩組術前都使用 povidone-iodine。加藥比較未達顯著，不能推定等效。",
    "37642415": "回溯比較給藥順序，分母為注射次數。流程改變與時間混雜，不能推定因果。",
    "33742787": "同步給藥的峰值與 AUCt 均上升。AUC∞ 只有六人。另段代謝物編號 DM-4013 與 DM-4103 不一致，不推定安全。",
    "11716045": "2 g 為鈣量，非碳酸鈣總重。最大值時間不同，未比較給藥間隔。",
    "37959369": "回溯三組皆用 denosumab。維生素 D 時程不同，不能推定不需補鈣或延伸到腎功能異常者。",
    "9851788": "正常血糖鉗夾七人。另八人測內源性分泌，不能併入或推算 insulin 劑量。",
    "3333017": "僅十分鐘輸注鈣刺激。口服鈣在另一組，未報輸注鈣鹽、劑量及反應幅度。",
    "1988776": "內源性胰島素為反應指標，早晚比較不能當成加藥效果。Pamine 未核鹽型。",
    "659621": "九個時間點與整體變異數分析結論不同，保留兩者。肌注溴鹽不可套用至甲基硫酸鹽。",
    "3391341": "口服溴鹽。血糖曲線 P 值只比較對照夜的兩個時段，非兩夜間比較。",
    "3018822": "比較兩種前處理，未設無前處理組，不能反推 methscopolamine 的獨立作用。",
    "323025": "兩天都先用 methscopolamine，無單用 physostigmine 組，未確認交互作用。",
    "2664169": "平均濃度變化，未確認 penicillamine 對映體與比較期間，不能套用至 D 型。",
    "6499353": "八人急性站姿血壓，未核兩藥鹽型與釋放特性。不可外推至持續性藥效錠。",
    "10777036": "飲酒挑戰的舒張壓有顯著差異。不可套用該 P 值至收縮壓或推論安全飲酒量。",
    "9098843": "只比較時序與釋放形式，未確認單用對照，不能推定等效或套用至註銷藥證。",
    "17075318": "固定順序，摘要劑量單位寫 mg/m。不能自行補成體表面積劑量。未核 gemcitabine 鹽型。",
    "19383850": "共同背景為 cisplatin。人體單核細胞總磷酸化物並非單一活性代謝物，未核製劑。",
    "12855261": "兩組都有 folinic acid，未報暴露增幅和毒性分級，未核 gemcitabine 鹽型。",
    "10483607": "兩組均輸注 calcium folinate，僅劑量不同。未設無 folinate 組，不能外推至口服錠。",
}


def kinetic_warnings(page: dict[str, Any]) -> list[str]:
    findings = [s for c in page["claims"] for s in c.get("studies", [])]
    findings.extend(
        c[k]["finding"]
        for c in page["comparisons"]
        if c["basis"] == "same_study"
        for k in ("anchor", "candidate")
    )
    arms = [s["kinetic_arm"] for s in findings if s.get("kinetic_arm")]
    warnings: list[str] = []
    pmids = {s.get("pmid") for s in findings}
    warnings.extend(STUDY_LIMITS[pid] for pid in sorted(STUDY_LIMITS.keys() & pmids))
    if any(
        (page.get(k) or {}).get("abstract_term")
        for k in ("name_match", "partner_name_match")
    ):
        warnings.append(
            "名稱僅依藥證成分與研究摘要對照，未確認特定產品、強度或給藥途徑。"
        )
    elif any(
        (page.get(k) or {}).get("basis") == "registry_spelling"
        for k in ("name_match", "partner_name_match")
    ):
        warnings.append("名稱僅依藥證成分登記與研究題名對照，仿單與產品適用性待核實。")
    for field in ("name_match", "partner_name_match"):
        match = page.get(field) or {}
        if match.get("basis") == "nhi_stereochemistry":
            warnings.append(
                "只核對健保成分名稱的 D 型。X000210100 藥證未定位，不套用同席產品或未指定構型的研究。"
            )
        if match.get("basis") == "cancelled_enzyme_insert":
            warnings.append(
                "AC39719100 藥證已註銷，健保 B06AA91 與藥證 V03AX 不同。僅核對鋸齒酵素歷史名稱，不能推定產品適用或供應。"
            )
        if match.get("basis") == "historical_insert":
            warnings.append(
                "N016796100 藥證已註銷。僅用歷史仿單核對核黃素名稱，不能推定供應、產品適用性、磷酸酯或鈉鹽等效。"
            )
        if match.get("basis") == "same_salt":
            warnings.append(
                "僅核對兩種馬來酸鹽名稱。冠脈激發資料不能外推至產科、產品替代或劑量。"
            )
            if match["scope"] == "rescue_denominator_unknown":
                warnings.append("實際救援人數不明，未計入有證據夥伴。")
        if match.get("basis") == "reviewed_pair":
            warnings.append(
                f"僅此研究配對將 {match['term']} 對照至 {match['target']}。未確認使用者產品、強度或途徑，不可按鹽型換算劑量。"
            )
    if pmids & {"17691587", "17691588", "17691589"} and any(
        (page.get(k) or {}).get("target") == "iron(iii) hydroxide polymaltose complex"
        for k in ("name_match", "partner_name_match")
    ):
        warnings.append(
            "AC46166100 的健保 B03AB04 與藥證 B03AB05 有差異，僅核對成分名稱。"
        )
    if pmids & COQ_STUDIES or any(
        (page.get(field) or {}).get("target") == "coenzyme q10"
        for field in ("name_match", "partner_name_match")
    ):
        warnings.append(
            "CoQ10 僅核對成分名稱，未逐篇確認氧化還原型態、強度或產品。不可將 ubiquinol 或內源性濃度視為相同用藥。"
        )
    if pmids & {"30157357", "41509099"}:
        warnings.append(
            "CoQ10 與 L-carnitine 的合用對照不等於協同作用。兩個研究的製劑、終點與分析人數不同，不能推算個人療效或換算劑量。"
        )
    if "18487480" in pmids:
        warnings.append(
            "24 小時收縮壓的摘要與正文分別列 ±0.09 和 ±0.9，待核表四。暫停換算信賴區間。"
        )
    if "12772396" in pmids:
        warnings.append(
            "試驗允許依 INR 調整 warfarin，不能排除個案反應下降或推定固定劑量安全。"
        )
    if "3899678" in pmids:
        warnings.append(
            "Smectite 未確認為台灣 dioctahedral smectite。達峰時間延長的百分比定義待查。"
        )
    if "7066165" in pmids:
        warnings.append(
            "Activated dimethicone 與 Asilone 複方分列，不能歸因到一般 dimethicone。"
        )
    if "17691587" in pmids:
        warnings.append(
            "紅血球攝鐵與四環黴素吸收速率是不同方向的觀察。不能用其中一項推論另一項或推及其他鐵劑。"
        )
    if "17723081" in pmids:
        warnings.append(
            "量測的是 mycophenolic acid。12 人為兩種鐵劑合計，兩臂對照值不同，不能互比或據此推定服藥間隔。"
        )
    if pmids & {
        "10600792",
        "10611182",
        "11726572",
        "4079381",
        "2595319",
        "3923019",
        "3922804",
        "6643949",
        "956353",
        "3182393",
        "1899397",
        "7074975",
    }:
        warnings.append(
            "限 hCG 激發研究。基礎濃度、峰值、積分及時點反應分開，不代表生殖療效，亦不證明歷史品項仍有供應。"
        )
    if pmids & {"9258962", "8232957"}:
        warnings.append(
            "餐後血氨、谷濃度和脂肪酸氧化分屬不同終點，不能推論預防肝毒性。"
        )
    if "17047160" in pmids:
        warnings.append(
            "限靜脈鉗夾試驗的血漿總肉鹼，不能外推肌肉濃度、特定胰島素製劑或口服咀嚼錠。"
        )
    if "11502782" in pmids:
        warnings.append(
            "限固定抑制 TSH 劑量下的症狀及生化指標，未證實吸收改變或普遍安全。"
        )
    if "4079381" in pmids:
        warnings.append("用藥前後組內顯著性不同，不能推定組間變化顯著。")
    if "33688374" in pmids:
        warnings.append(
            "併用 azithromycin 人數方法段 141、表二 143。風險因子檢定與組間 QTc 延長比較不同，兩組各有一例尖端扭轉型心室頻脈。未達顯著不代表安全。"
        )
    if "4051157" in pmids:
        warnings.append(
            "suxamethonium 即 succinylcholine。20 分鐘肌紅蛋白升幅與兒童 30 分鐘濃度不能合併，不能據此推論可預防惡性高熱。"
        )
    if "9029745" in pmids:
        warnings.append(
            "九人前後比較。trazodone 原藥未顯著增加，活性代謝物 m-CPP 增加。未核鹽型，不能推定安全。"
        )
    if "36038585" in pmids:
        warnings.append(
            "銅-64 口服示蹤後十三小時肝影像。摘要與表二有數值差異，請分開給藥頻次、肝活度百分比與標準攝取值。"
        )
    if "15481" in pmids:
        warnings.append(
            "題名 Correction of 指逆轉擬交感效應，保留題名警示。七人靜注前後比較，未取得原表。不能外推至台灣口服糖衣錠。"
        )
    if "38088886" in pmids:
        warnings.append(
            "口服氯化銅-64 示蹤的肝影像，配對檢定待核。不能外推至治療劑量、其他鹽型或血漿濃度。"
        )
    if "40620467" in pmids:
        warnings.append(
            "表二反應率的卡方 P 值無法按所列人數重現。勿混用緩解率、總分與依方案分析的分母。"
        )
    if "36183860" in pmids:
        warnings.append(
            "口服 S(+)-ketamine，合用組四人未服藥而排除。不可推論消旋體或其他給藥途徑。"
        )
    if "36241872" in pmids:
        warnings.append(
            "20 人交叉，主要自發痛與次要刷觸誘發痛面積結果不同。不能套用至台灣產品或推論臨床鎮痛。"
        )
    if "30740336" in pmids:
        warnings.append(
            "消融後外部測距 20、100、200 cm 的洗出估計不同。組內測距 P 值不能當成兩種準備方案的比較。"
        )
    if "40182185" in pmids:
        warnings.append(
            "51 人共 55 次療程。摘要稱 rhTSH 組較年輕，正文及表二中位數為 69 對 49.13 歲。24–48 小時全身終末有效半衰期不能套用至紅骨髓、血漿或治療活度。"
        )
    if "38069908" in pmids:
        warnings.append(
            "20% 人白蛋白輸注前後分別分析 7 人與 4 人。AUC 均值上升未達顯著，不能推論等效、安全、同袋配伍或台灣 25% 製劑的效果。"
        )
    if "28807037" in pmids:
        warnings.append(
            "53 人隨機、52 人給藥、七日登錄結果分母共 50 人。分開登錄平均與論文基線校正平均。美加與歐洲製劑分開核對，不能套用個別鹽型。"
        )
    if "41965525" in pmids:
        warnings.append(
            "登錄低血壓為 MAP 低於 65 mmHg，論文為相對基線下降至少 20%。兩定義及救援劑量分母待核。"
        )
    if "43229610" in pmids:
        warnings.append(
            "表二組間平均相減為 −3.00，正文列 −3.24，另有校正差 −3.02。不得以校正值消解原始差異。"
        )
    if "41814182" in pmids:
        warnings.append(
            "5% 白蛋白研究的輸注時間及計量欄位與登錄不同。次要終點不能推定單藥效果、等效或 25% 製劑的反應。"
        )
    if "43150982" in pmids:
        warnings.append(
            "論文登錄日期與公開首次提交日期不同。僅有加藥對照，不能判定協同或直接交互作用。"
        )
    if "42708226" in pmids:
        warnings.append(
            "區分首日基準、預期暴露及相反方向的清除率。文獻模型估值非實測組間比，口服研究不能外推皮膚乳膏。"
        )
    if "40609902" in pmids:
        warnings.append(
            "ATTIRE 事後次群。隨機分派的是白蛋白策略，對照亦可能給白蛋白，不能推定死亡單項或因果交互作用。"
        )
    if "18089356" in pmids:
        warnings.append(
            "移植後 20% 人白蛋白研究未見顯著差異，不能判定等效或套用 25% 製劑。"
        )
    if "19142668" in pmids:
        warnings.append(
            "兒童尿量與每日排鈉須分開看。排鈉 P=0.08，不能與其他輸注時序或族群合併。"
        )
    if "11511790" in pmids:
        warnings.append(
            "白蛋白前輸注後尿量與排鈉反應不同，摘要 AUC 單位待核，不支持混合配製。"
        )
    if pmids & {"30571543", "22311903"}:
        warnings.append(
            "限單次口服後的急性升壓，未證實 atomoxetine 鹽型，不外推長期療效或安全。"
        )
    if "2364573" in pmids:
        warnings.append(
            "同一篇 16 人研究的不同組別。限外用封包與局部血流激發，不能加總人數、套用口服製劑或推論時間交互作用。"
        )
    if pmids & {"3849459", "20572"}:
        warnings.append(
            "空腸及十二指腸研究分開，不推論腸溶膠囊、其他制酸劑或不同酵素單位。"
        )
    if pmids & {"1984743", "8174440"}:
        warnings.append(
            "分開兩個胰酶劑量的糞脂結果。未檢定劑量交互項，不推定其他製劑或酵素單位等效。"
        )
    if "407393" in pmids:
        warnings.append("僅限口服二價鐵示蹤劑，未列鐵鹽及合用檢定，不適用其他治療量。")
    if "7215391" in pmids:
        warnings.append(
            "摘要未指明維生素 B12 型別與酵素用量單位，不能對應 cyanocobalamin。"
        )
    if pmids & {"32122834", "27343781", "14693594", "8182872"}:
        warnings.append(
            "限麻醉研究的溶媒比較，無法分離比重、鈉含量及其他配方差異。不得套用靜脈輸液或推論產品相容、配製及給藥方式。"
        )
    if "19229529" in pmids:
        warnings.append(
            "原文用 torasemide，INN 依 PMID 15592327。健康志願者的鉀分率排泄不能預測長期電解質安全。"
        )
    if "8338977" in pmids:
        warnings.append(
            "僅引用截斷前的尿鈣與吸收分率結果，未列途徑。不可外推外用軟膏。"
        )
    if "18184078" in pmids:
        warnings.append("PMID 18184078 僅觀察細胞內核苷酸，不能據此推論臨床效益。")
    if "16446328" in pmids:
        warnings.append(
            "僅限兒童口服研究的分隊列耐受量，不同劑量下的 SN-38 AUC 不能解讀為等劑量交互作用。不可據此調整劑量。"
        )
    if pmids & {"11019371", "10685331"}:
        warnings.append(
            "原文採 leuprolide acetate，同鹽異名參見 PMID 12556096。不能推定製劑可互換或不同適應症共用結果。"
        )
    if pmids & {"11019371", "11316974"}:
        warnings.append(
            "分開預處理前基線、首次注射後睪固酮與 PSA 反應，不推論存活效益。"
        )
    if "15631865" in pmids:
        warnings.append("僅限術前熱潮紅，未報幅度，不能推論肌瘤反應。")
    if "10685331" in pmids:
        warnings.append(
            "限第三次注射起加入口服 estriol 的骨代謝指標，不推論骨折風險或陰道製劑效果。"
        )
    if pmids & {"2227611", "6541387"}:
        warnings.append("尿道閉合壓的研究須分開口服及陰道栓劑，不等同特定陰道錠。")
    if "2972159" in pmids:
        warnings.append("固定 desogestrel 背景，只測肝蛋白誘導，不能推論避孕效果。")
    if "26621682" in pmids:
        warnings.append("二期研究預設門檻 0.10，率比的 95% 信賴區間跨 1。")
    if "23043164" in pmids:
        warnings.append(
            "限原文第三組 insulin aspart，首小時及兩小時後方向不同，總暴露另列。"
        )
    if "20504899" in pmids:
        warnings.append(
            "摘要與原文須分開招募及分析人數，未見顯著差異不代表等效，不可據此混合注射。"
        )
    if "10716040" in pmids:
        warnings.append("吸收速率依給藥鐘點不同，總暴露與受質鹽型待核。")
    if "6179976" in pmids:
        warnings.append("鼻阻力和感覺症狀分開，鼻內結果不可套用已註銷的複方軟膏。")
    if "6354023" in pmids:
        warnings.append(
            "PC20 為支氣管激發終點，舊研究 PMID 149804 的 methacholine 曲線與預防收縮描述需回查。"
        )
    if "11156588" in pmids:
        warnings.append(
            "限前臂局部激發，區分風團與紅暈。封包、時程和刺激物不同不能合併。"
        )
    if "21707573" in pmids:
        warnings.append("限交替使用洗髮劑的療程比較，不推論可混合或藥動改變。")
    if pmids & {"22564116", "20150302"}:
        warnings.append(
            "混合注射研究顯示早期峰值受影響，血糖追蹤不足以證明相容。不可據此混合注射。"
        )
    if pmids & {"21138825", "29473704"}:
        warnings.append(
            "加藥後基礎胰島素劑量也有變動，須分開每日兩次與每週療程，不能排除低血糖。"
        )
    if "8310710" in pmids:
        warnings.append(
            "同篇分別比較兩種合用藥。全體的腎清除率不能當成個別合用效應，未見顯著差異不能推定安全。"
        )
    if pmids & {"3093909", "3020850", "1680365"}:
        warnings.append(
            "GHRH 激發須分開肽長、刺激次數與原本反應。不能將兒童結果直接套用到成人。"
        )
    if "8930940" in pmids:
        warnings.append("限健康志願者的實驗性胜肽輸注，不同兒茶酚胺的反應不同。")
    if "29402789" in pmids:
        warnings.append("限 propofol 注射後十秒的疼痛評估，不能推論術後鎮痛。")
    if "16296368" in pmids:
        warnings.append("限吸入麻醉背景下的心率反應，心率與血壓分開解讀。")
    if "6464523" in pmids:
        warnings.append("限刺激後膽囊排空，不能推論口服與注射等效。")
    if "22270141" in pmids:
        warnings.append("限 MRI 腸蠕動測量，合用與單用未報直接檢定，不推論協同。")
    if pmids & {"12370106", "12737677"}:
        warnings.append(
            "限停經後女性的刺激或抑制試驗。分開基礎濃度、激發反應與時間點，不能推定長期效果。"
        )
    if pmids & {"3133923", "3139830", "3113975"}:
        warnings.append(
            "年齡、劑量與刺激藥物不同，基礎泌乳素和刺激後反應須分開。研究未確認台灣鹽型。"
        )
    if pmids & {"18505442", "6488685"}:
        warnings.append(
            "病況及甲狀腺功能也在改變。治療前後差異無法單獨歸因於 carbimazole，不能推論直接酵素抑制。"
        )
    if "413302" in pmids:
        warnings.append(
            "限甲狀腺功能低下且接受 T4 治療者，未列分臂人數。不能轉用甲狀腺功能亢進族群。"
        )
    if pmids & {"8273984", "8853757", "6768534", "38901951"}:
        warnings.append(
            "蛋白結合型、游離型與口服示蹤結果須分開，不能推論點眼液或長期缺乏。"
        )
    if pmids & {"20528598", "2455927", "2547408", "1576060", "6421918", "3105472"}:
        warnings.append("氣道激發研究須區分預處理順序與測量終點，不能推論點眼液。")
    if pmids & {"3107168", "3824425"}:
        warnings.append(
            "濃度上升有毒性疑慮。同位素個案與六人研究可能重疊，不能加總或據此調整劑量。"
        )
    if pmids & {"2515206", "9478307"}:
        warnings.append("限 danazol 治療中的刺激試驗，不適用於特定產品。")
    if "16153398" in pmids:
        warnings.append(
            "未見 mosapride 解除 morphine 呼吸抑制。後續 naloxone 與動物結果分開，不能推定安全。"
        )
    if "6849511" in pmids:
        warnings.append(
            "限 thiopental 誘導與插管後肌痛，不能外推氯化鈣或其他誘導方案。"
        )
    if pmids & {"20921291", "3131152", "3150956"}:
        warnings.append("口服 calcitriol 的人體研究不能轉用至軟膏。")
    if "20921291" in pmids:
        warnings.append(
            "健康志願者分期接受兩種磷結合劑，未同時使用，不能推論腎病患者的劑量。"
        )
    if pmids & {"2855317", "3150956"}:
        warnings.append(
            "TRH 刺激的 TSH 與泌乳素是不同終點。限靜脈鮭魚降鈣素，細胞內拮抗為假說。"
        )
    if pmids & {"7457018", "569355"}:
        warnings.append(
            "分開基礎與 pentagastrin 刺激的胃酸分泌。壁細胞或胃泌素機制均未確立。"
        )
    if pmids & {"7029989", "672618"}:
        warnings.append(
            "分開糖尿病及健康組的 arginine 刺激反應。血糖、胰島素與生長激素不可互換。"
        )
    if "7298924" in pmids:
        warnings.append("限前臂外用溶液的局部癢感閾值，不能推論口服療效。")
    if "10848721" in pmids:
        warnings.append("外用合劑起效較快，不能據此推論協同或更強的止痛效果。")
    if "10426891" in pmids:
        warnings.append("外用乳膏的藥動比較僅九人濃度可測，止癢效果不能證明藥動改變。")
    if "9500747" in pmids:
        warnings.append("限兒童鼻噴六週後的 cosyntropin 刺激試驗，不能推論長期安全性。")
    if pmids & {"11136260", "15236886"}:
        warnings.append(
            "分開成人吸入與兒童鼻噴的 methacholine 激發反應。不得外推口內膏。"
        )
    if "14650101" in pmids:
        warnings.append(
            "口服六週後 AMP 激發 PC20 未變。運動耐受度與呼氣 NO 改善為其他終點，開放試驗無平行對照。"
        )
    if "7870930" in pmids:
        warnings.append(
            "作者總結單次給藥無交互作用，但泌乳素 AUC 小幅上升（P=0.04）。泌乳素和藥物濃度分開判讀。"
        )
    if "2375243" in pmids:
        warnings.append(
            "Biperiden 組僅五人。另臂 levodopa 有合併用藥及單位疑義，不移用其數值。"
        )
    if "6869204" in pmids:
        warnings.append(
            "達到相同升壓幅度所需劑量增加，表示敏感度降低。Phenylephrine 用 μg/kg，angiotensin II 用 ng/kg，兩者分開激發。"
        )
    if "3341390" in pmids:
        warnings.append(
            "外源 norepinephrine 的升壓反應與內源濃度分開，不推定特定鹽型或腎功能分組效果。"
        )
    if pmids & {"9352971", "9335408", "11579354"}:
        warnings.append(
            "分開靜脈與口服結合型雌激素的血流研究，不能推論長期心血管事件。"
        )
    if "2209876" in pmids:
        warnings.append(
            "12 人共 36 週期。兩種雌激素分組使用，P=0.96 是三組整體檢定，未提供成對檢定。"
        )
    if "1730327" in pmids:
        warnings.append("子宮內膜及體積變化不能推論妊娠結局。")
    if "6233752" in pmids:
        warnings.append("治療前後可比較者只有五人，不可用整個九人次群作分母。")
    if "2421511" in pmids:
        warnings.append(
            "基礎皮質醇下降與 dexamethasone 抑制試驗反應不同，不能外推至口內膏。"
        )
    if pmids & {"2998129", "204140"}:
        warnings.append(
            "限 insulin 誘發低血糖的刺激試驗。分開兩週與六個月以上的反應，不推定特定胰島素製劑或長期安全性。"
        )
    if pmids & {"1359818", "10231333", "8497817"}:
        warnings.append(
            "高張氯化鈉在試驗中用於吸入激發或誘痰，不能推論注射、沖洗或一般補液。"
        )
    if pmids & {"27128612", "26845343", "17002709", "10808170"}:
        warnings.append(
            "鼻內與下氣道研究的途徑和終點不同，不能推論皮膚外用 mometasone furoate。"
        )
    if "26845343" in pmids:
        warnings.append(
            "固定複方峰值比的 90% 信賴區間上限為 1.26。作者判斷無臨床相關作用，仍無法分離配方影響。"
        )
    if "9554347" in pmids:
        warnings.append(
            "尿道內給藥的反應以給藥次數計算，高劑量組合較常發生低血壓。不能推論全身給藥。"
        )
    if pmids & {"8072075", "7771004"}:
        warnings.append("海綿體內注射的局部疼痛研究不能外推至其他注射途徑。")
    if pmids & {"11371412", "16135166", "20528598"}:
        warnings.append(
            "吸入 mannitol 激發試驗不能套用至注射製劑。請分開氣道敏感度、咳嗽和恢復時間。"
        )
    if "11371412" in pmids:
        warnings.append(
            "Fexofenadine 和 montelukast 分別與安慰劑比較，這篇研究沒有兩者合用臂。"
        )
    if pmids & {"9241098", "6319278", "39815060"}:
        warnings.append("此處的 phenylephrine HCl 為靜脈試驗，不能直接套用至點眼液。")
    if pmids & {"6148733", "8131528"}:
        warnings.append(
            "靜脈或皮下 terbutaline sulfate 的刺激試驗不支持直接推論吸入用液劑。"
        )
    if "6801073" in pmids:
        warnings.append("六名閉經患者中五人分日接受刺激。未見顯著變化不能證明等效。")
    if "2015177" in pmids:
        warnings.append(
            "Carbachol 的汗腺刺激反應與 yohimbine 的對光反射、血壓和警醒度分開判讀。"
        )
    if any(s.get("pmid") == "6101508" for s in findings):
        warnings.append(
            "靜脈氯化鉀負荷研究中，propranolol 九人和 epinephrine 五人為不同實驗。不可借用對照值或套用口服緩釋錠。"
        )
    if any(s.get("pmid") == "15772515" for s in findings):
        warnings.append(
            "前臂血流試驗共 24 人，三個夥伴來自同一研究。動脈內 nicorandil 的局部反應不能推論口服療效。"
        )
    if any(s.get("pmid") == "19459762" for s in findings):
        warnings.append(
            "兩個隊列共 26 人。普通人類胰島素與 lispro 搭配不同劑量的 rHuPH20，早晚時段 AUC 不能當作總暴露。"
        )
    if any(s.get("pmid") == "28040235" for s in findings):
        warnings.append(
            "僅比較 rocuronium 注射後的退縮動作。疼痛分級文字與數字不符，不推論主觀疼痛或藥物戒斷。"
        )
    if any(s.get("pmid") == "22448810" for s in findings):
        warnings.append(
            "摘要與正文對胃內 pH 的數值順序相反，保留兩處紀錄，不能推定較佳給藥方式。"
        )
    if any(s.get("pmid") in {"3438222", "3615342", "3662276"} for s in findings):
        warnings.append(
            "先給鈣與後給鈣、單次與長期 verapamil 的族群及結果不同。血壓反應不能代表心率或房室傳導。"
        )
    if any(s.get("pmid") == "35440501" for s in findings):
        warnings.append(
            "受試者已使用 ACE 抑制劑或 ARB。短期尿白蛋白變化與高血鉀分開評估，三組整體檢定不能當作個別比較。"
        )
    if any(s.get("pmid") == "18612799" for s in findings):
        warnings.append(
            "10 人可分析，同一人有多個療程。比較筆數不能當成人數。oxcarbazepine 只測 MHD，早期基準值單位待查。未達顯著不能證明等效。"
        )
    if any(s.get("pmid") in {"39184322", "22266175"} for s in findings):
        warnings.append(
            "只限停經後女性的抗膽鹼挑戰研究。腦區活化和認知作業分開解讀，不推論長期保護效果或其他雌激素製劑。"
        )
    if any(s.get("pmid") in {"36328482", "20393696", "20350051"} for s in findings):
        warnings.append(
            "低甘草酸萃取物與 glycyrrhizin 分開查核。四種探針出自同一組 14 人。不可將研究用製劑套用於只登記甘草萃取物的產品，亦不能從萃取物重量換算甘草酸暴露。"
        )
    conditions = [s["study_condition"] for s in findings if "study_condition" in s]
    if any(s.get("pmid") == "14612892" and s.get("study_condition") for s in findings):
        warnings.append(
            "同一篇研究摘要與討論段的 simvastatin AUC 倍數不同。表 2 母藥與表 3 羥酸分開，不可用兩組平均之比取代原分析或推算劑量。"
        )
    if any(c["index_drug"] == "imatinib mesylate" for c in conditions):
        warnings.append("請分開 imatinib 與 CGP74588，核對 24 小時及外推 AUC 的方向。")
    if any(c["index_drug"] == "tamsulosin hcl" for c in conditions):
        warnings.append(
            "研究使用膠囊，須核對劑型、劑量及代謝表型。不同試驗臂的單次與穩態暴露不可合併。"
        )
    if any(c["index_drug"] == "oxytocin" for c in conditions):
        warnings.append(
            "限剖腹產的母體血流動力觀察。不可外推到引產或由未見顯著差異推論安全。"
        )
    if any(c["index_drug"] == "sulfamethoxazole" for c in conditions):
        warnings.append(
            "請分開母藥與羥胺代謝物，逐項核對 trimethoprim 背景。複方結果不可套用單方或眼用製劑，代謝物變化不能推定毒性。"
        )
    if any(c["index_drug"] == "glucagon" for c in conditions):
        warnings.append(
            "請區分透析、心血管與負荷試驗條件。不可將靜脈試驗結果外推為嚴重低血糖急救成效。"
        )
    if any(s.get("statin_time_course") for s in findings):
        warnings.append(
            "三位病人的 atorvastatin 母藥倍數僅限各採樣點。摘要 AUC 為大鼠資料。兩種代謝物各列四個降幅、五個時點，無法逐點配對。不可外推 simvastatin。"
        )
    if any(s.get("statin_table") for s in findings):
        warnings.append(
            "表 1 可按時點讀取原始欄值，不能補正文百分比。兩種代謝物在 0 小時與後四個時點方向相反。圖 2 與表 1 的前處理天數矛盾。表格未印單位，圖軸另列。"
        )
    if any(s.get("pmid") in {"10952477", "12451430"} for s in findings):
        warnings.append(
            "各 statin 分開試驗。沒有顯著差異不能推論等效，個體範圍與群體信賴區間不可混用。"
        )
    if any(s.get("psychomotor_context") for s in findings):
        warnings.append(
            "限 15 名健康受試者的特定交叉試驗。相對安慰劑，部分主觀反應增加、精神動作表現下降。分析排除較早時點，不能據此量化協同作用、推定血中濃度或套用於個別產品。"
        )
    if any(s.get("formulation_arms") for s in findings):
        warnings.append(
            "微粒化與非微粒化 glyburide 為不同試驗。請按 formulation_arms 各自的劑型、分母與對照引用。不可套用另一製劑的倍數或推論替代性。"
        )
    if any(c.get("role_scope") == "endpoint_only" for c in page["claims"]):
        warnings.append(
            "藥對排列與研究索引藥不一致，方向僅指研究終點。請查 study_condition，不推定哪一種藥影響另一種。"
        )
    if not arms:
        return warnings
    warnings.append(
        "人體藥動學限於列出的試驗條件，不能推定個別產品的效應、調整劑量或外推整類藥物。"
    )
    if any(s.get("oral_auc_strata") for s in findings):
        warnings.append(
            "請按 oral_auc_strata 分列觀察期間的 AUC 比值及摘要概述。未見改變不等於比值為 1，不能由兩點推算劑量閾值。"
        )
    if any(arm["observation"] == "no_apparent_change" for arm in arms):
        warnings.append(
            "有研究未觀察到明顯改變。reported 表示有資料，不能推論已排除交互作用或證實等效。"
        )
    return warnings


def conflict_sources(review: dict[str, Any]) -> Iterator[tuple[str, str, str]]:
    if conflict := review.get("dose_conflict"):
        if history := conflict.get("history"):
            yield "Drugs@FDA · NDA020973", history["index_url"], history["index_sha256"]
            for label in history["labels"]:
                yield (
                    f"Aciphex · {label['approved']} · PDF p.{label['page']}",
                    label["url"],
                    label["sha256"],
                )
                if letter := label.get("approval_letter"):
                    yield (
                        "FDA · " + label["submission"] + " · p.1",
                        letter["url"],
                        letter["sha256"],
                    )
        for name in ("openfda", "dailymed"):
            source = conflict[name]
            yield (
                "Aciphex · " + conflict["label_locator"] + " · " + name,
                source["url"],
                source["document_sha256"],
            )


def scope_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    if scope := data.get("endpoint_scope"):
        for row in scope["rows"]:
            if row["stop"] not in warnings:
                warnings.append(row["stop"])
        for ref in scope["sources"].values():
            yield ref["title"] + " · " + ref["locator"], ref["url"], ref["sha256"]


def case_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    for signal in data["registry_signals"]:
        warnings.append(signal["stop"])
        yield signal["title"], signal["html"]["url"], signal["html"]["sha256"]
    for report in data["case_reports"]:
        if report["stop"] not in warnings:
            warnings.append(report["stop"])
        for name in ("html", "pdf", "metadata"):
            source = report[name]
            yield report["title"] + " · " + name, source["url"], source["sha256"]


def taiwan_warning_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    """Only attach warnings reviewed for this pair, including shared-study views."""
    members = [*data["claims"]]
    for row in data["comparisons"]:
        if row["basis"] == "same_study":
            members.extend((row["anchor"], row["candidate"]))
    seen = set()
    for member in members:
        for signal in member.get("signals", []):
            if not (note := signal.get("taiwan_warning")):
                continue
            if note["summary"] not in warnings:
                warnings.append(note["summary"])
            if note["sha256"] not in seen:
                seen.add(note["sha256"])
                sections = "、".join(sorted(note["section_sha256"]))
                yield (
                    f"台灣 TFDA · {note['permit']} · 第 {sections} 節 · {note['observed'][:10]} 收件",
                    f"https://mcp.fda.gov.tw/exportpdf/{note['permit']}",
                    note["sha256"],
                )


# Fixed receipt URLs and digests. Never attach a sibling arm by PMID alone.
_PROTOCOL_SOURCES = {
    "P201000063-leR": (
        "PMDA · P201000063 · 審查報告 · PDF pp.2,24",
        "https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_A100_1.pdf",
        "990de9242dd37cc1a88922ba93154add588558442487bc31bc690cd97a4c1d9a",
    ),
    "P201000063-leK0": (
        "PMDA · P201000063 · 臨床概要 · PDF pp.21,61–64",
        "https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_K100_1.pdf",
        "cf230b639bb3ac205913544e1c3dfbd2feb37defa7b716d96622c032023e929b",
    ),
    "P201000063-leK1": (
        "PMDA · P201000063 · 表 2.7.6-11、12 · PDF pp.71,78–79",
        "https://www.pmda.go.jp/drugs/2010/P201000063/34027800_22200AMX00949_K101_1.pdf",
        "3ad87caae4ccb7d9d1a8ac33be8b4170672bb4bdba4c4068dc872e254d30d2b3",
    ),
    "P201100076": (
        "PMDA · P201100076 · PDF pp.4–5,45–46",
        "https://www.pmda.go.jp/drugs/2011/P201100076/79000500_22300AMX00517_A100_1.pdf",
        "aa2f05b00888ceede72aadad6522b393ea8e4ffba66cf96d260ffc07366cc054",
    ),
    "Lexapro JP": (
        "PMDA · レクサプロ · 2025-04 · §16.7",
        "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/ResultDataSetPDF/790005_1179054F1022_1_21",
        "bace7f93cc421ed0503572c4d8490804a74c2b3b9807879755e3947cc398c988",
    ),
    "PARLODEL": (
        "FDA · Parlodel · 3067506 · pp.1–3,10",
        "https://www.accessdata.fda.gov/drugsatfda_docs/label/2012/017962s065s068lbl.pdf",
        "831683154dad659e9c736cbdf29f41d0dc77086606e6b330664c51a385db311f",
    ),
    "ELLENCE": (
        "FDA · Ellence · 3672817 · pp.12,14",
        "https://www.accessdata.fda.gov/drugsatfda_docs/label/2014/050778s021lbl.pdf",
        "5a86689eef04f63c529e386e18a9cb0c63a82bddbd669fec7d0335238c2cb5c9",
    ),
    "B2124": (
        "FDA · 3208636 · B2124 · Tables 20–22",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2012/200677Orig1s000ClinPharmR.pdf",
        "123a9a253058cd1fa6e45ef5a89087f3cdd92284078f6ba4049157b838382b08",
    ),
    "G02C-3": (
        "TFDA · 衛署藥製字第032942號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%A3%BD%E5%AD%97%E7%AC%AC032942%E8%99%9F?export=opendata",
        "ea98a5bd10e6514987d71dc2550b0939d897c4826cdfabafbabedc8918dbc214",
    ),
    "L01D-2": (
        "TFDA · 衛署藥製字第047003號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%A3%BD%E5%AD%97%E7%AC%AC047003%E8%99%9F?export=opendata",
        "f441b07984490de9822f7c8579f7dda3c9f68f7f437f2067e8196a2fbfac087a",
    ),
    "H01C-3": (
        "TFDA · 衛署藥輸字第026095號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%BC%B8%E5%AD%97%E7%AC%AC026095%E8%99%9F?export=opendata",
        "c1eae294d90190660bf64067087f6f3e196050212e06a7e77781c1ca9d70ebf3",
    ),
    "REQUIP": (
        "FDA · REQUIP · 4824770 · pp.19,22",
        "https://www.accessdata.fda.gov/drugsatfda_docs/label/2021/020658s038lbl.pdf",
        "3be014ca572734952504bc8409b529d66e8563a5204c48e3323306cddbdf7033",
    ),
    "SCT PK 02": (
        "FDA · NDA 021323 · SCT PK 02 · Table 23",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2002/21-323.pdf_Lexapro_BioPharmr.pdf",
        "3d47bfab0cf6c2644f3cf4f9d0a52ad3b28fc808a1fce007b6db09aa77262f9c",
    ),
    "N04B-3": (
        "TFDA · 衛署藥輸字第022882號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%BC%B8%E5%AD%97%E7%AC%AC022882%E8%99%9F?export=opendata",
        "4b77c5bddf972994433fbdc37a44dfa20803d5c654726579e5f926b87930085d",
    ),
    "N06A-2": (
        "TFDA · 衛署藥製字第049629號 · 第 1、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%A3%BD%E5%AD%97%E7%AC%AC049629%E8%99%9F?export=opendata",
        "1aa1ce860c2f8a919dcf43b9f8792b2a20828df2a7db0d813c3c49e297102235",
    ),
    "NP28990": (
        "ClinicalTrials.gov · NCT01984229",
        "https://clinicaltrials.gov/api/v2/studies?query.term=NP28990&pageSize=16",
        "d1ccc54ad422f83dcbb552031d2f531dbd934900681293abeb8050d387f812e5",
    ),
    "NP29042": (
        "ClinicalTrials.gov · NCT01940510",
        "https://clinicaltrials.gov/api/v2/studies?query.term=NP29042&pageSize=16",
        "2f7f7240f4c35b5dcd116b336ac6be1176cb0ad2a7cdd39c5129d9c8d12fc33c",
    ),
    "NP28991": (
        "ClinicalTrials.gov · NCT02023125",
        "https://clinicaltrials.gov/api/v2/studies?query.term=NP28991&pageSize=16",
        "a4b1062642f33e50358861362b27ebd81ff2c7acdd7b7245db886d1bbb054757",
    ),
    "Tables 15–17": (
        "FDA · NDA 208434 · 3842065 · Tables 15–17",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2015/208434Orig1s000ClinPharmR.pdf",
        "c7379468f7d2908465d0c2f17ac358bcc653a765337ed4fa29279febd7b69e2c",
    ),
    "benzoate": (
        "FDA · 020864a · benzoate",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/98/020864a-stat-clinpharm-14.pdf",
        "08804fd33d06de4bfd157ac9072389b9f96220f8207d2c3e1e83d8b65425c514",
    ),
    "019 / 038": (
        "FDA · 020864a · 019 / 038",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/98/020864a-clinpharm-15.pdf",
        "28261b9d837574171eb406479b666bad77456346d8d64a037c80a147e852bbb2",
    ),
    "20260129": (
        "FDA · MAXALT · 20260129",
        "https://api.fda.gov/drug/label.json?search=openfda.application_number:NDA020864&limit=5",
        "d4fdebf96a524ca274c8a6eebf44890a23a0926e633ed6f263b846eb07ee5a82",
    ),
    "P1": (
        "FDA · 021427 · P1",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2004/021427_s000_Cymbalta_BioPharmr_P1.pdf",
        "5d6f93391ecd9ae2c3f8862df3893f8ad84c6db1c554b19977f1e1025fb3c1bf",
    ),
    "P2": (
        "FDA · 021427 · P2",
        "https://www.accessdata.fda.gov/drugsatfda_docs/nda/2004/021427_s000_Cymbalta_BioPharmr_P2.pdf",
        "57231aaeb945b57c2bed26cb9922776b279ea94ceced7a9e6d6be9fe90000e98",
    ),
    "2023": (
        "FDA · CYMBALTA · 2023",
        "https://www.accessdata.fda.gov/drugsatfda_docs/label/2023/021427s055s057lbl.pdf",
        "f3ce1e0e83e144a92e4dd90cdb304621937225dd2b447d9bda7549a43935d700",
    ),
    "L01E-2": (
        "TFDA · 衛部藥輸字第027028號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E9%83%A8%E8%97%A5%E8%BC%B8%E5%AD%97%E7%AC%AC027028%E8%99%9F?export=opendata",
        "8d65be1f8eb8ea1e87a599c532db8f3c0b3790412f5230f8b5cd1be3aca38826",
    ),
    "N02C-2": (
        "TFDA · 衛署藥製字第052537號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%A3%BD%E5%AD%97%E7%AC%AC052537%E8%99%9F?export=opendata",
        "ba22a63857a2c2d25d77e29b5c479d2f4c1c2c0283d8c8900a76e980cfaebb45",
    ),
    "N06A-3": (
        "TFDA · 衛署藥製字第056776號 · 第 1、3、7 節",
        "https://mcp.fda.gov.tw/im_detail_1/%E8%A1%9B%E7%BD%B2%E8%97%A5%E8%A3%BD%E5%AD%97%E7%AC%AC056776%E8%99%9F?export=opendata",
        "e90a7570ceb119213215bf3f0936cc8c27f0cc79521f6d5e7dec64f6a5ef85e1",
    ),
}


def protocol_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    keys: dict[str, None] = {}
    seen = set()
    for claim in data["claims"]:
        for study in claim.get("studies", []):
            condition = study.get("study_condition") or {}
            if review := condition.get("formulation_review"):
                for source in review["sources"]:
                    item = source["title"], source["url"], source["sha256"]
                    if item not in seen:
                        seen.add(item)
                        yield item
                if condition["limits"] not in warnings:
                    warnings.append(condition["limits"])
                continue
            batch = condition.get("batch")
            if study["pmid"] == "12123338" and set(claim["pair"]) == {
                "epirubicin",
                "paclitaxel",
            }:
                warnings.append(
                    "本篇每組六人，未核實研究鹽型。另查 epirubicin hcl 與 paclitaxel 可見 PMID 10561171，兩篇的代謝物數值不可合併。"
                )
            if (batch, study["pmid"]) in {
                ("20270101-t89a", "11167352"),
                ("20270101-t89b", "11284803"),
            } and set(claim["pair"]) == {"levocetirizine dihydrochloride", "histamine"}:
                keys.update(
                    dict.fromkeys(
                        ("P201000063-leR", "P201000063-leK0", "P201000063-leK1")
                    )
                )
                note = "組織胺為試驗刺激。皮膚與鼻腔終點分開，對照藥分期給予。研究膠囊不能代表台灣膜衣錠。"
                if note not in warnings:
                    warnings.append(note)
                continue
            if batch == "20270101-t88b" and study["pmid"] == "16120067":
                keys.update(dict.fromkeys(("N06A-2", "P201100076", "Lexapro JP")))
                note = "兩項獨立交叉試驗。PMDA 採 90% CI，論文採 95% CI。日本仿單稱峰值未受影響，審查報告另列 Cmax 比值。台灣第 7 節描述濃度方向，不能推論產品等效或三藥合用。"
                if note not in warnings:
                    warnings.append(note)
                continue
            if batch not in {"20270101-s57b", "20270101-s60b", "20270101-s62b"}:
                continue
            pair = set(claim["pair"])
            if batch == "20270101-s62b":
                pid = study["pmid"]
                if "pasireotide diaspartate" in pair:
                    keys["H01C-3"] = None
                    if pid == "24461109":
                        keys["B2124"] = None
                        note = "B2124 四組共用同一對照。摘要為血糖升高效應減弱百分比，FDA 表 21 為第七日組間比值，不能當成藥物濃度。"
                    else:
                        note = "僅限皮下注射液。反向 verapamil 濃度降低為探索分析。"
                elif "epirubicin hcl" in pair:
                    keys.update(dict.fromkeys(("L01D-2", "ELLENCE")))
                    if "paclitaxel" in pair:
                        warnings.append(
                            "另查 epirubicin 與 paclitaxel 可見未核鹽型的 PMID 12123338。FDA 彙整雙向時序的原藥結果與本摘要有差異。"
                        )
                    note = (
                        "原藥 AUC 中位增幅區間跨零。FDA 採平均值，代謝物顯著性不能移給原藥。"
                        if pid == "9543613"
                        else "先給 epirubicin，兩組共用四人對照。原藥與代謝物分開判讀，不可對調輸注順序。"
                    )
                else:
                    keys.update(dict.fromkeys(("G02C-3", "PARLODEL")))
                    note = {
                        "8045964": "沿用既有試驗，摘要生體可用率約增 40%，FDA 報 AUC 約增 38%。",
                        "1814735": "摘要單次總量 7.5 mg 與仿單 2.5 mg 錠須分開，未排除受體拮抗。",
                        "2357864": "同篇兩組，caffeine 檢力不足，台灣第 7 節只在引文題名提到 caffeine。",
                    }[pid]
            elif "ropinirole hydrochloride" in pair:
                keys.update(dict.fromkeys(("N04B-3", "REQUIP")))
                note = {
                    "10190658": "FDA 概述穩態藥動未改變，研究報 digoxin 峰值降低 25%，谷值比為 0.99。不能以單項取代其他終點。",
                    "10030765": "僅限合併脫羧酶抑制劑。Levodopa 峰值增幅在摘要為 16%，FDA 標示為 20%。兩個分析分母為 23 與 28 人，不可相加。",
                    "10424323": "兩個方向使用不同途徑的 theophylline。僅反向探針為靜注，不能合算。",
                }[study["pmid"]]
            elif "escitalopram (as oxalate)" in pair:
                keys.update(dict.fromkeys(("N06A-2", "SCT PK 02")))
                note = "SCT PK 02 是草酸鹽單劑研究。台灣仿單只用於核對成分。保留 Vz/F 的 P 值差異，不能推及長期使用。"
            elif "alectinib hcl" in pair:
                (partner,) = pair - {"alectinib hcl"}
                trial = {
                    "posaconazole": "NP28990",
                    "rifampin": "NP29042",
                    "esomeprazole": "NP28991",
                }[partner]
                keys.update(dict.fromkeys(("L01E-2", "Tables 15–17", trial)))
                note = "合併暴露與原藥分開判讀。合併比值見 FDA 審查，不能將兩種分析物的比值相加。"
            elif "rizatriptan (benzoate)" in pair:
                keys.update(
                    dict.fromkeys(("N02C-2", "benzoate", "019 / 038", "20260129"))
                )
                note = "四個試驗合計 51 人。台灣代表錠為 5 mg，研究為 10 mg。未顯著不等於無風險。"
            else:
                keys.update(dict.fromkeys(("N06A-3", "2023")))
                if study["pmid"] == "12621382":
                    keys.update(dict.fromkeys(("P1", "P2")))
                note = "僅限對應口服組。"
                if "paroxetine" in pair:
                    note += "摘要稱 paroxetine 已達穩態，FDA 審查認為五日未達穩態。"
            if note not in warnings:
                warnings.append(note)
    for key in keys:
        yield _PROTOCOL_SOURCES[key]


def trial_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    papers = set(data["research"])
    if stops := data.get("label_stops"):
        warnings[:0] = [item["reason"] for item in stops]
        emitted = set()
        for stop in stops:
            key = (stop["permit"], tuple(stop["sections"]), stop["source_sha256"])
            if key in emitted:
                continue
            emitted.add(key)
            yield (
                "TFDA · "
                + stop["permit"]
                + " · 第 "
                + "、".join(stop["sections"])
                + " 節",
                "https://mcp.fda.gov.tw/exportpdf/" + stop["permit"],
                stop["source_sha256"],
            )
    for claim in data["claims"]:
        for study in claim.get("studies", []):
            if comparison := study.get("pfs_registry"):
                yield (
                    "ClinicalTrials.gov · "
                    + comparison["study"]
                    + " · "
                    + comparison["nct"],
                    "https://clinicaltrials.gov/study/" + comparison["nct"],
                    comparison["sha256"],
                )
    if "28355112" in papers:
        yield (
            "J Clin Oncol · IELSG-19 · 勘誤 PMID 28679103",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC6162013/",
            "08013c8264d4b160d14f94e09483f21409da618a64f508c6be6fa9ce5ea100d5",
        )
    if "6499353" in papers:
        warnings.append(
            "台灣 verapamil 仿單列 prazosin 峰值約增 40%，八人原始摘要只報上升，未提供增幅。"
        )
        yield (
            "TFDA · 衛署藥輸字第019953號 · 第 7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第019953號",
            "a448acd8ccc992c1f8bcd7b489bb034ef6a5f3666db5b2a7f9fbefe49332538a",
        )
    if "10483607" in papers:
        warnings.append(
            "台灣 fluorouracil 仿單提示葉酸鈣衍生物加重毒性，不能由兩劑量間的藥動學結果解除。"
        )
        yield (
            "TFDA · 衛部藥製字第058033號 · 第 7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛部藥製字第058033號",
            "0e2ba8733afd91486f4895e4e9f366e4e13fbd738156cc39a7898fda6d0c04d7",
        )
    if "8440814" in papers:
        warnings.append(
            "原研究只寫 zinc，銅平衡相近不能排除排泄途徑的差異，未核鋅鹽與台灣製劑。"
        )
    # Wilzin is an independent EU label comparator. Never infer a study formulation.
    zinc_partners = {
        other
        for claim in data["claims"]
        for study in claim.get("studies", [])
        if study["pmid"] == "8440814"
        for other in claim["pair"]
        if other != "zinc"
    }
    zinc_partners.update(
        other
        for stop in data.get("label_stops", [])
        if stop.get("code") == "W000009100"
        for other in stop["pair"]
        if other != "zinc (acetate dihydrate)"
    )
    if zinc_partners:
        warnings.append(
            "歐盟 Wilzin 第 4.5 節未見整體銅平衡顯著變化，不能推定不同製劑合用安全。"
        )
        if zinc_partners & {"penicillamine", "trientine"}:
            warnings.append(
                "歐盟仿單記載合用螯合劑較單用鋅的糞銅減少、尿銅增加。形成複合物為推測。"
            )
        yield (
            "EMA · Wilzin · EU/1/04/286/002 · §4.5 · FR",
            "https://www.ema.europa.eu/fr/documents/product-information/wilzin-epar-product-information_fr.pdf",
            "5f1211bcb7b69783e7f7ef0cede27688f47c98d69b0a8b0af29a1c7d50d2d965",
        )
    if "23781325" in papers:
        warnings.append(
            "血糖條件未解。高胰島素不等同高血糖，不能把鉗夾輸注率換算為胰島素劑量。"
        )
    if "32945898" in papers:
        warnings.append(
            "NCT02782208 登錄主要終點為游離脂肪酸 AUC，胰島素敏感性列為次要。32945898 摘要以 GIR AUC 表示的胰島素敏感性為主要終點。待核原始方案與版本。"
        )
        yield (
            "ClinicalTrials.gov · NCT02782208 · 2020-03-26 · outcomesModule",
            "https://clinicaltrials.gov/api/v2/studies/NCT02782208",
            "f5e9ed4334c2852d9566b10244528db4fdfd4c2df8a21b67fa3d66a8ce429ca3",
        )
    if papers & {"32945898", "11574412", "15191347", "19567515", "17132823"}:
        warnings.append(
            "生長激素製劑與給藥方案待核。脂解及胰島素阻抗反應不一致，不能據此推定 acipimox 可抵消作用。"
        )
    if "34338413" in papers:
        warnings.append(
            "限靜脈 insulin aspart 鉗夾配對 14 人。葡萄糖輸注率不能換算胰島素劑量，不能推論皮下注射風險或混合相容性。"
        )
    if "8932545" in papers:
        warnings.append(
            "僅脊髓損傷組有合用比較，metoclopramide 為靜脈給藥，不外推口服製劑。"
        )
    if "22778886" in papers:
        warnings.append(
            "Cisatracurium 劑量在摘要與方法段相差十倍，未確認實際給藥量。不可換算或推定劑量。"
        )
    if papers & {"9849281", "14693597", "22778886", "22765768", "21366652"}:
        warnings.append("僅核對研究成分，鹽型及試驗製劑待查，不能套用到特定台灣產品。")
    if "38041752" in papers:
        warnings.append(
            "無射精限男性。合用對 silodosin 的 p＝0.435，對 mirabegron 的 p＝0.001。姿勢性低血壓前一比較未列 p 值，不能推定等效或安全。圖 1 隨機 110 人、分析 105 人，討論段一處藥名不一致。"
        )
    if "20080287" in papers:
        warnings.append(
            "台灣仿單列 24 人，研究摘要列 22 人。陽性姿勢測試為次數，非患者數。未確認同一試驗或相同分母。"
        )
        yield (
            "TFDA · 衛部藥製字第058393號 · 第 7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛部藥製字第058393號",
            "5fab3b8e376c2ec00ee0afb7bf8ddd462f50dbb5a2053033843cf8702e698975",
        )
    if "20014909" in papers:
        warnings.append(
            "僅 10 人完成交叉試驗。方法段明列 Strattera，鹽型依美國仿單，未核實批號。"
            "dextroamphetamine 分列 20 mg 與 20 mg/70 kg，實際個人劑量不明。反應減弱不能推定合用安全。"
        )
        yield (
            "PMC2796580 · Design and Procedure / Drugs · 方法段預覽",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC2796580/",
            "5da91910130f1e29998770da69fca71ad97d90533be676a4ba3b3004bd9bbf2f",
        )
        yield (
            "FDA · Strattera NDA021411 · 2009 · 第 3、11 節",
            "https://www.accessdata.fda.gov/drugsatfda_docs/label/2009/021411s029s030lbl.pdf",
            "d30c08e661c0ba5394d538d38501dd330932f3b224b9a78c3045a0f8c375e433",
        )
    if "14610241" in papers:
        warnings.append(
            "desipramine 與 midazolam 分屬不同 CYP2D6 代謝族群。摘要約 16% 指 midazolam 血漿藥動學變化，未指明指標及方向，不能當作 AUC 增幅。"
        )
    if "11122016" in papers:
        warnings.append(
            "酒精分組依問卷，測量的是 etretinate。觀察關聯不能提供安全飲酒量或推定妊娠安全。"
        )
        if not any(
            stop["permit"] == "衛署藥輸字第022118號"
            for stop in data.get("label_stops", [])
        ):
            yield (
                "TFDA · 衛署藥輸字第022118號 · 第 7 節",
                "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第022118號",
                "8c6667371df3ddc7e43a83f658f54c48aea2805edcfee51b4f694d3ce6a117ce",
            )
    if "8615057" in papers:
        warnings.append(
            "22 人中 14 人進入交叉試驗，血脂反應不表示 acitretin 清除率改變。"
        )
    if papers & {"17921613", "19466959"}:
        warnings.append(
            "台灣仿單第 7 節描述早晚分用，研究的短間隔或固定複方不能推論該時程的刺激性。"
        )
        yield (
            "TFDA · 衛署藥製字第046314號 · 第 7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛署藥製字第046314號",
            "16dd8b64fdf4ce093e3e49dd113f1a00449e378fda2c739ef133a6ccd7484ff9",
        )
    if "17921613" in papers:
        warnings.append(
            "人體手部皮膚與離體大鼠分開。19% 是人體局部試驗報告值，非增幅或全身生體可用率。"
        )
    if "23724808" in papers:
        warnings.append(
            "兩項試驗的病灶及乾燥終點分列。未控制乳膏基劑，不能推論成分協同。"
        )
    if papers & {"25081290", "20408074", "27905340"}:
        warnings.append(
            "研究的是玻璃體內注射後短期眼壓，可能涉及注射程序，不能推論藥物代謝交互作用或常規預防用藥。"
        )
        yield (
            "TFDA · 衛部菌疫輸字第000990號 · 第 3、7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛部菌疫輸字第000990號",
            "0daadc9afef1b1056e819ea99d11c471d1a0cb1abee641db13cabb4379d331e7",
        )
    if "20408074" in papers:
        warnings.append(
            "僅有 brimonidine 與 timolol 固定複方的比較，不能推定任一單方的效果。"
        )
    if "25081290" in papers:
        warnings.append("立即眼壓差異未達顯著，30 分鐘結果不能取代主要終點。")
    if "32607598" in papers:
        warnings.append(
            "52 人試驗未達招募目標，化療後四週與十二週分開解讀。PMID 31182448 為另一試驗計畫。"
        )
    if "37036756" in papers:
        warnings.append("第一期合用資料僅與歷史資料比較，未設同期單用對照。")
        yield (
            "PMC10085060 · RESULTS · Pharmacokinetics",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC10085060/",
            "5458db00065810527feb73ba34f7545e65c57b212b8090c19ae5d7d99d993e62",
        )
    if "29045303" in papers:
        warnings.append(
            "非隨機合用。校正 riluzole 劑量後，無與有併用 fluvoxamine 的估計濃度為 79 與 164 ng/mL（p=0.035）。仿單第 7 節為 CYP1A2 體外推論，不能當作因果或個案歸因。"
        )
        yield (
            "PubMed Search MCP · PMC5679444 · 正文預覽",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC5679444/",
            "4909715791f669d2c3c224102a1ca356d26a7de8fde094c354b346f46d370c3e",
        )
        yield (
            "TFDA · 衛署藥輸字第021905號 · 第 7 節",
            "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第021905號",
            "92da630359085c86ab614d7f009e5bf2ce0924dc9c5ec9d7d1a246b5aa0d84e5",
        )
    if papers & {"2318583", "10672874", "900246"}:
        warnings.append(
            "PMID 10672874 並列 benoxinate 與 oxybuprocaine，限研究成分名稱，未核實同一鹽型、產品或濃度。"
        )
        yield (
            "PubMed · PMID 10672874 · 研究用名",
            "https://pubmed.ncbi.nlm.nih.gov/10672874/",
            "f4c371dfc20f93cd0b24ab6d8545ce61a4b9bcc389678d0f0e865003c67f38cd",
        )
    if "15244497" in papers:
        warnings.append(
            "僅限口服 tazarotene 與固定複方。部分內分泌指標在界外，不能推論外用乳膏、避孕效果或妊娠安全。"
        )
    if "30909333" in papers:
        warnings.append("事後分析比值非正式交互作用檢定，乳液與乳膏不可互推。")
    if "9892908" in papers:
        warnings.append(
            "同一研究的兩組共用 174 人載體對照，不可重複計入分母或套用共同 p 值。"
        )
    if "27306589" in papers:
        warnings.append(
            "AUC 衡量皮膚蒼白，非血中濃度。目測主終點未達顯著，次終點紅度 a* 差 469（95% CI 74 至 863，p=0.020），亮度 L* 差 -336（p=0.12）。不可推定製劑等效。"
        )
        yield (
            "PMC5108427 · Results · Skin blanching",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC5108427/",
            "851c476a1e808157bfdbf9c08082647380048e379b53316ef385be1fee27d07d",
        )
    if "35697332" in papers:
        warnings.append(
            "NCT03577171 第 24 週 entecavir 谷濃度平均 0.411 與 0.408 ng/mL（13 與 12 人），第 12 週為 12 與 11 人。峰值樣本不足，未計算谷峰比。病毒量下降不能證明藥動等效。"
        )
        yield (
            "ClinicalTrials.gov · NCT03577171 · 2021-01-28 · ETV 谷濃度及未計算的谷峰比",
            "https://clinicaltrials.gov/api/v2/studies/NCT03577171",
            "8f2cdc3c2743d7042cc8e9eade3c04eb6a0f4a6d20b3ed1d2c6d72429f7123ef",
        )
    if "39950613" in papers:
        warnings.append(
            "表二合併 ETV 與 TFV。表三採歷史對照，ETV 的 AUC、峰濃度、谷濃度各有 12、16、12 人，不能視為同期單用比較。"
        )
    if "36477590" in papers:
        warnings.append(
            "作者稱無交互作用，也提醒 entecavir 暴露可能上升。AUC 0-t 與外推 AUC 0-∞ 分列，不推定等效。"
        )
    if "17675455" in papers:
        warnings.append(
            "BA24469100 台灣仿單列 adefovir dipivoxil，研究摘要未核實前驅藥製劑。"
        )
        yield (
            "TFDA · 衛署藥輸字第024469號 · 第 1、3、7、11 節",
            "https://mcp.fda.gov.tw/exportpdf/衛署藥輸字第024469號",
            "7b4001fedafc308fa24694beea2e1c96b895d88b941e62e992c0fd9d25a7523c",
        )
    if "26426736" in papers:
        warnings.append(
            "Griseofulvin 峰濃度增加 37%，總暴露變化小。不可套用同篇其他受試藥的峰濃度下降幅度。"
        )
    if "26239766" in papers:
        warnings.append(
            "僅十人完成。心率、收縮壓及舒張壓交互項未顯著，事後舒張壓差異不能證明協同。台灣仿單 5.2 為動物資料，不推論同一製劑或安全。"
        )
        yield (
            "PubMed Search MCP · PMC4584195 · §§2.1–2.2, 3.2–3.3 預覽",
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC4584195/",
            "da48753fe80d14b5a2d859d200c79d61ee74e9f2ef7172b836c51856ecf8977c",
        )
    if papers & {
        "7332739",
        "7135277",
        "6753224",
        "1948791",
        "8564100",
        "925375",
        "9872814",
        "8564099",
    } or any(
        (data.get(field) or {}).get("target") == "dinoprostone"
        for field in ("name_match", "partner_name_match")
    ):
        warnings.append(
            "PGE2 與 prostaglandin E2 僅對照 dinoprostone 成分。吸入或皮內研究不能轉用陰道錠。"
        )
        yield (
            "DailyMed · CERVIDIL · v10 · §11",
            "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/f3bc9031-0620-4a50-b440-f661cadfeb1d.xml",
            "57731e3691f1dfa304182ab29726cbd30b54b139e52ca8129b4b3df1cafda086",
        )
    if "6753224" in papers:
        warnings.append("氣道反應依激發時相而異，不能把擴張期和擴張後結果合併。")
    if "8564099" in papers:
        warnings.append(
            "摘要的 PD20 降低與反應減弱方向待核，不自行反轉數值或轉用口服 aspirin。"
        )
    if papers & {
        "24341659",
        "863523",
        "6985836",
        "7051958",
        "18518938",
        "21876312",
        "12072104",
        "28732435",
        "15324466",
    }:
        warnings.append("未核實研究用 levamisole 鹽型與台灣錠劑，不能推論臨床替代性。")
    if "24341659" in papers:
        warnings.append("Td 的月別分母不同，不以隨機人數代替實際追蹤人數。")
    if "863523" in papers:
        warnings.append("限疫苗中的白喉抗原特異反應，不推論破傷風抗體。")
    if papers & {"6985836", "7051958"}:
        warnings.append("DNCB 是研究用的皮膚激發物，沒有腫瘤療效或安全性的證明。")
    if "15324466" in papers:
        warnings.append("藥動比較使用歷史單用對照。另一項 66 人試驗不納入藥動分母。")
    if papers & {
        "25636714",
        "32727835",
        "30092324",
        "24448345",
        "17425783",
        "23962535",
    }:
        warnings.append(
            "限破傷風抗原的抗體反應。疫苗組成、接種時序與各研究反應門檻不同，不能推定單價產品等效或臨床防護。"
        )
    if "25636714" in papers:
        warnings.append("第三週與第六週分列。第六週勝算比的信賴區間跨 1。")
    if "23962535" in papers:
        warnings.append("摘要總數與組別加總不合，免疫分析人數不能代入破傷風分析。")
    if "38478634" in papers:
        warnings.append(
            "NCT03965962 同疫苗組第 14、28、42 天中和抗體幾何平均效價分別為 2.40 對 5.41、6.49 對 12.4、13.6 對 19.8 IU/mL（加 HRIG 對單用）。各期有檢體者 213 對 69、239 對 77、226 對 76 人。限次要描述，不能用主要不劣分析推定可省略 HRIG。"
        )
        yield (
            "ClinicalTrials.gov · NCT03965962",
            "https://clinicaltrials.gov/api/v2/studies/NCT03965962",
            "685bc5e1c823e987d0ce786deec2e3fc545d33b68dc32ff49100db0c649397f7",
        )
    if "24873986" in papers:
        warnings.append(
            "NCT01466387 固定日本腦炎及狂犬病疫苗，另加 MenACWY-CRM。第 57 天主要分析 97 對 96 人，達標率分析 99 對 98 人。PCECV 為類別線索，未核實研究品牌與批號。"
        )
        yield (
            "ClinicalTrials.gov · NCT01466387",
            "https://clinicaltrials.gov/api/v2/studies/NCT01466387",
            "6ca7165c495082978319a54cd4f6935b8314431f71b66d93df3f1730f140ec43",
        )
        yield (
            "CDC · ACIP 2008 · PCECV",
            "https://www.cdc.gov/mmwr/preview/mmwrhtml/rr5703a1.htm",
            "92c3ccbc321b1e6653f9109f8e10e2d71ab63abcd2749bd874b3ba372837d359",
        )
    if "31743394" in papers:
        warnings.append(
            "NCT02564471 第四劑後第 28 天為次要終點。早期採血與達標時點未解，不由組平均推算個人達標率。美國 RabAvert 後續仿單不能證明實際批號或台灣品項。"
        )
        yield (
            "ClinicalTrials.gov · NCT02564471",
            "https://clinicaltrials.gov/api/v2/studies/NCT02564471",
            "3919abc9af7074f3f543cec6dff5d2c5fe0bcca64ac1f2c5920c408578fe615d",
        )
        yield (
            "DailyMed · RabAvert · v9",
            "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/84b7a672-eeb1-4527-84ac-68196b156be2.xml",
            "130951abdde6be9dda57086a2ab3e0ad8d91a8d3da36c9136c8b78697ea26c62",
        )
    if papers & {"26005163", "26994987"}:
        warnings.append(
            "NCT01662440 的兩篇報告共用受試者。以同一時程比較共同接種，不將加速組的差異歸因於單一成分。"
        )
        yield (
            "ClinicalTrials.gov · NCT01662440",
            "https://clinicaltrials.gov/api/v2/studies/NCT01662440",
            "dc1ec078a9e6ae004c6c6c1059dade85ef08c26542c5488b8cdcc8dc41ba8fb0",
        )
    if "17296819" in papers:
        warnings.append(
            "兩個加鐵組共用同一對照，187 人隨機分組，129 人可評估，不能重複計算。"
        )
    if "25988769" in papers:
        warnings.append(
            "按血紅素調量。反應指數組間有差異，藥量組間未見顯著差異，不能據此調量。"
        )
    if {"18399713", "19229529"} & papers:
        yield (
            "PubMed · 15592327 · torsemide / torasemide 名稱核對",
            "https://pubmed.ncbi.nlm.nih.gov/15592327/",
            "107b170d7aea9dd637216e34d14393d4e7e0389a3263c505f29e197946ab23bb",
        )
    if "18399713" in papers:
        warnings.append(
            "依 PMID 15592327 核對 torasemide 名稱。兩組各 12 人分別與加藥前比較，沒有直接比較兩種 ARB。基因型與性別的差異不能當成合用藥效應。"
        )
    if "29106076" in papers:
        warnings.append(
            "僅限健康人使用超治療劑量 rivaroxaban 後的靜脈試驗。未觀察到逆轉不代表等效或安全，不能推論口服製劑效果。"
        )
    if "30571543" in data["research"]:
        warnings.append(
            "NCT00223691 列商品別名，2015 年美國仿單列鹽型與基質量。研究方法預覽未指明實際發藥的品牌與編號。"
        )
        yield (
            "ClinicalTrials.gov · NCT00223691",
            "https://clinicaltrials.gov/api/v2/studies/NCT00223691",
            "871b72a940fc7c9a802285e7769c96fe2a987ab6a6f05579d108e4d65e32b604",
        )
        yield (
            "FDA · STRATTERA · 2015 · 3, 16.1",
            "https://www.accessdata.fda.gov/drugsatfda_docs/label/2015/021411s046lbl.pdf",
            "490111608b0572a24d372d50ce114456c61dd2758222c16c4177c4f6079fccfa",
        )
    if not data["counts"].get("trial_reviews"):
        return
    warnings.append(
        "FDA 審評表或摘要僅限所列試驗條件，未核實期刊對應。不可推定台灣品項適用、等效或安全。"
    )
    seen = set()
    for item in data["trial_reviews"]:
        source = item["source"]["pdf"]
        if source["sha256"] not in seen:
            seen.add(source["sha256"])
            yield "FDA · " + item["nda"], source["url"], source["sha256"]
        if check := item["publication_check"]:
            warnings.append("給藥日與候選文獻不一致，保留兩種記載。")
            yield (
                "PubMed · 待核對 " + check["candidate_pmid"],
                "https://pubmed.ncbi.nlm.nih.gov/" + check["candidate_pmid"] + "/",
                check["abstract_sha256"],
            )
        if conflict := item["conflict"]:
            warning = (
                "FDA 審查文件的給藥量有衝突，不可推定實際劑量或自行換算。"
                if conflict["field"] == "dose_mg"
                else "安慰劑組人數有衝突，不可推算總數。"
            )
            if warning not in warnings:
                warnings.append(warning)


def pk_sources(
    data: dict[str, Any], warnings: list[str]
) -> Iterator[tuple[str, str, str]]:
    if tables := data.get("pk_tables"):
        for study in tables["studies"].values():
            source = study["source"]
            yield "PMC · " + study["pmid"], source["url"], source["sha256"]
        for name, source in tables["sources"].items():
            title = {
                "pub.html": "Springer · Results",
                "aws.pdf": "PMC · Supplemental figure 1",
                "EU.html": "EudraCT · 2017-004453-16",
                "crossref.json": "Crossref · DOI",
            }.get(name)
            if not title:
                target = next(
                    r["target"]
                    for r in tables["rows"]
                    if r.get("publisher_table") == name
                )
                title = "Springer · " + target
            yield title, source["url"], source["sha256"]
        for row in tables["rows"]:
            if row["stop"] not in warnings:
                warnings.append(row["stop"])


class DDIEvidenceProvider:
    descriptor = get_provider_descriptor("ddi-evidence")

    async def query(self, request: ProviderQuery) -> ProviderResult:
        graph = load_graph()
        try:
            data = graph.lookup(
                request.text, DDIFilters.model_validate(request.context), request.limit
            )
        except ValueError:
            return ProviderResult(
                provider_id=self.descriptor.id,
                status=ResponseStatus.ERROR,
                data=None,
                errors=[
                    ErrorDetail(
                        code="invalid_ddi_query",
                        provider=self.descriptor.id,
                        message="Check system, drug, pathway, PMID, DOI, signal, axis, role, distinct partner and cursor.",
                    )
                ],
            )
        sources = []
        for field in ("name_match", "partner_name_match"):
            if not (match := data.get(field)):
                continue
            if match.get("basis") == "nhi_stereochemistry":
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title="健保 114 年成分與英文品名核對 · D-penicillamine",
                        uri="https://github.com/u9401066/pharmacy-mcp/blob/main/docs/architecture/atc3/u19-stereo.json",
                        version=match["source_sha256"],
                    )
                )
            elif match.get("basis") == "cancelled_enzyme_insert":
                sources.extend(
                    [
                        SourceReference(
                            provider=self.descriptor.id,
                            title="B06A-2 · 歷史成分名稱與分類差異",
                            uri="https://github.com/u9401066/pharmacy-mcp/blob/main/docs/architecture/atc3/u84-name.json",
                            version=match["source_sha256"],
                        ),
                        SourceReference(
                            provider=self.descriptor.id,
                            title="衛署藥製字第039719號（已註銷）· 仿單第 1 頁",
                            uri=match["url"],
                            version=match["pdf_sha256"],
                        ),
                    ]
                )
            elif match.get("basis") == "historical_insert":
                sources.extend(
                    [
                        SourceReference(
                            provider=self.descriptor.id,
                            title="A11H-3 歷史成分對照及 WHO ATC A11HA04",
                            uri="https://github.com/u9401066/pharmacy-mcp/blob/main/docs/architecture/atc3/u23-name.json",
                            version=match["source_sha256"],
                        ),
                        SourceReference(
                            provider=self.descriptor.id,
                            title="內衛藥製字第016796號（已註銷）· 仿單第 1 頁組成",
                            uri="https://mcp.fda.gov.tw/insert/pdfcasefile/i_6454f139-55db-4ac4-9af0-92396f7bcb91?c=2",
                            version=match["pdf_sha256"],
                        ),
                    ]
                )
            elif match.get("basis") == "same_salt":
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title="G02A-2 · GSRS IR84JPZ1RK · PubChem CID 5281072 · 僅核對馬來酸鹽異名",
                        uri="https://github.com/u9401066/pharmacy-mcp/blob/main/docs/architecture/atc3/u72-salt.json",
                        version=match["source_sha256"],
                    )
                )
            elif match.get("basis") == "registry_spelling":
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title="台灣健保代表品項與藥證成分登記 · 114 年",
                        uri="https://github.com/u9401066/pharmacy-mcp/blob/7de1dd09117675833865718c9c594773d051240a/docs/architecture/atc3/identity-114.json",
                        version=match["identity_sha256"],
                    )
                )
            elif match.get("basis") not in {"study_spelling", "reviewed_pair"}:
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=f"TFDA · {match['permit']} · 第 1 節成分",
                        uri="https://mcp.fda.gov.tw/exportpdf/"
                        + quote(match["permit"], safe=""),
                        version=match["section_sha256"],
                    )
                )
            synonym = match.get("synonym_pmid")
            if (
                synonym
                and match.get("term") == match.get("synonym")
                and synonym not in data["research"]
            ):
                paper = graph.reports["research"][synonym]
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=f"{paper['title']} · PMID {synonym}",
                        uri=paper["url"],
                        version=match["synonym_sha256"],
                    )
                )
            if match["pmid"] not in data["research"]:
                paper = graph.reports["research"][match["pmid"]]
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=f"{paper['title']} · PMID {match['pmid']}",
                        uri=(
                            f"https://pmc.ncbi.nlm.nih.gov/articles/{paper['pmcid']}/"
                            if "xml_sha256" in match
                            else paper["url"]
                        ),
                        version=match.get("xml_sha256") or match["abstract_sha256"],
                    )
                )
        for review in data["regulatory_reviews"]:
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title="FDA · " + review["nda"],
                    uri=review["url"],
                    version=review["document_sha256"],
                )
            )
            for title, url, version in conflict_sources(review):
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=title,
                        uri=url,
                        version=version,
                    )
                )
        for label in data["labels"].values():
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title="US label · " + label["title"],
                    uri=label["url"],
                    version=label["version"],
                )
            )
        for claim in data["claims"]:
            for finding in claim.get("studies", []):
                if safety := finding.get("silodosin_safety"):
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title=safety["citation"] + " · " + finding["locator"],
                            uri=safety["url"],
                            version=safety["sha256"],
                            retrieved_at=safety["observed"],
                        )
                    )
                for proof in finding.get("statin_table", {}).get("sources", []):
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title="PMID 37251310 · " + proof["locator"],
                            uri=proof["url"],
                            version=proof["sha256"],
                            retrieved_at=proof["observed_at"],
                        )
                    )
                if context := finding.get("psychomotor_context") or finding.get(
                    "statin_time_course"
                ):
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title=context["pmcid"] + " · " + context["sections"],
                            uri=f"https://pmc.ncbi.nlm.nih.gov/articles/{context['pmcid']}/",
                            version=context["content_sha256"],
                        )
                    )
        for study in data["research"].values():
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title=study["title"],
                    uri=study["url"],
                    version=study.get("publisher_pdf", {}).get("sha256")
                    or study.get("html_sha256")
                    or study.get("xml_sha256")
                    or study["abstract_sha256"],
                )
            )
        if table := data["role_source"]:
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title="US FDA · CYP and transporter examples, Table 1",
                    uri=table["url"],
                    version=table["table_sha256"],
                )
            )
        warnings = [
            "未經專業覆核。美國仿單有版本及地區限制。查核範圍以各筆摘要或全文定位為準，無資料不能推論安全。"
        ]
        for title, url, version in (
            *taiwan_warning_sources(data, warnings),
            *pk_sources(data, warnings),
            *trial_sources(data, warnings),
            *protocol_sources(data, warnings),
            *case_sources(data, warnings),
            *scope_sources(data, warnings),
        ):
            sources.append(
                SourceReference(
                    provider=self.descriptor.id, title=title, uri=url, version=version
                )
            )
        # Bind the local strength discrepancy to the phosphate, never generic
        # clindamycin, hydrochloride, or a comparison candidate.
        phosphate = any(
            "clindamycin phosphate" in claim["pair"] for claim in data["claims"]
        )
        if phosphate:
            data["strength_conflicts"] = [
                {
                    "code": "AC37622323",
                    "permit": "衛署藥製字第037622號",
                    "form": "外用凝膠劑",
                    "basis": "clindamycin phosphate",
                    "tfda43_mg_per_g": 12,
                    "insert_mg_per_g": 120,
                    "insert_clindamycin_base_equivalent_mg_per_g": 10,
                    "history": {
                        "status": "source_difference",
                        "effective_date": None,
                        "insert_pdf_phosphate_mg_per_g": {
                            "DP236A01IN": 120,
                            "DP236A01IN02": 12,
                        },
                        "label_pdf_phosphate_mg_per_g": {"DP236A06AT00": 12},
                        "electronic_table_description_mg_per_g": 12,
                    },
                    "allow_conversion": False,
                    "clinical_transfer": False,
                }
            ]
            warnings.append(
                "僅限 AC37622323。TFDA 成分表每克磷酸酯 12 mg，仿單 1.1 列 120 mg，另列相當於 clindamycin 10 mg。廠商上傳的兩版仿單也有差異，6 g 外盒列 12.0 mg。核定版待查，禁止換算或由研究推定產品劑量。"
            )
            for title, url, digest, observed in [
                (
                    "TFDA 43 · 衛署藥製字第037622號 · 成分含量",
                    "https://data.fda.gov.tw/data/opendata/export/43/csv",
                    "4e05ea15e3e936878781ec02c974b607a0f1717639ec5fabd71c834e215fe7c3",
                    "2026-12-14T03:46:42.705390+00:00",
                ),
                (
                    "TFDA · 衛署藥製字第037622號 · 第 1.1 節",
                    "https://mcp.fda.gov.tw/exportpdf/"
                    + quote("衛署藥製字第037622號", safe=""),
                    "12b539630c918407dc621ba7af455d29459e50af27349499d7692209100796e8",
                    "2027-01-01T05:13:52.980314+00:00",
                ),
                (
                    "TFDA · 衛署藥製字第037622號 · 廠商上傳仿單 DP236A01IN p.1",
                    "https://mcp.fda.gov.tw/insert/pdfcasefile/i_1c58d2df-79f1-46d2-8304-3b177a3f01eb",
                    "5cfd999c3c29ef622513a57aaa4de231cfe8e91eb79d10ee31a51a509d11cb6e",
                    "2027-01-01T10:02:08.959687+00:00",
                ),
                (
                    "TFDA · 衛署藥製字第037622號 · 廠商上傳仿單 DP236A01IN02 p.1",
                    "https://mcp.fda.gov.tw/insert/pdfcasefile/i_e98898d4-8bd0-463a-a082-30982fa121f0",
                    "5d5b3b19d935d9abbcf59bbe5a8a7a71e5faa22dfb21357e209e3eef597fbb44",
                    "2027-01-01T10:02:06.689207+00:00",
                ),
                (
                    "TFDA · 衛署藥製字第037622號 · 廠商上傳外盒 6 g DP236A06AT00 p.1",
                    "https://mcp.fda.gov.tw/insert/lablefiles/0a5424c4-efc1-47be-abc8-5f887f57b0f5_3?c=2",
                    "be1738b75fd97c81e221c1757aeedbb7e7a95c6424265fcf34a3ac2235aca557",
                    "2027-01-01T10:02:31.822206+00:00",
                ),
            ]:
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=title,
                        uri=url,
                        version=digest,
                        retrieved_at=observed,
                    )
                )
        warnings.extend(kinetic_warnings(data))
        if any("dose_conflict" in r for r in data["regulatory_reviews"]):
            warnings.append(CONFLICT_WARNING)
        if data["regulatory_reviews"]:
            warnings.append(
                "原查核紀錄另有 regulatory_update。FDA 審查報告只支持各表所列的人體藥動學終點，勿合併不同試驗、濃度與暴露量。"
            )
        if any(q["scope"] == "endpoint" for q in data["open_questions"]):
            warnings.append(
                "配對仍缺指定終點。依 open_questions 核對原因與下一步，不得用其他終點補值。"
            )
        if data["uncertainty"] == "unresolved":
            warnings.append(
                "有未解差異。並列各研究的條件與結果，變因僅供查證，不代表已證實的原因。"
            )
        if lead := data.get("formulation_lead"):
            pid = lead["pmid"]
            detail = "製劑" if lead["status"] == "product_unverified" else "鹽型"
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title=f"{detail}待核的文獻線索 · PMID {pid}",
                    uri=f"https://pubmed.ncbi.nlm.nih.gov/{pid}/",
                    version=lead["abstract_sha256"],
                )
            )
            warnings.append(
                f"研究未核實指定{detail}。僅供依 PMID 複查配方與給藥途徑，不能將研究結論套用至本次配對。"
            )
            if lead["source_disputed"]:
                notes = lead["source_discrepancies"]
                if notes:
                    warnings.extend(
                        f"PMID {pid} 原文有未解差異。{note} 停止推算。"
                        for note in notes
                    )
                else:
                    warnings.append("此配對的研究終點或條件有未解差異，停止合併推算。")
            if lead["add_on_only"]:
                warnings.append("該研究僅比較加藥結果，不能判定交互作用。")
        articles = [
            *data.get("journal_studies", []),
            *(
                s["journal_review"]
                for c in data["claims"]
                for s in c.get("studies", [])
                if s.get("journal_review")
            ),
        ]
        for article in articles:
            if article.get("scope") == "possible_shared_population":
                warnings.append(article["limitations"])
                for paper in article["observations"]:
                    sources.append(
                        SourceReference(
                            provider=self.descriptor.id,
                            title=paper["citation"]
                            + " · "
                            + paper["doi"]
                            + " · "
                            + paper["locator"],
                            uri=paper["url"],
                            version=paper["pdf_sha256"],
                        )
                    )
                continue
            if article.get("source_level") in {
                "publisher_abstract",
                "crossref_deposited_abstract",
            }:
                warnings.append(
                    "僅核原刊摘要，不能推定療效、劑量或安全。" + article["limitations"]
                )
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=article["journal"]
                        + " · "
                        + article["doi"]
                        + " · "
                        + article["locator"],
                        uri=article["url"],
                        version=article["abstract_sha256"],
                    )
                )
                continue
            warnings.append(
                "日本人體研究，不能外推產品、臨床療效或安全。" + article["limitations"]
            )
            sources.append(
                SourceReference(
                    provider=self.descriptor.id,
                    title="J-STAGE · " + article["doi"] + " · " + article["locator"],
                    uri=article["url"],
                    version=article["pdf_sha256"],
                )
            )
        if exposure := data.get("exposure_review"):
            warnings.append(
                "試驗方案或類別合計無法確認兩藥實際合用，不推論安全。"
                + exposure["reason"]
            )
            for proof in exposure["sources"]:
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=proof["title"],
                        uri=proof["url"],
                        version=proof["sha256"],
                    )
                )
        if posted := data.get("posted_result"):
            warnings.append(
                "登錄分組資料未提供獨立藥對效果，不得推定交互作用、協同或安全。"
                + posted["limitations"]
            )
            for proof in posted["sources"]:
                sources.append(
                    SourceReference(
                        provider=self.descriptor.id,
                        title=proof["title"],
                        uri=proof["url"],
                        version=proof["sha256"],
                    )
                )
        elif data["resolution"] == "unknown":
            warnings.append(UNKNOWN_WARNING)
        has_add_on = any(
            study["design"] == "randomized_add_on"
            for claim in data["claims"]
            for study in claim.get("studies", [])
        )
        matched_controls = any(
            study.get("matched_monotherapy_mg")
            for claim in data["claims"]
            for study in claim.get("studies", [])
        )
        historical = [
            comparison
            for claim in data["claims"]
            for study in claim.get("studies", [])
            if (
                comparison := study.get("study_condition", {}).get(
                    "historical_comparison"
                )
            )
        ]
        if historical:
            warnings.append(
                "僅有歷史對照，缺同期比較。不可據此推論等效、無交互作用或安全性。"
            )
            if any(
                x["drug"] == "aflibercept" and x["route"] == "intravenous"
                for x in historical
            ):
                warnings.append(
                    "Aflibercept 僅限靜脈腫瘤療程，不能外推至玻璃體內注射。"
                )
        if matched_controls:
            warnings.append(
                "合用與兩項等量單藥對照只支持聯合反應，未確立交互作用、協同作用、因果方向或安全性。"
            )
        limited_comparisons = {
            study["comparison_basis"]
            for claim in data["claims"]
            for study in claim.get("studies", [])
            if study.get("comparison_basis")
        }
        if "dose_normalized_formulations" in limited_comparisons:
            warnings.append(
                "比值經劑量校正，分母是單方製劑。不能當作原始暴露比、分離合用成分的作用或推定產品可替代。"
            )
        if "limited_detectability" in limited_comparisons:
            warnings.append(
                "多數血中濃度低於偵測限。未檢出不能當作零，不能估算暴露比、確認因果方向或外推其他給藥途徑。"
            )
        if "population_pk_covariate" in limited_comparisons:
            warnings.append(
                "群體藥動模型的共變項不能當作有無合用的實測暴露比，不能由整體清除率推定個別交互作用方向。"
            )
        if "historical_pk_control" in limited_comparisons:
            warnings.append(
                "歷史對照與合用組的給藥時程不同，無法分離藥物作用。不能推定沒有交互作用或合用安全。"
            )
        if "observational_add_on" in limited_comparisons:
            warnings.append(
                "觀察性加藥比較缺單方對照，不能確認交互作用、協同或因果方向。"
            )
        if "discretionary_rescue" in limited_comparisons:
            warnings.append(
                "救援藥由醫師裁量，隨機分組不能證明每人都曾合用。用量差異不能換算暴露或劑量。"
            )
        if "uncontrolled_combination" in limited_comparisons:
            warnings.append(
                "單臂合用研究缺獨立對照，反應率或體外敏感性不能確立人體交互作用、協同、劑量或安全性。"
            )
        if "combination_vs_untreated" in limited_comparisons:
            warnings.append(
                "僅比較合用與未用藥，缺兩個單方對照。不得推定各成分的作用方向或協同。"
            )
        if "titrated_rescue" in limited_comparisons:
            warnings.append(
                "救援用量受方案門檻、滴定與治療時間影響，不代表藥物濃度或劑量換算。"
            )
        if "variable_dose_crossover" in limited_comparisons:
            warnings.append(
                "交叉試驗的各期劑量不同，未報直接組間差值。不能由未達顯著推定等效或安全。"
            )
        component_controls = any(
            study.get("component_controls")
            for claim in data["claims"]
            for study in claim.get("studies", [])
        )
        if component_controls:
            if any(
                study.get("component_controls") and study["design"] == "observational"
                for claim in data["claims"]
                for study in claim.get("studies", [])
            ):
                warnings.append(
                    "觀察性三組比較，組間基線與既往治療可能不同。不得從組間差推定藥物交互作用。"
                )
            from pharmacy_mcp.domain.models.ddi import FENOTEROL_DEVICES

            if any(
                study.get("pmid") in FENOTEROL_DEVICES
                for claim in data["claims"]
                for study in claim.get("studies", [])
            ):
                warnings.append(
                    "不可跨定量噴霧、霧化器與乾粉裝置換算劑量。FEV1 絕對變化、預測值百分比變化與基線變化百分比須分開判讀。"
                )
            warnings.append(
                "研究含兩個單方對照，成分劑量可能不同。不得據此推定協同、因果方向、等效或產品適用性。"
            )
        if any(c.get("shared_control_pmid") for c in data["claims"]):
            warnings.append(
                "同篇研究另有兩個單方對照的終點。保留初次 randomized_add_on 分類，不重複計算受試者，也不能推論協同。"
            )
        if any(
            study["design"] == "randomized_add_on"
            and study["pmid"] != claim.get("shared_control_pmid")
            for claim in data["claims"]
            for study in claim.get("studies", [])
        ):
            warnings.append(
                "randomized_add_on 僅比較加藥後的聯合療效，不能據此判定藥物交互作用、協同作用、因果方向或安全性。"
            )
        if data["resolution"] == "comparison_only":
            warnings.append(
                "僅列研究比較候選。相同角色不能證明療效相同，個別組內顯著性不能證明藥物間差異。不得據此換藥。"
            )
        if table:
            warnings.append(
                "酵素及轉運蛋白角色只提示可能機制。保留註腳與代謝物限制，不得外推個別配對的方向、強度或臨床結果。"
            )
        if data["truncated"]:
            warnings.append("尚有後續資料，請使用 next_cursor。")
        return ProviderResult(
            provider_id=self.descriptor.id,
            status=ResponseStatus.PARTIAL
            if data["truncated"]
            or data.get("journal_sha256")
            or data.get("overlap_sha256")
            or data.get("publisher_sha256")
            or data.get("deposit_sha256")
            or data.get("exposure_sha256")
            or phosphate
            or data.get("label_stops")
            or STUDY_LIMITS.keys() & data["research"].keys()
            or {
                "30571543",
                "28807037",
                "38069908",
                "40182185",
                "36241872",
                "30740336",
                "38088886",
                "15481",
                "9029745",
                "36038585",
                "8440814",
            }
            & data["research"].keys()
            or data["counts"].get("trial_reviews")
            or has_add_on
            or matched_controls
            or limited_comparisons
            or any(
                (data.get(k) or {}).get("abstract_term")
                or (data.get(k) or {}).get("basis")
                in {
                    "nhi_stereochemistry",
                    "historical_insert",
                    "cancelled_enzyme_insert",
                }
                for k in ("name_match", "partner_name_match")
            )
            or COQ_STUDIES.intersection(data["research"])
            or {"17723081", "17691587", "3899678", "7066165"} & data["research"].keys()
            or component_controls
            or historical
            or data["open_questions"]
            or data["registry_signals"]
            or data["resolution"]
            in {"unknown", "case_signal_only", "mechanism_only", "comparison_only"}
            or data["uncertainty"] == "unresolved"
            else ResponseStatus.OK,
            data=data,
            sources=sources,
            warnings=warnings,
        )
