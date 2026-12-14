"""List historical insert links from two captures of a public TFDA e-label.

Offline only. A history entry is not a current insert or an effective date.
"""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors


def history_links(permit: str, body: bytes) -> list[dict[str, str | None]]:
    html = body.decode("utf-8-sig")
    anchors = _Anchors()
    anchors.feed(html)
    anchors.close()
    opening = 'data_popup="popup-history">'
    closing = 'data-popup_close="popup-history"'
    if (
        anchors.permits != [permit]
        or html.count(opening) != 1
        or html.count(closing) != 1
    ):
        raise ValueError("Missing or ambiguous permit/history")
    section, sep, _ = html.split(opening)[1].partition(closing)
    if not sep:
        raise ValueError("Historical section boundaries")
    links = []
    for attrs, title in re.findall(r"<a\b([^>]+)>([^<]*)</a>", section, re.I):
        href = re.findall(r'\shref="([^"]+)"', attrs)
        if (
            len(href) == 1
            and title.strip() == "檢視"
            and re.fullmatch(
                "/im_detail_1/" + re.escape(permit) + r"\?item=\d+", href[0]
            )
        ):
            links.append({"url": "https://mcp.fda.gov.tw" + href[0], "filename": None})
            continue
        if (
            len(href) != 1
            or not re.fullmatch(r"/insert/pdfcasefile/i_[a-f0-9-]{36}", href[0])
            or not title.strip()
        ):
            raise ValueError("Invalid historical PDF reference")
        links.append(
            {"url": "https://mcp.fda.gov.tw" + href[0], "filename": title.strip()}
        )
    # The close anchor's start tag ends after the delimiter.
    if len(re.findall(r"<a\b[^>]*>", section, re.I)) != len(links):
        raise ValueError("Unparsed historical link")
    return links


def paper_links(permit, body):
    """Return manufacturer uploads separately, preserving missing upload times."""
    html = body.decode("utf-8-sig")
    anchors = _Anchors()
    anchors.feed(html)
    anchors.close()
    opening = 'data_popup="popup-new2">'
    closing = 'data-popup_close="popup-new2"'
    if (
        anchors.permits != [permit]
        or html.count(opening) != 1
        or html.count(closing) != 1
    ):
        raise ValueError("Missing or ambiguous permit/paper section")
    section, sep, _ = html.split(opening)[1].partition(closing)
    if not sep or "紙本仿單樣式(自行上傳)" not in section:
        raise ValueError("Invalid paper section")
    entries = []
    for attrs, title, date in re.findall(
        r'<a\b([^>]+)>([^<]+)</a></td>\s*<td data-label="上傳日期">([^<]*)</td>',
        section,
        re.I,
    ):
        href = re.findall(r'\shref="([^"]+)"', attrs)
        if (
            len(href) != 1
            or not re.fullmatch(
                r"/fileshow/(?:trans0506)?[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                href[0],
            )
            or not title.strip().lower().endswith(".pdf")
            or date
            and not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", date
            )
        ):
            raise ValueError("Unexpected paper link or upload date")
        entries.append(
            {
                "url": "https://mcp.fda.gov.tw" + href[0],
                "filename": title.strip(),
                "uploaded": date or None,
            }
        )
    if len(re.findall(r"<a\b[^>]*>", section, re.I)) != len(entries) or section.count(
        'data-label="檔案名稱"'
    ) != len(entries):
        raise ValueError("Unparsed paper link")
    return entries


def paper_pair(permit, first, again):
    entries = paper_links(permit, first)
    if entries != paper_links(permit, again):
        raise ValueError("Paper file list changed")
    return entries


def pair(permit, first, again):
    links = history_links(permit, first)
    if links != history_links(permit, again):
        raise ValueError("Historical file list changed")
    return {
        "permit": permit,
        "observations": [sha256(b).hexdigest() for b in (first, again)],
        "links": links,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("permit")
    parser.add_argument("first", type=Path)
    parser.add_argument("again", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            pair(args.permit, args.first.read_bytes(), args.again.read_bytes()),
            ensure_ascii=False,
            indent=2,
        )
    )
