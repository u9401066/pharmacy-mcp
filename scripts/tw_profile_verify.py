"""Verify local openFDA/EMA/JAPIC/PubChem/TFDA material without retaining or emitting label text."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from subprocess import run

from pharmacy_mcp.domain.models.tw_experimental import (
    ExperimentalBinding,
    FormComparison,
    HumanMetabolism,
)
from pharmacy_mcp.domain.models.tw_profile import (
    ComponentRoleSource,
    SaltIdentity,
    SynonymSource,
    ThiamineNitrateIdentity,
)
from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles


def verify(source, payload):
    if isinstance(source, ComponentRoleSource):
        html = payload.decode("utf-8")
        rows = re.findall(
            r"<tr[^>]*>(.*?)</tr>"
            if source.id == "evea"
            else r"<table[^>]*>(.*?)</table>",
            html,
            re.S,
        )
        text = [" ".join(re.sub(r"<[^>]*>", " ", row).split()) for row in rows]
        expected = {
            "アリルイソプロピルアセチル尿素": ("60mg", "鎮静成分です。"),
            "ノスカピン": ("48mg", "せきをしずめます。"),
            "グアヤコールスルホン酸カリウム": ("240mg", "たんを切れやすくします。"),
        }
        dose, role = expected[source.term]
        if (
            sha256(payload).hexdigest() != source.sha256
            or sum(
                row.startswith(source.term + " ")
                and dose in row.split()
                and row.endswith(role)
                for row in text
            )
            != 1
        ):
            raise ValueError("Changed manufacturer component row")
        return "manufacturer_component_role"
    if isinstance(source, SynonymSource):
        records = json.loads(payload)["InformationList"]["Information"]
        if (
            source.version != "sha256:" + sha256(payload).hexdigest()
            or len(records) != 1
            or str(records[0]["CID"]) != source.id
            or not {source.salt_term or source.canonical, source.term}
            <= set(records[0]["Synonym"])
        ):
            raise ValueError("Changed or ambiguous PubChem synonym")
        return "synonym"
    if source.jurisdiction == "TW":
        from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

        page = _Anchors()
        html = payload.decode("utf-8-sig")
        page.feed(html)
        page.close()
        if (
            page.permits != [source.id]
            or sha256(payload).hexdigest() != source.sha256
            or ">10.1</td>" not in html
            or ">作用機轉</td>" not in html
        ):
            raise ValueError("Changed TFDA mechanism document")
        return "document"
    if source.jurisdiction in {"EU", "JP"}:
        if sha256(payload).hexdigest() != source.sha256:
            raise ValueError(f"{source.jurisdiction} document changed")
        return "document"
    records = json.loads(payload)["results"]
    if len(records) != 1 or (records[0]["id"], records[0]["version"]) != (
        source.id,
        source.version,
    ):
        raise ValueError("Different or ambiguous label version")
    item = records[0]
    if item["effective_time"] != source.effective_on.strftime("%Y%m%d"):
        raise ValueError("Label effective date changed")
    for field, expected in source.fields_sha256.items():
        value = json.dumps(
            item[field], ensure_ascii=False, separators=(",", ":")
        ).encode()
        if sha256(value).hexdigest() != expected:
            raise ValueError(f"Changed source field: {field}")
    return "fields"


def verify_nitrate(source, synonyms, components, moiety):
    for doc, raw in [
        (source, synonyms),
        (source.components, components),
        (source.moiety, moiety),
    ]:
        if doc.version != "sha256:" + sha256(raw).hexdigest():
            raise ValueError("Changed PubChem identity observation")
    (entry,) = json.loads(synonyms)["InformationList"]["Information"]
    if (
        str(entry["CID"]) != source.id
        or not {"THIAMINE MONONITRATE", "thiamine nitrate"} <= set(entry["Synonym"])
        or sorted(json.loads(components)["IdentifierList"]["CID"]) != [944, 1130]
        or json.loads(moiety)["IdentifierList"]["CID"] != [1130]
    ):
        raise ValueError("Unverified thiamine component")


def verify_salt(source, synonyms, components, moiety):
    source.verify_locators()
    for doc, raw in (
        (source, synonyms),
        (source.components, components),
        (source.moiety, moiety),
    ):
        if doc.version != "sha256:" + sha256(raw).hexdigest():
            raise ValueError("Changed salt observation")
    (entry,) = json.loads(synonyms)["InformationList"]["Information"]
    if (
        str(entry["CID"]) != source.id
        or source.term not in entry["Synonym"]
        or sorted(json.loads(components)["IdentifierList"]["CID"])
        != sorted([source.parent_cid, source.other_cid])
        or json.loads(moiety)["IdentifierList"]["CID"] != [source.parent_cid]
    ):
        raise ValueError("Unverified salt components")


def verify_discrepancy(permit, source, raw):
    if (
        not source.valid_link(permit)
        or sha256(raw).hexdigest() != source.document_sha256
    ):
        raise ValueError("Changed conflicting document")
    if source.section == "1.1":
        from tw_small_products import extract

        text = extract(permit, raw)
    else:
        result = run(
            ["pdftotext", "-f", "1", "-l", "1", "-", "-"],
            input=raw,
            check=True,
            capture_output=True,
            timeout=20,
        )
        page = "".join(result.stdout.decode().split())
        if (
            page.count(permit) != 1
            or page.count("成份：") != 1
            or page.count("賦形劑：") != 1
        ):
            raise ValueError("Unverified PDF locator")
        text = page.split("成份：")[1].split("賦形劑：")[0]
    if (
        text.count(source.labeled.replace(" ", "")) != 1
        or "DextromethorphanHCl" in text
    ):
        raise ValueError("Missing salt discrepancy")


def verify_repeats(folder, batch):
    from tw_small_products import extract

    for permit, common in batch.permits.items():
        for tag, digest in [
            ("prior", common.prior_sha256),
            ("current", common.document_sha256),
        ]:
            raw = (folder / f"{permit}-{tag}.html").read_bytes()
            active = extract(permit, raw).removeprefix("有效成分及含量")
            if (
                sha256(raw).hexdigest() != digest
                or sha256(active.encode()).hexdigest() != common.section_sha256
                or not re.fullmatch(
                    r"(?:每錠中含有：(?:有效成分及含量⇒)?Acetaminophen500\.0毫克\(mg\)。|Eachtabletcontains：Acetaminophen…+500mg)",
                    active,
                )
            ):
                raise ValueError("Changed active tablet section")
        # Image-only panels were transcribed at the pinned locator. A new file
        # cannot inherit those observations, even if it carries the same URL.
        box = (folder / f"{permit}-pack.pdf").read_bytes()
        if (
            not box.startswith(b"%PDF-")
            or sha256(box).hexdigest() != common.package_sha256
        ):
            raise ValueError("Changed package panels")
        print(permit, "shared tablet strength")


def verify_shared_liquids(folder, batch):
    from tw_small_products import extract

    for permit, common in batch.permits.items():
        for tag, digest in [
            ("prior", common.prior_sha256),
            ("current", common.document_sha256),
        ]:
            raw = (folder / f"{permit}-{tag}.html").read_bytes()
            active = extract(permit, raw)
            if (
                sha256(raw).hexdigest() != digest
                or sha256(active.encode()).hexdigest() != common.section_sha256
            ):
                raise ValueError("Changed active liquid section")
        # Image panels must be read again on any change, even at the same URL.
        for i, panel in enumerate(common.boxes):
            box = (folder / f"{permit}-pack-{i}.pdf").read_bytes()
            if (
                not box.startswith(b"%PDF-")
                or sha256(box).hexdigest() != panel.document_sha256
            ):
                raise ValueError("Changed flavor panel")
        print(permit, "shared per mL strengths", len(common.boxes), "panels")


def verify_solution(folder, permit, unit, raw):
    from unicodedata import normalize

    from tw_formulation_html import visible
    from tw_insert_history import pair
    from tw_small_products import extract

    iv = unit.basis == "concentrate_ml"
    marker = "體外試驗證實itraconazole會干擾黴菌細胞麥角醇之合成"

    def fields(body):
        html = body.decode("utf-8-sig")
        active = extract(permit, body)
        text = visible(html)
        (section,) = re.findall(r"10\.1作用機轉(.*?)10\.3臨床前", text)
        if (
            not re.match(r"目前尚無資訊。?10\.2藥效藥理特性", section)
            or section.count(marker) != 1
            or text.split("中文品名")[1].split("英文品名")[0]
            != "".join(unit.source.title.split())
            or html.count('data-label="成分代碼"') != 1
            or "主成分0812203500ITRACONAZOLE10.000000MG" not in text
            or not (
                active.startswith("有效成分及含量每毫升的濃縮液含itraconazole10毫克。")
                and "每毫升的混合液含itraconazole3.33毫克。" in active
                if iv
                else re.fullmatch(
                    r"有效成分及含量Eachmlcontains：Itraconazole…+10mg", active
                )
            )
        ):
            raise ValueError("Changed solution, prescription or pharmacodynamics")
        return active, section

    expected = fields(raw)
    history = unit.history
    pages = []
    previous = unit.source.observed_at
    for tag, (digest, observed) in zip(
        ("first", "again"), unit.rechecks.items(), strict=True
    ):
        prefix = f"solution-{tag}-{permit[-7:-1]}-"
        html = (folder / (prefix + "0.html")).read_bytes()
        pdf = (folder / (prefix + "h0.pdf")).read_bytes()
        if (
            previous >= observed
            or sha256(html).hexdigest() != digest
            or fields(html) != expected
            or not pdf.startswith(b"%PDF-")
            or sha256(pdf).hexdigest() != history.document_sha256
            or history.repeat_sha256 != history.document_sha256
        ):
            raise ValueError("Changed solution capture")
        previous = observed
        pages.append(html)
    if not previous < history.observed_at < history.rechecked_at or pair(
        permit, *pages
    )["links"] != [{"url": history.url, "filename": history.locator.split()[0]}]:
        raise ValueError("Changed solution history")
    paper = run(
        ["pdftotext", "-layout", "-", "-"],
        input=pdf,
        capture_output=True,
        check=True,
        timeout=20,
    ).stdout.decode()
    sheets = ["".join(normalize("NFKC", s).split()) for s in paper.split("\f")]
    front = sheets[0]
    if (
        permit not in front
        or marker not in sheets[8 if iv else 0]
        or not (
            "宜克黴落靜脈注射液" in front
            and "每毫升的濃縮液含itraconazole10毫克" in front
            and "每毫升的混合液含itraconazole3.33毫克" in front
            if iv
            else "速克黴內服液劑" in front
            and re.search("Eachmlcontains:Itraconazole-+10mg", front)
        )
        or unit.unit_mg != "10"
        or unit.mixed_mg_per_ml != ("3.33" if iv else None)
    ):
        raise ValueError("Changed solution PDF")
    print(
        permit, unit.basis, "three HTML captures and historical PDF, section 10.2 only"
    )


def verify_product_units(folder, book):
    from unicodedata import normalize

    from tw_formulation_html import visible
    from tw_small_products import extract

    def norm(text):
        return normalize("NFKC", text).casefold().replace("®", "")

    for permit, unit in book.units.items():
        raw = (folder / f"{permit}.html").read_bytes()
        verify(unit.source, raw)
        active = norm(extract(permit, raw))
        html = raw.decode("utf-8-sig")
        text = visible(html)
        if (
            text.split("中文品名")[1].split("英文品名")[0]
            != "".join(unit.source.title.split())
            or html.count('data-label="成分名稱"') != 1
            or f'data-label="成分名稱">{unit.ingredient.upper()}</td>' not in html
        ):
            raise ValueError("Changed product or ingredient")
        mechanism = norm(text).split("10.1作用機轉")
        if len(mechanism) != 2:
            raise ValueError("Missing mechanism")
        if unit.source.section == "10.2":
            verify_solution(folder, permit, unit, raw)
            continue
        if unit.ingredient == "voriconazole":
            amount = unit.unit_mg
            if "遠黴" in unit.source.title:
                noun = "每錠" if unit.basis == "tablet" else "每小瓶"
                statement = re.escape(norm(unit.source.title) + ":" + permit)
                ok = (
                    len(
                        re.findall(
                            statement + rf":?{noun}中含:voriconazole[.]+{amount}mg",
                            active,
                        )
                    )
                    == 1
                )
            elif unit.basis == "vial":
                ok = "每一小瓶輸注溶液用凍晶粉末中含有200毫克的voriconazole" in active
            else:
                section = active.split("輸注溶液用凍晶粉末")[0]
                doses = re.findall(r"([0-9]+)毫克", section)
                ok = (
                    "膜衣錠含有" in section
                    and "的voriconazole" in section
                    and doses in (["50", "200"], ["200"])
                    and amount in doses
                )
            ok = ok and re.search(
                r"抑制黴菌中由細胞色素p-?450所媒介的14α-l[ae]nosterol去甲基化作用,這是黴菌麥角脂醇之生物合成的必要步驟",
                mechanism[1].split("10.2")[0],
            )
        elif unit.ingredient == "rivaroxaban":
            amounts = re.findall(
                r"含有?:?rivaroxaban[.]*(\d+(?:\.\d+)?)(?:mg|毫克)", active
            )
            ok = (
                amounts.count(unit.unit_mg) == 1
                and (unit.unit_mg + "毫克") in norm(unit.source.title)
                and mechanism[1].startswith(
                    "rivaroxaban為口服生體可用率之高選擇性直接凝血因子xa抑制劑"
                )
            )
            if "字第" in active:
                ok = (
                    ok
                    and f"({permit}):每一顆膜衣錠含rivaroxaban{unit.unit_mg}毫克"
                    in active
                )
        else:
            ok = (
                active.count("itraconazole") == 1
                and re.search(r"每[一顆]膠囊含有?:?itraconazole[.]*100mg", active)
                and mechanism[1].startswith(
                    "體外研究證實itraconazole會阻礙真菌細胞麥角脂醇的合成"
                )
            )
        if not ok:
            raise ValueError(f"Review active section and target for {permit}")
    for permit, stop in book.unit_stops.items():
        for index, doc in enumerate(stop.documents):
            pdf = stop.reason in {"different_permit", "unresolved_version"}
            raw = (
                folder / (f"{permit}-{index}.pdf" if pdf else f"{permit}.html")
            ).read_bytes()
            if sha256(raw).hexdigest() != doc.document_sha256:
                raise ValueError("Changed document at stopped permit")
            if stop.reason == "unresolved_version":
                page = run(
                    ["pdftotext", "-f", "1", "-l", "1", "-layout", "-", "-"],
                    input=raw,
                    capture_output=True,
                    check=True,
                ).stdout.decode()
                compact = "".join(norm(page).split())
                if (
                    permit not in compact
                    or "提克黴凍晶靜脈注射劑200毫克" not in compact
                ):
                    raise ValueError("Changed PDF permit or product")
            elif stop.reason == "vial_amount_difference":
                active = norm(extract(permit, raw))
                text = norm(visible(raw.decode("utf-8-sig")))
                if (
                    "voriconazole211.300000mg" not in text
                    or "每一小瓶輸注溶液用凍晶粉末中含有200毫克的voriconazole"
                    not in active
                ):
                    raise ValueError("Changed vial amounts")
            elif pdf:
                if not raw.startswith(b"%PDF-") or (index == 0) == (
                    doc.printed_permit == permit
                ):
                    raise ValueError("Review PDF permit")
            elif "itraconazole" not in norm(
                extract(permit, raw)
            ) or "10.1作用機轉目前尚無資訊" not in visible(raw.decode("utf-8-sig")):
                raise ValueError("Review previously unavailable mechanism")
    print("Product units", len(book.units), "stops", len(book.unit_stops))


def verify_reviews(folder, batch):
    from tw_formulation_html import visible
    from tw_small_products import extract

    for permit, item in batch.permits.items():
        for doc in item.documents:
            html = doc.section_sha256 is not None
            raw = (
                folder
                / ("product-" + doc.document_sha256 + (".html" if html else ".pdf"))
            ).read_bytes()
            if sha256(raw).hexdigest() != doc.document_sha256 or (
                not html and not raw.startswith(b"%PDF-")
            ):
                raise ValueError("Changed product source")
            if not html:
                continue
            active = extract(doc.permit, raw)
            if sha256(active.encode()).hexdigest() != doc.section_sha256:
                raise ValueError("Changed section 1.1")
            if item.dl_hcl:
                amount = item.mg_by_code["1212001810"]
                if not re.search(
                    r"dl-MethylephedrineHydrochloride-*" + re.escape(amount) + "mg",
                    active,
                ):
                    raise ValueError("Missing explicit dl strength")
            if doc.shell_sha256:
                text = visible(raw.decode())
                shell = text.split("1.2賦形劑")[1].split("1.3劑型")[0]
                if sha256(shell.encode()).hexdigest() != doc.shell_sha256 or any(
                    k not in shell for k in item.shells
                ):
                    raise ValueError("Changed section 1.2")
        print(permit, len(item.documents), "observations", item.stop or "scoped dl")


def verify_common_actives(item, active, raw):
    """Check the shared panel and the independent flavor list without assigning numbers."""
    from tw_formulation_html import visible

    if item.shared.flavor_boxes:
        header = "有效成分及含量EachCapsuleContains：有效成分及含量："
        terms = {
            "2808800110": "CodeinePhosphate",
            "1212001813": "DL-MethylephedrineHydrochloride",
            "2808000100": "Acetaminophen",
            "0400000810": "ChlorpheniramineMaleate",
            "4800001420": "Guaifenesin",
        }
        flavors = item.shared.marks
    else:
        header = "有效成分及含量每錠含(EachTabletcontains):"
        terms = {"2808000100": "Acetaminophen", "2820009450": "CaffeineAnhydrous"}
        flavors = sorted(["原味", "蘋果", "鳳梨"])
    expected = header + "".join(
        f"{name}|{item.mg_by_code[code]}mg" for code, name in terms.items()
    )
    html = visible(raw.decode("utf-8-sig"))
    section = html.split("1.2其他成分(賦形劑)")
    if (
        set(terms) != item.mg_by_code.keys()
        or re.sub(r"[.]{2,}|…+", "|", active) != expected
        or len(section) != 2
        or "2用途" not in section[1]
        or sorted(re.findall(r"([一-龥]+)：", section[1].split("2用途")[0])) != flavors
    ):
        raise ValueError("Changed common actives or excipient groups")


def verify_name_context(item, read):
    refs = item.name_context
    if not refs:
        return
    if "Neusilin" in refs:
        raw = read(refs["Neusilin"], "html")
        if (
            b"Its chemical name is magnesium aluminometasilicate or magnesium aluminosilicate."
            not in raw
            or sorted(item.box_mg.values()) != ["33.33"] * 2 + ["33.334"] * 5
        ):
            raise ValueError("Changed manufacturer's description or package strengths")
        return
    versions = (
        {"4162LZ0N4O": "6"}
        if item.code == "2824000210"
        else {"3G6A5W338E": "141", "9T65I06326": "30"}
    )
    for unii, version in versions.items():
        source = refs[unii + "-names"]
        record = json.loads(read(refs[unii], "json"))
        names = {e["name"].strip().upper() for e in json.loads(read(source, "json"))}
        if (
            record["approvalID"] != unii
            or record["version"] != version
            or record["_names"]["url"] != source.url
            or len(names) == 0
            or {"CAFFEINE DEHYDRATED", "CAFFEINE DEHYDRATE", "BEZOAR BOVIS"} & names
            or unii == "4162LZ0N4O"
            and not {"BEZOAR", "CALCULUS BOVIS"} <= names
        ):
            raise ValueError("Recheck GSRS terms and material scope")


def verify_packages(folder, batch):
    from tw_small_products import extract

    def read(source, suffix):
        raw = (folder / f"panel-{source.document_sha256}.{suffix}").read_bytes()
        if sha256(raw).hexdigest() != source.document_sha256:
            raise ValueError("Changed package evidence")
        return raw

    for permit, item in batch.permits.items():
        verify_name_context(item, read)
        for doc in item.documents:
            if doc.section_sha256:
                raw = read(doc, "html")
                active = extract(permit, raw)
                if item.shared:
                    verify_common_actives(item, active, raw)
                if item.basis == "six_tablets_per_day":
                    terms = {
                        "2808000100": "Acetaminophen",
                        "0400000810": "ChlorpheniramineMaleate",
                        "4800003320": "TipepidineHibenzate",
                        "1212001813": "dl-MethylephedrineHydrochloride",
                        "2820000450": "AnhydrousCaffeine",
                        "8810100800": "ThiamineDisulfide",
                        "8810200400": "Riboflavin",
                        "2824000210": "BezoarBovis",
                    }
                    expected = (
                        "有效成分及含量1日量(6錠中)有效成分含量有效成分含量"
                        + "".join(
                            f"{term}{item.mg_by_code[code]}mg"
                            for code, term in terms.items()
                        )
                    )
                    if active != expected:
                        raise ValueError(
                            "Changed daily basis or ingredient declarations"
                        )
                if cap := item.microcaps:
                    from tw_formulation_html import visible

                    html = visible(raw.decode("utf-8-sig"))
                    expected = (
                        f"有效成分及含量有效成分及含量：每公克含：Acetaminophen(Microcaps){cap.description}|"
                        f"{cap.preparation_mg}mg(equivalenttoAcetaminophen{cap.active_mg}mg，"
                        f"{cap.excipient}{cap.excipient_mg}mg)Acetaminophen|{cap.separate_active_mg}mg"
                    )
                    if (
                        re.sub(r"…+", "|", active) != expected
                        or f"小兒普挪痛顆粒{cap.label_mg_per_g}毫克/公克" not in html
                        or f"PANATOLGRANULE{cap.label_mg_per_g}MG/G" not in html
                    ):
                        raise ValueError(
                            "Changed preparation or declared product strength"
                        )
                if eq := item.declared_equivalent:
                    term = f"Caffeineanhydrous{eq.registered_mg}mg(eq.toCaffeine{eq.equivalent_mg}mg)"
                    if active.count(term) != 1:
                        raise ValueError("Changed registered or equivalent mass")
                if item.basis == "pack":
                    from tw_formulation_followup import NAMES
                    from tw_formulation_html import parse_line, visible

                    html = visible(raw.decode("utf-8-sig"))
                    header = "有效成分及含量每包含："
                    if (
                        not active.startswith(header)
                        or html.count("5公克") != 2
                        or html.count("6包裝6~200包鋁箔袋盒裝（每包5公克）。7儲存方式")
                        != 1
                        or html.count("包裝(每包5公克)6~200包鋁箔袋盒裝") != 1
                    ):
                        raise ValueError("Changed package mass")
                    terms = [
                        (NAMES[term.lower()], amount)
                        for term, amount in parse_line(active[len(header) :])
                    ]
                    if len(terms) != 6 or dict(terms) != item.mg_by_code:
                        raise ValueError("Changed per-pack contents")
                if sha256(active.encode()).hexdigest() != doc.section_sha256:
                    raise ValueError("Changed extract section")
            elif not read(doc, "pdf").startswith(b"%PDF-"):
                raise ValueError("Invalid TFDA panel")
        if ref := item.equivalent_names:
            (entry,) = json.loads(read(ref, "json"))["InformationList"]["Information"]
            if str(entry["CID"]) != ref.cid or not set(ref.terms) <= set(
                entry["Synonym"]
            ):
                raise ValueError("Changed ether terms")
        print(
            permit,
            len(item.documents),
            "documents",
            item.stop or item.basis,
        )
    if not hasattr(batch, "alias_check"):
        return
    check = batch.alias_check
    query = json.loads(read(check.query, "json"))
    names = json.loads(read(check.names, "json"))
    terms = {n["name"].upper() for n in names}
    if (
        query.get("total") != check.total
        or query.get("content") != []
        or query.get("query") != "q=" + check.term
        or check.term in terms
        or "TIPEPIDINE CITRATE" not in terms
    ):
        raise ValueError("Review registry result")


def verify_nested_insert(folder, permit, mixture):
    from tw_formulation_html import visible
    from tw_small_products import extract

    versions = {
        "prior": mixture.prior_sha256,
        "first": mixture.documents[0].document_sha256,
        "again": mixture.recheck_sha256,
    }
    for tag, digest in versions.items():
        name = permit if tag == "prior" else f"{permit[-7:-1]}-0.html"
        body = (folder / f"nested-{tag}-{name}").read_bytes()
        active = extract(permit, body)
        page = visible(body.decode("utf-8-sig"))
        if (
            sha256(body).hexdigest() != digest
            or sha256(active.encode()).hexdigest() != mixture.section_sha256
            or sha256(page.encode()).hexdigest() != mixture.visible_sha256
            or "中文品名" + mixture.title not in page
            or page.count(
                "主成分" + mixture.parent_code + "KAKKONTOOEXTRACT500.000000MG"
            )
            != 1
            or len(re.findall(r"主成分[0-9]{10}", page)) != 13
        ):
            raise ValueError("Changed nested insert or registry")
        quantities = mixture.per_sachet_mg
        herbs = "、".join(
            x.local_name
            + str(x.per_sachet_g if quantities else x.three_sachets_g)
            + "g"
            for x in mixture.inputs.values()
        )
        names = {
            "2808000100": "Acetaminophen",
            "2808600900": "Ethenzamide",
            "0400000810": "ChlorpheniramineMaleate",
            "4800002400": "Noscapine",
            "4800003320": "TipepidineHibenzate",
            "2820000450": "CaffeineAnhydrous" if quantities else "AnhydrousCaffeine",
            mixture.parent_code: "KakkontoExtract(" + herbs + ")",
        }
        heading = (
            "每1包(1.1g)中：有效成分每包1日量3包"
            if quantities
            else "一日量3包(每包1.1g)中：有效成分含量"
        )
        if heading not in active or any(
            active.count(
                names[code]
                + (quantities[code] + "mg" if quantities else "")
                + mg
                + "mg"
            )
            != 1
            for code, mg in mixture.three_sachets_mg.items()
        ):
            raise ValueError("Changed nested extract basis or label amounts")


def verify_scan(folder, study, hit, article):
    html = (folder / f"{study.pmcid}.html").read_text(encoding="utf-8")
    canonical = f"https://pmc.ncbi.nlm.nih.gov/articles/{study.pmcid}/"
    if (
        hit["retrieval"]["tier"] != "exact"
        or hit["pmc"] != study.pmcid
        or article["pmc_id"] != study.pmcid
        or article["abstract"]
        or hit["abstract_snippet"]
        or article["pages"] != "220-3"
        or f'<meta name="citation_pmid" content="{study.pmid}">' not in html
        or f'<link rel="canonical" href="{canonical}">' not in html
        or f'<meta name="citation_title" content="{study.title.rstrip(".")}">'
        not in html
    ):
        raise ValueError("Mismatched scanned article")
    links = re.findall(r'<img class="graphic" src="([^"]+)"[^>]*?alt="([0-9]+)"', html)
    if links != [(page.url, str(page.page)) for page in study.pages]:
        raise ValueError("Mismatched page order or source")
    for page in study.pages:
        image = (folder / f"{study.pmcid}-{page.page}.png").read_bytes()
        if (
            not image.startswith(b"\x89PNG\r\n\x1a\n")
            or sha256(image).hexdigest() != page.sha256
        ):
            raise ValueError("Mismatched scan fingerprint")


def verify_studies(folder, evidence, group, indices):
    raw = json.loads((folder / f"{group}-details.json").read_bytes())
    if raw["tool"] != "fetch_article_details" or raw["pmids_requested"] != [
        s.pmid for s in evidence.studies
    ]:
        raise ValueError(f"Missing {group} details")
    searches = []
    for i, query in enumerate(evidence.searches):
        result = json.loads((folder / f"{group}-search-{i}.json").read_bytes())
        status = result["search_status"]
        if (
            result["tool"] != "unified_search"
            or result["analysis"]["original_query"] != query
            or status["state"] != "completed"
            or status["failed_sources"]
            or "pubmed" not in status["successful_sources"]
        ):
            raise ValueError(f"Missing {group} search")
        searches.append(result["articles"])
    for i, s, a in zip(indices, evidence.studies, raw["articles"], strict=True):
        (hit,) = [item for item in searches[i] if item["pmid"] == s.pmid]
        if (
            hit.get("retrieval", {}).get("broadened")
            or (group == "glucose" and hit["retrieval"]["tier"] != "exact")
            or "Journal Article" not in a["publication_types"]
            or any(
                getattr(s, k) != a[k] or str(hit[k]) != a[k]
                for k in ("pmid", "title", "year")
            )
            or hit["doi"] != a["doi"]
            or s.doi != (a["doi"] or None)
        ):
            raise ValueError(f"Review {group} study " + s.pmid)
        if s.scope == "scanned_pages":
            verify_scan(folder, s, hit, a)
        elif (
            not a["abstract"].strip()
            or sha256(a["abstract"].encode()).hexdigest() != s.abstract_sha256
        ):
            raise ValueError(f"Review {group} study " + s.pmid)
        print(s.pmid, group, s.scope)


def verify_pet(folder, pet):
    raw = json.loads((folder / "caffeine-pet.json").read_bytes())
    if raw["tool"] != "fetch_article_details" or not pet.bound():
        raise ValueError("Missing PET details")
    for i, (s, a) in enumerate(zip(pet.studies, raw["articles"], strict=True)):
        search = json.loads((folder / f"caffeine-search-{i}.json").read_bytes())
        if (
            search["tool"] != "unified_search"
            or search["analysis"]["original_query"] != s.search
            or search["search_status"]["state"] != "completed"
            or search["search_status"]["failed_sources"]
            or not any(
                h["pmid"] == s.pmid
                and h["retrieval"]["tier"] == "exact"
                and h["title"] == s.title
                for h in search["articles"]
            )
            or any(getattr(s, k) != a[k] for k in ("pmid", "doi", "title", "year"))
            or sha256(a["abstract"].encode()).hexdigest() != s.abstract_sha256
        ):
            raise ValueError("Review PET study")
        print(s.pmid, s.receptor, s.tracer, s.exposure)


def verify_borneol(folder, permit, check):
    from tw_small_products import extract

    for i, ref in enumerate(check.registry):
        raw = (folder / f"borneol-{i}.json").read_bytes()
        (item,) = json.loads(raw)["PropertyTable"]["Properties"]
        if (
            sha256(raw).hexdigest() != ref.document_sha256
            or item["CID"] != ref.cid
            or item["InChIKey"] != ref.inchikey
        ):
            raise ValueError("Review borneol name lookup")
    for i, d in enumerate(check.documents):
        html = not i and check.section_sha256
        versions = {
            "first": d.document_sha256,
            "again": check.recheck_sha256 if html else d.document_sha256,
        }
        if html:
            versions["prior"] = check.prior_sha256
        for tag, digest in versions.items():
            suffix = "html" if html else "pdf"
            body = (folder / f"borneol-{tag}-{permit[-7:-1]}-{i}.{suffix}").read_bytes()
            if sha256(body).hexdigest() != digest or (
                not html and not body.startswith(b"%PDF-")
            ):
                raise ValueError("Changed powder evidence")
            if html:
                active = extract(permit, body)
                if sha256(active.encode()).hexdigest() != check.section_sha256 or any(
                    name.replace(" ", "") + mg + "mg"
                    not in re.sub(r"\.{2,}", "", active)
                    for name, mg in check.label_mg.items()
                ):
                    raise ValueError("Changed powder section")
    print(permit, check.stop)


def verify_capsule(folder, check):
    for i, doc in enumerate(check.documents):
        first = (folder / f"001343-{i}.pdf").read_bytes()
        repeat = (folder / f"again-001343-{i}.pdf").read_bytes()
        if first != repeat or sha256(first).hexdigest() != doc.document_sha256:
            raise ValueError("Changed Supermon PDF")
        if i:
            continue
        text = run(
            ["pdftotext", "-layout", "-", "-"],
            input=first,
            capture_output=True,
            check=True,
        ).stdout.decode()
        section = text.split("Each Capsule Contains:")[1].split("賦形劑")[0]
        rows = [
            re.sub(r"[.\s…]+", "", line)
            for line in section.splitlines()
            if line.strip()
        ]
        if "衛署藥製字第001343號" not in "".join(text.split()) or rows != [
            "Methyltestosterone20mg",
            "ThiamineHydrochloride20mg",
            "Riboflavin2mg",
            "PyridoxineHydrochloride2mg",
            "Nicotinamide20mg",
            "Cyanocobalamin10mcg",
            "DL-Methionine200mg",
            "Caffeine30mg",
            "Taurine50mg",
        ]:
            raise ValueError("Check Supermon quantities and units")
    print("Supermon", len(rows), "components")


def verify_panel(folder, permit, check):
    from tw_formulation_html import visible

    for key, docs in [("", check.documents), ("att-", check.attachments)]:
        for i, doc in enumerate(docs):
            html = not key and i == 0 and check.prior_sha256
            suffix = "html" if html else "pdf"
            versions = {
                "first": doc.document_sha256,
                "again": check.recheck_sha256 if html else doc.document_sha256,
            }
            if html:
                versions["prior"] = check.prior_sha256
            for tag, digest in versions.items():
                body = (
                    folder / f"panel-{tag}-{permit[-7:-1]}-{key}{i}.{suffix}"
                ).read_bytes()
                if sha256(body).hexdigest() != digest or (
                    not html and not body.startswith(b"%PDF-")
                ):
                    raise ValueError(f"Changed panel for {permit}")
                if html:
                    raw = body.decode()
                    text = visible(raw)
                    if (
                        sha256(text.encode()).hexdigest() != check.visible_sha256
                        or "Eachpack(1.5g)contains:" not in text
                        or any(
                            d.url.removeprefix("https://mcp.fda.gov.tw") not in raw
                            for d in check.attachments
                        )
                        or any(
                            f"{r.printed_name.replace(' ', '')}{float(r.printed_mg):.1f}mg"
                            not in text
                            for r in check.panels
                        )
                    ):
                        raise ValueError("Changed pack panel or linked attachments")
    for ref in check.registry:
        payload = (
            folder / ("panel-" + ref.query.replace(" ", "-") + ".json")
        ).read_bytes()
        if sha256(payload).hexdigest() != ref.document_sha256:
            raise ValueError("Changed compound record")
        obj = json.loads(payload)
        if ref.cid is None:
            if obj["Fault"]["Code"] != "PUGREST.NotFound":
                raise ValueError("Changed spelling lookup")
        else:
            (record,) = obj["InformationList"]["Information"]
            if record["CID"] != ref.cid or not set(ref.terms) <= set(record["Synonym"]):
                raise ValueError("Changed registry terms")
    print(permit, len(check.panels), "panel rows")


def verify_editions(folder, permit, check):
    from tw_formulation_html import visible

    for i, doc in enumerate(check.documents):
        name = f"{permit[-7:-1]}-{i}"
        if i == 0 and check.prior_sha256:
            for filename, expected in [
                (permit, check.prior_sha256),
                (f"first-{name}.html", doc.document_sha256),
                (f"again-{name}.html", check.recheck_sha256),
            ]:
                raw = (folder / ("edition-" + filename)).read_bytes()
                text = visible(raw.decode())
                label = text.split("有效成分及含量", 1)[1].split("1.2其他成分", 1)[0]
                if (
                    sha256(raw).hexdigest() != expected
                    or sha256(text.encode()).hexdigest() != check.visible_sha256
                    or "4400001311LYSOZYMEHYDROCHLORIDE15.000000(Potency)MG" not in text
                    or "lysozyme" in label.casefold()
                    or label.count("mg") != 5
                    or any(
                        k.replace(" ", "") + v + "mg"
                        not in re.sub(r"\.{2,}", "", label)
                        for k, v in check.printings[0].amounts.items()
                    )
                ):
                    raise ValueError(
                        "Changed Viken active list or detailed prescription"
                    )
            continue
        for tag in ("first", "again"):
            body = (folder / f"edition-{tag}-{name}.pdf").read_bytes()
            if (
                not body.startswith(b"%PDF-")
                or sha256(body).hexdigest() != doc.document_sha256
            ):
                raise ValueError(f"Changed printing {name}")
        if name in {"003971-0", "003971-2", "003343-0", "028346-0"}:
            text = "".join(
                run(
                    ["pdftotext", "-layout", "-", "-"],
                    input=body,
                    capture_output=True,
                    check=True,
                )
                .stdout.decode()
                .split()
            )
            words = {
                "003971-0": ["Bucetin30mg", "Caffeine5mg"],
                "003971-2": ["MagnesiumTrisilicate100mg", "CaffeineAnhydrous5mg"],
                "003343-0": ["PulvisRadixPolygalae", "3.125mg"],
                "028346-0": ["MethylHesperidine", "10mg"],
            }[name]
            if not all(word in text for word in words):
                raise ValueError("Recheck printed ingredients " + name)
    print(permit, len(check.documents), "printings")


def verify_printing_set(folder, permit, check):
    from pharmacy_mcp.domain.models.tw_mixture import SharedPanels

    shared = isinstance(check, SharedPanels)
    prefix = "shared-panel" if shared else "multi"
    for i, doc in enumerate(check.documents):
        name = f"{permit[-7:-1]}-{i}"
        for tag in ("first", "again"):
            body = (folder / f"{prefix}-{tag}-{name}.pdf").read_bytes()
            if (
                not body.startswith(b"%PDF-")
                or sha256(body).hexdigest() != doc.document_sha256
            ):
                raise ValueError("Changed printing " + name)
        if shared:
            if doc.role != "insert" or i == (
                2 if check.stop == "unclear_strength" else 1
            ):
                continue  # image-only panels, including one insert
        elif not (check.flavors or check.glucuronic_acid):
            continue  # scans are bound by hash and page locator
        text = run(
            ["pdftotext", "-raw", "-", "-"], input=body, capture_output=True, check=True
        ).stdout.decode()
        text = re.sub(r"[\s…]+|\.{2,}", "", text).lower()
        if shared:
            patterns = ["每ml", "acetaminophen10mg", r"chlorpheniraminemaleate0\.083mg"]
            if check.stop == "single_flavor_only":
                patterns = [
                    "香檳口味",
                    "eachmlcontains",
                    r"acetaminophen11\.67mg",
                    r"caffeineanhydrous1\.33mg",
                    r"chlorpheniraminemaleate0\.13mg",
                    r"dl-methylephedrinehydrochloride0\.67mg",
                ]
            elif permit == "衛署藥製字第048647號":
                patterns = [
                    "每ml",
                    "acetaminophen10mg",
                    "potassiumguaiacolsulfonate3mg",
                    r"caffeineanhydrous1\.65mg",
                    "香檳味",
                    "玉桂味",
                ]
            elif i in check.unclear_indices:
                patterns.extend(
                    [
                        "potassiumguaiacolsulfonate3mg",
                        r"caffeineanhydrous\.2mg",
                        "人蔘味",
                        "香檳味",
                    ]
                )
            else:
                patterns.extend(
                    [
                        r"carbetapentanecitrate0\.333mg",
                        r"dl-methylephedrinehcl0\.333mg",
                        r"caffeineanhydrous0\.833mg",
                        "草莓味",
                        "草莓橘子味",
                    ]
                )
        elif check.flavors:
            # Some inserts repeat each text fragment four times.
            patterns = [
                check.flavors[i] + "口味",
                "每ml",
                r"acetaminophen(?:15)+mg",
                r"chlorpheniraminemale(?:ate)+(?:0\.1)+mg",
                r"caffeineanhydrous(?:1\.67)+mg",
                r"cassialiquidextract(?:0\.01)+ml",
            ]
        else:
            patterns = [
                "每膠囊",
                "ginsengpowder350mg",
                "methyltestosterone10mg",
                "vitaminb120mg",
                "vitaminb25mg",
                "vitaminb63mg",
                "caffeine30mg",
            ]
            if check.glucuronic_acid[i] == "excipient":
                patterns.extend(["賦形劑】glucuronicacid、", "實驗室檢驗確認"])
            else:
                patterns.extend(["glucuronicacid100mg", "男性更年期障礙"])
        if permit not in text or not all(re.search(p, text) for p in patterns):
            raise ValueError("Changed ingredient role or strength " + name)
    print(permit, len(check.documents), "multi-insert")


def verify_tannate(folder, permit, check):
    from defusedxml import ElementTree

    def paired(first, again):
        body = (folder / ("tannate-" + first)).read_bytes()
        if body != (folder / ("tannate-" + again)).read_bytes():
            raise ValueError("Changed repeat capture " + first)
        return body

    for i, d in enumerate(check.documents):
        suffix = f"-{permit[-7:-1]}-{i}.pdf"
        body = paired("first" + suffix, "again" + suffix)
        if (
            not body.startswith(b"%PDF-")
            or sha256(body).hexdigest() != d.document_sha256
        ):
            raise ValueError("Changed granule document " + permit)
        if not i and check.box_number == "19401":
            text = run(
                ["pdftotext", "-raw", "-", "-"],
                input=body,
                capture_output=True,
                check=True,
            ).stdout.decode()
            text = re.sub(r"[\s….]", "", text).lower()
            if not all(
                word in text
                for word in (
                    permit,
                    "eachgmcontains",
                    "acetaminophen100mg",
                    "diphenhydraminetannate8mg",
                    "hesperidin4mg",
                    "caffeineanhydrous10mg",
                )
            ):
                raise ValueError("Recheck granule ingredient list")
    if check.stop:
        print(permit, check.stop)
        return
    for key, name in [
        ("OPI52249ZG", "tannate"),
        ("E750O06Y6O", "hesperidin"),
        ("relationships", "relationships"),
    ]:
        ref = check.gsrs[key]
        raw = paired(
            name + ("1" if key == "relationships" else "") + ".json", name + "2.json"
        )
        if sha256(raw).hexdigest() != ref.document_sha256:
            raise ValueError("Changed GSRS record " + key)
        row = json.loads(raw)
        if key == "relationships":
            if not any(
                r["type"] == "ACTIVE MOIETY"
                and r["relatedSubstance"]["approvalID"] == "8GTS82S83M"
                and r["relatedSubstance"]["refPname"] == "Diphenhydramine"
                for r in row
            ):
                raise ValueError("Missing salt relationship")
        elif (
            row["approvalID"] != key
            or row["version"] != ref.version
            or row["status"] != "approved"
            or row["_name"].lower()
            != ("hesperidin" if key == "E750O06Y6O" else "diphenhydramine tannate")
            or (
                key == "OPI52249ZG"
                and row["_relationships"]["url"] != check.gsrs["relationships"].url
            )
        ):
            raise ValueError("Changed GSRS identity " + key)
    (article,) = ElementTree.fromstring(paired("study.xml", "study2.xml")).findall(
        "PubmedArticle"
    )
    study = check.hesperidin_study
    abstract = "\n".join(
        "".join(node.itertext()) for node in article.findall(".//AbstractText")
    )
    if (
        study.pmid != article.findtext(".//PMID")
        or study.doi != article.findtext('.//ArticleId[@IdType="doi"]')
        or study.year != article.findtext(".//PubDate/Year")
        or study.title != article.findtext(".//ArticleTitle")
        or study.abstract_sha256 != sha256(abstract.encode()).hexdigest()
    ):
        raise ValueError("Changed hesperidin study")
    print(permit, "GSRS and PMID", study.pmid)


def verify_declaration(folder, permit, check):
    import csv

    from pharmacy_mcp.infrastructure.storage.tw_graph import _csv_file

    for digest, expected in check.rhizome_name_rows.items():
        path = folder / f"panel62-{digest}.csv"
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Changed rhizome name export")
        with _csv_file(path) as source:
            rows = [
                i
                for i, r in enumerate(csv.DictReader(source), 1)
                if r["成分代碼"] == "9200024910"
                and r["成分名稱"] == "CNIDIUM RHIZOMA(CNIDII RHIZOMA)"
            ]
        if rows != expected:
            raise ValueError("Changed registered material name")
    for i, doc in enumerate(check.documents):
        suffix = f"-{permit[-7:-1]}-{i}.pdf"
        body = (folder / ("panel62-first" + suffix)).read_bytes()
        if (
            not body.startswith(b"%PDF-")
            or sha256(body).hexdigest() != doc.document_sha256
            or body != (folder / ("panel62-again" + suffix)).read_bytes()
        ):
            raise ValueError("Changed permit document " + permit)
        # Only the two text inserts can be independently checked here. Scans
        # require visual review whenever the pinned document changes.
        if i or check.stop not in (None, "foreign_permit"):
            continue
        text = run(
            ["pdftotext", "-layout", "-", "-"],
            input=body,
            capture_output=True,
            check=True,
        ).stdout.decode()
        text = re.sub(r"[\s…]", "", text).lower()
        if check.stop:
            if "衛署成製字第014756號" not in text or permit in text:
                raise ValueError("Recheck foreign permit")
        else:
            panel = text.partition("eachmlcontains:")[2].partition("【賦形劑】")[0]
            if permit not in text or panel != "".join(
                line.printed.lower().replace(" ", "") + line.mg + "mg"
                for line in check.printed_mg_per_ml.values()
            ):
                raise ValueError("Recheck per-mL declaration")
    print(permit, check.stop or "declared per mL")


def pdf_payload(raw):
    # Compare only after checking BOTH original file hashes.
    raw = re.sub(rb"/ModDate\(D:\d{14}\+08'00'\)", b"/ModDate()", raw, count=1)
    return re.sub(rb"(/ID\[<[A-F0-9]{32}>)<[A-F0-9]{32}>\]", rb"\1<>]", raw, count=1)


def verify_capsules(folder, book):
    from tw_formulation_html import visible
    from tw_insert_history import pair
    from tw_small_products import extract

    for permit, review in book.capsule_variants.items():
        docs = review.documents

        def read(doc, ext):
            bodies = []
            for digest in (doc.document_sha256, doc.repeat_sha256):
                body = (folder / f"capsule-{digest}.{ext}").read_bytes()
                if (
                    sha256(body).hexdigest() != digest
                    or doc.observed_at >= doc.rechecked_at
                ):
                    raise ValueError("Changed capsule source")
                bodies.append(body)
            if ext == "pdf" and (
                bodies[0] != bodies[1] or not bodies[0].startswith(b"%PDF-")
            ):
                raise ValueError("Unstable capsule PDF")
            return bodies

        if pair(permit, *read(docs[0], "html"))["links"] != [
            {"url": d.url, "filename": f}
            for d, f in zip(docs[1:5], review.history_files, strict=True)
        ]:
            raise ValueError("Changed shell history")
        panels = []
        for doc in docs[:3]:
            for body in read(doc, "html"):
                active = extract(permit, body)
                shell = (
                    visible(body.decode())
                    .split("1.2其他成分(賦形劑)")[1]
                    .split("2用途(適應症)")[0]
                )
                if (
                    sha256(active.encode()).hexdigest() != review.active_sha256
                    or sha256(shell.encode()).hexdigest() != review.excipients_sha256
                    or not all(
                        name in shell for name in ("大豐膠囊", "廣得利膠囊", "Gelatin")
                    )
                ):
                    raise ValueError("Changed capsule panel")
                panels.append(active)
        for doc in docs[3:5]:
            raw = read(doc, "pdf")[0]
            text = run(
                ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
                input=raw,
                capture_output=True,
                check=True,
                timeout=20,
            ).stdout.decode()
            compact = "".join(text.split())
            if permit not in compact or "Gelatin" not in compact:
                raise ValueError("Unverified printed shell")
            panels.append(compact)
        terms = (
            "Acetaminophen(Paracetamol)",
            "Ethenzamide(Ethoxybenzamide)",
            "CodeinePhosphate",
            "ChlorpheniramineMaleate",
            "DL-MethylephedrineHCl",
            "CaffeineAnhydrous",
        )
        for panel in panels:
            if "每粒膠囊中含有" not in panel or not all(
                term + mg + "mg" in re.sub(r"\.{2,}", "", panel)
                for term, mg in zip(terms, review.mg_by_code.values(), strict=True)
            ):
                raise ValueError("Missing per capsule amount")
        for body in read(docs[5], "html"):
            active = extract(review.shell_permit, body)
            if (
                sha256(active.encode()).hexdigest() != review.shell_active_sha256
                or "Gelatin" + review.empty_shell_gelatin_mg + "mg"
                not in active.replace("…", "")
            ):
                raise ValueError("Empty capsule mismatch")
        for doc in docs[6:]:
            read(doc, "pdf")
        print(permit, len(docs), "capsule sources")


def verify_registered_salt(folder, book):
    from tw_insert_history import paper_links
    from tw_small_products import extract

    panel = book.registered_salt
    if not panel:
        return

    def read(name, expected):
        raw = (folder / ("b6-" + name)).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("Changed registered salt source " + name)
        return raw

    permit = panel.permit
    (stop,) = [
        b.stops[permit] for b in book.combinations if permit in getattr(b, "stops", {})
    ]
    active = extract(permit, read("prev.html", stop.document_sha256))
    page, paper, box = panel.documents
    terms = [
        "Methyltestosterone",
        "ThiamineHydrochloride",
        "Riboflavin",
        "VitminB6(HCL)",
        "Nicotinamide",
        "Caffeine",
    ]
    expected = [
        term + amount + "mg"
        for term, amount in zip(terms, panel.printed_mg.values(), strict=True)
    ]
    for tag, field in (("first", "document_sha256"), ("again", "repeat_sha256")):
        for reference in [*panel.documents, *panel.references.values()]:
            if reference.observed_at >= reference.rechecked_at:
                raise ValueError("Invalid registered salt timestamp")
        reg, names, pub = (
            json.loads(read(f"{tag}-{k}.json", panel.references[k].document_sha256))
            for k in (panel.matched_unii, "names-" + panel.matched_unii, "6019")
        )
        (item,) = pub["InformationList"]["Information"]
        if (
            reg["approvalID"] != panel.matched_unii
            or reg["status"] != "approved"
            or reg["deprecated"]
            or reg["_names"]["url"]
            != panel.references["names-" + panel.matched_unii].url
            or reg["version"] != panel.references[panel.matched_unii].version
            or not {"PYRIDOXINE HYDROCHLORIDE", "VITAMIN B6 HYDROCHLORIDE"}
            <= {x["name"] for x in names if not x["deprecated"]}
            or item["CID"] != 6019
            or not {panel.matched_unii, "Vitamin B6 (hydrochloride)", "Pyridoxine HCl"}
            <= set(item["Synonym"])
        ):
            raise ValueError("Review B6 salt identity")
        html = read(tag + "-003159-0.html", getattr(page, field))
        pdf = read(tag + "-003159-p0.pdf", getattr(paper, field))
        pack = read(tag + "-003159-1.pdf", getattr(box, field))
        text = run(
            ["pdftotext", "-layout", "-", "-"],
            input=pdf,
            capture_output=True,
            check=True,
        ).stdout.decode()
        first, second, *_ = text.split("\f")

        def compact(s):
            return re.sub(r"\.{2,}", "", "".join(s.split()))

        (upload,) = paper_links(permit, html)
        (row,) = [r for r in html.decode().split("</tr>") if f">{panel.code}</td>" in r]
        if (
            extract(permit, html) != active
            or f">{panel.registered_name}</td>" not in row
            or ">2.000000</td>" not in row
            or ">MG</td>" not in row
            or paper.url != upload["url"]
            or panel.paper_uploaded != upload["uploaded"]
            or not pack.startswith(b"%PDF")
            or paper.document_sha256 != paper.repeat_sha256
            or box.document_sha256 != box.repeat_sha256
            or permit not in compact(first)
            or "5.Vitamin B6" not in second
            or any(
                term not in compact(first) or term not in compact(active)
                for term in expected
            )
        ):
            raise ValueError("Review B6 insert, prescription and print")
    print(permit, "registered salt name only")


def verify_maleate(folder, book):
    from tw_small_products import extract

    salt = book.maleate

    def checked(name, h):
        data = (folder / ("stereo-" + name)).read_bytes()
        if sha256(data).hexdigest() != h:
            raise ValueError("Changed salt evidence " + name)
        return data

    sources = {}
    for key, ref in salt.references.items():
        if ref.observed_at >= ref.rechecked_at:
            raise ValueError("Review salt observation times")
        for tag in ("first", "again"):
            sources[key] = json.loads(checked(f"{tag}-{key}.json", ref.document_sha256))
    for unii, cid, stereo, activity, term in (
        (
            salt.matched_unii,
            "5281068",
            "RACEMIC",
            "( + / - )",
            "dl-Chlorpheniramine maleate",
        ),
        (
            salt.excluded_unii,
            "5281070",
            "ABSOLUTE",
            "( + )",
            "d-Chlorpheniramine maleate",
        ),
    ):
        record = sources[unii]
        (item,) = sources[cid]["InformationList"]["Information"]
        names = item["Synonym"]
        if (
            record["approvalID"] != unii
            or record["version"] != salt.references[unii].version
            or record["deprecated"]
            or record["status"] != "approved"
            or record["structure"]["stereochemistry"] != stereo
            or record["structure"]["opticalActivity"] != activity
            or str(item["CID"]) != cid
            or not {unii, term, record["_name"]}.issubset(names)
        ):
            raise ValueError("Changed maleate stereochemistry")
    for permit, panel in salt.products.items():
        stem = permit[-7:-1]
        prior = next(
            b.stops[permit]
            for b in book.combinations
            if permit in getattr(b, "stops", {})
        )
        for i, doc in enumerate(panel.documents):
            html = "/exportpdf/" in doc.url
            filename = f"{stem}-{i}." + ("html" if html else "pdf")
            first = checked("first-" + filename, doc.document_sha256)
            again = checked("again-" + filename, doc.repeat_sha256)
            if doc.observed_at >= doc.rechecked_at:
                raise ValueError("Review panel times")
            if html:
                earlier = checked("prev-" + filename, prior.document_sha256)
                for body in (first, again, earlier):
                    section = extract(permit, body)
                    if (
                        sha256(section.encode()).hexdigest() != panel.section_sha256
                        or panel.printed_name.replace(" ", "") not in section
                    ):
                        raise ValueError("Changed electronic salt panel")
            else:
                if not all(b.startswith(b"%PDF-") for b in (first, again)):
                    raise ValueError("Expected printed salt source")
                if i == 0 and doc.document_sha256 != prior.document_sha256:
                    raise ValueError("Changed printed insert")
                if not panel.stop and pdf_payload(first) != pdf_payload(again):
                    raise ValueError("Review changed package")
                for batch in book.package_batches():
                    if permit in batch.permits:
                        (old,) = (
                            d
                            for d in batch.permits[permit].documents
                            if d.url == doc.url
                        )
                        raw = (folder / f"panel-{old.document_sha256}.pdf").read_bytes()
                        if sha256(
                            raw
                        ).hexdigest() != old.document_sha256 or pdf_payload(
                            first
                        ) != pdf_payload(raw):
                            raise ValueError("Prior package changed")
        print(permit, panel.stop or "maleate names")


def verify_maker(folder, permit, panel):
    import csv
    import io
    import zipfile

    for db, number, digest, line in [
        (
            "r4",
            36,
            "d2c9a9e17e7efc539f8e355a387841ad6e972a19c735438641b47294f6c0c1af",
            56031,
        ),
        ("r4", 37, list(panel.signatures)[0], 19935),
        ("r12", 37, list(panel.signatures)[1], 18826),
    ]:
        path = folder / f"maker-{db}-{number}.zip"
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Changed manufacturer export")
        with zipfile.ZipFile(path) as z, z.open(f"{number}_2.csv") as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
            hits = [
                (i, row["製造商名稱"])
                for i, row in enumerate(rows, 1)
                if row["許可證字號"] == permit
            ]
            if hits != [(line, "旭能醫藥生技股份有限公司")]:
                raise ValueError("Changed registered manufacturer")


def verify_unit_conflict(permit, panel, pages, pdf):
    from decimal import Decimal

    from tw_insert_history import pair
    from tw_small_products import extract

    history = panel.documents[1]
    if pair(permit, *pages)["links"] != [
        {"url": history.url, "filename": history.locator.split()[0]}
    ]:
        raise ValueError("Changed historical link")
    names = [
        "Acetaminophen",
        "Chlorpheniraminemaleate",
        "Caffeineanhydrous",
        "Dextromethorphanhydrobromide",
        "ThiamineHydrochloride",
        "DL-Methylephedrinehydrochloride",
        "Riboflavin",
        "PotassiumGuaiacolsulfonate",
    ]
    amounts = {key: Decimal(value) for key, value in panel.printed_mg.items()}
    expected = list(zip(names, panel.printed_mg.values(), strict=True))

    def ingredients(text):
        return re.findall(r"([A-Za-z-]+)\.{2,}([0-9.]+)mg", text)

    for raw in pages:
        html = raw.decode("utf-8-sig")
        active = extract(permit, raw)
        rows = [
            re.findall(r'<td data-label="[^"]+">([^<]*)</td>', r)
            for r in re.findall(r"<tr>(.*?)</tr>", html, re.S)
            if 'data-label="成分代碼"' in r
        ]
        if (
            "好安感冒維他命膠囊" not in html
            or html.count("<td>EACH CAPSULE CONTAINS:</td>") != 1
            or sha256(active.encode()).hexdigest()
            != "eb5f504bcef165ecae3ae4148e656d6a0571747d32c918fafdfd1683a04184f0"
            or ingredients(active) != expected
            or len(rows) != 8
            or {
                k: Decimal(value)
                for role, k, _, value, _, unit in rows
                if role == "主成分" and unit == "MG"
            }
            != amounts
        ):
            raise ValueError("Changed capsule composition")
    text = run(
        ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
        input=pdf,
        capture_output=True,
        check=True,
    ).stdout.decode()
    text = "".join(text.split())
    if (
        permit not in text
        or "感冒維他命膠囊" not in text
        or "【成分】每錠含" not in text
        or ingredients(text.split("其他成分")[0]) != expected
    ):
        raise ValueError("Changed historical unit or composition")


def verify_comparisons(folder, book):
    from tw_small_products import extract

    for permit, panel in (book.comparisons | book.payment_checks).items():
        payment = panel.payment
        salt = payment and permit in book.comparisons
        conflict = panel.stop == "historical_unit_conflict"
        pages = []
        if panel.stop == "manufacturer_conflict":
            verify_maker(folder, permit, panel)
        for i, doc in enumerate(panel.documents):
            extension = "html" if salt or (conflict and i == 0) else "pdf"
            if doc.observed_at >= doc.rechecked_at:
                raise ValueError("Invalid comparison capture order")
            for tag, expected in (
                ("first", doc.document_sha256),
                ("again", doc.repeat_sha256),
            ):
                body = (
                    folder / f"imprint-{tag}-{permit[-7:-1]}-{i}.{extension}"
                ).read_bytes()
                if sha256(body).hexdigest() != expected:
                    raise ValueError("Changed comparison source")
                if conflict and i == 0:
                    pages.append(body)
                elif salt:
                    section = extract(permit, body)
                    if sha256(
                        section.encode()
                    ).hexdigest() != payment.section_sha256 or not re.search(
                        r"DextromethorphanHydrobromide…+10mg", section
                    ):
                        raise ValueError("Changed printed salt")
                elif (
                    not body.startswith(b"%PDF-")
                    or doc.document_sha256 != doc.repeat_sha256
                ):
                    raise ValueError("Changed comparison PDF")
                elif conflict and tag == "again":
                    verify_unit_conflict(permit, panel, pages, body)
        if payment:
            verify_payment(folder, payment, salt)


def verify_payment(folder, payment, salt=False):
    import csv

    path = folder / "payment.csv"
    if sha256(path.read_bytes()).hexdigest() != payment.document_sha256:
        raise ValueError("Changed NHI payment file")
    periods = []
    with path.open(encoding="utf-8-sig", newline="") as src:
        for i, row in enumerate(csv.DictReader(src), 2):
            if row["藥品代號"] != payment.code:
                continue
            if (
                row["藥品中文名稱"] != ("為您好感冒膠囊" if salt else payment.title)
                or row["藥品英文名稱"]
                != ("GOOD FOR YOU ANTI-COLD CAPSULES" if salt else payment.english)
                or row["藥品代碼超連結"]
                != "https://lmspiq.fda.gov.tw/web/DRPIQ/DRPIQ1000Result?licId="
                + payment.link_id
                or (
                    row["成分"].split("+").count(payment.payment_component) != 1
                    if salt
                    else row["成分"].split("+") != payment.components
                )
            ):
                raise ValueError("Changed payment identity or component")
            periods.append((i, row["有效起日"].strip(), row["有效迄日"].strip()))
    if periods != payment.periods:
        raise ValueError("Changed payment periods")


def grouped_rows(html):
    """Only an isolated prescription heading followed by one complete active table."""
    from html import unescape

    start = 'data_popup="popup-element">'
    end = 'data-popup_close="popup-element"'
    if html.count(start) != 1 or html.count(end) != 1:
        raise ValueError("Ambiguous prescription section")
    block, sep, _ = html.split(start)[1].partition(end)
    tables = re.findall(r'<table class="table">(.*?)</table>', block, re.S)
    if (
        not sep
        or len(tables) != 2
        or block.count("<table") != 2
        or re.search(r"<(?:script|style|img|svg|iframe)\b|rowspan|colspan", block, re.I)
        or "".join(tables[0].split())
        != '<thead><tr><thscope="col">處方標示</th><td>Eachcapsulecontains：</td></tr></thead>'
    ):
        raise ValueError("Ambiguous prescription heading")
    cols = ["成分類別", "成分代碼", "成分名稱", "含量描述", "含量", "單位"]
    header, sep, body = tables[1].partition("<tbody>")
    if not sep or re.findall(r'<th scope="col">([^<]+)</th>', header) != cols:
        raise ValueError("Changed prescription columns")
    rows = {}
    for tr in re.findall(r"<tr>(.*?)</tr>", body, re.S):
        cells = re.findall(r'<td data-label="([^"]+)">([^<]*)</td>', tr)
        if [k for k, _ in cells] != cols or tr.count("<td") != 6:
            raise ValueError("Missing prescription cells")
        kind, code, name, value, description, unit = [unescape(v) for _, v in cells]
        if (
            kind != "主成分"
            or code in rows
            or description
            or unit != "MG"
            or not re.fullmatch(r"[0-9]+\.[0-9]{6}", value)
        ):
            raise ValueError("Ambiguous prescription row")
        rows[code] = (name, value)
    if len(rows) != 8 or body.count("<tr") != 8 or body.count("<td") != 48:
        raise ValueError("Incomplete prescription group")
    return rows, sha256(block.encode()).hexdigest()


def verify_grouped_prescription(folder, book):
    from decimal import Decimal

    from tw_insert_history import pair
    from tw_small_products import extract

    group = book.grouped_prescription
    if not group:
        return
    permit = group.permit
    (package,) = [
        b.permits[permit] for b in book.package_batches() if permit in b.permits
    ]
    page, *boxes = group.documents
    (paper,) = group.history

    def read(doc, name):
        raw = []
        for tag, digest in (
            ("first", doc.document_sha256),
            ("again", doc.repeat_sha256),
        ):
            data = (folder / f"group-{tag}-049170-{name}").read_bytes()
            if (
                sha256(data).hexdigest() != digest
                or doc.observed_at >= doc.rechecked_at
            ):
                raise ValueError("Changed capsule group source")
            raw.append(data)
        if name.endswith(".pdf") and (
            raw[0] != raw[1] or not raw[0].startswith(b"%PDF-")
        ):
            raise ValueError("Recheck packaging or historical insert")
        return raw

    pages = read(page, "0.html")
    if pair(permit, *pages)["links"] != [
        {"url": paper.url, "filename": paper.filename}
    ]:
        raise ValueError("Changed capsule history")
    read(paper, "h0.pdf")
    for i, (doc, old) in enumerate(zip(boxes, package.documents[2:], strict=True), 1):
        if (doc.url, doc.document_sha256) != (old.url, old.document_sha256):
            raise ValueError("Unbound packaging observation")
        read(doc, f"{i}.pdf")
    for old in package.documents[:2]:
        raw = (folder / f"panel-{old.document_sha256}.html").read_bytes()
        if sha256(raw).hexdigest() != old.document_sha256 or old.url != page.url:
            raise ValueError("Changed capsule baseline")
        pages.append(raw)
    expected = {
        code: (name, format(Decimal(group.printed_mg[code]), ".6f"))
        for code, name in group.names.items()
    }
    printed = {
        "2808000100": "Acetaminophen",
        "0400000810": "ChlorpheniramineMaleate",
        "4800001010": "Dextromethorphanhydrobromide",
        "1212001813": "dl-Methylephedrinehydrochloride",
        "4800002800": "PotassiumGuaiacolSulfonate",
        "2820000450": "CaffeineAnhydrous",
        "8810101000": "ThiamineNitrate",
        "8810200400": "Riboflavin",
    }
    for raw in pages:
        active = extract(permit, raw)
        line = "有效成分及含量每膠囊含：" + "".join(
            name + group.printed_mg[code] + "mg" for code, name in printed.items()
        )
        if (
            sha256(active.encode()).hexdigest() != group.section_sha256
            or re.sub(r"\.{2,}", "", active) != line
            or grouped_rows(raw.decode("utf-8-sig")) != (expected, group.detail_sha256)
        ):
            raise ValueError("Changed capsule table, basis or amounts")
    print("049170: 4 pages, 8 active rows, 5 packaging files and one historical insert")


def verify_prescription(folder, book):
    from decimal import Decimal

    from tw_formulation_html import parse_line, sections
    from tw_insert_history import pair

    rx = book.prescription
    if not rx:
        return
    verify_payment(folder, rx.payment)
    permit = rx.permit
    page, box = rx.documents
    previous, paper = rx.history
    (stop,) = [
        b.stops[permit] for b in book.combinations if permit in getattr(b, "stops", {})
    ]
    old = (folder / "rx-prev-017299.html").read_bytes()
    if sha256(old).hexdigest() != stop.document_sha256:
        raise ValueError("Changed prescription baseline")

    def read(doc, name):
        raws = []
        for tag, expected in (
            ("first", doc.document_sha256),
            ("again", doc.repeat_sha256),
        ):
            raw = (folder / f"rx-{tag}-017299-{name}").read_bytes()
            if (
                doc.observed_at >= doc.rechecked_at
                or sha256(raw).hexdigest() != expected
            ):
                raise ValueError("Changed prescription source " + name)
            raws.append(raw)
        if name.endswith(".pdf") and not all(b.startswith(b"%PDF-") for b in raws):
            raise ValueError("Expected prescription PDF")
        if name == "h1.pdf" and raws[0] != raws[1]:
            raise ValueError("Inconsistent prescription PDF")
        return raws

    pages = read(page, "0.html")
    if pair(permit, *pages)["links"] != [
        {"url": x.url, "filename": x.filename} for x in rx.history
    ]:
        raise ValueError("Changed prescription history")

    def package_payload(raw):
        # The stamped package repeats its second PDF identifier in both
        # literal and hexadecimal form. Preserve the permanent ID and body.
        (token,) = re.findall(rb"\)\(((?:[A-F0-9]{2}-){5}[A-F0-9])\)\]/W\[1 3 2\]", raw)
        ident = token.hex().upper().encode()
        if raw.count(ident) != 2 or raw.count(token) != 1:
            raise ValueError("Unexpected stamp identifiers")
        data = raw.replace(ident, b"").replace(token, b"")
        return re.sub(rb"/ModDate\(D:\d{14}\+08'00'\)", b"/ModDate()", data, count=1)

    def render(raw):
        return run(
            ["pdftoppm", "-scale-to", "1800", "-"],
            input=raw,
            capture_output=True,
            check=True,
        ).stdout

    first, second = read(box, "1.pdf")
    if (
        package_payload(first) != package_payload(second)
        or not (pixels := render(first))
        or pixels != render(second)
    ):
        raise ValueError("Changed package content")
    pdf, _ = read(paper, "h1.pdf")
    text = run(
        ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
        input=pdf,
        capture_output=True,
        check=True,
    ).stdout.decode()
    text = "".join(text.split())
    names = [
        "Acetaminophen",
        "CaffeineAnhydrous",
        "Ethoxybenzamide",
        rx.pdf_text.replace(" ", ""),
        "ChlorpheniramineMaleate",
    ]
    amounts = [
        rx.printed_mg[k]
        for k in ("2808000100", "2820000450", "2808600900", rx.code, "0400000810")
    ]
    if (
        permit not in text
        or "KMC1.2" not in text
        or parse_line(text.split("EachCapsuleContains：")[1].split("其他成分")[0])
        != list(zip(names, amounts, strict=True))
    ):
        raise ValueError("Changed historical composition")
    names[3] = rx.insert_text.replace(" ", "")
    for raw in [old, *pages, *read(previous, "h0.html")]:
        html = raw.decode("utf-8-sig")
        active = (
            sections(permit, raw)[0]
            .split("EachCapsuleContains:")[1]
            .split("其他成分")[0]
        )
        if (
            parse_line(active) != list(zip(names, amounts, strict=True))
            or html.count("<td>EACH CAPSULE CONTAINS:</td>") != 1
        ):
            raise ValueError("Changed electronic composition")
        rows = [
            re.findall(r'<td data-label="[^"]+">([^<]*)</td>', r)
            for r in re.findall(r"<tr>(.*?)</tr>", html, re.S)
            if 'data-label="成分代碼"' in r
        ]
        if rows != [
            [
                "主成分",
                code,
                term,
                f"{Decimal(rx.printed_mg[code]):.6f}",
                rx.printed_mg[code],
                "MG",
            ]
            for code, term in rx.names.items()
        ]:
            raise ValueError("Changed prescription rows")
    print(permit, "verified five registered ingredients, printed discrepancy retained")


def verify_imprints(folder, book):
    import csv
    import io
    import zipfile

    panels = book.imprints | book.basis_checks
    for permit, check in panels.items():
        for i, doc in enumerate(check.documents):
            if permit in book.basis_checks and (
                doc.document_sha256 != doc.repeat_sha256
                or doc.observed_at >= doc.rechecked_at
            ):
                raise ValueError("Review unit observations")
            for tag, h in (
                ("first", doc.document_sha256),
                ("again", doc.repeat_sha256),
            ):
                b = (folder / f"imprint-{tag}-{permit[-7:-1]}-{i}.pdf").read_bytes()
                if not b.startswith(b"%PDF-") or sha256(b).hexdigest() != h:
                    raise ValueError("Changed permit imprint " + permit)
    # r4 lacks manufacturer edges, so replay against both pinned raw exports.
    exports = {h for check in panels.values() for h in check.manufacturer_rows}
    for h in exports:
        path = folder / f"imprint-{h}.zip"
        if sha256(path.read_bytes()).hexdigest() != h:
            raise ValueError("Changed TFDA 37 source")
        with zipfile.ZipFile(path) as z:
            (name,) = z.namelist()
            seen = set()
            with io.TextIOWrapper(z.open(name), encoding="utf-8-sig") as src:
                for index, row in enumerate(csv.DictReader(src), 2):
                    permit = row["許可證字號"]
                    if permit not in panels:
                        continue
                    check = panels[permit]
                    if (
                        permit in seen
                        or check.manufacturer_rows[h] != index
                        or row["製造商名稱"] != check.registered_manufacturer
                        or row["劑型"] != check.form
                        or row["中文品名"] != check.title
                        or (
                            permit == "衛署藥製字第020125號"
                            and sorted(row["包裝"].split(";;"))
                            != sorted(["罐裝", "瓶裝"])
                        )
                        or (
                            permit == "衛署藥製字第049524號"
                            and row["包裝"] != "PTP 鋁箔盒裝"
                        )
                    ):
                        raise ValueError("Changed TFDA 37 imprint " + permit)
                    seen.add(permit)
            if seen != panels.keys():
                raise ValueError("Missing permit imprint")


def product_listing(payload: bytes, name: str, permit: str) -> dict[str, str]:
    """Check both rendered layouts on this catalog without executing page scripts."""
    import html

    page = payload.decode("utf-8")
    if re.findall(r"<h1>([^<]+)</h1>", page) != [name] or re.findall(
        r'href="https://mcp\.fda\.gov\.tw/im_detail_1/([^"]+)"', page
    ) != [permit]:
        raise ValueError("Unexpected catalog identity")
    panels = re.findall(r"<p>每ml含：</p>\s*<ul>(.*?)</ul>", page, re.S)
    if len(panels) != 2 or panels[0] != panels[1]:
        raise ValueError("Catalog layouts disagree")
    results = {}
    for line in panels[0].strip().splitlines():
        row = re.fullmatch(r"<li>([^<]+?) ([0-9]+(?:\.[0-9]+)?) mg</li>", line.strip())
        if not row or html.unescape(row[1]) in results:
            raise ValueError("Missing or duplicate catalog term")
        results[html.unescape(row[1])] = row[2]
    if not results:
        raise ValueError("Empty catalog panel")
    return results


def verify_flavors(folder, book):
    from html import unescape

    from tw_insert_history import pair

    for permit, check in book.flavor_evidence.items():
        pages = []
        history = []
        for doc in check.documents:
            for obs in doc.observations:
                source = folder / f"flavor-{obs.sha256}.{doc.format}"
                raw = source.read_bytes()
                if sha256(raw).hexdigest() != obs.sha256:
                    raise ValueError("Changed flavor source")
                if doc.format == "html":
                    pages.append(raw)
                    text = unescape(re.sub("<[^>]*>", "", raw.decode()))
                else:
                    if not raw.startswith(b"%PDF-"):
                        raise ValueError("Expected PDF")
                    # Box images and draft text are manually transcribed, bound by digest.
                    if doc.role == "box" or doc.draft:
                        continue
                    text = run(
                        ["pdftotext", "-layout", str(source), "-"],
                        check=True,
                        capture_output=True,
                    ).stdout.decode()
                compact = "".join(text.split())
                if permit not in compact or (
                    doc.flavor and doc.flavor + "口味" not in compact
                ):
                    raise ValueError("Changed permit or flavor")
                if check.insert_markers_by_flavor:
                    left, right = compact.split("當歸口味：", 1)[1].split(
                        "柑橘口味：", 1
                    )
                    if "DL-MethylephedrineHCI" not in compact or any(
                        name.replace(" ", "") not in panel
                        for flavor, panel in (("當歸", left), ("柑橘", right))
                        for name in check.insert_markers_by_flavor[flavor]
                    ):
                        raise ValueError("Changed salt or excipient panel")
            if doc.role == "history":
                history.append(doc.url)
        if pages and any(
            [link["url"] for link in pair(permit, *pages[i : i + 2])["links"]]
            != history
            for i in range(0, len(pages), 2)
        ):
            raise ValueError("Changed insert history")


def verify_spelling(folder, book):
    from tw_insert_history import pair
    from tw_small_products import extract

    for permit, check in book.spellings.items():
        if page := getattr(check, "web_page", None):
            for tag in ("first", "again"):
                source = (
                    folder / f"spelling-{tag}-{permit[-7:-1]}-web.html"
                ).read_bytes()
                if (
                    page.permit != permit
                    or sha256(source).hexdigest() != page.document_sha256
                    or product_listing(source, page.name, permit) != page.listed_mg
                ):
                    raise ValueError("Changed manufacturer listing")

        def read(doc, suffix, permit=permit, check=check):
            captures = []
            for tag, digest in (
                ("first", doc.document_sha256),
                ("again", doc.repeat_sha256),
            ):
                raw = (folder / f"spelling-{tag}-{permit[-7:-1]}-{suffix}").read_bytes()
                if (
                    sha256(raw).hexdigest() != digest
                    or doc.observed_at >= doc.rechecked_at
                ):
                    raise ValueError("Changed spelling source " + suffix)
                captures.append(raw)
            first, second = captures
            if suffix.endswith(".html"):
                for body in captures:
                    active = extract(permit, body)
                    if (
                        sha256(active.encode()).hexdigest() != check.section_sha256
                        or check.insert_text.replace(" ", "") not in active
                    ):
                        raise ValueError("Changed spelling panel")
            elif not first.startswith(b"%PDF-") or first != second:
                raise ValueError("Changed printed source")
            return first, second

        for i, doc in enumerate(check.documents):
            if i == 0 and check.section_sha256:
                first, second = read(doc, "0.html")
                if pair(permit, first, second)["links"] != [
                    {"url": d.url, "filename": d.filename} for d in check.history
                ]:
                    raise ValueError("Changed history list")
            else:
                first, _ = read(doc, f"{i}.pdf")
                if i == 0:
                    content = run(
                        ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
                        input=first,
                        capture_output=True,
                        check=True,
                    ).stdout.decode()
                    if check.insert_text.replace(" ", "") not in re.sub(
                        r"\s", "", content
                    ):
                        raise ValueError("Missing spelling in original insert")
        j = 0
        for doc in check.history:
            if doc.filename:
                read(doc, f"h{j}.pdf")
                j += 1
            else:
                read(doc, "prev.html")
        print(
            permit, check.stop or "printed name", len(check.history), "historical links"
        )


def verify_citrate(folder, book):
    from tw_formulation_html import sections
    from tw_material_names import material_names

    check = book.citrate
    evidence = material_names(
        folder / "historical-refresh-36.csv",
        folder / "historical-refresh-43.csv",
        {int(k): v.model_dump() for k, v in check.name_exports.items()},
        {check.material_code},
    )[check.material_code]
    if (
        evidence["status"] != "multiple_names"
        or evidence["withheld"]
        or evidence["records"] != [r.model_dump() for r in check.material_records]
        or {r.registered_name for r in check.material_records}
        != {"TIPEPIDINE CITRATE (ASTRAZAN)"}
    ):
        raise ValueError("Changed historical citrate names")

    def pair(name, first, again):
        captures = []
        for tag, digest in (("first", first), ("again", again)):
            body = (folder / f"citrate-{tag}-{name}").read_bytes()
            if sha256(body).hexdigest() != digest:
                raise ValueError("Changed citrate source " + name)
            captures.append(body)
        return captures

    identity = check.identity
    entry, ref = identity.registry
    raw = json.loads(pair("salt.json", entry.document_sha256, entry.document_sha256)[0])
    links = json.loads(pair("rel.json", ref.document_sha256, ref.document_sha256)[0])
    if (
        raw["status"] != "approved"
        or raw["approvalID"] != identity.salt_unii
        or raw["version"] != entry.version
        or raw["_name"] != identity.salt
        or raw["_relationships"]["url"] != ref.url
        or [
            (
                link["relatedSubstance"]["approvalID"],
                link["relatedSubstance"]["refPname"],
            )
            for link in links
            if link["type"] == "ACTIVE MOIETY"
        ]
        != [(identity.moiety_unii, identity.moiety)]
    ):
        raise ValueError("Changed citrate identity")
    for permit, product in check.products.items():
        for i, d in enumerate(product.documents):
            html = "exportpdf" in d.url
            name = f"{permit[-7:-1]}-{i}." + ("html" if html else "pdf")
            pair_data = pair(name, d.document_sha256, d.repeat_sha256)
            if html:
                prior = book.reviews.permits[permit].documents[0]
                for body in pair_data:
                    active = sections(permit, body)[0]
                    if (
                        sha256(active.encode()).hexdigest() != prior.section_sha256
                        or "TipepidineCitrate6.67mg" not in active
                        or "dl-MethylephedrineHydrochloride6.67mg" not in active
                    ):
                        raise ValueError("Changed citrate capsule section")
            elif pdf_payload(pair_data[0]) != pdf_payload(pair_data[1]):
                raise ValueError("Changed citrate panel")
            elif d.role == "insert":
                text = run(
                    ["pdftotext", "-layout", "-", "-"],
                    input=pair_data[0],
                    capture_output=True,
                    check=True,
                ).stdout.decode()
                text = re.sub(r"[.…\s]", "", text)
                if not all(
                    term in text
                    for term in (
                        permit,
                        "TipepidineCitrate1mg",
                        "PotassiumGuaiacolSulfate4mg",
                    )
                ):
                    raise ValueError("Recheck liquid name conflict")
        print(permit, product.stop or "registered citrate name only")


def verify_column_checks(folder, book):
    from tw_formulation_html import sections

    from pharmacy_mcp.domain.models.tw_facts import indication_text
    from pharmacy_mcp.domain.models.tw_formulation import PortionBatch

    def capture(tag, name, digest):
        body = (folder / f"columns-{tag}-{name}").read_bytes()
        if sha256(body).hexdigest() != digest:
            raise ValueError("Changed timed source " + name)
        return body

    portions = next(
        b.portions for b in book.combinations if isinstance(b, PortionBatch)
    )
    for p, review in book.column_checks.items():
        for i, doc in enumerate(review.documents):
            html = doc.locator == "1.1"
            name = f"{p[-7:-1]}-{i}." + ("html" if html else "pdf")
            left = capture("first", name, doc.document_sha256)
            right = capture("again", name, doc.repeat_sha256)
            if html:
                prior = portions[p].documents[i]
                for body in (left, right):
                    active, ind, _ = sections(p, body)
                    if (
                        sha256(active.encode()).hexdigest() != prior.active_sha256
                        or sha256(indication_text(ind).encode()).hexdigest()
                        != prior.indication_sha256
                    ):
                        raise ValueError("Changed timed insert")
            elif not left.startswith(b"%PDF-") or (
                left != right
                and (
                    review.stop != "blank_and_dash"
                    or pdf_payload(left) != pdf_payload(right)
                )
            ):
                raise ValueError("Changed printed packaging")
        if identity := review.identity:
            entry, links = identity.registry

            def pair(suffix, ref):
                name = identity.salt_unii + suffix + ".json"
                capture("again", name, ref.document_sha256)
                return json.loads(capture("first", name, ref.document_sha256))

            salt = pair("", entry)
            rel = pair("-rel", links)
            if (
                salt["status"] != "approved"
                or salt["approvalID"] != identity.salt_unii
                or salt["_name"] != identity.salt
                or salt["version"] != entry.version
                or salt["_relationships"]["url"] != links.url
                or [
                    (
                        v["relatedSubstance"]["approvalID"],
                        v["relatedSubstance"]["refPname"],
                    )
                    for v in rel
                    if v["type"] == "ACTIVE MOIETY"
                ]
                != [(identity.moiety_unii, identity.moiety)]
            ):
                raise ValueError("Changed timed salt evidence")
        if study_set := review.experimental:
            verify_binding_fields(
                study_set, (folder / "columns-details-0.json").read_bytes()
            )
        print(p, review.stop, len(review.documents), "printed only")


def verify_historical_salt(folder, permit, check):
    from tw_material_names import material_names

    def paired(name, expected):
        data = (folder / ("historical-first-" + name)).read_bytes()
        if (
            data != (folder / ("historical-again-" + name)).read_bytes()
            or sha256(data).hexdigest() != expected
        ):
            raise ValueError("Changed historical salt source")
        return data

    evidence = material_names(
        folder / "historical-refresh-36.csv",
        folder / "historical-refresh-43.csv",
        {int(k): v.model_dump() for k, v in check.name_exports.items()},
        {check.material_code},
    )[check.material_code]
    if (
        evidence["status"] != "one_name"
        or evidence["withheld"]
        or evidence["records"] != [r.model_dump() for r in check.material_records]
    ):
        raise ValueError("Changed historical material records")
    entry = check.gsrs["75S19OE56R"]
    rel = check.gsrs["75S19OE56R relationships"]
    salt = json.loads(paired("salt.json", entry.document_sha256))
    links = json.loads(paired("rel.json", rel.document_sha256))
    if (
        salt["status"] != "approved"
        or salt["approvalID"] != "75S19OE56R"
        or salt["version"] != entry.version
        or salt["_name"].upper() != check.material_records[0].english_title
        or salt["_relationships"]["url"] != rel.url
        or [
            (
                link["relatedSubstance"]["approvalID"],
                link["relatedSubstance"]["refPname"],
            )
            for link in links
            if link["type"] == "ACTIVE MOIETY"
        ]
        != [("FF28EJQ494", "Promethazine")]
    ):
        raise ValueError("Changed historical salt identity")
    body = paired(permit[-7:-1] + "-0.pdf", check.documents[0].document_sha256)
    text = run(
        ["pdftotext", "-layout", "-f", "1", "-l", "1", "-", "-"],
        input=body,
        capture_output=True,
        check=True,
    ).stdout.decode()
    text = re.sub(r"\s", "", text).lower()
    active = text.partition("有效成分及含量：")[2].partition("賦形劑：")[0]
    if (
        permit not in text
        or "eachcapsulecontains" not in text
        or not re.fullmatch(
            r"salicylamide[.]+300mgacetaminophen[.]+180mgcaffeineanhydrous[.]+25mg"
            + check.material_records[0].registered_name.lower().replace(" ", "")
            + r"[.]+13[.]5mg",
            active,
        )
    ):
        raise ValueError("Recheck capsule panel")
    print(permit, "historical name and per-capsule salt")


def verify_granules(folder, permit, item):
    from decimal import Decimal

    from tw_formulation_html import visible
    from tw_insert_history import pair
    from tw_small_products import extract

    def read(digest, ext):
        body = (folder / f"granule-{digest}.{ext}").read_bytes()
        if sha256(body).hexdigest() != digest:
            raise ValueError("Changed granule capture")
        return body

    pages = [
        read(h, "html")
        for h in (
            item.prior_sha256,
            item.documents[0].document_sha256,
            item.recheck_sha256,
        )
    ]
    (history,) = item.attachments
    if pair(permit, *pages[1:])["links"] != [
        {"url": history.url, "filename": item.history_filename}
    ]:
        raise ValueError("Changed granule history")
    for body in pages:
        section = extract(permit, body)
        page = visible(body.decode("utf-8-sig"))
        if (
            sha256(section.encode()).hexdigest() != item.section_sha256
            or sha256(page.encode()).hexdigest() != item.visible_sha256
            or re.findall(r"主成分([0-9]{10})", page) != item.printed_order
            or "CINNAMOMIRAMULUSEXTARCT1.500000eqtoCINNAMONIRAMULUSEXTRACT1.5mgMG"
            not in page
            or "桂枝浸膏CinnamomiRamulusExtract" not in section
            or "EachGmcontains:" not in section
        ):
            raise ValueError("Changed bilingual composition or registry")
        amounts = [Decimal(v) for v in re.findall(r"([0-9]+(?:\.[0-9]+)?)mg", section)]
        if amounts != [Decimal(item.label_mg[c]) for c in item.printed_order]:
            raise ValueError("Changed printed milligrams")
    for doc in [*item.documents[1:], history]:
        if not read(doc.document_sha256, "pdf").startswith(b"%PDF-"):
            raise ValueError("Invalid granule PDF")
    print(permit, len(item.printed_order), "printed components")


def verify_mixtures(folder, book):
    from pharmacy_mcp.domain.models.tw_mixture import (
        BorneolCheck,
        DeclarationPanel,
        EditionCheck,
        GranulePanel,
        HistoricalSalt,
        NestedExtract,
        PanelReview,
        PrintingSet,
        SharedPanels,
        TannatePanels,
    )

    for permit, mixture in book.mixtures.items():
        if isinstance(mixture, GranulePanel):
            verify_granules(folder, permit, mixture)
            continue
        if isinstance(mixture, HistoricalSalt):
            verify_historical_salt(folder, permit, mixture)
            continue
        if isinstance(mixture, DeclarationPanel):
            verify_declaration(folder, permit, mixture)
            continue
        if isinstance(mixture, TannatePanels):
            verify_tannate(folder, permit, mixture)
            continue
        if isinstance(mixture, (PrintingSet, SharedPanels)):
            verify_printing_set(folder, permit, mixture)
            continue
        if isinstance(mixture, EditionCheck):
            verify_editions(folder, permit, mixture)
            continue
        if isinstance(mixture, PanelReview):
            verify_panel(folder, permit, mixture)
            continue
        if permit == "衛署藥製字第001343號":
            verify_capsule(folder, mixture)
            continue
        if isinstance(mixture, BorneolCheck):
            verify_borneol(folder, permit, mixture)
            continue
        nested = isinstance(mixture, NestedExtract)
        prefix = "nested" if nested else "mixed"
        for i, doc in enumerate(mixture.documents):
            if nested and not i:
                verify_nested_insert(folder, permit, mixture)
                continue
            for stage in ("first", "again"):
                path = folder / f"{prefix}-{stage}-{permit[-7:-1]}-{i}.pdf"
                raw = path.read_bytes()
                if (
                    not raw.startswith(b"%PDF-")
                    or sha256(raw).hexdigest() != doc.document_sha256
                ):
                    raise ValueError("Changed mixed formula document")
        print(permit, "mixture", mixture.stop or mixture.basis)


def verify_botanicals(folder, book):
    from tw_formulation_html import visible

    for permit, panel in book.botanicals.items():
        for i, doc in enumerate([panel.earlier, *panel.documents], -1):
            name = (
                permit + ".html"
                if i < 0
                else f"{permit[-7:-1]}-{i}" + (".pdf" if i else ".html")
            )
            body = (folder / ("plant-" + name)).read_bytes()
            if sha256(body).hexdigest() != doc.document_sha256:
                raise ValueError("Changed botanical document")
            if i > 0:
                if not body.startswith(b"%PDF-"):
                    raise ValueError("Expected package PDF")
                continue
            html = body.decode("utf-8-sig")
            section = (
                visible(html).split("1.1有效成分及含量")[1].split("2用途(適應症)")[0]
            )
            if sha256(section.encode()).hexdigest() != panel.section_sha256:
                raise ValueError("Changed botanical section")
            active, _ = section.split("1.2其他成分(賦形劑)")
            if attachment := panel.attachment:
                block = html.split(">有效成分及含量</td>")[1].split(">1.2</td>")[0]
                image = (folder / "plant-table").read_bytes()
                if (
                    active
                    or block.count("<img") != 1
                    or block.count(
                        '<img src="'
                        + attachment.url.removeprefix("https://mcp.fda.gov.tw")
                        + '" />'
                    )
                    != 1
                    or not image.startswith(b"\xff\xd8\xff")
                    or sha256(image).hexdigest() != attachment.document_sha256
                ):
                    raise ValueError("Changed tablet ingredient image")
            else:
                if not active.startswith("有效成分一日含量(3包/6g)每公克含量作用"):
                    raise ValueError("Unexpected granule headings")
                for code, mg in panel.unit_mg.items():
                    amounts = panel.daily_mg[code] + "mg" + mg + "mg"
                    if code in panel.powders:
                        item = panel.powders[code]
                        amounts = (
                            item.name.replace(" ", "")
                            + "("
                            + item.local_name
                            + ")"
                            + amounts
                        )
                    if amounts not in active.replace(",", ""):
                        raise ValueError("Missing granule quantity")
        print(permit, "powders", panel.discrepancies())


def verify_compositions(folder, book):
    from tw_formulation_html import visible
    from tw_small_products import extract

    for permit, panel in book.compositions.items():
        stem = "roles-" + permit[-7:-1]
        for i, doc in enumerate([panel.earlier, *panel.documents], -1):
            name = (
                "roles-" + permit + ".html"
                if i < 0
                else f"{stem}-{i}" + (".pdf" if i else ".html")
            )
            body = (folder / name).read_bytes()
            if sha256(body).hexdigest() != doc.document_sha256:
                raise ValueError("Changed composition source")
            if i > 0:
                if not body.startswith(b"%PDF-"):
                    raise ValueError("Expected package PDF")
                continue
            active = extract(permit, body)
            tail = visible(body.decode()).split(active)
            if (
                len(tail) != 2
                or not tail[1].startswith("1.2其他成分(賦形劑)")
                or "2用途(適應症)" not in tail[1]
            ):
                raise ValueError("Missing excipient boundary")
            other = tail[1].split("2用途(適應症)")[0]
            if sha256((active + other).encode()).hexdigest() != panel.section_sha256:
                raise ValueError("Changed composition section")
            if panel.shell_by_code:
                expected = (
                    "CapsuleShell("
                    + "、".join(panel.shell_by_code.values()).replace(" ", "")
                    + ")。"
                )
                if not other.endswith(expected):
                    raise ValueError("Changed capsule shell")
        if source := panel.synonyms:
            raw = (
                folder / ("roles-" + source.url.split("/")[-3] + ".json")
            ).read_bytes()
            (item,) = json.loads(raw)["InformationList"]["Information"]
            if (
                sha256(raw).hexdigest() != source.document_sha256
                or item["CID"] != source.cid
                or not set(source.terms) <= set(item["Synonym"])
            ):
                raise ValueError("Changed colorant terms")
        print(permit, "composition", panel.stop or panel.basis)


def verify_preparations(folder, book):
    from tw_formulation_html import visible
    from tw_small_products import extract

    for permit, prep in book.preparations.items():
        stem = "prep-" + permit[-7:-1]
        for i, doc in enumerate([prep.insert, *prep.packages]):
            html = not i and prep.section_sha256
            suffix = ".html" if html else ".pdf"
            raw = (folder / f"{stem}-{i}{suffix}").read_bytes()
            if sha256(raw).hexdigest() != doc.document_sha256:
                raise ValueError("Changed preparation document")
            if html:
                prior = (folder / f"prep-{permit}.html").read_bytes()
                if sha256(prior).hexdigest() != prep.prior_sha256:
                    raise ValueError("Changed earlier insert")
                for body in (prior, raw):
                    text = visible(body.decode())
                    start = extract(permit, body)
                    section = (
                        start
                        + "1.2其他成分(賦形劑)Gelatin,Glyceroltristearate,Lactosemonohydrate,Water,Quinolineyellow,Erythrosine,Titaniumdioxide."
                    )
                    if (
                        text.count(section + "2用途") != 1
                        or sha256(section.encode()).hexdigest() != prep.section_sha256
                    ):
                        raise ValueError("Changed actives or excipients")
            elif not raw.startswith(b"%PDF-"):
                raise ValueError("Expected a preparation PDF")
        for source in prep.synonyms:
            raw = (
                folder / ("prep-" + source.url.split("/")[-3] + ".json")
            ).read_bytes()
            (item,) = json.loads(raw)["InformationList"]["Information"]
            if (
                sha256(raw).hexdigest() != source.document_sha256
                or item["CID"] != source.cid
                or not set(source.terms) <= set(item["Synonym"])
            ):
                raise ValueError("Changed preparation name evidence")
        print(permit, "insert and packaging", prep.stop or prep.basis)


def verify_packs(folder, book):
    for permit, panel in book.pack_checks.items():
        pdf = (folder / (permit + ".pdf")).read_bytes()
        if (
            not pdf.startswith(b"%PDF-")
            or sha256(pdf).hexdigest() != panel.document_sha256
        ):
            raise ValueError("Changed pack insert")
        doc = panel.synonyms
        raw = (folder / (doc.url.split("/")[-3] + ".json")).read_bytes()
        if sha256(raw).hexdigest() != doc.document_sha256:
            raise ValueError("Changed name evidence")
        (item,) = json.loads(raw)["InformationList"]["Information"]
        if item["CID"] != doc.cid or not set(doc.terms) <= set(item["Synonym"]):
            raise ValueError("Missing ingredient terms")
        print(permit, "label and terms", panel.stop or "per pack")


def verify_binding_fields(source, raw):
    data = json.loads(raw)
    if data.get("tool") != "fetch_article_details":
        raise ValueError("Unexpected study capture")
    for ref in source.studies:
        (article,) = [a for a in data["articles"] if a["pmid"] == ref.pmid]

        if (
            any(getattr(ref, k) != article[k] for k in ("pmid", "doi", "year", "title"))
            or sha256(article["abstract"].encode()).hexdigest() != ref.abstract_sha256
        ):
            raise ValueError("Changed experimental evidence")


def verify_binding(source, raw):
    verify_binding_fields(source, raw)
    articles = json.loads(raw)["articles"]
    if [a["pmid"] for a in articles] != [s.pmid for s in source.studies] or any(
        "HMGB1" not in article["abstract"] for article in articles
    ):
        raise ValueError("Unexpected study capture")


def check_reporting_tables(signal, text):
    pages = text.split("\f")
    if len(pages) < 6 or "Table 2." not in pages[3] or "Table 4." not in pages[5]:
        raise ValueError("Missing JADER tables")
    summary = " ".join(pages[3].replace("\ue30f", "-").split())
    if (
        "Skin & subcutaneous tissue disorders 329 40518 7.58(6.56-8.76) 1212 1.66(1.41-1.96)"
        not in summary
    ):
        raise ValueError("Changed class ROR")
    # Table 4 has two independent comparisons. Read only the AIAU columns.
    table = pages[5]
    if not re.search(r"AIAU\s+a\s+Total Event Relative .*Acetaminophen", table):
        raise ValueError("Changed JADER column order")
    lines = [
        line.split() for line in table.splitlines() if "＋" in line or "－" in line
    ]
    lines = [row for row in lines if row and row[0] != "＋"]
    if len(lines) != 2 * len(signal.strata):
        raise ValueError("Changed JADER table layout")
    for row, positive, negative in zip(
        signal.strata, lines[::2], lines[1::2], strict=True
    ):

        def cells(c):
            return [str(c.event), str(c.other), str(c.total), f"{c.percent:.1f}"]

        prefix = [
            *row.soc.split(),
            "＋",
            *cells(row.with_aiau),
            f"{row.reported_relative_risk:.1f}",
        ]
        if (
            positive[: len(prefix)] != prefix
            or len(positive) <= len(prefix)
            or positive[len(prefix)].replace("＜", "<").rstrip("\ue159")
            != row.pearson_p
            or negative[:5] != ["－", *cells(row.without_aiau)]
        ):
            raise ValueError("Changed AIAU row: " + row.soc)


def verify_reporting(folder, signal):
    base = folder / f"jader-{signal.pmid}"
    search = json.loads((folder / (base.name + "-search.json")).read_bytes())
    details = json.loads((folder / (base.name + "-details.json")).read_bytes())
    (hit,) = [a for a in search["articles"] if a["pmid"] == signal.pmid]
    (record,) = [a for a in details["articles"] if a["pmid"] == signal.pmid]
    html = base.with_suffix(".html").read_text(encoding="utf-8")
    pdf = base.with_suffix(".pdf").read_bytes()
    if (
        search["tool"] != "unified_search"
        or search["search_status"]["state"] != "completed"
        or search["search_status"]["failed_sources"]
        or hit["retrieval"]["tier"] != "exact"
        or hit["retrieval"]["broadened"]
        or details["tool"] != "fetch_article_details"
        or signal.pmid not in details["pmids_requested"]
        or record["doi"] != signal.doi
        or hit["doi"] != signal.doi
        or sha256(record["abstract"].encode()).hexdigest() != signal.abstract_sha256
        or f'name="citation_doi" content="{signal.doi}"' not in html
        or f'name="citation_pdf_url" content="{signal.url}"' not in html
        or sha256(pdf).hexdigest() != signal.document_sha256
    ):
        raise ValueError("Mismatched JADER source")
    text = run(
        ["pdftotext", "-layout", "-", "-"], input=pdf, capture_output=True, check=True
    ).stdout.decode()
    check_reporting_tables(signal, text)
    print(signal.pmid, signal.database, len(signal.strata), "reporting strata")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    book, _ = load_profiles()
    from ddi_update import verify_psychomotor
    from tw_profile_precautions import verify_precautions

    from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

    verify_precautions(args.folder, book)
    pair = json.loads(read_batch("ddi_batches/20261214-z08-psychomotor.json"))
    verify_psychomotor(
        args.folder / "PMC3240720.json",
        pair["decisions"][0]["findings"][0]["psychomotor_context"],
    )
    for signal in book.reporting_evidence.values():
        verify_reporting(args.folder, signal)
    verify_packs(args.folder, book)
    verify_preparations(args.folder, book)
    verify_compositions(args.folder, book)
    verify_botanicals(args.folder, book)
    verify_mixtures(args.folder, book)
    verify_column_checks(args.folder, book)
    verify_citrate(args.folder, book)
    verify_capsules(args.folder, book)
    verify_maleate(args.folder, book)
    verify_registered_salt(args.folder, book)
    verify_imprints(args.folder, book)
    verify_comparisons(args.folder, book)
    verify_prescription(args.folder, book)
    verify_grouped_prescription(args.folder, book)
    from tw_prescription_tables import verify_tables

    verify_tables(args.folder, book)
    verify_flavors(args.folder, book)
    verify_spelling(args.folder, book)
    # Each new group is checked automatically. Multi-query batches must record
    # which original (non-broadened) search supplied each paper.
    query_indices = {
        "noscapine": (0, 0, 0, 1, 1, 1, 1),
        "dextromethorphan": (0, 0, 1, 2),
        "guaifenesin": (0, 0, 1, 2, 2),
    }
    for prefix, groups in (
        ("endpoint", book.endpoint_evidence),
        ("identity", book.identity_evidence),
        ("regimen", book.regimen_evidence),
    ):
        for name, group in groups.items():
            indices = (
                (0,) * len(group.studies)
                if len(group.searches) == 1
                else query_indices[name]
            )
            verify_studies(args.folder, group, f"{prefix}-{name}", indices)
    if book.isomer_evidence:
        verify_studies(args.folder, book.isomer_evidence, "isomer", (0, 1, 1, 0, 0))
    if book.am404:
        verify_studies(args.folder, book.am404, "am404", (0, 1, 1, 1))
    if book.glucose:
        verify_studies(args.folder, book.glucose, "glucose", (1, 0, 0, 0, 2, 2, 2))
    if book.caffeine_pet:
        verify_pet(args.folder, book.caffeine_pet)
    if book.units:
        verify_product_units(args.folder, book)
    if book.repeats:
        verify_repeats(args.folder, book.repeats)
    if book.shared_liquids:
        verify_shared_liquids(args.folder, book.shared_liquids)
    if book.reviews:
        verify_reviews(args.folder, book.reviews)
    for package_batch in book.package_batches():
        verify_packages(args.folder, package_batch)
    if book.strengths:
        from tw_formulation_html import visible

        for tablet in book.strengths.permits.values():
            source = tablet.source
            raw = (args.folder / f"{source.id}.html").read_bytes()
            verify(source, raw)
            text = visible(raw.decode("utf-8-sig"))
            if raw.count('data-label="成分名稱"'.encode()) != 1 or any(
                text.count(marker) != 1
                for marker in [
                    "中文品名" + source.title + "英文品名",
                    f"9200081910EdoxabanTosilate{tablet.salt_mg}(asedoxabanfreebase.........{tablet.free_base_mg}MG)MG",
                    "1.1有效成分及含量每顆膜衣錠含有15毫克，30毫克，60毫克edoxaban",
                    "10.1作用機轉Lixiana®是一種具有高度選擇性、直接且可逆之第Xa凝血因子(FXa)抑制劑",
                ]
            ):
                raise ValueError("Changed tablet strength or mechanism")
            print(source.id, "tablet strength")
    for name, source in {**book.mechanism_sources, **book.alias_sources}.items():
        if isinstance(source, HumanMetabolism | FormComparison):
            prefix = "panel" if isinstance(source, FormComparison) else "dl"
            search = json.loads((args.folder / f"{prefix}-search.json").read_bytes())
            details = json.loads((args.folder / f"{prefix}-details.json").read_bytes())
            if (
                search["tool"] != "unified_search"
                or search["analysis"]["original_query"] != source.search
                or search["search_status"]["state"] != "completed"
                or search["search_status"]["failed_sources"]
                or details["tool"] != "fetch_article_details"
            ):
                raise ValueError("Missing human study search")
            for study in source.studies:
                (article,) = [a for a in details["articles"] if a["pmid"] == study.pmid]
                if (
                    not any(
                        a["pmid"] == study.pmid
                        and a["title"] == study.title
                        and a["retrieval"]["tier"] == "exact"
                        for a in search["articles"]
                    )
                    or any(
                        article[k] != getattr(study, k)
                        for k in ("title", "doi", "year")
                    )
                    or sha256(article["abstract"].encode()).hexdigest()
                    != study.abstract_sha256
                ):
                    raise ValueError("Changed human study")
                print(name, study.pmid)
            continue
        if isinstance(source, ExperimentalBinding):
            verify_binding(
                source, (args.folder / "glycyrrhizic-acid-abstracts.json").read_bytes()
            )
            print(name, len(source.studies), "experimental abstracts")
            continue
        if isinstance(source, SaltIdentity):
            verify_salt(
                source,
                *[
                    (args.folder / f"{source.id}-{field}.json").read_bytes()
                    for field in ("synonyms", "components", "parent")
                ],
            )
            print(name, "salt identity only")
            continue
        if isinstance(source, ThiamineNitrateIdentity):
            verify_nitrate(
                source,
                *[
                    (args.folder / (stem + ".json")).read_bytes()
                    for stem in ["thiamine%20mononitrate", "parts", "thiamine-cid"]
                ],
            )
            print(name, "salt components")
            continue
        if isinstance(source, ComponentRoleSource):
            print(
                name, verify(source, (args.folder / f"{source.id}.html").read_bytes())
            )
            continue
        if isinstance(source, SynonymSource):
            print(
                name, verify(source, (args.folder / f"{source.id}.json").read_bytes())
            )
            continue
        if source.jurisdiction == "TW" or name in book.additional_sources:
            for doc in (
                source if source.jurisdiction == "TW" else None,
                book.additional_sources.get(name),
            ):
                if doc:
                    raw = (args.folder / f"{doc.id}.html").read_bytes()
                    names = book.ingredients[name].names
                    if name == "pentoxyverine":
                        names = {"4800000510": names["4800000510"]}
                    if (
                        len(names) != 1
                        or f'data-label="成分名稱">{next(iter(names.values()))}</td>'
                        not in raw.decode("utf-8-sig")
                        or raw.count('data-label="成分名稱"'.encode()) != 1
                    ):
                        raise ValueError("Check TFDA single ingredient")
                    print(doc.id, verify(doc, raw))
            if source.jurisdiction == "TW":
                continue
        ext = "json" if source.jurisdiction == "US" else "pdf"
        print(name, verify(source, (args.folder / f"{name}.{ext}").read_bytes()))

    for permit, conflict in book.salt_conflicts.items():
        suffix = ".html" if conflict.section == "1.1" else ".pdf"
        verify_discrepancy(
            permit, conflict, (args.folder / (permit + suffix)).read_bytes()
        )
        print(permit, "salt conflict")
    for name, contrast in book.contrasts.items():
        record = json.loads((args.folder / f"{contrast.pmid}.json").read_bytes())
        if (
            str(record["pmid"]) != contrast.pmid
            or record["doi"] != contrast.doi
            or record["title"] != contrast.title
            or sha256(record["abstract"].encode()).hexdigest()
            != contrast.abstract_sha256
        ):
            raise ValueError("Changed contrasting study")
        print(name, contrast.pmid, "abstract")


if __name__ == "__main__":
    main()
