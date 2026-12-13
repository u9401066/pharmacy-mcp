"""Local TFDA HTML locator check. Never persist or return document text."""

import hashlib
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from pydantic import ValidationError

from pharmacy_mcp.domain.models.tw_facts import LabelCandidate


class _Anchors(HTMLParser):
    """Count non-empty paragraphs in numbered top-level TFDA sections."""

    def __init__(self) -> None:
        super().__init__()
        self.permits: list[str] = []
        self.sections: dict[str, str] = {}
        self.paragraphs: Counter[str] = Counter()
        self.section = ""
        self.heading = False
        self.inner = 0
        self.paragraph = False
        self.title = ""
        self.stopped = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        classes = (fields.get("class") or "").split()
        if tag == "input" and fields.get("id") == "txtPdrNo":
            self.permits.append(fields.get("value") or "")
        if "popup" in classes:
            self.stopped = True
        if self.stopped:
            return
        if tag == "span" and "title-name" in classes:
            self.title = ""
            self.heading = True
        if tag == "div" and (self.inner or "toggle-inner" in classes):
            self.inner += 1
        if tag == "p" and self.inner and self.section:
            self.paragraph = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self.heading:
            self.heading = False
            match = re.fullmatch(r"(\d{1,2})\s+(.+)", self.title.strip())
            self.section = match[1] if match else ""
            if match:
                if self.section in self.sections:
                    raise ValueError("Ambiguous section")
                self.sections[self.section] = match[2]
        if tag == "p":
            self.paragraph = False
        if tag == "div" and self.inner:
            self.inner -= 1
            if not self.inner:
                self.paragraph = False
                self.section = ""

    def handle_data(self, data: str) -> None:
        if self.stopped:
            return
        if self.heading:
            self.title += data
        if self.paragraph and data.strip():
            self.paragraphs[self.section] += 1
            self.paragraph = False


def verify_html(html: Path, candidates: Path) -> dict[str, str | int]:
    """Check one page before discarding it. Semantics still require review."""
    with html.open("rb") as stream:
        body = stream.read(8 * 1024 * 1024 + 1)
    if len(body) > 8 * 1024 * 1024:
        raise ValueError("Oversized HTML")
    digest = hashlib.sha256(body).hexdigest()
    page = _Anchors()
    page.feed(body.decode("utf-8-sig"))
    page.close()
    headings = {
        "indication": "適應症",
        "contraindication": "禁忌",
        "interaction": "交互作用",
        "warning": "警語",
        "adverse_effect": "副作用",
    }
    count = 0
    with candidates.open("rb") as stream:
        for count, line in enumerate(iter(lambda: stream.readline(8193), b""), 1):
            if len(line) > 8192:
                raise ValueError("Oversized candidate")
            try:
                item = LabelCandidate.model_validate_json(line)
            except ValidationError:
                raise ValueError(f"Invalid candidate at row {count}") from None
            if (
                page.permits != [item.permit]
                or digest != item.document_sha256
                or item.url != f"https://mcp.fda.gov.tw/exportpdf/{item.permit}"
                or not page.sections.get(item.section, "").startswith(
                    ("性狀" if item.section == "1" else "用法")
                    if item.kind == "route"
                    else headings[item.kind]
                )
                or page.paragraphs[item.section] < item.paragraph
            ):
                raise ValueError(f"Unverified document or locator at row {count}")
    if not count:
        raise ValueError("No candidates")
    return {
        "document_sha256": digest,
        "locators_checked": count,
        "review": "unreviewed",
    }
