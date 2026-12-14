"""Reconstruct locally observed TFDA section 3 indexes. Never export label text."""

import re
from hashlib import sha256
from html import unescape

from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

HEADINGS = (
    "有下列情形者，請勿使用",
    "有下列情形者，使用前請洽醫師診治",
    "有下列情形者，使用前請先諮詢醫師藥師藥劑生",
)
TITLE = r'<td class="title-name"[^>]*>(3\.\d+)</td>\s*<td class="title-name"[^>]*>(.*?)</td>'
ITEM = TITLE.replace(r"3\.\d+", r"3\.\d+\.\d+")


def visible(markup):
    return "".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def extract(permit, payload):
    text = payload.decode("utf-8-sig")
    anchors = _Anchors()
    anchors.feed(text)
    anchors.close()
    if anchors.permits != [permit]:
        raise ValueError("Changed TFDA permit")
    groups = list(re.finditer(TITLE, text, re.S))
    if [r[1] for r in groups] != ["3.1", "3.2", "3.3", "3.4"] or tuple(
        visible(r[2]) for r in groups[:3]
    ) != HEADINGS:
        return []
    entries = []
    for current, following in zip(groups[:3], groups[1:], strict=True):
        section = current[1]
        body = text[current.end() : following.start()]
        if re.search(r"<(?:script|iframe|object|img|svg|style)\b", body, re.I):
            raise ValueError("Unsupported content in TFDA precautions")
        numbered = re.findall(ITEM, body, re.S)
        if numbered:
            lines = [visible(x) for _, x in numbered]
            if [n for n, _ in numbered] != [
                f"{section}.{i + 1}" for i in range(len(lines))
            ] or visible(body) != "".join(n + visible(x) for n, x in numbered):
                raise ValueError("Nonsequential or mixed subheadings")
            layout = "subheading"
        elif "<li" in body:
            lines = [visible(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", body, re.S)]
            if "".join(lines) != visible(body):
                raise ValueError("Mixed list")
            layout = "list"
        elif (
            section == "3.1"
            and visible(body).lstrip("※") == "曾因本藥成分引起過敏的人。"
        ):
            lines = [visible(body).lstrip("※")]
            layout = "paragraph"
        else:
            pieces = re.split(r"([0-9]{1,2})[.．]", visible(body))
            lines = pieces[2::2]
            if pieces[0] or pieces[1::2] != [str(i + 1) for i in range(len(lines))]:
                raise ValueError("Unnumbered paragraph")
            layout = "inline"
        if not lines or not all(lines):
            raise ValueError("Missing rows")
        for i, line in enumerate(lines, 1):
            entries.append(
                {
                    "section": section,
                    "layout": layout,
                    "ordinal": i,
                    "item_sha256": sha256(line.rstrip("。").encode()).hexdigest(),
                }
            )
    return entries


def selected_sections(permit, payload, headings):
    if extract(permit, payload):
        raise ValueError("Overlapping label layouts")
    page = payload.decode("utf-8-sig")
    titles = list(re.finditer('<span class="title-name"[^>]*>(.*?)</span>', page))
    stops = [i for i, t in enumerate(titles) if t[1].strip() == "全部選擇"]
    if len(stops) != 1:
        raise ValueError("Missing label boundary")
    scope = titles[: stops[0] + 1]
    sections = {}
    for heading in headings:
        (index,) = [i for i, t in enumerate(scope[:-1]) if t[1].strip() == heading]
        segment = page[scope[index].end() : scope[index + 1].start()]
        if re.search(r"<(?:script|iframe|object|img|svg|style)\b", segment, re.I):
            raise ValueError("Unsupported section layout")
        body = visible(segment)
        if not body:
            raise ValueError("Empty section")
        sections[heading] = body
    return sections


def disposition_rows(payload):
    from xml.etree import ElementTree

    root = ElementTree.fromstring(payload)
    if any(
        root.findtext(f"./front/article-meta/article-id[@pub-id-type='{key}']") != value
        for key, value in (
            ("pmid", "35160309"),
            ("pmcid", "PMC8836664"),
            ("doi", "10.3390/jcm11030858"),
        )
    ):
        raise ValueError("Changed disposition paper")
    result = []
    for number, substance in ((2, "carisoprodol"), (3, "meprobamate")):
        (table,) = root.findall(f".//table-wrap[@id='jcm-11-00858-t00{number}']")
        if (
            table.findtext("label") != f"Table {number}"
            or substance not in "".join(table.find("caption").itertext()).lower()
        ):
            raise ValueError("Wrong analyte")
        day = None
        for tr in table.findall(".//tr"):
            fields = ["".join(c.itertext()).strip() for c in tr]
            if fields[0].startswith("Day "):
                day = int(fields[0].split()[1])
            if fields[0] == "Cmax (ng/mL)":
                result.append(
                    {
                        "table": number,
                        "substance": substance,
                        "day": day,
                        "n": int(fields[1]),
                        "mean_ng_ml": float(fields[2]),
                        "sd_ng_ml": float(fields[3]),
                    }
                )
    return result


def verify_other(folder, book):
    for permit, panel in book.other_precautions.items():
        for tag, receipt in zip(("first", "again"), panel.captures, strict=True):
            raw = (folder / f"precautions-{tag}-{permit}.html").read_bytes()
            if sha256(raw).hexdigest() != receipt.sha256:
                raise ValueError("Changed alternate label")
            bodies = selected_sections(
                permit, raw, [x.heading for x in panel.sections.values()]
            )
            for section in panel.sections.values():
                text = bodies[section.heading]
                missing = text.rstrip("。") == "目前尚無資訊" or (
                    section.heading == "10 藥理特性"
                    and text
                    == "目前尚無資訊10.1作用機轉目前尚無資訊10.2藥效藥理特性目前尚無資訊10.3臨床前安全性資料目前尚無資訊"
                )
                if (
                    sha256(text.encode()).hexdigest() != section.section_sha256
                    or (section.status == "no_information_stated") != missing
                ):
                    raise ValueError("Changed section contents or status")
        if panel.disposition:
            payload = (folder / "PMC8836664.xml").read_bytes()
            if sha256(
                payload
            ).hexdigest() != panel.disposition.document_sha256 or disposition_rows(
                payload
            ) != [r.model_dump() for r in panel.disposition.cmax]:
                raise ValueError("Changed parent/metabolite comparison")
    print(len(book.other_precautions), "other TFDA precaution panels verified")


def verify_precautions(folder, book):
    verify_other(folder, book)
    for permit, panel in book.precautions.items():
        expected = [row.model_dump(exclude={"topic"}) for row in panel.items]
        for capture, receipt in zip(("first", "again"), panel.captures, strict=True):
            data = (folder / f"precautions-{capture}-{permit}.html").read_bytes()
            if (
                sha256(data).hexdigest() != receipt.sha256
                or extract(permit, data) != expected
            ):
                raise ValueError(f"Changed TFDA precaution source for {permit}")
    print(len(book.precautions), "verified TFDA precaution panels")


def replay(folder, worklist, book):
    """Pin the v89 pending electronic cohort. Future captures require separate review."""
    from datetime import UTC, datetime

    links = {
        r["permit"]: r["insert_urls"][0]
        for r in worklist["profile_followup"]["pending"]
        if r["insert_urls"] == ["https://mcp.fda.gov.tw/exportpdf/" + r["permit"]]
    }
    if (
        len(links) != 49
        or not book.precautions.keys() <= links.keys()
        or sha256("\n".join(sorted(links)).encode()).hexdigest()
        != "0e6768f015adb919660a084f1c4864dd11e09cf89a3cfe8b20ada619817344c3"
    ):
        raise ValueError("Changed v89 electronic cohort")
    other = {
        "衛署藥製字第000977號": "3.2 為其他注意事項，須核對兩節格式。",
        "衛署藥製字第016490號": "第 3 節缺此格式的小節編號，須逐段定位。",
        "衛署藥製字第047807號": "注意事項無章號，先區分日夜包。",
    }
    results = {}
    for permit, url in sorted(links.items()):
        captures = []
        observations = []
        for tag in ("first", "again"):
            path = folder / f"precautions-{tag}-{permit}.html"
            raw = path.read_bytes()
            observations.append(extract(permit, raw))
            captures.append(
                {
                    "observed_at": datetime.fromtimestamp(
                        path.stat().st_mtime, UTC
                    ).isoformat(),
                    "sha256": sha256(raw).hexdigest(),
                }
            )
        panel = book.precautions.get(permit)
        expected = (
            [item.model_dump(exclude={"topic"}) for item in panel.items]
            if panel
            else []
        )
        if observations != [expected, expected]:
            raise ValueError(f"Changed sections for {permit}, review separately")
        result = {"url": url, "captures": captures, "items": len(expected)}
        if panel:
            if [r["sha256"] for r in captures] != [r.sha256 for r in panel.captures]:
                raise ValueError(f"New document for {permit}, review separately")
        else:
            result.update(
                reason="section_layout",
                next_step=other.get(
                    permit, "3.1 為用法用量。另查第 4 節禁忌及第 5 節警語。"
                ),
            )
        results[permit] = result
    return {
        "scope": "v89_pending_single_electronic",
        "denominator": len(links),
        "indexed": len(book.precautions),
        "items": sum(x["items"] for x in results.values()),
        "permits": results,
    }


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    from pharmacy_mcp.infrastructure.providers.tw_profile import load_profiles

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "worklist", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = replay(
        args.folder,
        json.loads(args.worklist.read_bytes()),
        load_profiles("20261214bg")[0],
    )
    with args.output.open("x") as out:
        print(json.dumps(report, ensure_ascii=False, indent=2), file=out)
