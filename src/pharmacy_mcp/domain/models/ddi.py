"""Keep substance roles, pair-specific reports and study endpoints distinct."""

import hashlib
import json
import re
from collections import defaultdict
from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pharmacy_mcp.domain.models.ddi_journal import JournalLayer
from pharmacy_mcp.domain.models.ddi_pk import PKTables, StatinTable
from pharmacy_mcp.domain.models.ddi_scope import EndpointScope

# These exact combinations have studies of the named drug with no verified
# formulation. Do not derive keys by trimming words from user input.
FORMULATION_LEADS = {
    ("cisatracurium besylate", "ephedrine"): ("cisatracurium", "25097735"),
    ("cisatracurium besylate", "ketamine"): ("cisatracurium", "23115682"),
    ("cisatracurium besylate", "esketamine"): ("cisatracurium", "40295922"),
    ("cisatracurium besylate", "remifentanil"): ("cisatracurium", "22977750"),
    ("cisatracurium besylate", "propofol"): ("cisatracurium", "24573971"),
    ("levocetirizine dihydrochloride", "ciclesonide"): (
        "levocetirizine",
        "25729623",
    ),
    ("cisatracurium besylate", "nitrous oxide"): ("cisatracurium", "20718983"),
    ("cisatracurium besylate", "dexamethasone"): ("cisatracurium", "28367286"),
    ("pilocarpine hcl", "dapiprazole"): ("pilocarpine", "7557512"),
    ("pilocarpine hcl", "uf-021"): ("pilocarpine", "8109466"),
    ("ivabradine hydrochloride", "capsaicin"): ("ivabradine", "36241872"),
    ("guanethidine sulfate", "epinephrine"): ("guanethidine", "352088"),
    ("vinorelbine tartrate", "cisplatin"): ("vinorelbine", "1336784"),
    ("neomycin (sulfate)", "niacin"): ("neomycin", "6388897"),
    ("neomycin (sulfate)", "cholestyramine"): ("neomycin", "387820"),
    ("somatropin", "acipimox"): ("growth hormone", "32945898"),
    ("somatropin", "prednisolone"): ("growth hormone", "9440482"),
    ("somatropin", "hydrocortisone"): ("growth hormone", "8796136"),
    ("somatropin", "cortisone acetate"): ("growth hormone", "14616886"),
    ("somatropin", "testosterone"): ("growth hormone", "21239519"),
    ("somatropin", "testosterone enanthate"): ("growth hormone", "15827107"),
    ("somatropin", "oxandrolone"): ("growth hormone", "7350294"),
    ("thyrotropin alfa", "iodine-123"): (
        "recombinant human thyrotropin",
        "16317054",
    ),
    ("thyrotropin alfa", "fludeoxyglucose f 18"): (
        "recombinant human thyrotropin",
        "14715833",
    ),
    ("terlipressin acetate", "norepinephrine"): ("terlipressin", "21929764"),
    ("terlipressin-acetate (=glypressin)", "norepinephrine"): (
        "terlipressin",
        "21929764",
    ),
    ("lercanidipine hydrochloride", "enalapril"): ("lercanidipine", "17581601"),
    ("lercanidipine hydrochloride", "fluvastatin"): (
        "lercanidipine",
        "19033449",
    ),
    ("lercanidipine hydrochloride", "carvedilol"): (
        "lercanidipine",
        "31353479",
    ),
    ("emedastine (as difumarate)", "ethanol"): ("emedastine", "11949773"),
    ("phenylpropanolamine hcl (=dl-norephedrine hcl)", "selegiline"): (
        "phenylpropanolamine",
        "17554106",
    ),
    ("trazodone hydrochloride", "clarithromycin"): ("trazodone", "19242403"),
    ("trazodone hydrochloride", "viloxazine"): ("trazodone", "40360261"),
}


FORMULATION_LEAD_UPDATES = {
    "20270102-u75b": {
        ("ritodrine hcl", "indomethacin"): ("ritodrine", "400862"),
        ("ritodrine hcl", "hydrocortisone"): ("ritodrine", "6846409"),
    },
    "20270102-u71b": {
        ("methylergonovine maleate", "tiapamil"): ("methylergometrine", "3885699"),
        ("methylergonovine maleate", "nifedipine"): ("methylergometrine", "2035442"),
        ("methylergonovine maleate", "molsidomine"): ("methylergometrine", "2035442"),
        ("methylergonovine maleate", "diltiazem"): ("methylergonovine", "8561443"),
    },
    "20270102-u35b": {
        ("midodrine hcl", "octreotide"): ("midodrine", "9467537"),
        ("midodrine hcl", "tolvaptan"): ("midodrine", "27614145"),
        ("midodrine hcl", "pyridostigmine"): ("midodrine", "28794253"),
        ("cisatracurium besylate", "rocuronium"): ("cisatracurium", "29517695"),
    },
}


class DDIFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: Literal["drug", "pathway", "pmid", "doi", "signal", "compare"] = "drug"
    axis: Literal["role", "study"] | None = None
    partner: str | None = Field(default=None, min_length=1, max_length=150)
    role: Literal["inhibitor", "inducer", "substrate"] | None = None
    cursor: str | None = Field(default=None, max_length=100)


def key(value: str) -> str:
    return " ".join(value.casefold().replace("’", "'").split())


Record = dict[str, Any]

# The TW insert names individual drugs and classes. Do not expand classes
# into inferred drug pairs or promote a label to a human comparison.
ACITRETIN_TW: Record = {
    "status": "contraindicated",
    "jurisdiction": "TW",
    "permit": "衛署藥輸字第022118號",
    "sections": ["4", "7"],
    "observed": "2027-01-01T05:13:59.392185+00:00",
    "source_sha256": "8c6667371df3ddc7e43a83f658f54c48aea2805edcfee51b4f694d3ce6a117ce",
    "approved_label_version": None,
    "clinical_transfer": False,
}


UBIDECARENONE_TW: Record = {
    "status": "contraindicated",
    "jurisdiction": "TW",
    "code": "AC40042100",
    "permit": "衛署藥製字第040042號",
    "form": "糖衣錠",
    "strength": "10 mg",
    "sections": ["4"],
    "section_sha256": {
        "4": "5d3eacd1e858a603253ae3e20f4e774ffbd0e7b6dd4c9a038f7bfd58b88d70c5",
        "7": "19866aed3548adfd071806d7a26a091d5bcb8f753a855c1963c197c91bf45644",
    },
    "observed": "2027-01-01T15:33:13.811954+00:00",
    "source_sha256": "36fe895e4ff9ffdb4fd83e20c9d3bb7b6ebd2e286b455ff14fdaef36288af3e5",
    "approved_label_version": None,
    "printed_version": "NEQ-PI-J200708-v02",
    "clinical_transfer": False,
    "pair": ["coenzyme q10", "warfarin"],
    "partner_scope": "ingredient",
    "reason": "台灣 AC40042100（衛署藥製字第040042號）10 mg 糖衣錠仿單第 4 節禁忌列服用 warfarin 者不宜使用。第 7 節無資訊，不能據此或由調劑後的試驗解除禁忌。",
}


def zinc_label_stops(
    query: str, partner: str, filters: DDIFilters, papers: Record
) -> list[Record]:
    """Show label-only partners for the reviewed hydrate, never inherit zinc studies."""
    if (
        filters.system != "drug"
        or filters.role
        or papers.get("8440814", {}).get("abstract_sha256")
        != "192ebb70408fb938da9d144748b941c7c0cb27ec36c995f1933abde1c95b66ea"
    ):
        return []
    hydrate = {"zinc (acetate dihydrate)", "zinc acetate dihydrate"}
    if query in hydrate:
        other = partner
    elif partner in hydrate:
        other = query
    else:
        return []
    names = {"ascorbic acid": "維生素 C", "trientine": "trientine"}
    if other in {"vitamin c", "維生素c", "維生素 c"}:
        other = "ascorbic acid"
    return [
        {
            "pair": sorted(["zinc (acetate dihydrate)", drug]),
            "status": "insufficient_evidence",
            "partner_scope": "ingredient",
            "jurisdiction": "TW",
            "code": "W000009100",
            "permit": "衛署罕藥製字第000009號",
            "form": "膠囊劑",
            "sections": ["7"],
            "section_sha256": {
                "7": "fd64a3bef814aaf21ee8b577c0465ef9087887c52c182f934b04178372eecc12"
            },
            "source_sha256": "4787d62f8db20c4a8edb1d80e8f839d81a31b39a92d640669463ff87b0421de2",
            "observed": "2027-01-01T09:02:35.569141+00:00",
            "approved_label_version": None,
            "clinical_transfer": False,
            "reason": f"台灣威爾鋅膠囊第 7 節未證實與 {name} 的交互作用，也未證實合用安全。原研究未明列鋅鹽，不套用至此品項。",
        }
        for drug, name in names.items()
        if not other or other == drug
    ]


def acitretin_stops(
    query: str, partner: str, filters: DDIFilters, claims: list[Record], papers: Record
) -> list[Record]:
    # Gate this review to snapshots containing the exact reviewed study.
    if (
        papers.get("18273721", {}).get("abstract_sha256")
        != "eedc30eacd509a6cb8887648ec2dca9e6ad080dcbbe84dc0586ebca1b10558ca"
    ):
        return []
    named = {
        "methotrexate": (
            "ingredient",
            "回溯病例系列沒有同期對照，不能解除禁忌或排除肝損傷。",
        ),
        "tetracycline": (
            "class",
            "第 7 節列 tetracycline，第 4 節列 tetracyclines，兩者皆可能升高顱內壓。",
        ),
        "vitamin a": ("ingredient", "有維生素 A 過多症風險。"),
        "retinoids": ("class", "仿單限定其他 retinoids，有維生素 A 過多症風險。"),
    }
    rows = []
    for name, (scope, reason) in named.items():
        pair = ["acitretin", name]
        if name == "tetracycline" and "tetracyclines" in (query, partner):
            pair[1] = "tetracyclines"
        if filters.system == "drug" and not filters.role:
            if query not in pair or (partner and partner not in pair):
                continue
        elif not any(sorted(c["pair"]) == pair for c in claims):
            continue
        rows.append(
            {
                **deepcopy(ACITRETIN_TW),
                "pair": pair,
                "partner_scope": scope,
                "reason": f"台灣衛署藥輸字第022118號仿單第 4、7 節列 acitretin 與 {name} 併用禁忌。{reason}",
            }
        )
    return rows


# The frozen NHI ingredient includes the antibody description. Keep the
# connection scoped to the specific reviewed TFDA text and primary study.
CETUXIMAB_NAME = {
    "term": "cetuximab",
    "registered": "cetuximab, chimeric antibody",
    "code": "KC00877238",
    "permit": "衛署菌疫輸字第000877號",
    "section": "1",
    "section_sha256": "13d433725790249a489b147620678d5bef1334ab2f935d4a2a634e770d3d9c1e",
    "pmid": "31788317",
    "xml_sha256": "6c7ade7f0589a7644bce7da6d0c34f253ec35a092f44c38d41cf264744a2ad34",
}


# Literal names of one registered salt, restricted to the reviewed studies.
MALEATE_STUDIES = {
    "estradiol 17beta": (
        "16412806",
        "b53214e1020255961b61929477201a35ade1e6c0588dfe3cde74ee6c4db65446",
    ),
    "nitroglycerin": (
        "107881",
        "5a49bdbe587c192bf2c5b52f5986dfe53d668a1116015d0fda7ae62a93a3f921",
    ),
}
MALEATE_SOURCE = "373cea9d48f70dc4934f640390eb3ce6cd8e7dee5596092eac8e9be0bd995c5d"

# Pair-specific spelling bridge. Never infer a salt by stripping a suffix.
PROTOCOL_NAMES = {
    "escitalopram": {
        "terms": ["escitalopram (as oxalate)", "escitalopram oxalate"],
        "batch": "20270101-t88b",
        "permit": "衛署藥製字第049629號",
        "section_sha256": "046828726788096885377cd791ac7cb471272ee31ac7e163b07c522ade873c95",
        "partners": ["cimetidine", "omeprazole"],
        "pmid": "16120067",
        "abstract_sha256": "b6666cf1aa48a799bb3ad0404db0237f00f6a4b2ff3a23da5fd1271736138a9c",
    },
    "bromocriptine (mesylate)": {
        "terms": ["bromocriptine", "bromocriptine mesylate"],
        "batch": "20270101-s62b",
        "permit": "衛署藥製字第032942號",
        "section_sha256": "410b44026aa4176c4b0fce9ec1f0918b323321fb4b68b087d6b51073dd5a56d0",
    },
    "bromocriptine": {
        "terms": ["bromocriptine (mesylate)", "bromocriptine mesylate"],
        "batch": "20270101-s62b",
        "permit": "衛署藥製字第032942號",
        "section_sha256": "410b44026aa4176c4b0fce9ec1f0918b323321fb4b68b087d6b51073dd5a56d0",
    },
    "epirubicin hcl": {
        "terms": ["epirubicin", "epirubicin hydrochloride"],
        "batch": "20270101-s62b",
        "permit": "衛署藥製字第047003號",
        "section_sha256": "65d489a42d3d927e38ee1be60f3875ecc1b69d025ffd30cba797a014e7ca1ae8",
    },
    "pasireotide diaspartate": {
        "terms": ["pasireotide"],
        "batch": "20270101-s62b",
        "permit": "衛署藥輸字第026095號",
        "section_sha256": "a679146dfbab53de18e7f850b8a07d33ec93ae77303757271b4be9863782f818",
    },
    "ropinirole hydrochloride": {
        "terms": ["ropinirole", "ropinirole hcl"],
        "batch": "20270101-s60b",
        "permit": "衛署藥輸字第022882號",
        "section_sha256": "aa1886e4e9f63eb157fc8796d7752a0559adf070feb3da5ffe219c08554f302f",
    },
    "escitalopram (as oxalate)": {
        "terms": ["escitalopram", "escitalopram oxalate"],
        "batch": "20270101-s60b",
        "permit": "衛署藥製字第049629號",
        "section_sha256": "046828726788096885377cd791ac7cb471272ee31ac7e163b07c522ade873c95",
    },
    "alectinib hcl": {
        "terms": ["alectinib", "alectinib hydrochloride"],
        "permit": "衛部藥輸字第027028號",
        "section_sha256": "193edb9bdabca62768637f06622433f3b0cb2327f7b005d462a026b531b29afa",
    },
    "rizatriptan (benzoate)": {
        "terms": ["rizatriptan", "rizatriptan benzoate"],
        "permit": "衛署藥製字第052537號",
        "section_sha256": "c0e8d7699b7dbe7d9ed9f9f5a67af327eed46b7cb1fa56a195accbdeda1eb557",
    },
    "duloxetine( hydrochloride)": {
        "terms": [
            "duloxetine",
            "duloxetine hcl",
            "duloxetine hydrochloride",
            "duloxetine (hydrochloride)",
        ],
        "permit": "衛署藥製字第056776號",
        "section_sha256": "276181304eb2e8bbf53b42c885ffa8ee20a3943d6a48c84b610476b8a5c1003a",
    },
}


# These exact study spellings are backed by the publication alone.
# Never remove salts or punctuation from an arbitrary query.
# The English name and ingredient field on the same NHI row preserve D.
# This never resolves unspecified penicillamine, L, DL, or a TFDA product.
D_PENICILLAMINE_NAME = {
    "basis": "nhi_stereochemistry",
    "term": "penicillamine d-",
    "target": "d-penicillamine",
    "seat": "M01C-1",
    "code": "X000210100",
    "permit_status": "no_locator",
    "source_sha256": "eaad844b75f01eef35b916441e01436a259538f89c122e3b1d90494c2d82a19b",
    "pmid": "795022",
    "abstract_sha256": "c8ef95cd10b8a7c60218af713478c9c34d43aa40487dd5a82466eee16e6960f6",
}

# A cancelled registration supplies a historical spelling only. Keep the exact
# NHI and TFDA names distinct from phosphate derivatives and clinical products.
SERRAPEPTASE_NAME: Record = {
    "basis": "cancelled_enzyme_insert",
    "term": "serrapeptase (=serratiopeptidase)",
    "registered": "SERRAPEPTASE (SERRATIOPEPTIDASE)",
    "synonym": "serratiopeptidase",
    "target": "serrapeptase",
    "seat": "B06A-2",
    "code": "AC39719100",
    "permit": "衛署藥製字第039719號",
    "cancelled": ["已註銷"],
    "source_sha256": "ceffbc409a964e43199bd8abf1278e0efdbf1abdcfdc455d6f71b8bf661f4192",
    "pdf_sha256": "31bd7dfd676a9fcb427bdb20f07b012e00ae4624460d7c91744236dab4eaaf9f",
    "url": "https://mcp.fda.gov.tw/insert/pdfcasefile/i_dce7f45d-a100-4b8e-80cc-179a794ded0a?c=2",
    "pmid": "3525882",
    "abstract_sha256": "0c5e954c5bc0a4413d4bab7185194bde9fad795a2b43af4fac13ac4b51547bb5",
    "synonym_pmid": "853579",
    "synonym_sha256": "fb0e75f33b4e2c57dcd484606080bfde74b8a9c1b20117db8f5fffbac1845889",
}

RIBOFLAVIN_NAME: Record = {
    "basis": "historical_insert",
    "term": "riboflavin (=vit b2)",
    "registered": "RIBOFLAVIN (VIT B2)",
    "target": "riboflavin",
    "seat": "A11H-3",
    "code": "N016796100",
    "permit": "內衛藥製字第016796號",
    "cancelled": ["已註銷"],
    "source_sha256": "74de76644bfaa027a595d5d24b5fba534d4819a437e3bbca74837debca47db37",
    "pdf_sha256": "52eac7e9f0455292f88c48a2f25eb6261baf9c038a7a7331ec0369a9d4494956",
    "pmid": "16391577",
    "abstract_sha256": "c10e7e1c155adafb91fe34302f13aede81dae64196fbf6a1f4b009e6d3036935",
}

STUDY_SPELLINGS = [
    {
        "term": "oxybuprocaine",
        "target": "benoxinate",
        "basis": "study_spelling",
        "pmid": "2318583",
        "abstract_sha256": "1c9d2a1c41c754ecc5a6ee72bc555be966e3f12a9b0b454d982e5182f80f9244",
        "synonym_pmid": "10672874",
        "synonym_sha256": "f4c371dfc20f93cd0b24ab6d8545ce61a4b9bcc389678d0f0e865003c67f38cd",
    },
    {
        "term": "pge2",
        "target": "dinoprostone",
        "basis": "study_spelling",
        "pmid": "8564100",
        "abstract_sha256": "cb56ae0a5bafff5247cb167f9470957cb94305483170846671f84b7de34c5210",
    },
    {
        "term": "prostaglandin e2",
        "target": "dinoprostone",
        "basis": "study_spelling",
        "pmid": "7332739",
        "abstract_sha256": "819f9f42e60a1456454776fc40cb71c7f830008605da5b25bf676a7c37da40e2",
    },
    {
        "term": "doxepin hydrochloride",
        "target": "doxepin (hcl)",
        "basis": "study_spelling",
        "pmid": "10848721",
        "abstract_sha256": "e7f70b8129613f445761f3910a627c8259d6cbdad8d78e411b39268de3846c2a",
    },
    {
        "term": "salmon calcitonin",
        "target": "calcitonin salmon",
        "basis": "study_spelling",
        "pmid": "569355",
        "abstract_sha256": "bf349d6e397abda83e926b0d7b7692bf2f0de3ea296cf62b8db1e8ad1d8e2c67",
    },
    {
        "term": "montelukast sodium",
        "target": "montelukast (sodium)",
        "basis": "study_spelling",
        "pmid": "15776131",
        "abstract_sha256": "44a4d01e74d22774eece5747f6c5973b1dacb58911cebcb16a083f1e4bcac8af",
    },
]


# An exact spelling in two frozen registration records. Neither record
# establishes a dose, route, insert version or product-level applicability.
CALCITRIOL_NAME = {
    "basis": "registry_spelling",
    "term": "calcitriol (=dihydroxycholecalciferol 1-alpha， 25-)",
    "registered": "CALCITRIOL (DIHYDROXYCHOLECALCIFEROL 1-ALPHA, 25-)",
    "target": "calcitriol",
    "pmid": "3131152",
    "abstract_sha256": "98db09f1f66d6065dd4e74b113db1c9b3a99bfb8be3b5be3c8100319ecafb010",
    "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
}
CALCITRIOL_EXEMPLARS = {
    "A11C-1": ("AC40864100", "衛署藥製字第040864號", "軟膠囊劑"),
    "D05A-2": ("BC23403343", "衛署藥輸字第023403號", "軟膏劑"),
}


# Require the exact frozen name, every representative product and the named study.
# Only explicitly described devices. A common route cannot establish dose equivalence.
FENOTEROL_DEVICES = {
    "2879458": "nebulizer",
    "2974463": "nebulizer",
    "1530836": "dry_powder",
    "3563116": "unknown",
    "2105675": "unknown",
}


REGISTRY_NAMES: list[tuple[str, dict[str, str], dict[str, tuple[str, str, str]]]] = [
    (
        "20270101-s66b",
        {
            "basis": "registry_spelling",
            "term": "clindamycin (phosphate)",
            "registered": "CLINDAMYCIN PHOSPHATE",
            "target": "clindamycin phosphate",
            "pmid": "9883434",
            "abstract_sha256": "2a42a9491db462ad882ff8d84b136ff2400e61ed9a5d7136c9aa547464ea4265",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"D10A-1": ("AC37622323", "衛署藥製字第037622號", "外用凝膠劑")},
    ),
    (
        "20270101-s66b",
        {
            "basis": "registry_spelling",
            "term": "betamethasone (dipropionate)",
            "registered": "BETAMETHASONE (AS DIPROPIONATE)",
            "target": "betamethasone dipropionate",
            "pmid": "12444337",
            "abstract_sha256": "d855bf14792fb911b4059541caa421e2ee6a34bdb1f4b21707d7f2ef11993c69",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"D07A-2": ("AC19616321", "衛署藥製字第019616號", "軟膏劑")},
    ),
    ("20270101-s28", CALCITRIOL_NAME, CALCITRIOL_EXEMPLARS),
    (
        "20270101-s29",
        {
            "basis": "registry_spelling",
            "term": "cromolyn sodium(=sodium cromoglycate)",
            "registered": "CROMOLYN SODIUM (EQ TO SODIUM CROMOGLICATE)(EQ TO SODIUM CROMOGLYCATE)",
            "target": "sodium cromoglycate",
            "pmid": "2455927",
            "abstract_sha256": "87e6d5e248e9e171635899746e877d8e7725cc17f415a2a10f72c11ad9776d83",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"S01G-1": ("AC39964477", "衛署藥製字第039964號", "點眼液劑")},
    ),
    (
        "20270101-s29",
        {
            "basis": "registry_spelling",
            "term": "cyanocobalamin (=vit b12)",
            "registered": "CYANOCOBALAMIN (VIT B12)",
            "target": "cyanocobalamin",
            "pmid": "8273984",
            "abstract_sha256": "60e56a53b80bd54df8a7da1c002c9538a5bcc42453ae22a3be7da6dfb87a30ca",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"S01X-3": ("B001973421", "衛署藥輸字第001973號", "點眼液劑")},
    ),
    (
        "20270101-s29",
        {
            "basis": "registry_spelling",
            "term": "danazol (=cyclomen)",
            "registered": "DANAZOL ( EQ TO CYCLOMEN )",
            "target": "danazol",
            "pmid": "3107168",
            "abstract_sha256": "452b1354d7b943ca3c9150065c8331e235bbee767836953ac225c53c16a9fbe3",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"G03X-2": ("AC31280100", "衛署藥製字第031280號", "膠囊劑")},
    ),
    (
        "20270101-s34",
        {
            "basis": "registry_spelling",
            "term": "pancreatin (pancreas powder)",
            "registered": "PANCREATIN (PANCREAS POWDER)",
            "target": "pancreatin",
            "pmid": "1984743",
            "abstract_sha256": "9b47847f84296dfc902a626088bfecc56a464dac8a2eb1a82a7ac39cc14cbb91",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"A09A-1": ("BC27421100", "衛部藥輸字第027421號", "腸溶微粒膠囊劑")},
    ),
    (
        "20270101-s37",
        {
            "basis": "registry_spelling",
            "term": "carnitine l-",
            "registered": "L-CARNITINE INNER SALT",
            "target": "l-carnitine",
            "pmid": "9258962",
            "abstract_sha256": "a14565cce2ef20692e7c5476f2cc679d4e0a7c7fab888e256f342c49576a0c69",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"A16A-1": ("VC00006100", "衛署罕藥輸字第000006號", "咀嚼錠")},
    ),
    (
        "20270101-s86b",
        {
            "basis": "registry_spelling",
            "term": "fenoterol hbr",
            "registered": "FENOTEROL HYDROBROMIDE",
            "target": "fenoterol hydrobromide",
            "pmid": "2105675",
            "abstract_sha256": "f85bfc857d5121b33070fa7ebb696d8da31db73dd726f0f4242465324b117fac",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
        },
        {"R03A-3": ("BC23074163", "衛署藥輸字第023074號", "口腔氣化噴霧劑")},
    ),
    (
        "20270101-t03b",
        {
            "basis": "registry_spelling",
            "term": "iron (hydroxide polymaltose complex)",
            "registered": "IRON (HYDROXIDE POLYMALTOSE COMPLEX)",
            "target": "iron(iii) hydroxide polymaltose complex",
            "pmid": "17691589",
            "abstract_sha256": "6c3ee0fe689b75dd00f12ab54e852d1bdc7a9e2a9b5b4944db50be2f7d28b944",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
            "abstract_term": "iron(iii)-hydroxide polymaltose complex",
            "synonym": "iron(iii)-hydroxide polymaltose complex",
        },
        {"B03A-1": ("AC46166100", "衛署藥製字第046166號", "咀嚼錠")},
    ),
    (
        "20270101-t03b",
        {
            "basis": "registry_spelling",
            "term": "iron (polysaccharide complex)",
            "registered": "IRON (POLYSACCHARIDE COMPLEX)",
            "target": "polysaccharide iron complex",
            "pmid": "17723081",
            "abstract_sha256": "a42eb87c29a3b96560632db4893237ac32f6dd9e96958ed0d91343ea1c7cffe9",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
            "abstract_term": "polysaccharide iron complex",
        },
        {"B03A-2": ("AC45855100", "衛署藥製字第045855號", "膠囊劑")},
    ),
    (
        "20270101-t03b",
        {
            "basis": "registry_spelling",
            "term": "trihexyphenidyl hcl (=benzhexol hydrochloride)",
            "registered": "TRIHEXYPHENIDYL HCL (EQ TO BENZHEXOL HYDROCHLORIDE)",
            "target": "trihexyphenidyl hydrochloride",
            "pmid": "7352851",
            "abstract_sha256": "852d6e1266e200925732d7c21edf26f070d6bfa4ac62b357861229764c0a7383",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
            "abstract_term": "trihexyphenidyl hydrochloride",
            "synonym": "trihexyphenidyl hcl",
        },
        {"N04A-1": ("AC395971G0", "衛署藥製字第039597號", "錠劑")},
    ),
    (
        "20270101-t05b",
        {
            "basis": "registry_spelling",
            "term": "ubidecarenone",
            "registered": "UBIDECARENONE",
            "target": "coenzyme q10",
            "pmid": "9621803",
            "abstract_sha256": "510d412753fc2f3ff7e974beda97125c6112e530d6379145495e56fa01adb498",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
            "abstract_term": "coenzyme q10 (ubidecarenone)",
            "synonym": "coq10",
            "synonym_pmid": "41261512",
            "synonym_sha256": "7a5e58eb7add3961ad4beb0d5929667ad5c33b788f4e7af57ed33bac5fbf31f3",
        },
        {"C01E-1": ("AC40042100", "衛署藥製字第040042號", "糖衣錠")},
    ),
    (
        "20270102-t97b",
        {
            "basis": "registry_spelling",
            "term": "butenafine hcl",
            "registered": "BUTENAFINE HYDROCHLORIDE",
            "target": "butenafine hydrochloride",
            "pmid": "11714064",
            "abstract_sha256": "900c55b20c4b0d53880d1e95ee51d4193986428863f0f3e5598144841be975d1",
            "identity_sha256": "0dd5dbe3708e64c69093a6919754ce946d3ea1020e77f497ce970fa919bd62bb",
            "abstract_term": "butenafine hydrochloride",
        },
        {"D01A-2": ("AC44012329", "衛署藥製字第044012號", "乳膏劑")},
    ),
]


# Reviewed ingredient identities. A salt, release form or dose must never be
# removed by a general string transformation. The evidence ledger validates
# the same entries against the frozen NHI exemplar and TFDA section.
NHI_STUDY_NAMES = [
    {
        "term": "sulfasalazine (=salazosulphapyridine)",
        "target": "sulfasalazine",
        "registered": "SULFASALAZINE (SALAZOSULPHAPYRIDINE)",
        "seat": "A07E-1",
        "code": "AB43929100",
        "permit": "衛署藥製字第043929號",
        "section": "1",
        "section_sha256": "624bfae3c38e1a29e317837d64a1d62373ddea1a70af302ad8134e9de506a239",
        "pmid": "39513407",
        "xml_sha256": "2bb8755661e6f20ea013de0997e67077f315129238c20ca4f6b8f00e30aefd49",
    },
    {
        "term": "mesalazine （＝aminosalicylic acid meta-)",
        "target": "mesalazine",
        "synonym": "mesalamine",
        "registered": "MESALAZINE(MESALAMINE)",
        "seat": "A07E-2",
        "code": "BC24962112",
        "permit": "衛署藥輸字第024962號",
        "section": "1",
        "section_sha256": "d4b72d7cc22dad318d241e11cb368c81a56441566a5687f7ffe85ca2b5d849b0",
        "pmid": "24868146",
        "xml_sha256": "7e78ebb451f299c31522f433101645414dc58ddeacb7d4f48a0e74d73288d4b5",
    },
    {
        "term": "ascorbic acid (=vit c)",
        "target": "ascorbic acid",
        "registered": "ASCORBIC ACID (VIT C)",
        "seat": "A11G-1",
        "code": "NC06513212",
        "permit": "內衛藥製字第006513號",
        "section": "1",
        "section_sha256": "f260535d5b8be940817081ac4de0d1a088f1dacd5204b19fe3eac558fd05c50a",
        "pmid": "7589058",
        "abstract_sha256": "4c375bbd6641ef2b15295fc7c83e9a24dfa67f05f2dc1a4b978efc55ae572fe2",
    },
]


class StudyGroup(BaseModel):
    """Curated co-exposures, not inferred from sharing a PMID."""

    model_config = ConfigDict(extra="forbid")
    pmid: str
    context: str = Field(min_length=1)
    coexposures: list[str] = Field(min_length=1)
    targets: list[str] = Field(min_length=2)


def add_on_only(claim: Record) -> bool:
    """A mechanistic follow-up alone cannot upgrade a randomized add-on comparison."""
    studies = claim.get("studies") or []
    return (
        bool(studies)
        and studies[0]["design"] == "randomized_add_on"
        and all(
            study["design"] == "randomized_add_on"
            or (
                study["design"] == "human_mechanistic"
                and study.get("relation") == "different_endpoint"
                and not study.get("component_controls")
            )
            for study in studies
        )
    )


class DDIGraph:
    """Exact-name adjacency indexes. No class expansion or strength extrapolation."""

    def __init__(
        self,
        reports: Record,
        table: Record,
        snapshot: str,
        groups: list[StudyGroup] | None = None,
        regulatory: dict[tuple[str, ...], Record] | None = None,
        regulatory_sha256: str | None = None,
        pk_tables: PKTables | None = None,
        cases: dict[str, list[Record]] | None = None,
        case_sha256: str | None = None,
        scope_raw: bytes | None = None,
        registry: list[Record] | None = None,
        registry_sha256: str | None = None,
        statin_table: StatinTable | None = None,
        trial_reviews: dict[tuple[str, ...], list[Record]] | None = None,
        trial_sha256: str | None = None,
        include_ubidecarenone_stop: bool = False,
        through: str | None = None,
        exposure_reviews: list[Record] | None = None,
        exposure_sha256: str | None = None,
        posted_results: list[Record] | None = None,
        posted_sha256: str | None = None,
        journal_raw: bytes | None = None,
        overlap_raw: bytes | None = None,
        publisher_raw: bytes | None = None,
        deposit_raw: bytes | None = None,
    ):
        self.snapshot = snapshot
        self.maleate_review = through is None or through >= "20270102-u71b"
        self.formulation_leads = FORMULATION_LEADS.copy()
        for start, leads in sorted(FORMULATION_LEAD_UPDATES.items()):
            if through is None or through >= start:
                self.formulation_leads.update(leads)
        self.include_ubidecarenone_stop = include_ubidecarenone_stop
        self.statin_table = statin_table
        self.trial_reviews = trial_reviews or {}
        self.trial_sha256 = trial_sha256
        self.exposure_reviews: dict[tuple[str, ...], Record] = {}
        self.exposure_sha256 = exposure_sha256
        for review in exposure_reviews or []:
            if (
                through is not None
                or not exposure_sha256
                or review["credit"] is not False
                or review["clinical_transfer"] is not False
                or review["interaction_estimate"] is not None
                or review["overlap"] is not None
                or review["scope"] != "trial_exposure_review_only"
                or not review["sources"]
                or not review["listed_agents"]
                or not review["subject_terms"]
            ):
                raise ValueError("Invalid exposure review")
            for subject in review["subject_terms"]:
                for agent in review["listed_agents"]:
                    pair = tuple(sorted((key(subject), key(agent))))
                    if (
                        not pair[0]
                        or pair[0] == pair[1]
                        or pair in self.exposure_reviews
                    ):
                        raise ValueError("Ambiguous trial exposure")
                    self.exposure_reviews[pair] = review
        self.posted_sha256 = posted_sha256
        self.posted_results: dict[tuple[str, ...], Record] = {}
        for item in posted_results or []:
            pair = tuple(sorted(key(drug) for drug in item["pair"]))
            if (
                through is not None
                or not posted_sha256
                or len(pair) != 2
                or not pair[0]
                or pair[0] == pair[1]
                or pair in self.posted_results
                or item["status"] != "unresolved"
                or item["credit"] is not False
                or item["clinical_transfer"] is not False
                or not item["sources"]
                or not re.fullmatch(r"NCT[0-9]{8}", item["nct"])
            ):
                raise ValueError("Invalid posted trial result")
            self.posted_results[pair] = item
        self.registry_sha256 = registry_sha256
        self.registry: dict[tuple[str, str], list[Record]] = defaultdict(list)
        for signal in registry or []:
            for field in ("pmid", "doi"):
                idx = (field, key(signal[field]))
                if idx in self.registry:
                    raise ValueError("Duplicate registry publication")
                self.registry[idx].append(signal)
            if discrepancy := signal["discrepancy"]:
                self.registry["signal", discrepancy["kind"]].append(signal)
            for name in signal["pair"]:
                self.registry["drug", key(name)].append(signal)
        self.cases = cases or {}
        self.case_sha256 = case_sha256
        self.pk_tables = pk_tables
        self.pk_sha256 = pk_tables.sha256 if pk_tables else None
        self.regulatory = regulatory or {}
        self.regulatory_sha256 = regulatory_sha256
        self.reports = reports
        self.table = table
        self.claims: dict[tuple[str, str], list[Record]] = defaultdict(list)
        self.roles: dict[tuple[str, str], list[Record]] = defaultdict(list)
        self.comparisons: dict[str, list[Record]] = defaultdict(list)
        for claim in reports["claims"]:
            trace = reports.get("traces", {}).get(tuple(sorted(claim["pair"])))
            if trace:
                claim.update(
                    {
                        "trace": trace["history"],
                        "signals": trace["signals"],
                        "studies": [*claim.get("studies", []), *trace["findings"]],
                    }
                )
            for kind in {sig["kind"] for sig in claim.get("signals", [])}:
                self.claims["signal", kind].append(claim)
            for drug in claim["pair"]:
                self.claims["drug", key(drug)].append(claim)
            pathways = {
                *claim["pathways"],
                *(
                    path
                    for study in claim.get("studies", [])
                    for path in study.get("pathways", [])
                ),
            }
            for pathway in pathways:
                self.claims["pathway", key(pathway)].append(claim)
            dois = {r["doi"].casefold() for r in self.cases.get(claim["id"], [])}
            for pmid in sorted({r["pmid"] for r in claim.get("studies", [])}):
                if doi := reports["research"][pmid].get("doi"):
                    dois.add(doi.casefold())
                self.claims["pmid", pmid].append(claim)
            for doi in dois:
                self.claims["doi", doi].append(claim)
        if (overlap_raw or publisher_raw or deposit_raw) and not journal_raw:
            raise ValueError("Missing journal layer")
        if journal_raw and through is not None:
            raise ValueError("Journal supplement is current-only")
        self.journal = (
            JournalLayer(
                journal_raw,
                self.claims,
                reports["research"],
                overlap_raw,
                publisher_raw,
                deposit_raw,
            )
            if journal_raw
            else None
        )
        self.scope = (
            EndpointScope(scope_raw, reports["claims"])
            if scope_raw is not None
            else None
        )
        for row in table["edges"]:
            for field in ("drug", "pathway"):
                self.roles[field, key(row[field])].append(row)

        for group in groups or []:
            for fixed in group.coexposures:
                observations: dict[str, Record] = {}
                for target in group.targets:
                    trace = reports["traces"].get(tuple(sorted((fixed, target))), {})
                    matched = [
                        f
                        for f in trace.get("findings", [])
                        if f["pmid"] == group.pmid
                        and f["design"] == "human_pk"
                        and f["endpoint"].startswith(target + " AUC")
                    ]
                    if len(matched) != 1 or target in observations or target == fixed:
                        raise ValueError("Invalid or ambiguous study comparison")
                    observations[target] = {
                        "drug": target,
                        "finding": matched[0],
                        "signals": trace["signals"],
                    }
                for drug, anchor in observations.items():
                    for other, candidate in observations.items():
                        if other != drug:
                            self.comparisons[drug].append(
                                {
                                    "basis": "same_study",
                                    "coexposure": fixed,
                                    "pmid": group.pmid,
                                    "context": group.context,
                                    "endpoint": "AUC",
                                    "anchor": anchor,
                                    "candidate": candidate,
                                }
                            )

        for drug, row in self.index_crossovers(reports):
            self.comparisons[drug].append(row)

    @staticmethod
    def index_crossovers(reports: Record) -> list[tuple[str, Record]]:
        """Use reciprocal, curated arms only. Shared citations do not define groups."""
        result = []
        groups: dict[tuple[str, str, str], dict[str, Record]] = defaultdict(dict)
        for pair, trace in reports.get("traces", {}).items():
            for finding in trace["findings"]:
                arm = finding.get("kinetic_arm")
                if not arm or not arm["compare_with"]:
                    continue
                drug = arm["coadministered"]
                group = groups[finding["pmid"], arm["probe"], arm["common_endpoint"]]
                if drug in group or tuple(sorted([drug, arm["probe"]])) != pair:
                    raise ValueError("Duplicate or misplaced crossover arm")
                group[drug] = {
                    "drug": drug,
                    "finding": finding,
                    "signals": trace["signals"],
                }
        for (pmid, probe, endpoint), group in groups.items():
            contexts = set()
            for drug, member in group.items():
                arm = member["finding"]["kinetic_arm"]
                if set(arm["compare_with"]) != group.keys() - {drug}:
                    raise ValueError("Missing reciprocal crossover arm")
                contexts.add(
                    tuple(
                        arm[k]
                        for k in (
                            "participants",
                            "cohort",
                            "design",
                            "probe_regimen",
                            "comparator",
                        )
                    )
                )
            if len(contexts) != 1:
                raise ValueError("Inconsistent crossover context")
            for drug, anchor in group.items():
                for other, candidate in group.items():
                    if other != drug:
                        result.append(
                            (
                                drug,
                                {
                                    "basis": "same_study",
                                    "coexposure": probe,
                                    "pmid": pmid,
                                    "endpoint": endpoint,
                                    "context": "同一交叉試驗以相同探針測量。各組對照結果無法確立組間差異、臨床等效或可替代性。",
                                    "anchor": anchor,
                                    "candidate": candidate,
                                    "measured_substance": probe,
                                    "therapeutic_equivalence": "not_assessed",
                                },
                            )
                        )
        return result

    def _compare(self, drug: str, partner: str, axis: str | None) -> list[Record]:
        rows = (
            []
            if axis == "role"
            else [
                r
                for r in self.comparisons.get(drug, [])
                if not partner or partner == r["candidate"]["drug"]
            ]
        )
        if axis != "study":
            for anchor in self.roles.get(("drug", drug), []):
                for other in self.roles["pathway", key(anchor["pathway"])]:
                    if other["drug"] == drug or (partner and other["drug"] != partner):
                        continue
                    if anchor["role"] == other["role"]:
                        basis = "same_role"
                    elif {anchor["role"], other["role"]} == {"inducer", "inhibitor"}:
                        basis = "opposite_modulation"
                    else:
                        continue
                    rows.append({"basis": basis, "anchor": anchor, "candidate": other})
        return sorted(
            rows,
            key=lambda r: (
                r["basis"] != "same_study",
                r["candidate"]["drug"],
                r["basis"],
            ),
        )

    def _paths(self, a: str, b: str) -> list[Record]:
        paths = []
        for actor, target in sorted(((a, b), (b, a))):
            for mod in self.roles.get(("drug", actor), []):
                if mod["role"] == "substrate":
                    continue
                for sub in self.roles.get(("drug", target), []):
                    if sub["role"] == "substrate" and mod["pathway"] == sub["pathway"]:
                        paths.append(
                            {
                                "basis": "shared_pathway_only",
                                "modulator": mod,
                                "substrate": sub,
                            }
                        )
        return paths

    def reviewed_name(self, term: str) -> Record | None:
        """Only apply a unique alias backed by an indexed study in this snapshot."""
        if not term or any(
            idx.get(("drug", term)) for idx in (self.claims, self.roles, self.registry)
        ):
            return None
        matches = [
            row
            for row in (
                CETUXIMAB_NAME,
                *(link for _, link, _ in REGISTRY_NAMES),
                *NHI_STUDY_NAMES,
                D_PENICILLAMINE_NAME,
                RIBOFLAVIN_NAME,
                SERRAPEPTASE_NAME,
                *STUDY_SPELLINGS,
            )
            if term in (row["term"], row.get("registered", "").casefold())
            or row.get("synonym") == term
        ]
        if len(matches) != 1:
            return None
        match = matches[0]
        pid = match["pmid"]
        # The historical mapping was reviewed with this batch. Do not surface it
        # in earlier snapshots that only contain the folic acid study.
        if (
            match.get("basis") == "historical_insert"
            and self.reports["research"].get("1590670", {}).get("abstract_sha256")
            != "37ea5a3aa9b81812bbbad4f09654793cd5768cae28ac0a70d0877c8f5904ab55"
        ):
            return None
        if phrase := match.get("abstract_term"):
            # The reviewed abstract is hash-bound below. This spelling change
            # applies to that literal only and never strips salts from a query.
            if match["target"] == "coenzyme q10":
                if phrase != f"{match['target']} ({match['term']})":
                    return None
            elif (
                phrase.replace("iron(iii)-hydroxide", "iron(iii) hydroxide")
                != match["target"]
            ):
                return None
        elif match.get("basis") in {
            "registry_spelling",
            "nhi_stereochemistry",
            "historical_insert",
            "cancelled_enzyme_insert",
        }:
            title = key(self.reports["research"].get(pid, {}).get("title", ""))
            target = match["target"]
            if not re.search(r"(?<!\w)" + re.escape(target) + r"(?!\w)", title):
                return None
            if target == "calcitriol" and "(calcitriol)" not in title:
                return None
        if match.get("basis") == "study_spelling" and term not in key(
            self.reports["research"].get(pid, {}).get("title", "")
        ):
            return None
        if (
            "synonym_pmid" in match
            and self.reports["research"]
            .get(match["synonym_pmid"], {})
            .get("abstract_sha256")
            != match["synonym_sha256"]
        ):
            return None
        digest = "xml_sha256" if "xml_sha256" in match else "abstract_sha256"
        target = match.get("target") or match["registered"]
        if self.reports["research"].get(pid, {}).get(digest) != match[
            digest
        ] or not any(
            study["pmid"] == pid
            for row in self.claims.get(("drug", target), [])
            for study in row.get("studies", [])
        ):
            return None
        return {**deepcopy(match), "term": term}

    def protocol_name(self, term: str, other: str) -> Record | None:
        """Resolve only an unambiguous, reviewed pair in the active graph."""
        if not term or not other or term == other:
            return None
        if (
            any(
                other in row["pair"]
                for index in (self.claims, self.registry)
                for row in index.get(("drug", term), ())
            )
            or tuple(sorted((term, other))) in self.trial_reviews
        ):
            return None
        if (
            self.maleate_review
            and term == "methylergonovine maleate"
            and other in MALEATE_STUDIES
        ):
            target = "methylergometrine maleate"
            pid, digest = MALEATE_STUDIES[other]
            claims = [
                row
                for row in self.claims.get(("drug", target), ())
                if other in row["pair"]
            ]
            if len(claims) != 1 or claims[0].get("signals"):
                return None
            studies = claims[0].get("studies", [])
            if (
                len(studies) != 1
                or studies[0]["pmid"] != pid
                or studies[0].get("study_condition", {}).get("source_sha256") != digest
                or self.reports["research"].get(pid, {}).get("abstract_sha256")
                != digest
            ):
                return None
            return {
                "basis": "same_salt",
                "term": term,
                "target": target,
                "permit": "衛署藥製字第021893號",
                "unii": "IR84JPZ1RK",
                "cid": 5281072,
                "pmid": pid,
                "abstract_sha256": digest,
                "source_sha256": MALEATE_SOURCE,
                "scope": "rescue_denominator_unknown"
                if pid == "107881"
                else "coronary_challenge_only",
            }
        candidates = []
        for row in self.claims.get(("drug", other), ()):
            studies = row.get("studies", ())
            if not studies or row.get("signals"):
                continue
            reviews = [
                s.get("study_condition", {}).get("formulation_review") for s in studies
            ]
            review = reviews[0]
            if (
                review
                and review["term"] == term
                and review["partner"] == other
                and review["target"] in row["pair"]
                and self.reports["research"][review["pmid"]].get("abstract_sha256")
                == review["abstract_sha256"]
                and all(
                    r
                    and r["batch"] == review["batch"]
                    and r["term"] == term
                    and s["pmid"] == review["pmid"]
                    and s["study_condition"]["source_sha256"] == review["source_sha256"]
                    for r, s in zip(reviews, studies, strict=True)
                )
            ):
                candidates.append(
                    {
                        "basis": "reviewed_pair",
                        **{
                            k: review[k]
                            for k in (
                                "term",
                                "target",
                                "permit",
                                "section_sha256",
                                "pmid",
                                "abstract_sha256",
                            )
                        },
                    }
                )
        for target, record in PROTOCOL_NAMES.items():
            if term not in record["terms"] or target == other:
                continue
            for claim in self.claims.get(("drug", target), ()):
                if other not in claim["pair"]:
                    continue
                studies = claim.get("studies", ())
                # An additional study for the base could involve another salt.
                if "partners" in record and (
                    other not in record["partners"]
                    or len(studies) != 1
                    or studies[0]["pmid"] != record["pmid"]
                    or studies[0].get("study_condition", {}).get("source_sha256")
                    != record["abstract_sha256"]
                ):
                    return None
                for study in studies:
                    condition = study.get("study_condition", {})
                    if condition.get("batch") != record.get("batch", "20270101-s57b"):
                        continue
                    pid = study["pmid"]
                    paper = self.reports["research"].get(pid, {})
                    if condition.get("source_sha256") != paper.get(
                        "abstract_sha256"
                    ) or not condition.get("source_sha256"):
                        return None
                    candidates.append(
                        {
                            "basis": "reviewed_pair",
                            "term": term,
                            "target": target,
                            "permit": record["permit"],
                            "section_sha256": record["section_sha256"],
                            "pmid": pid,
                            "abstract_sha256": condition["source_sha256"],
                        }
                    )
        return candidates[0] if len(candidates) == 1 else None

    def formulation_lead(self, term: str, other: str) -> Record | None:
        """Point to a reviewed search lead without resolving a formulation or importing a claim."""
        selected = self.formulation_leads.get((term, other))
        if not selected:
            return None
        drug, pmid = selected
        paper = self.reports["research"].get(pmid)
        if not paper or not paper.get("abstract_sha256"):
            return None
        for row in self.claims.get(("drug", drug), ()):
            if other not in row["pair"]:
                continue
            for study in row.get("studies", ()):
                if study["pmid"] == pmid:
                    return {
                        "status": "product_unverified"
                        if term in {"somatropin", "thyrotropin alfa"}
                        else "salt_unverified",
                        "requested": term,
                        "study_drug": drug,
                        "partner": other,
                        "pmid": pmid,
                        "abstract_sha256": paper["abstract_sha256"],
                        "source_disputed": bool(row.get("signals")),
                        "source_discrepancies": [
                            signal["contexts"][pmid]
                            for signal in row.get("signals", [])
                            if signal["kind"] == "source_discrepancy"
                            and pmid in signal["contexts"]
                        ],
                        "add_on_only": study["design"] == "randomized_add_on",
                        "clinical_transfer": False,
                    }
        return None

    def lookup(self, text: str, filters: DDIFilters, limit: int) -> Record:
        q = key(text)
        partner = key(filters.partner or "")
        matches: list[Record] = []
        if filters.system in {"drug", "compare"}:
            for field, term in (("query", q), ("partner", partner)):
                if link := self.reviewed_name(term):
                    matches.append(
                        {**link, "fields": [field], "clinical_transfer": False}
                    )
                    target = link.get("target") or link["registered"]
                    if field == "query":
                        q = target
                    else:
                        partner = target
        # A generic name can already have CYP roles. Preserve those paths and
        # change only the pair lookup, never comparisons or role-only queries.
        path_terms = (q, partner)
        if filters.system == "drug" and partner and not filters.role and not matches:
            options = [
                (field, link)
                for field, term, other in (
                    ("query", q, partner),
                    ("partner", partner, q),
                )
                if (link := self.protocol_name(term, other))
            ]
            if len(options) == 1:
                field, link = options[0]
                matches.append({**link, "fields": [field], "clinical_transfer": False})
                if field == "query":
                    q = link["target"]
                else:
                    partner = link["target"]
        if not q or (
            "partner" in filters.model_fields_set
            and (
                not partner
                or q == partner
                or filters.system not in {"drug", "compare"}
                or filters.role
            )
        ):
            raise ValueError("Invalid partner")
        if (filters.system == "compare" and filters.role) or (
            filters.axis and filters.system != "compare"
        ):
            raise ValueError("Invalid comparison filters")
        if filters.system == "signal" and (
            filters.role
            or q
            not in {"context_difference", "discordant_results", "source_discrepancy"}
        ):
            raise ValueError("Invalid signal")
        if filters.system == "pmid" and (
            filters.role or not q.isascii() or not q.isdecimal()
        ):
            raise ValueError("Invalid PMID")
        if filters.system == "doi":
            q = text.strip().casefold()
            if filters.role or not re.fullmatch(r"10\.[0-9]{4,9}/\S+", q):
                raise ValueError("Invalid DOI")
        exposure = (
            self.exposure_reviews.get(tuple(sorted((q, partner))))
            if filters.system == "drug" and partner and not matches and not filters.role
            else None
        )
        posted = (
            self.posted_results.get(tuple(sorted((q, partner))))
            if filters.system == "drug" and partner and not matches and not filters.role
            else None
        )
        token = hashlib.sha256(
            json.dumps(
                [
                    self.snapshot,
                    self.regulatory_sha256,
                    self.pk_sha256,
                    self.case_sha256,
                    self.registry_sha256,
                    *([self.posted_sha256] if posted else []),
                    *([self.exposure_sha256] if exposure else []),
                    *(
                        [
                            self.journal.sha256,
                            self.journal.overlap_sha256,
                            self.journal.publisher_sha256,
                            self.journal.deposit_sha256,
                        ]
                        if self.journal
                        else []
                    ),
                    *([self.trial_sha256] if self.trial_sha256 else []),
                    *([self.statin_table.sha256] if self.statin_table else []),
                    self.scope.sha256 if self.scope else None,
                    q,
                    *([path_terms] if path_terms != (q, partner) else []),
                    filters.model_dump(exclude={"cursor"}),
                ]
            ).encode()
        ).hexdigest()
        start = 0
        if filters.cursor is not None:
            prefix, _, pos = filters.cursor.partition(".")
            if (
                prefix != token
                or not pos.isascii()
                or not pos.isdecimal()
                or len(pos) > 9
            ):
                raise ValueError("Invalid cursor")
            start = int(pos)
        index = (filters.system, q)
        claims = [
            c
            for c in self.claims.get(index, [])
            if not filters.role and (not partner or partner in c["pair"])
        ]
        roles = [
            r
            for r in self.roles.get(index, [])
            if not partner and (not filters.role or filters.role == r["role"])
        ]
        paths = self._paths(*path_terms) if partner and filters.system == "drug" else []
        comparisons = (
            self._compare(q, partner, filters.axis)
            if filters.system == "compare"
            else []
        )
        signals = [
            s
            for s in self.registry.get(index, [])
            if not filters.role and (not partner or partner in s["pair"])
        ]
        trials = [
            observation
            for pair, observations in self.trial_reviews.items()
            if filters.system == "drug"
            and not filters.role
            and q in pair
            and (not partner or partner in pair)
            for observation in observations
        ]
        articles = (
            [
                r
                for r in self.journal.index.get(index, [])
                if not filters.role and (not partner or partner in r["pair"])
            ]
            if self.journal
            else []
        )
        items = [
            (name, row)
            for name, group in (
                ("claims", claims),
                ("journal_studies", articles),
                ("trial_reviews", trials),
                ("registry_signals", signals),
                ("paths", paths),
                ("roles", roles),
                ("comparisons", comparisons),
            )
            for row in group
        ]
        if start and start >= len(items):
            raise ValueError("Out of range")
        page: dict[str, list[Record]] = {
            "claims": [],
            "registry_signals": [],
            "paths": [],
            "roles": [],
            "comparisons": [],
        }
        if articles:
            page["journal_studies"] = []
        if trials:
            page["trial_reviews"] = []
        for name, row in items[start : start + limit]:
            page[name].append(row)
        for n, c in enumerate(page["claims"]):
            if self.journal:
                c = self.journal.project(c)
            if self.statin_table:
                c = self.statin_table.attach(c)
            findings = c.get("studies", [])
            # Generated claims inherit pair order. When it disagrees with the
            # indexed study drug, report the endpoint without guessing causal roles.
            first = findings[0] if findings else {}
            # A later review may document both single-agent arms for another
            # endpoint in the original trial. Keep the initial coding in studies.
            if first.get("design") == "randomized_add_on" and any(
                f.get("component_controls")
                and f["pmid"] == first["pmid"]
                and f["endpoint"] != first["endpoint"]
                for f in findings
            ):
                c = {
                    **c,
                    "shared_control_pmid": first["pmid"],
                    "mechanism": "Same report, distinct endpoints. Both monotherapy arms documented on follow-up. Do not double count participants or infer synergy.",
                }
            condition = first.get("study_condition")
            # Paired absorption studies can measure opposite substances.
            indexes = {
                s["study_condition"]["index_drug"]
                for s in findings
                if s.get("study_condition")
            }

            if (
                condition
                and c.get("trace")
                and not c.get("label")
                and c.get("affected")
                and c.get("endpoint") == first["endpoint"]
                and (c["affected"] != condition["index_drug"] or len(indexes) > 1)
            ):
                c = {
                    k: v
                    for k, v in c.items()
                    if k not in {"affected", "coadministered"}
                }
                c["role_scope"] = "endpoint_only"
            has_signal = c["id"] in self.cases
            levels = {self.reports["research"][s["pmid"]]["checked"] for s in findings}
            page["claims"][n] = {
                **c,
                "research_status": "section_checked"
                if "fulltext_section" in levels or first.get("journal_review")
                else "abstract_checked"
                if findings
                else "case_report_only"
                if has_signal
                else "not_linked",
                "research_scope": "pair" if findings or has_signal else "none",
            }
        labels = {
            c["label"]: self.reports["labels"][c["label"]]
            for c in page["claims"]
            if c["label"]
        }
        studies = {
            s["pmid"]: self.reports["research"][s["pmid"]]
            for c in page["claims"]
            for s in c.get("studies", [])
        }
        edges = page["roles"] + [
            path[field]
            for path in page["paths"]
            for field in ("modulator", "substrate")
        ]
        for comparison in page["comparisons"]:
            if comparison["basis"] == "same_study":
                for member in ("anchor", "candidate"):
                    for signal in comparison[member]["signals"]:
                        for pid in signal["contexts"]:
                            studies[pid] = self.reports["research"][pid]
                pid = comparison["pmid"]
                studies[pid] = self.reports["research"][pid]
            else:
                edges.extend([comparison["anchor"], comparison["candidate"]])
        table = None
        if edges:
            table = {k: self.table[k] for k in ("url", "version", "table_sha256")}
            table["notes"] = {
                str(i): self.table["notes"][str(i)]
                for edge in edges
                for i in edge["notes"]
            }
        # Pair queries retain their stop reason even on a later pathway-only page.
        open_questions: dict[tuple[str, ...], Record] = {}
        case_reports = []
        relevant = claims if partner and filters.system == "drug" else page["claims"]
        stops = acitretin_stops(q, partner, filters, relevant, self.reports["research"])
        stops.extend(zinc_label_stops(q, partner, filters, self.reports["research"]))
        if self.include_ubidecarenone_stop:
            pair = UBIDECARENONE_TW["pair"]
            if filters.system == "drug" and not filters.role:
                applies = q in pair and (not partner or partner in pair)
            else:
                applies = any(sorted(c["pair"]) == pair for c in relevant)
            if applies:
                stops.append(deepcopy(UBIDECARENONE_TW))
        for claim in relevant:
            for report in self.cases.get(claim["id"], []):
                if filters.system != "doi" or report["doi"].casefold() == q:
                    case_reports.append(report)
            history = claim.get("trace", [])
            if history and (follow_up := history[-1].get("follow_up")):
                pair = tuple(sorted(claim["pair"]))
                open_questions[pair] = {
                    "pair": list(pair),
                    "batch": history[-1]["batch"],
                    "observed": history[-1]["observed"],
                    **follow_up,
                }
        for report in case_reports:
            if question := open_questions.get(tuple(sorted(report["pair"]))):
                question.setdefault("case_updates", []).append(
                    {
                        k: report[k]
                        for k in ("doi", "endpoint", "remaining", "next_step", "stop")
                    }
                )
        reviews = []
        if filters.system == "drug":
            for pair, question in open_questions.items():
                if review := self.regulatory.get(pair):
                    reviews.append(review)
                    question["regulatory_update"] = {
                        k: review[k]
                        for k in ("nda", "status", "remaining", "next_step")
                    }
                    if conflict := review.get("dose_conflict"):
                        question["regulatory_update"]["stop"] = conflict["stop"]
        scope = self.scope.select(relevant, open_questions) if self.scope else None
        lead = None
        if (
            filters.system == "drug"
            and partner
            and not matches
            and not filters.role
            and not (claims or trials or stops or signals or paths or roles)
        ):
            lead = self.formulation_lead(q, partner) or self.formulation_lead(
                partner, q
            )
        for claim in page["claims"]:
            for study in claim.get("studies", []):
                if review := study.get("journal_review"):
                    pid = study["pmid"]
                    studies[pid] = {
                        **studies[pid],
                        "doi": review["doi"],
                        "checked": "fulltext_section",
                        "locator": review["locator"],
                    }
        has_overlap = any(
            r.get("scope") == "possible_shared_population" for r in articles
        )
        has_deposit = any(
            r.get("source_level") == "crossref_deposited_abstract" for r in articles
        )
        has_publisher = any(
            r.get("source_level") == "publisher_abstract" for r in articles
        )
        has_journal = bool(
            any("pdf_sha256" in r for r in articles)
            or any(
                s.get("journal_review")
                for c in page["claims"]
                for s in c.get("studies", [])
            )
        )
        more = start + limit < len(items)
        return deepcopy(
            {
                "schema": "ddi-evidence/3",
                **(
                    {"journal_sha256": self.journal.sha256}
                    if has_journal and self.journal
                    else {}
                ),
                **(
                    {"deposit_sha256": self.journal.deposit_sha256}
                    if self.journal and has_deposit
                    else {}
                ),
                **(
                    {"publisher_sha256": self.journal.publisher_sha256}
                    if self.journal and has_publisher
                    else {}
                ),
                **(
                    {"overlap_sha256": self.journal.overlap_sha256}
                    if has_overlap and self.journal
                    else {}
                ),
                **({"name_match": matches[0]} if matches else {}),
                **({"partner_name_match": matches[1]} if len(matches) > 1 else {}),
                "snapshot": self.snapshot,
                "regulatory_sha256": self.regulatory_sha256,
                **({"trial_sha256": self.trial_sha256} if trials else {}),
                "pk_sha256": self.pk_sha256,
                "case_sha256": self.case_sha256,
                "registry_sha256": self.registry_sha256,
                "case_reports": case_reports,
                "endpoint_scope": scope,
                "doi_match": {
                    "doi": q,
                    "pmids": sorted(
                        {
                            pid
                            for pid, study in studies.items()
                            if (study.get("doi") or "").casefold() == q
                        }
                        | {
                            r["registered_pmid"]
                            for r in articles
                            if r.get("registered_pmid")
                            and r.get("doi", "").casefold() == q
                        }
                    ),
                    "case_dois": [report["doi"] for report in case_reports],
                    **({"journal_dois": [q]} if articles else {}),
                    **(
                        {
                            "registry_pmids": [
                                s["pmid"] for s in page["registry_signals"]
                            ]
                        }
                        if page["registry_signals"]
                        else {}
                    ),
                }
                if filters.system == "doi"
                else None,
                "pk_tables": self.pk_tables.select(page["claims"], page["comparisons"])
                if self.pk_tables
                else None,
                "regulatory_reviews": reviews,
                "review": self.reports["review"],
                "retrieved_on": self.reports["retrieved_on"],
                "resolution": "comparison_only"
                if comparisons
                else "add_on_only"
                if claims and all(add_on_only(c) for c in claims)
                else "reported"
                if claims
                else "journal_only"
                if articles
                else "case_signal_only"
                if signals
                else "regulatory_only"
                if trials or stops
                else "mechanism_only"
                if paths or roles
                else "unknown",
                "counts": {
                    "claims": len(claims),
                    **({"journal_studies": len(articles)} if articles else {}),
                    **({"trial_reviews": len(trials)} if trials else {}),
                    "registry_signals": len(signals),
                    "roles": len(roles),
                    "paths": len(paths),
                    "comparisons": len(comparisons),
                },
                **page,
                "labels": labels,
                "research": studies,
                "role_source": table,
                "open_questions": list(open_questions.values()),
                **({"label_stops": stops} if stops else {}),
                **({"formulation_lead": lead} if lead else {}),
                **(
                    {"posted_result": posted, "posted_sha256": self.posted_sha256}
                    if posted and not start
                    else {}
                ),
                **(
                    {
                        "exposure_review": exposure,
                        "exposure_sha256": self.exposure_sha256,
                    }
                    if exposure and not start
                    else {}
                ),
                "uncertainty": "unresolved"
                if exposure
                or posted
                or has_journal
                or has_deposit
                or has_publisher
                or has_overlap
                or any(
                    s.get("statin_table")
                    for c in page["claims"]
                    for s in c.get("studies", [])
                )
                or any(s["discrepancy"] for s in page["registry_signals"])
                or any(t["conflict"] or t["publication_check"] for t in trials)
                or any("dose_conflict" in r for r in reviews)
                or any(c.get("signals") for c in claims)
                or any(
                    r[side].get("signals")
                    for r in comparisons
                    for side in ("anchor", "candidate")
                )
                else "not_assessed",
                "truncated": more,
                "next_cursor": f"{token}.{start + limit}" if more else None,
            }
        )
