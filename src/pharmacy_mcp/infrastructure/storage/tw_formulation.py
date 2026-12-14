"""Replay a bounded TFDA HTML section in full. Do not use fuzzy drug names."""

import re
import subprocess
import unicodedata
from hashlib import sha256
from html import unescape

from pharmacy_mcp.domain.models.tw_formulation import Basis
from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

# Exact spellings for this batch, preserving stereochemistry, salt and hydration.
NAMES = {
    "chlorzoxazone": "1220000600",
    "bromvalerylurea": "2824000300",
    "thiaminedisulfide": "8810100800",
    "noscapine": "4800002400",
    "potassiumguaiacolsulfonate": "4800002800",
    "carbinoxaminemaleate": "0400000610",
    "caffeine(anhydrous)": "2820000450",
    "acetaminophen(eqtoparacetamol)": "2808000100",
    "phenylephrinehydrochloride": "1212002310",
    "salicylamide": "2808601400",
    "ascorbicacid": "8816000100",
    "acetaminophen": "2808000100",
    "ethoxybenzamide": "2808600900",
    "ethenzamide": "2808600900",
    "caffeine": "2820000400",
    "caffeineanhydrous": "2820000450",
    "dextromethorphanhydrobromide": "4800001010",
    "dextromethorphanhbr": "4800001010",
    "guaifenesin": "4800001420",
    "guaiacolglycerylether": "4800001420",
    "dl-methylephedrinehydrochloride": "1212001813",
    "dl-methylephedrinehcl": "1212001813",
    "methylephedrinedl-hcl": "1212001813",
    "chlorpheniraminemaleate": "0400000810",
    "dl-chlorpheniraminemaleate": "0400000813",
    "d-chlorpheniraminemaleate": "0400000811",
    "pseudoephedrinehydrochloride": "1212002610",
    "pseudoephedrinehcl": "1212002610",
    "codeinephosphate": "2808800110",
}
HEADERS: dict[Basis, tuple[str, ...]] = {
    "capsule": (
        "每膠囊中含有:",
        "每一膠囊含有:",
        "每粒膠囊中含(eachcapsulecontains):",
        "每粒中含有:",
        "有效成分及含量(eachcapsulecontains):",
        "每一粒膠囊含",
        "有效成分及含量(每粒含):",
        "每顆膠囊含",
        "每粒含:有效成分及含量:",
        "每顆膠囊含有:",
        "每膠囊含:",
        "eachcapsulecontains:",
        "每粒膠囊中含有:",
        "有效成分及含量:eachcapsulecontains:",
        "每膠囊中含(eachcapsulecontains):",
        "每膠囊中含:",
        "每粒含有:",
        "eachcapsulecontains:有效成分及含量:",
        "每膠囊含(eachcapsulecontains):",
        "(每粒中含有)",
    ),
    "tablet": (
        "有效成分及含量:每錠含:",
        "有效成分及含量:每錠含有:",
        "每錠中含有:有效成分及含量:",
        "每錠含:有效成分及含量:",
        "eachtabletcontains:有效成分及含量",
        "eachtabletcontains:有效成分及含量有效成分含量",
        "每錠中含有:",
        "(每錠)",
        "每錠中含:有效成分及含量:",
        "每錠含有:",
        "每錠中含有:【有效成分及含量】",
    ),
    "mL": (
        "每毫升(ml)含有",
        "每毫升(ml)含有含量:",
        "有效成分及含量:每ml含有:",
        "每ml含有:有效成分及含量:",
        "每ml中含有:",
        "每ml含有:",
        "每毫升(ml)中含有有效成分及含量:",
        "有效成分及含量:每ml中含有下列成分:",
        "有效成分及含量:每ml中含有下列成分:",
        "eachmlcontains有效成分及含量:",
        "有效成分及含量(每毫升ml中含)",
        "有效成分及含量:eachmlcontains",
        "eachmlcontains:",
        "每ml含有有效成分及含量:",
        "有效成分及含量(eachmlcontains):",
        "每毫升含有:有效成分及含量:",
        "eachmlcontains:有效成分及含量:",
        "每毫升中含(eachmlcontains):",
        "有效成分及含量:每ml中含",
        "每ml含:",
        "每ml中含有下列成分:",
        "有效成分及含量:(每ml中含有)",
    ),
    "g": (
        "每公克(包)含:",
        "eachgmcontains:有效成分及含量:有效成分及含量:",
        "每g含:",
        "有效成分及含量:eachgramcontains:",
    ),
}
# A vocabulary change must not change the yield of a frozen batch.
COMBINATION_NAMES = {
    **NAMES,
    "triprolidinehcl": "0400004110",
    "guaiphenesin": "4800001420",
    "thiaminehydrochloride": "8810100900",
    "thiaminehcl": "8810100900",
    "thiaminemononitrate": "8810101001",
    "thiaminenitrate": "8810101000",
    "riboflavin": "8810200400",
    "riboflavin(vitb2)": "8810200400",
    "riboflavin(維他命b2)": "8810200400",
    "thiaminehydrochloride(維他命b1)": "8810100900",
    "triprolidinehydrochloride": "0400004110",
    "paracetamol": "2808000100",
    "acetaminophen(paracetamol)": "2808000100",
}
COMBINATION_HEADERS: dict[Basis, tuple[str, ...]] = {
    **HEADERS,
    "pack_1.2g": ("每包(1.2g)中含",),
    "capsule": (
        "每膠囊中含有",
        "每粒膠囊中含有",
        "有效成分及含量:每膠囊中含:",
        "有效成分及含量:每粒膠囊中含有:",
        "有效成分及含量eachcapsulecontains:",
        *HEADERS["capsule"],
    ),
    "tablet": ("每錠中含:", *HEADERS["tablet"]),
}


def item_pattern(names: dict[str, str]) -> re.Pattern[str]:
    return re.compile(
        r"("
        + "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
        + r")(?:[.…]{2,}|…|-{4,})?(\()?([0-9]{1,6}(?:\.[0-9]{1,6})?)(?:mg|毫克\(mg\))(?(2)\))"
    )


ITEM = item_pattern(NAMES)
COMBINATION_ITEM = item_pattern(COMBINATION_NAMES)
PUNCT = str.maketrans("︰：（），", "::(),")


def extract_formula(
    permit: str, payload: bytes, *, variant: bool = False, combination: bool = False
) -> tuple[Basis, dict[str, str]]:
    text = payload.decode("utf-8-sig")
    anchors = _Anchors()
    anchors.feed(text)
    anchors.close()
    start = ">1.1</td>"
    heading = ">有效成分及含量</td>"
    end = ">1.2</td>"
    if (
        anchors.permits != [permit]
        or any(text.count(t) != 1 for t in (start, heading, end))
        or not text.index(start) < text.index(heading) < text.index(end)
    ):
        raise ValueError("section_locator")
    if not re.fullmatch(
        r'\s*<td class="title-name"', text.split(start)[1].split(heading)[0]
    ):
        raise ValueError("section_heading")
    block = re.sub(r"<td\b[^<>]*\Z", "", text.split(heading)[1].split(end)[0])
    block = block.replace("<!-- sub-2 內層(2) -->", "").replace(
        "<!-- sub-2 內層(2) end-->", ""
    )
    if re.search(r"<(?!/?(?:br|p|span|strong|td|tr|table|tbody)\b)", block, re.I):
        raise ValueError("unsupported_markup")
    visible = unescape(re.sub(r"<[^>]*>", " ", block))
    if re.search(r"[0-9]\s+[0-9]|\s\.[0-9]", visible):
        raise ValueError("split_number")
    body = "".join(visible.casefold().split()).translate(PUNCT)
    vocabulary = COMBINATION_HEADERS if combination else HEADERS
    headers = [
        (h, b) for b, values in vocabulary.items() for h in values if body.startswith(h)
    ]
    if not headers:
        raise ValueError("no_explicit_basis")
    header, basis = max(headers, key=lambda x: len(x[0]))
    body = body[len(header) :].removesuffix("。")
    amounts = parse_amounts(
        body.removesuffix(".") if variant else body,
        variant=variant,
        combination=combination,
    )

    if combination and permit == "衛署藥製字第046182號":
        # Both documents spell the anhydrous form with parentheses.
        if "caffeine(anhydrous)" not in body or "2820000450" not in amounts:
            raise ValueError("unverified_caffeine_form")
        amounts["2820009450"] = amounts.pop("2820000450")
    return basis, amounts


def parse_amounts(
    body: str, *, variant: bool = False, combination: bool = False
) -> dict[str, str]:
    amounts = {}
    pattern, names = (
        (COMBINATION_ITEM, COMBINATION_NAMES) if combination else (ITEM, NAMES)
    )
    while body:
        item = pattern.match(body)
        if not item:
            raise ValueError("unparsed_component")
        code = names[item[1]]
        if code in amounts:
            raise ValueError("duplicate_component")
        amounts[code] = item[3]
        body = body[item.end() :]
        if len(body) > 1 and body[0] in "、,":
            body = body[1:]
    if combination:
        if len(amounts) not in ((8,) if variant else (5, 6, 7, 8)):
            raise ValueError("component_count")
    elif not (1 if variant else 5) <= len(amounts) <= 6:
        raise ValueError("component_count")
    return amounts


# Only contiguous text blocks. Explicit end markers prevent partial matches.
PDF_HEADINGS: dict[Basis, tuple[str, ...]] = {
    "tablet": ("【成分】每錠中含",),
    "capsule": ("【成分】eachcapsulecontains:",),
    "mL": (
        "主成份:每毫升(ml)含有",
        "【主要成分】eachmlcontains:",
        "成分:每ml含",
        "〔成分〕:eachmlcontains:",
        "【成分】:每毫升含",
        "成分:eachmlcontains:",
    ),
}


PDF_EXTENDED: dict[Basis, tuple[str, ...]] = {
    "tablet": (*PDF_HEADINGS["tablet"], "【成分】eachtabletcontains:"),
    "capsule": (
        *PDF_HEADINGS["capsule"],
        "【主成分】:每膠囊中含有",
        "【成分】有效成分及含量:每膠囊中含有下列成分:",
    ),
    "mL": (
        *PDF_HEADINGS["mL"],
        "【成分】有效成分及含量eachmlcontains",
        "【成分】有效成分及含量:每ml中含有下列成分:",
        "【成分】eachmlcontains",
        "〔成份〕:eachmlcontains:",
    ),
}


def pdf_formula(
    permit: str,
    text: str,
    *,
    extended: bool = True,
    combination: bool = False,
    recheck: bool = False,
) -> tuple[Basis, dict[str, str]]:
    text = unicodedata.normalize("NFKC", text)
    clean = "".join(text.split())
    if set(re.findall(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]+號", clean)) != {permit}:
        raise ValueError("pdf_permit")
    first_page = text.split("\f")[0].casefold()
    # Never concatenate numbers split across words or columns into one strength.
    first = "".join(re.sub(r"(?<=\d)\s+(?=\d)", "?", first_page).split())
    headings = PDF_EXTENDED if extended else PDF_HEADINGS
    if combination:
        headings = {
            **headings,
            "g": ("【成分】每gm中含",),
            "capsule": (*headings["capsule"], "成分:eachcapsulecontains:"),
        }
        if permit == "衛署藥製字第030982號":
            headings["capsule"] = (
                *headings["capsule"],
                "【主成分】:eachcapsulesconatins:",
            )
        if permit == "衛署藥製字第018831號":
            headings["pack_1g"] = ("【主要成分】每包(1公克)中含有:",)
    if recheck:
        headings = {
            **headings,
            "capsule": (
                *headings["capsule"],
                "[成分]:每粒膠囊中含有:",
                "【成份】每粒膠囊中含",
                "【成分】:每粒膠囊內含",
            ),
            "mL": (*headings["mL"], "[成分]:每ml中含有:"),
            "tablet": (*headings["tablet"], "【成分】每錠含:"),
            "g": (*headings.get("g", ()), "【成分】每公克中含有:"),
        }
    matches = [
        (heading, basis)
        for basis, items in headings.items()
        for heading in items
        if heading in first
    ]
    if len(matches) != 1 or first.count(matches[0][0]) != 1:
        raise ValueError("pdf_heading")
    heading, basis = matches[0]
    section = first.split(heading)[1]
    if extended:
        section = section.removeprefix(permit)
    end = (
        r"其他成分\(賦形劑\)|【適應症】|【賦形劑】|【作用】|適應症:|賦形劑:|〔適應症〕"
    )
    if recheck:
        end += r"|\[賦形劑\]:|【劑型】"
    parts = re.split(end, section, maxsplit=1)
    if len(parts) != 2:
        raise ValueError("pdf_end")
    amounts = parse_amounts(parts[0], combination=combination)
    if basis == "pack_1g":
        # 018831 explicitly lists one gram per packet. The TFDA row uses the
        # alternative code CAFFEINE (ANHYDROUS), never unspecified caffeine.
        if "2820000450" not in amounts:
            raise ValueError("missing_anhydrous_caffeine")
        amounts["2820009450"] = amounts.pop("2820000450")
    return basis, amounts


# Page-one layout and headings were visually checked for these exact files.
CHECKED_PDFS = {
    "衛署藥製字第030982號": (
        "3e992e7e2da613ce33c4c6520e35e53a72de1155c55abe895fc932b9bdb5b749",
        "-raw",
    ),
    "衛署藥製字第018831號": (
        "e8fc911798bee0ce7475a540260e01fd41f8b10ed17310c9fab687ddf20db1c0",
        "-layout",
    ),
}


def extract_pdf(
    permit: str,
    payload: bytes,
    *,
    extended: bool = True,
    combination: bool = False,
    recheck: bool = False,
) -> tuple[Basis, dict[str, str]]:
    if not payload.startswith(b"%PDF-") or len(payload) > 10485760:
        raise ValueError("pdf_format")
    mode = "-raw" if recheck else "-layout"
    if combination and permit in CHECKED_PDFS:
        expected, mode = CHECKED_PDFS[permit]
        if sha256(payload).hexdigest() != expected:
            raise ValueError("pdf_layout_changed")
    result = subprocess.run(
        ["pdftotext", mode, "-enc", "UTF-8", "-", "-"],
        input=payload,
        capture_output=True,
        timeout=15,
        check=True,
    )
    if combination and not result.stdout.strip():
        raise ValueError("no_pdf_text")
    return pdf_formula(
        permit,
        result.stdout.decode(),
        extended=extended,
        combination=combination,
        recheck=recheck,
    )
