"""Replay a bounded TFDA HTML section in full. Do not use fuzzy drug names."""

import re
import subprocess
import unicodedata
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
ITEM = re.compile(
    r"("
    + "|".join(map(re.escape, sorted(NAMES, key=len, reverse=True)))
    + r")(?:[.…]{2,}|…|-{4,})?(\()?([0-9]{1,6}(?:\.[0-9]{1,6})?)(?:mg|毫克\(mg\))(?(2)\))"
)
PUNCT = str.maketrans("︰：（），", "::(),")


def extract_formula(
    permit: str, payload: bytes, *, variant: bool = False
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
    headers = [
        (h, b) for b, values in HEADERS.items() for h in values if body.startswith(h)
    ]
    if not headers:
        raise ValueError("no_explicit_basis")
    header, basis = max(headers, key=lambda x: len(x[0]))
    body = body[len(header) :].removesuffix("。")
    return basis, parse_amounts(
        body.removesuffix(".") if variant else body, variant=variant
    )


def parse_amounts(body: str, *, variant: bool = False) -> dict[str, str]:
    amounts = {}
    while body:
        item = ITEM.match(body)
        if not item:
            raise ValueError("unparsed_component")
        code = NAMES[item[1]]
        if code in amounts:
            raise ValueError("duplicate_component")
        amounts[code] = item[3]
        body = body[item.end() :]
        if len(body) > 1 and body[0] in "、,":
            body = body[1:]
    if not (1 if variant else 5) <= len(amounts) <= 6:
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
    permit: str, text: str, *, extended: bool = True
) -> tuple[Basis, dict[str, str]]:
    text = unicodedata.normalize("NFKC", text)
    clean = "".join(text.split())
    if set(re.findall(r"(?:衛[部署]|內衛)藥[製輸]字第[0-9]+號", clean)) != {permit}:
        raise ValueError("pdf_permit")
    first_page = text.split("\f")[0].casefold()
    # Never concatenate numbers split across words or columns into one strength.
    first = "".join(re.sub(r"(?<=\d)\s+(?=\d)", "?", first_page).split())
    matches = [
        (heading, basis)
        for basis, items in (PDF_EXTENDED if extended else PDF_HEADINGS).items()
        for heading in items
        if heading in first
    ]
    if len(matches) != 1 or first.count(matches[0][0]) != 1:
        raise ValueError("pdf_heading")
    heading, basis = matches[0]
    section = first.split(heading)[1]
    if extended:
        section = section.removeprefix(permit)
    parts = re.split(
        r"其他成分\(賦形劑\)|【適應症】|【賦形劑】|【作用】|適應症:|賦形劑:|〔適應症〕",
        section,
        maxsplit=1,
    )
    if len(parts) != 2:
        raise ValueError("pdf_end")
    return basis, parse_amounts(parts[0])


def extract_pdf(
    permit: str, payload: bytes, *, extended: bool = True
) -> tuple[Basis, dict[str, str]]:
    if not payload.startswith(b"%PDF-") or len(payload) > 10485760:
        raise ValueError("pdf_format")
    result = subprocess.run(
        ["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
        input=payload,
        capture_output=True,
        timeout=15,
        check=True,
    )
    return pdf_formula(permit, result.stdout.decode(), extended=extended)
