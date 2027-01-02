"""Bind TFDA label observations to a frozen cohort and reviewed study pairs."""

import argparse
import hashlib
import json
import re
import runpy
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

from pharmacy_mcp.infrastructure.storage.tw_label_html import _Anchors

ATC = runpy.run_path(str(Path(__file__).with_name("atc3_inserts.py")))
ROOT = ATC["ROOT"]
SHA = ATC["SHA"]
read = ATC["read"]
PREFIX = "20261231-pk2"
PATCH = ROOT / "progress-114-pk2.json"
INDEX = ROOT / "product-114-pk2.json"
NOTES = ROOT / "product-114-pk2-review.json"


NEXT_PATCH = ROOT / "progress-114-q3b.json"
NEXT_INDEX = ROOT / "product-114-q3b.json"
NEXT_NOTES = ROOT / "product-114-q3b-review.json"
RECHECK = ROOT / "source-recheck-q3b.json"
RECEIPTS = ROOT / "q3-receipts.json"


PREVIOUS = {
    "r3": "r2",
    "r4": "r3",
    "r5b": "r4",
    "r6": "r5b",
    "r7c": "r6",
    "r8b": "r7c",
    "r9c": "r8b",
    "s10b": "r9c",
    "s11c": "s10b",
    "s12": "s11c",
    "s13b": "s12",
    "s14b": "s13b",
    "s15b": "s14b",
    "s16b": "s15b",
    "s17b": "s16b",
    "s18b": "s17b",
    "s19b": "s18b",
    "s20b": "s19b",
    "s21b": "s20b",
    "s22b": "s21b",
    "s23b": "s22b",
    "s24b": "s23b",
    "s25b": "s24b",
    "s26b": "s25b",
    "s27b": "s26b",
    "s28b": "s27b",
    "s29b": "s28b",
    "s30b": "s29b",
    "s31b": "s30b",
    "s32b": "s31b",
    "s33b": "s32b",
    "s34b": "s33b",
    "s35b": "s34b",
    "s36b": "s35b",
    "s37b": "s36b",
    "s38b": "s37b",
    "s39b": "s38b",
    "s41b": "s39b",
    "s42b": "s41b",
    "s43b": "s42b",
    "s44b": "s43b",
    "s45b": "s44b",
    "s46b": "s45b",
    "s47b": "s46b",
    "s48b": "s47b",
    "s49b": "s48b",
    "s51b": "s49b",
    "s52b": "s51b",
    "s53b": "s52b",
    "s54b": "s53b",
    "s55b": "s54b",
    "s57b": "s55b",
    "s60b": "s57b",
    "s62b": "s60b",
    "s66b": "s62b",
    "s68b": "s66b",
    "s70b": "s68b",
    "s73b": "s70b",
    "s75b": "s73b",
    "s76b": "s75b",
    "s78b": "s76b",
    "s80b": "s78b",
    "s82b": "s80b",
    "s84b": "s82b",
    "s86b": "s84b",
    "s88b": "s86b",
    "s90b": "s88b",
    "s92b": "s90b",
    "s94b": "s92b",
    "s96b": "s94b",
    "s98b": "s96b",
    "s99b": "s98b",
    "t01b": "s99b",
    "t03b": "t01b",
    "t05b": "t03b",
    "t07b": "t05b",
    "t09b": "t07b",
    "t11b": "t09b",
    "t13b": "t11b",
    "t15b": "t13b",
    "t17b": "t15b",
    "t19b": "t17b",
    "t21b": "t19b",
    "t22b": "t21b",
    "t24b": "t22b",
    "t26b": "t24b",
    "t28b": "t26b",
    "t35b": "t28b",
    "t37b": "t35b",
    "t40b": "t37b",
    "t41b": "t40b",
    "t42b": "t41b",
    "t46b": "t42b",
    "t49b": "t46b",
    "t51b": "t49b",
    "t52b": "t51b",
    "t55b": "t52b",
    "t60b": "t55b",
    "t63b": "t60b",
    "t66b": "t63b",
    "t71b": "t66b",
    "t74b": "t71b",
    "t76b": "t74b",
    "t78b": "t76b",
    "t82b": "t78b",
    "t84b": "t82b",
    "t85b": "t84b",
    "t88b": "t85b",
    "t89b": "t88b",
    "t91b": "t89b",
    "t95b": "t91b",
    "t97b": "t95b",
    "t99b": "t97b",
    "u02b": "t99b",
    "u06b": "u02b",
    "u08b": "u06b",
    "u14b": "u08b",
    "u15b": "u14b",
    "u17b": "u15b",
    "u19b": "u17b",
    "u21b": "u19b",
    "u23b": "u21b",
    "u24b": "u23b",
    "u26b": "u24b",
    "u28b": "u26b",
    "u30b": "u28b",
    "u31b": "u30b",
    "u33b": "u31b",
    "u35b": "u33b",
    "u37b": "u35b",
    "u41b": "u37b",
    "u43b": "u41b",
    "u45b": "u43b",
    "u49b": "u45b",
    "u51b": "u49b",
    "u53b": "u51b",
    "u56b": "u53b",
    "u63b": "u56b",
    "u66b": "u63b",
    "u71b": "u66b",
    "u75b": "u71b",
    "u84b": "u75b",
}
LATEST = "u84b"
CAPTURE_DATES = {
    "s22b": "20270101",
    "s23b": "20270101",
    "s24b": "20270101",
    "s25b": "20270101",
    "s26b": "20270101",
    "s27b": "20270101",
    "s28b": "20270101",
    "s29b": "20270101",
    "s30b": "20270101",
    "s31b": "20270101",
    "s32b": "20270101",
    "s33b": "20270101",
    "s34b": "20270101",
    "s35b": "20270101",
    "s36b": "20270101",
    "s37b": "20270101",
    "s38b": "20270101",
    "s39b": "20270101",
    "s41b": "20270101",
    "s42b": "20270101",
    "s43b": "20270101",
    "s44b": "20270101",
    "s45b": "20270101",
    "s46b": "20270101",
    "s47b": "20270101",
    "s48b": "20270101",
    "s49b": "20270101",
    "s51b": "20270101",
    "s52b": "20270101",
    "s53b": "20270101",
    "s54b": "20270101",
    "s55b": "20270101",
    "s57b": "20270101",
    "s60b": "20270101",
    "s62b": "20270101",
    "s66b": "20270101",
    "s68b": "20270101",
    "s70b": "20270101",
    "s73b": "20270101",
    "s75b": "20270101",
    "s76b": "20270101",
    "s78b": "20270101",
    "s80b": "20270101",
    "s82b": "20270101",
    "s84b": "20270101",
    "s86b": "20270101",
    "s88b": "20270101",
    "s90b": "20270101",
    "s92b": "20270101",
    "s94b": "20270101",
    "s96b": "20270101",
    "s98b": "20270101",
    "s99b": "20270101",
    "t01b": "20270101",
    "t03b": "20270101",
    "t05b": "20270101",
    "t07b": "20270101",
    "t09b": "20270101",
    "t11b": "20270101",
    "t13b": "20270101",
    "t15b": "20270101",
    "t17b": "20270101",
    "t19b": "20270101",
    "t21b": "20270101",
    "t22b": "20270101",
    "t24b": "20270101",
    "t26b": "20270101",
    "t28b": "20270101",
    "t35b": "20270101",
    "t37b": "20270101",
    "t40b": "20270101",
    "t41b": "20270101",
    "t42b": "20270101",
    "t46b": "20270101",
    "t49b": "20270101",
    "t51b": "20270101",
    "t52b": "20270101",
    "t55b": "20270101",
    "t60b": "20270101",
    "t63b": "20270101",
    "t66b": "20270101",
    "t71b": "20270101",
    "t74b": "20270101",
    "t76b": "20270101",
    "t78b": "20270101",
    "t82b": "20270101",
    "t84b": "20270101",
    "t85b": "20270101",
    "t88b": "20270101",
    "t89b": "20270101",
    "t91b": "20270102",
    "t95b": "20270102",
    "t97b": "20270102",
    "t99b": "20270102",
    "u02b": "20270102",
    "u06b": "20270102",
    "u08b": "20270102",
    "u14b": "20270102",
    "u15b": "20270102",
    "u17b": "20270102",
    "u19b": "20270102",
    "u21b": "20270102",
    "u23b": "20270102",
    "u24b": "20270102",
    "u26b": "20270102",
    "u28b": "20270102",
    "u30b": "20270102",
    "u31b": "20270102",
    "u33b": "20270102",
    "u35b": "20270102",
    "u37b": "20270102",
    "u41b": "20270102",
    "u43b": "20270102",
    "u45b": "20270102",
    "u49b": "20270102",
    "u51b": "20270102",
    "u53b": "20270102",
    "u56b": "20270102",
    "u63b": "20270102",
    "u66b": "20270102",
    "u71b": "20270102",
    "u75b": "20270102",
    "u84b": "20270102",
}
TITLES = ROOT / "title-114-r5b.json"
BATCHES = ("pk2", "q3b", "r1b", "r2", *PREVIOUS)


def locations(batch):
    if batch not in BATCHES:
        raise ValueError("Unknown product review")
    return (
        ROOT / f"progress-114-{batch}.json",
        ROOT / f"product-114-{batch}.json",
        ROOT / f"product-114-{batch}-review.json",
    )


class Page(_Anchors):
    def __init__(self):
        super().__init__()
        self.content = {}

    def handle_data(self, data):
        if self.section and self.inner and not self.stopped and data.strip():
            self.content.setdefault(self.section, []).append(data.strip())
        super().handle_data(data)


def terms(text, partners):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    normalized = re.sub(r"(?<![a-z])rifampicin(?![a-z])", "rifampin", normalized)
    return sorted(
        p
        for p in partners
        if re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", normalized)
    )


def reviewed_terms(permit, text, partners):
    digest = hashlib.sha256(text.encode()).hexdigest()
    if (permit, digest) in {
        (
            "衛署藥輸字第025258號",
            "2ff0fecde774a0ef6a311bc9361272693160ed35f4651d716956d65970c80be9",
        ),
        (
            "衛署藥輸字第022882號",
            "ab1ab429f1aad2bbe51f9961bf35ac85f80ed24dc97a53c1657db570a8ce88ef",
        ),
    }:
        return (
            {"levodopa": ["左多巴"]}
            if "levodopa" in partners and "左多巴" in text
            else {}
        )
    if (permit, digest) != (
        "衛部藥輸字第026414號",
        "3bb03080c72653ca08742e853e2c2e354c778623a3211ac84c65fae6d94c4baf",
    ):
        return {}
    # Only the exact Chinese names reviewed in the frozen interaction section.
    # The antacid is one combined exposure. Never infer either single ingredient.
    aliases = {
        "aspirin": ("乙醯水楊酸", "阿斯匹靈"),
        "aluminum and magnesium hydroxide": ("氫氧化鋁/氫氧化鎂",),
    }
    return {
        name: list(tokens)
        for name, tokens in aliases.items()
        if name in partners and all(t in text for t in tokens)
    }


def extract(
    path,
    permit,
    url,
    partners,
    *,
    legacy_scope=False,
    include_pk=False,
    record_stops=False,
):
    receipt = read(path.with_suffix(".json"))
    raw = path.with_suffix(".raw").read_bytes()
    if (
        receipt["source"] != url
        or receipt["code"] != "200"
        or hashlib.sha256(raw).hexdigest() != receipt["sha256"]
    ):
        raise ValueError("Wrong TFDA capture")
    if raw.startswith(b"%PDF"):
        if unquote(receipt["url"]) != url:
            raise ValueError("Unexpected PDF redirect")
        text = path.with_suffix(".txt").read_text(encoding="utf8")
        if permit not in re.sub(r"\s+", "", text):
            if record_stops:
                return {
                    **receipt,
                    "scope": "pdf_permit_unverified" if text.strip() else "pdf_no_text",
                    "hits": [],
                }
            raise ValueError("Unknown PDF permit")
        # A whole-document hit requires manual review of the printed section.
        return {**receipt, "scope": "pdf_text", "hits": terms(text, partners)}
    if (
        unquote(receipt["url"])
        != f"https://mcp.fda.gov.tw/im_detail_1/{permit}?export=opendata"
    ):
        raise ValueError("Unexpected page redirect")
    page = Page()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    if page.permits != [permit] or page.inner:
        raise ValueError("Unverified permit")
    if (
        (
            page.sections.get("7") in ("儲存條件", "儲存方式")
            or (
                page.sections.get("7") == "類別"
                and page.sections.get("8") in ("儲存方式", "儲存條件")
                and page.sections.get("4") == "用法用量"
            )
        )
        and page.sections.get("3") == "使用上注意事項"
        and "交互作用" not in page.sections.values()
    ):
        return {**receipt, "scope": "no_interaction_heading", "hits": []}
    if not page.sections:
        # Paper-only inserts can be linked twice, with packaging files nearby.
        names = {}
        for target, name in re.findall(
            r'href="(/(?:insert/pdfcasefile|fileshow)/[A-Za-z0-9_-]+)">([0-9-]+\.pdf)</a>',
            raw.decode("utf-8-sig"),
        ):
            names.setdefault(name, []).append("https://mcp.fda.gov.tw" + target)
        if len(names) == 1:
            (urls,) = names.values()
            if (
                len(urls) == len(set(urls)) == 2
                and "/insert/pdfcasefile/" in urls[0]
                and "/fileshow/" in urls[1]
            ):
                return {
                    **receipt,
                    "scope": "attachment_index",
                    "hits": [],
                    "attachments": urls,
                }
    if page.sections.get("7") != "交互作用":
        raise ValueError("Unverified label or section")
    sections = {k: " ".join(page.content.get(k, [])) for k in ("1", "3", "7")}
    if not all(sections.values()):
        raise ValueError("Missing product, administration or interaction text")
    hits = terms(sections["7"], partners)
    names = reviewed_terms(permit, sections["7"], partners)
    if names:
        hits = sorted(set(hits) | names.keys())
    # Only this version names the combination under review. Do not split it.
    combination = "trimethoprim/sulfamethoxazole"
    confirmed = (
        permit == "衛署藥輸字第009147號"
        and hashlib.sha256(sections["7"].encode()).hexdigest()
        == "20300c6a52b4997bdfa3d2bcaaef5e9c8d07f515ad3ac2a0c11975254467993b"
        and "co-trimoxazole" in partners
        and combination in sections["7"]
    )
    if confirmed:
        hits = sorted(set(hits) | {"co-trimoxazole"})
    aspirin = (
        permit == "衛署藥製字第040699號"
        and hashlib.sha256(sections["7"].encode()).hexdigest()
        == "7f9dc65debd005d0cff7a8d014432029aee0afe744c61f30ce93a5ba911ebe37"
        and "aspirin" in partners
        and "acetylsalicylic acid" in sections["7"]
    )
    if aspirin:
        hits = sorted(set(hits) | {"aspirin"})
    matches = {"7": hits}
    if include_pk and page.sections.get("11") == "藥物動力學特性":
        text = " ".join(page.content.get("11", []))
        if text:
            sections["11"] = text
            matches["11"] = terms(text, partners)
    return {
        **receipt,
        **(
            {"reviewed_combination": {"co-trimoxazole": combination}}
            if confirmed
            else {}
        ),
        **(
            {"reviewed_synonym": {"aspirin": "acetylsalicylic acid"}} if aspirin else {}
        ),
        **({"reviewed_chinese": names} if names else {}),
        **({"section_hits": matches} if include_pk else {}),
        "scope": "no_information"
        if not legacy_scope
        and re.fullmatch(
            r"(?:[(（]依文獻記載[)）]\s*)?目前尚無資[訊料]。?",
            sections["7"].strip().strip("\ufeff").strip(),
        )
        else "html_section_7",
        "section_sha256": {
            k: hashlib.sha256(v.encode()).hexdigest() for k, v in sections.items()
        },
        "hits": sorted({p for names in matches.values() for p in names}),
    }


class _CohortReplay:
    """Keep validated, read-only cohort inputs local to one traversal."""

    def __init__(self):
        raw = (ROOT / "progress-114.json").read_bytes()
        self.base_sha = hashlib.sha256(raw).hexdigest()
        self.base = json.loads(raw)
        identity = (ROOT / "identity-114.json").read_bytes()
        self.identity_sha = hashlib.sha256(identity).hexdigest()
        if self.base["identity_sha256"] != self.identity_sha or self.base[
            "volume_sha256"
        ] != SHA(ROOT / "volume-114.json"):
            raise ValueError("Invalid cohort chain")
        self.exemplars = json.loads(identity)["exemplars"]
        self.batches = {}

    def load(self, batch):
        if batch not in self.batches:
            patch = read(locations(batch)[0])
            if (
                patch["from"] != self.base["snapshot"]
                or patch["prior_sha256"] != self.base_sha
                or patch["through"]
                != CAPTURE_DATES.get(batch, "20261231") + "-" + batch
            ):
                raise ValueError("Invalid cohort chain")
            self.batches[batch] = (
                self.base["seats"] | patch["seats"],
                self.base["evidence"] | patch["evidence"],
                patch["snapshot"],
            )
        return self.batches[batch]


def cohort(batch="pk2"):
    return _CohortReplay().load(batch)


def _arm_states(study):
    states = {}
    for status in ("after", "held"):
        for partner, pmids in study[status].items():
            for pmid in pmids:
                key = (partner, pmid)
                if key in states:
                    raise ValueError("Ambiguous study arm")
                states[key] = "counted" if status == "after" else "held"
    return states


def study_delta(batch):
    """Queue each changed study arm once, retaining every affected product."""
    replay = _CohortReplay()
    prior = PREVIOUS[batch]
    old, before, source = replay.load(prior)
    seats, after, target = replay.load(batch)
    for version, snapshot in ((prior, source), (batch, target)):
        path, index_path, _ = locations(version)
        index = read(index_path)
        if index["patch_sha256"] != SHA(path) or index["snapshot"] != snapshot:
            raise ValueError("Stale product snapshot")
    if old.keys() != seats.keys():
        raise ValueError("Changed cohort seats")
    products = {}
    for seat, row in sorted(seats.items()):
        name, code = row["name"], row["example_code"]
        if (name, code) != (old[seat]["name"], old[seat]["example_code"]):
            raise ValueError("Changed representative")
        products.setdefault(name, {})[seat] = code
    changes = []
    for name, codes in sorted(products.items()):
        left, right = _arm_states(before[name]), _arm_states(after[name])
        for partner, pid in sorted(left.keys() | right.keys()):
            key = (partner, pid)
            if left.get(key) != right.get(key):
                changes.append(
                    {
                        "name": name,
                        "partner": partner,
                        "pmid": pid,
                        "products": codes,
                        "before": left.get(key),
                        "after": right.get(key),
                    }
                )
    return {
        "prior": prior,
        "batch": batch,
        "source": source,
        "target": target,
        "clinical_transfer": False,
        "changes": changes,
    }


def targets(seats, batch):
    ids = {k for k, v in seats.items() if v["after"] >= 3}
    if batch == "q3b":
        ids -= read(INDEX)["records"].keys()
    return ids


def changed_products(seats, studies, batch, replay):
    old, prior, _ = replay.load(PREVIOUS[batch])
    return {
        k
        for k, v in seats.items()
        if v["after"] >= 3
        and (
            old[k]["after"] < 3
            or any(
                studies[v["name"]][field] != prior[v["name"]][field]
                for field in ("after", "held")
            )
        )
    }


# A timeout is an observation about transport only. Replay the original
# attempt even if a later batch has retrieved the same permit successfully.
RETRY_LOGS = {
    "s39b": "e4838700d12f50d9327d9258bbd92fbb7aa3bb2b696fff088cffbc5e191eb5f4",
    "s38b": "bc1236e5e9cf20f7d0ea69ea743f127cae88d6683d81f04dfeb789c3c04519c1",
    "s37b": "99e1959b5dd36727162e7a475419f4777f74af7ac269a0c4e73fd781dd7d2f3b",
    "s34b": "872501fcf40a29709d309dd74bcf3c6ec9f2c85c520af1a49675685ef2e6b64f",
    "s35b": "d41325fef00034708f999276f45f663bc868b7e8e1a8ab658e09d8d4483075bb",
    "s36b": "4d30b505de167b013dd668c5b7f97fb21537b4a36d59b18a1177ab7a3b84f010",
    "s33b": "cd49f7fb793005f78f45f8d0e0eeb9d76166c8d918f9a03e9d53a3a6ea538694",
    "s32b": "4866246890ce81e6f04e96a43960a87acef21a183921cbf40e1f360f3e7c2322",
    "s31b": "309f3c01f9c4ac959560bf1f93da171e65063004a4574508d2c75975b8347733",
    "s30b": "cd986470887fb7c0c3b16bc1b24abc781dac45f1f9330083664d36952e33ed51",
    "s29b": "004ec908eac9d25e5e268e06eaa03f5e1add3f1ea18c67d93ca8e2eb187138cf",
    "s28b": "e04e446ab6e3971857dc8f37dc933eb495ff1930e7c2ceb6496cbb8b5defa936",
    "s27b": "62bbf883354601d976fcc56afe138c40edee0c309424e7e9cb42e81e54a67dc1",
    "s26b": "1936dbf4b28bb3d20ff84a1b3acdbfe3ed174bd83ba284e3aaf5ec467522793d",
    "s25b": "7dcc6283ba1c128f19c40d2a9dfe994439ddaa5b32cc715604cd7b56333a4800",
    "s24b": "c08155959877c86f067cc8355bcc88e5b0860552eb1e975043cb08a92befc4f2",
    "s23b": "f2b2f1d56030fd843126fce7d57882436eadfbeac70e91fc188b91c353ff5456",
    "s22b": "41087cdd82b5b2195571aa7f008e6b6c0530460c9a510040d3e9279f269215ec",
    "s21b": "bda14d6936f591b5259d6e21fa498f41f1c9f60f6f0847b76e3d463de0c5be9c",
}


def split_attempts(doc, seats):
    """Only first failures for eligible products belong in the new index."""
    attempts = doc["attempts"]
    repeated = doc.get("retry_of", {})
    candidates = set(doc.get("candidates", []))
    if (
        not (repeated.keys() | candidates) <= attempts.keys()
        or candidates != {key for key in attempts if seats[key]["after"] < 3}
        or repeated.keys() & candidates
    ):
        raise ValueError("Invalid retry cohort")
    new = {
        k: a for k, a in attempts.items() if k not in candidates and k not in repeated
    }
    return new, {k: (digest, attempts[k]) for k, digest in repeated.items()}


def append_attempts(notes, records, retries):
    for key, (digest, attempt) in retries.items():
        record = records.get(key, {})
        original = record.get("retrieval_pending")
        if not original or record["captures"]:
            raise ValueError("Retry without a pending insert")
        history = notes["seats"][key].setdefault("attempt_history", [original])
        last = history[-1]
        if (
            digest != last["receipt_sha256"]
            or last["receipt_sha256"] == attempt["receipt_sha256"]
            or any(last[k] != attempt[k] for k in ("key", "code", "permit"))
            or last.get("source") != attempt.get("source")
            or last.get("sources") != attempt.get("sources")
            or any(
                datetime.fromisoformat(r["observed"])
                <= datetime.fromisoformat(last["observed"])
                for r in attempt.get("receipts", [])
            )
            or datetime.fromisoformat(attempt["observed"])
            <= datetime.fromisoformat(last["observed"])
        ):
            raise ValueError("Broken retry chain")
        history.append(attempt)


def group_timeouts(rows):
    """One seat can have multiple versions. Bind all of them in URL order."""
    if len(rows) == 1:
        return rows[0]
    ordered = sorted(rows, key=lambda row: row["source"])
    urls = [row["source"] for row in ordered]
    if len(set(urls)) != len(urls):
        raise ValueError("Duplicate timeout source")
    digest = hashlib.sha256(
        b"".join(bytes.fromhex(r["receipt_sha256"]) for r in ordered)
    )
    return {
        **{k: ordered[0][k] for k in ("key", "code", "permit")},
        "observed": max((r["observed"] for r in ordered), key=datetime.fromisoformat),
        "sources": urls,
        "reason": "timeout_no_response",
        "receipt_sha256": digest.hexdigest(),
        "receipts": ordered,
    }


def timeout_attempts(raw):
    """Keep the receipt hash and public fields only, never raw curl diagnostics."""
    observed = {}
    for line in raw.read_bytes().splitlines():
        row = json.loads(line)
        if set(row) != {
            "key",
            "code",
            "permit",
            "source",
            "observed",
            "exit_code",
            "bytes",
            "error",
        }:
            raise ValueError("Unexpected timeout fields")
        key = row["key"]
        if not row.pop("error").startswith("curl: (28) Operation timed out"):
            raise ValueError("Invalid timeout receipt")
        observed.setdefault(key, []).append(
            {
                **row,
                "reason": "timeout_no_response",
                "receipt_sha256": hashlib.sha256(line).hexdigest(),
            }
        )
    if not observed:
        raise ValueError("Empty timeout ledger")
    return {key: group_timeouts(rows) for key, rows in observed.items()}


def validate_attempts(attempts, seats, products=None):
    if products is None:
        products = read(ROOT / "identity-114.json")["exemplars"]
    for key, attempt in attempts.items():
        if key not in seats:
            raise ValueError("Unknown timeout seat")
        code = seats[key]["example_code"]
        product = products[code]
        urls = list(ATC["links"](product["inserts"]))
        rows = attempt.get("receipts", [attempt])
        if (
            not urls
            or [r["source"] for r in rows] != urls
            or group_timeouts(rows) != attempt
        ):
            raise ValueError("Unbound insert timeout")
        for row in rows:
            if (
                row["key"] != key
                or row["code"] != code
                or row["permit"] != product["permit"]
                or datetime.fromisoformat(row["observed"]).tzinfo is None
                or type(row["exit_code"]) is not int
                or type(row["bytes"]) is not int
                or row["exit_code"] != 28
                or row["bytes"] != 0
                or row["reason"] != "timeout_no_response"
                or not re.fullmatch("[0-9a-f]{64}", row["receipt_sha256"])
            ):
                raise ValueError("Unbound insert timeout")


def timeout_ledger(raw, batch):
    """Classify new, repeated and below-threshold attempts against frozen products."""
    attempts = timeout_attempts(raw)
    seats = cohort(batch)[0]
    validate_attempts(attempts, seats)
    prior = PREVIOUS[batch]
    index, notes = extend_review(read(locations(prior)[2]), batch=prior)
    repeated = {}
    candidates = []
    for key in attempts:
        if seats[key]["after"] < 3:
            candidates.append(key)
        elif key in index["records"]:
            record = index["records"][key]
            if "retrieval_pending" not in record:
                raise ValueError("Cannot replace an existing insert with a timeout")
            history = notes["seats"][key].get(
                "attempt_history", [record["retrieval_pending"]]
            )
            repeated[key] = history[-1]["receipt_sha256"]
    doc = {
        "identity_sha256": SHA(ROOT / "identity-114.json"),
        "attempts": attempts,
        **({"retry_of": repeated} if repeated else {}),
        **({"candidates": sorted(candidates)} if candidates else {}),
    }
    _, retries = split_attempts(doc, seats)
    append_attempts(notes, index["records"], retries)
    return doc


def pending_inserts(batch, seats, replay, cache=None):
    if batch not in RETRY_LOGS:
        return {}, {}
    path = ROOT / f"insert-retry-{batch}.json"
    doc = read(path)
    if SHA(path) != RETRY_LOGS[batch] or doc["identity_sha256"] != replay.identity_sha:
        raise ValueError("Changed insert retry ledger")
    attempts = doc["attempts"]
    validate_attempts(attempts, seats, replay.exemplars)
    if cache:
        raw = cache.parent / f"{batch[:-1]}retry-fail.jsonl"
        if raw.exists() and timeout_attempts(raw) != attempts:
            raise ValueError("Changed timeout receipts")
    return split_attempts(doc, seats)


def inherited_pending(batch, selected, replay):
    """A new study for an existing seat does not imply a new insert request."""
    carried = {}
    while selected and batch in PREVIOUS:
        batch = PREVIOUS[batch]
        if batch not in RETRY_LOGS:
            continue
        earlier, _ = pending_inserts(batch, replay.load(batch)[0], replay)
        for key in selected.intersection(earlier):
            if key in carried:
                raise ValueError("Duplicate original insert failure")
            carried[key] = earlier[key]
    return carried


def capture(cache, batch="pk2"):
    replay = _CohortReplay()
    seats, studies, snapshot = replay.load(batch)
    selected = (
        changed_products(seats, studies, batch, replay)
        if batch in PREVIOUS
        else targets(seats, batch)
    )
    volume = read(ROOT / "volume-114.json")["groups"]
    ids = replay.exemplars
    pending, _ = pending_inserts(batch, seats, replay, cache)
    if not pending.keys() <= selected:
        raise ValueError("Unexpected insertion delay")
    pending.update(inherited_pending(batch, selected - pending.keys(), replay))
    records = {}
    for key, seat in seats.items():
        if key not in selected:
            continue
        code = seat["example_code"]
        product = ids[code]
        item = volume[key[:4]]["top"][int(key[-1]) - 1]
        partners = studies[seat["name"]]["after"]
        if (
            code != item["example_code"]
            or item["name"] != seat["name"]
            or len(partners) != seat["after"]
        ):
            raise ValueError("Exemplar mismatch")
        probes = set(partners)
        if batch not in ("pk2", "q3b"):
            probes.update(studies[seat["name"]]["held"])
            if seat["name"] == "GABAPENTIN":
                probes.update(("probenecid", "cimetidine"))
        captures = (
            []
            if key in pending
            else [
                extract(
                    cache / f"{key}-{n}",
                    product["permit"],
                    url,
                    probes,
                    legacy_scope=batch == "pk2",
                    include_pk=batch == "r2" or batch in PREVIOUS,
                    record_stops=batch in PREVIOUS,
                )
                for n, url in enumerate(ATC["links"](product.get("inserts", [])), 1)
            ]
        )
        records[key] = {
            "name": seat["name"],
            "code": code,
            "ingredient": item["example_ingredient"],
            "form": product["form"],
            "identity": seat["identity"],
            "permit": product.get("permit"),
            "captures": captures,
            **({"retrieval_pending": pending[key]} if key in pending else {}),
        }
    return {
        "patch_sha256": SHA(locations(batch)[0]),
        "snapshot": snapshot,
        "records": records,
    }


def checked(index, notes, batch="pk2"):
    seats, studies, snapshot = cohort(batch)
    _, path, _ = locations(batch)
    if (
        index["patch_sha256"] != SHA(locations(batch)[0])
        or index["snapshot"] != snapshot
        or notes["index_sha256"] != SHA(path)
        or index != read(path)
    ):
        raise ValueError("Stale review or index")
    records = index["records"]
    if (
        records.keys() != targets(seats, batch)
        or notes["seats"].keys() != records.keys()
    ):
        raise ValueError("Incomplete review")
    for k, decision in notes["seats"].items():
        entry = records[k]
        fields = {"next_step", "route", "pairs"}
        if batch not in ("pk2", "q3b"):
            fields.add("withheld")
        if set(decision) != fields:
            raise ValueError("Invalid decision fields")
        if entry["code"] != seats[k]["example_code"] or not decision["next_step"]:
            raise ValueError("Missing next step or wrong exemplar")
        pairs = decision["pairs"]
        withheld = decision.get("withheld", {})
        if pairs.keys() & withheld.keys():
            raise ValueError("Ambiguous review")
        if batch not in ("pk2", "q3b") and pairs.keys() | withheld.keys() != {
            h for c in entry["captures"] for h in c["hits"]
        }:
            raise ValueError("Unclassified label hit")
        for partner, stop in withheld.items():
            if (
                not stop["reason"]
                or not stop["next_step"]
                or not any(partner in c["hits"] for c in entry["captures"])
            ):
                raise ValueError("Missing label or stop")
            if stop["status"] == "unresolved":
                ids = studies[entry["name"]]["held"].get(partner)
                if not ids or stop["pmids"] != ids:
                    raise ValueError("Missing disputed study")
            elif stop["status"] == "pending":
                ids = studies[entry["name"]]["after"].get(partner)
                if not ids or stop["pmids"] != ids:
                    raise ValueError("Missing candidate study")
            elif stop["status"] == "no_matched_study":
                receipts = read(ROOT / "r1-receipts.json")
                if (
                    partner in studies[entry["name"]]["after"]
                    or partner in studies[entry["name"]]["held"]
                    or not stop["searches"]
                    or any(
                        key not in receipts
                        or partner not in receipts[key]["q"].casefold()
                        or entry["name"].lower() not in receipts[key]["q"].casefold()
                        for key in stop["searches"]
                    )
                ):
                    raise ValueError("Unbound search")
            else:
                raise ValueError("Unknown stop")
        if pairs and (
            entry["identity"] != "concordant_fields"
            or len(entry["captures"]) != 1
            or entry["captures"][0]["scope"] not in ("html_section_7", "pdf_text")
            or decision["route"] != "oral"
            or entry["form"] in ("點耳液劑", "點眼液劑")
            or not entry["permit"]
        ):
            raise ValueError("Unresolved product")
        for partner, link in pairs.items():
            if partner not in entry["captures"][0]["hits"] or link[
                "pmid"
            ] not in studies[entry["name"]]["after"].get(partner, []):
                raise ValueError("Unbound label or study")
            if (
                link["status"]
                not in ("direction_only", "different_conditions", "source_difference")
                or not link["limits"]
            ):
                raise ValueError("Unknown adjudication")
    return records


def fulltext_receipt(path, pmid, *, detail=False):
    """Summarize an MCP response without crediting an access notice as text."""
    response = read(path)
    if (
        response.get("tool") != "get_fulltext"
        or response.get("identifiers", {}).get("pmid") != pmid
    ):
        raise ValueError("Wrong full text response")
    body = (response.get("content") or "").strip()
    status = "unavailable"
    if body.casefold().startswith("not available for public api users"):
        status = "access_notice"
    elif (
        detail
        and (response.get("section_selection") or {}).get("status") == "not_found"
    ):
        status = "section_not_found"
    elif detail and re.fullmatch(
        r"(?:#{1,6}\s*Full Text\s+)?The Full Text of this article is available as a PDF(?:\s*\([\d.]+\s*[KMG]?B\))?\.?",
        " ".join(body.split()),
        flags=re.IGNORECASE,
    ):
        status = "pdf_pointer_only"
    elif body:
        headings = {
            (s.get("title") or "").strip().casefold()
            for s in response.get("content_sections", []) or []
            if (s.get("content") or "").strip()
        }
        if headings:
            status = (
                "references_only"
                if headings <= {"references", "selected references", "bibliography"}
                else "preview_only"
            )
    return {"sha256": SHA(path), "response": status}


def followups(seat, review, through=LATEST):
    """Only include rechecks published by the requested product snapshot."""
    allowed = {locations(batch)[0] for batch in BATCHES[: BATCHES.index(through) + 1]}
    expected = {
        k: v for k, v in review["pairs"].items() if v["status"] == "source_difference"
    }
    result = {}
    for path, patch, notes, receipts in (
        (RECHECK, NEXT_PATCH, NOTES, RECEIPTS),
        (
            ROOT / "source-recheck-r1b.json",
            *locations("r1b")[::2],
            ROOT / "r1-receipts.json",
        ),
        (
            ROOT / "source-recheck-r2.json",
            *locations("r2")[::2],
            ROOT / "r2-recheck-receipts.json",
        ),
        (
            ROOT / "source-recheck-r4.json",
            *locations("r4")[::2],
            ROOT / "r4-recheck-receipts.json",
        ),
        (
            ROOT / "source-recheck-r7c.json",
            *locations("r7c")[::2],
            ROOT / "r7c-receipts.json",
        ),
        (
            ROOT / "source-recheck-r8b.json",
            *locations("r8b")[::2],
            ROOT / "r8-receipts.json",
        ),
        (
            ROOT / "source-recheck-s10b.json",
            *locations("s10b")[::2],
            ROOT / "s10-receipts.json",
        ),
        (
            ROOT / "source-recheck-s11c.json",
            *locations("s11c")[::2],
            ROOT / "s11c-receipts.json",
        ),
        (
            ROOT / "source-recheck-s12.json",
            *locations("s12")[::2],
            ROOT / "s12-receipts.json",
        ),
        (
            ROOT / "source-recheck-s13b.json",
            *locations("s13b")[::2],
            ROOT / "s13-receipts.json",
        ),
        (
            ROOT / "source-recheck-s15b.json",
            *locations("s15b")[::2],
            ROOT / "s15-receipts.json",
        ),
        (
            ROOT / "source-recheck-s16b.json",
            *locations("s16b")[::2],
            ROOT / "s16-receipts.json",
        ),
        (
            ROOT / "source-recheck-s20b.json",
            *locations("s20b")[::2],
            ROOT / "s20-receipts.json",
        ),
        (
            ROOT / "source-recheck-s46b.json",
            *locations("s46b")[::2],
            ROOT / "s46-receipts.json",
        ),
    ):
        if patch not in allowed:
            continue
        document = read(path)
        if (
            document["review_sha256"] != SHA(notes)
            or document["receipts_sha256"] != SHA(receipts)
            or document["snapshot"] != read(patch)["snapshot"]
            or document["patch_sha256"] != SHA(patch)
        ):
            raise ValueError("Stale follow-up")
        checks = document["seats"].get(seat, {})
        if not checks:
            continue
        prior = read(notes)["seats"][seat]["pairs"]
        searches = read(receipts)
        for key, check in checks.items():
            search = searches[check["search"]]
            if (
                key in result
                or key not in expected
                or expected[key] != prior.get(key)
                or check["original"] != expected[key]["pmid"]
                or not {
                    check["original"],
                    *check["reviewed"],
                    *check.get("excluded", {}),
                }
                <= set(search["pmids"])
                or check["status"] != "unresolved"
                or not check["limits"]
                or not check["next_step"]
            ):
                raise ValueError("Unbound follow-up")
            result[key] = {
                **check,
                "snapshot": document["snapshot"],
                "observed": search["observed"],
            }
    if result.keys() != expected.keys():
        raise ValueError("Missing source difference")
    return result


ADJUDICATION = ROOT / "product-114-r1b-adjudicated.json"


def pdf_interactions(text):
    """Read only the printed interaction section in the reviewed Taiwan insert."""
    parts = text.split("【藥物交互作用】")
    if len(parts) != 2 or "【" not in parts[1]:
        raise ValueError("Missing or ambiguous PDF boundaries")
    return parts[1].split("【", 1)[0].strip()


ADAPALENE_GEL = ("AC46314321", "衛署藥製字第046314號", "外用凝膠劑")
ADAPALENE_GEL_HASH = "16dd8b64fdf4ce093e3e49dd113f1a00449e378fda2c739ef133a6ccd7484ff9"


def validate_case(key, row, case, identity, cache):
    oral = case["route"] == "oral" and row["form"] in {
        "膜衣錠",
        "錠劑",
        "糖衣錠",
        "腸溶糖衣錠",
        "腸溶膜衣錠",
        "持續性藥效膠囊劑",
        "持續性藥效錠",
        "膠囊劑",
        "持續性藥效膜衣錠",
        "緩釋錠",
        "軟膠囊劑",
        "顆粒劑",
    }
    injection = case["route"] == "injection" and (
        row["form"] in {"注射劑", "凍晶注射劑"}
        or (
            row["form"] == "注射液劑"
            and row["code"] == "BC26095208"
            and (row["permit"], case.get("administration_sha256")) == PASIREOTIDE_INSERT
        )
    )
    skin_gel = (
        case["route"] == "topical"
        and (row["code"], row["permit"], row["form"]) == ADAPALENE_GEL
    )
    if (
        any(case.get(f) != row[f] for f in ("code", "permit", "ingredient", "form"))
        or not row["permit"]
        or identity.get("permit") != row["permit"]
        or not (oral or injection or skin_gel)
        or len(row["captures"]) != 1
        or not case["next_step"]
    ):
        raise ValueError("Wrong product or route")
    source = row["captures"][0]
    if source["sha256"] != case["sha256"]:
        raise ValueError("Mismatched insert")
    if source["scope"] == "html_section_7":
        if case["locator"] not in ("7", "11") or case["section_sha256"] != source[
            "section_sha256"
        ].get(case["locator"]):
            raise ValueError("Mismatched label section")
    elif source["scope"] == "pdf_text" and case["locator"] == "【藥物交互作用】":
        if cache:
            path = cache / f"{key}-1.txt"
            section = pdf_interactions(path.read_text(encoding="utf8"))
            if (
                SHA(path.with_suffix(".raw")) != source["sha256"]
                or hashlib.sha256(section.encode()).hexdigest()
                != case["section_sha256"]
                or set(terms(section, case["pairs"])) != case["pairs"].keys()
            ):
                raise ValueError("Wrong PDF section")
    else:
        raise ValueError("No interaction section")
    if skin_gel and (
        source["sha256"] != ADAPALENE_GEL_HASH
        or source["scope"] != "html_section_7"
        or identity.get("cancelled")
        or identity.get("ingredients") != ["ADAPALENE"]
        or row["name"] != "ADAPALENE"
        or row["identity"] != "concordant_fields"
        or any(
            not case.get(field) or case[field] != source["section_sha256"].get(section)
            for field, section in (
                ("composition_sha256", "1"),
                ("administration_sha256", "3"),
            )
        )
    ):
        raise ValueError("Unverified skin gel")
    if injection and (
        source["scope"] != "html_section_7"
        or not case.get("administration_sha256")
        or case["administration_sha256"] != source["section_sha256"].get("3")
        or not case.get("composition_sha256")
        or case.get("composition_sha256") != source["section_sha256"].get("1")
        or identity.get("cancelled")
        or (
            identity.get("ingredients") != [row["name"]]
            and not (
                row["identity"] == "review"
                and identity.get("flags") == ["ingredient"]
                and identity.get("forms") == [row["form"]]
                and (
                    (
                        identity.get("ingredients") == [row["name"] + " HYDROCHLORIDE"]
                        and row["ingredient"].startswith(row["name"] + " HCL ")
                    )
                    or (
                        row["name"] == "EPINEPHRINE"
                        and row["permit"] == "衛署藥製字第000480號"
                        and row["ingredient"]
                        == "EPINEPHRINE (=ADRENALIN=EPIRENAMINE) 1 MG/ML"
                        and identity["ingredients"]
                        == ["EPINEPHRINE (ADRENALINEPIRENAMINE)"]
                    )
                )
                and case.get("ingredient_review")
            )
        )
    ):
        raise ValueError("Unverified injection")
    if "title_review" in case:
        title = case["title_review"]
        document = read(TITLES)
        names = document["records"].get(row["code"])
        if (
            row["identity"] != "review"
            or identity["flags"] != ["title"]
            or "ingredient_review" in case
            or identity["cancelled"]
            or identity["ingredients"] != [row["name"]]
            or identity["forms"] != [row["form"]]
            or source["scope"] != "html_section_7"
            or not names
            or document["identity_sha256"] != SHA(ROOT / "identity-114.json")
            or title["audit_sha256"] != SHA(TITLES)
            or any(names[f] != row[f] for f in ("permit", "ingredient", "form"))
            or names["status"] not in ("quotes", "reviewed_mark")
            or names["status"]
            != ATC["M"]["title_result"](row["code"], names["nhi"], names["tfda"])
            or title["status"] != names["status"]
            or not title["basis"]
            or title["section_sha256"] != source["section_sha256"]["1"]
            or title["administration_sha256"] != source["section_sha256"]["3"]
        ):
            raise ValueError("Unverified title basis")
        return
    match = case.get("ingredient_review")
    if row["identity"] == "concordant_fields" and not match:
        return
    if (
        row["identity"] != "review"
        or identity["flags"] != ["ingredient"]
        or not match
        or source["scope"] != "html_section_7"
        or match["registered"] != identity["ingredients"]
        or not match["basis"]
        or match["section_sha256"] != source["section_sha256"]["1"]
        or match["administration_sha256"] != source["section_sha256"]["3"]
    ):
        raise ValueError("Unverified ingredient basis")


def adjudicate(document, cache=None):
    """Resolve only the pending label/PMID checks, keeping the source ledger intact."""
    _, idx, review = locations("r1b")
    identity = ROOT / "identity-114.json"
    if (
        document["index_sha256"] != SHA(idx)
        or document["notes_sha256"] != SHA(review)
        or document["identity_sha256"] != SHA(identity)
    ):
        raise ValueError("Stale adjudication")
    index, notes = read(idx), read(review)
    records = checked(index, notes, "r1b")
    entries = read(identity)["exemplars"]
    pending = {
        k: {p: v["pmids"] for p, v in d["withheld"].items() if v["status"] == "pending"}
        for k, d in notes["seats"].items()
    }
    if document["seats"].keys() != {k for k, v in pending.items() if v}:
        raise ValueError("Changed pending seats")
    for key, case in document["seats"].items():
        row = records[key]
        validate_case(key, row, case, entries[row["code"]], cache)
        note = notes["seats"][key]
        if (
            note["route"] not in ("pending", "oral")
            or case["pairs"].keys() != pending[key].keys()
        ):
            raise ValueError("Changed pending scope")
        for partner, link in case["pairs"].items():
            if (
                link["pmids"] != pending[key][partner]
                or not link["limits"]
                or link["status"] not in ("direction_only", "different_conditions")
            ):
                raise ValueError("Unbound comparison")
            del note["withheld"][partner]
            note["pairs"][partner] = {**link, "pmid": link["pmids"][0]}
        note["route"] = case["route"]
        note["next_step"] = case["next_step"]
        note["label_locator"] = case["locator"]
        if "ingredient_review" in case:
            note["ingredient_review"] = case["ingredient_review"]
    return index, notes


def verify_eye_trial_stop(row, case, partners):
    """Bind the reviewed ophthalmic trial to a stop on the injection label."""
    stop = case.get("withheld", {}).get("guanethidine", {})
    (capture,) = row["captures"]
    if (
        row["permit"] != "衛署藥製字第000480號"
        or case["route"] != "injection"
        or case["locator"] != "7"
        or "guanethidine" not in capture["section_hits"]["7"]
        or stop.get("status") != "route_mismatch"
        or stop.get("study_route") != "ophthalmic"
        or stop.get("pmids") != ["352088"]
        or partners.get("guanethidine") != stop["pmids"]
        or stop.get("section_sha256") != capture["section_sha256"]["7"]
        or stop.get("abstract_sha256")
        != "80cf5387c79ee4c7a901c0368230d010d586a462a257357b9537846f21a15df9"
        or not stop.get("reason")
        or not stop.get("next_step")
    ):
        raise ValueError("Unbound ophthalmic trial on injection label")


def verify_current_links(review, evidence):
    """Stop inherited links if later research changes their evidence status."""
    for partner, link in review["pairs"].items():
        if link["pmid"] not in evidence["after"].get(partner, []):
            raise ValueError("Prior product link needs renewed review")
    for partner, stop in review["withheld"].items():
        if stop["status"] == "route_mismatch" and stop["pmids"] != evidence[
            "after"
        ].get(partner):
            raise ValueError("Route mismatch needs renewed review")
        if stop["status"] == "prodrug_unverified" and stop["pmids"] != evidence[
            "after"
        ].get(partner):
            raise ValueError("Prodrug identity needs renewed review")
        if stop["status"] == "background_regimen" and stop["pmids"] != evidence[
            "after"
        ].get(partner):
            raise ValueError("Background regimen needs renewed review")
        if stop["status"] == "unresolved" and stop["pmids"] != evidence["held"].get(
            partner
        ):
            raise ValueError("Prior dispute needs renewed review")


GLUCAGON_INSERT = (
    "衛署菌疫輸字第000735號",
    "58da3e84bf8bc12f36f7059baff7b8a7b77bcca3a53a6ec7c291966d10b6d62f",
)
# Section 3 mentions IV glucose after nonresponse, not IV glucagon for rescue.
EPIRUBICIN_INSERT = (
    "衛署藥製字第047003號",
    "eba202370ff255396b60b513b2a71ea6abd41cf6e52f1d26bed04ff0c210d257",
)
PASIREOTIDE_INSERT = (
    "衛署藥輸字第026095號",
    "bb4efad1476e48760d35db2aa9cd926e614d068fea82967aacdaa9bb30ba5d31",
)
MITOMYCIN_INSERT = (
    "衛部藥輸字第028315號",
    "c675dab16b98dd2a4a31928ada6bfe364f249fbca038b14a4c0e0f423735bd33",
)
REVIEWED_INDICATION_ROUTES = {
    MITOMYCIN_INSERT: {
        "general_administration": [
            "intravenous",
            "intraarterial",
            "intrapleural",
            "intraperitoneal",
        ],
        "bladder_instillation": ["intravesical"],
    },
    EPIRUBICIN_INSERT: {
        "systemic_chemotherapy": ["intravenous"],
        "bladder_instillation": ["intravesical"],
    },
    GLUCAGON_INSERT: {
        "severe_hypoglycemia": ["subcutaneous", "intramuscular"],
        "diagnostic_gastrointestinal_motility": ["intravenous", "intramuscular"],
    },
}
RANIBIZUMAB_INSERT = (
    "衛部菌疫輸字第000990號",
    "f1e6306052d7f6d492d111d5436fa81e580a2bbb5bab9806f7474ca9fa66ce92",
)
# Section 3 warns against IV use. Only the subcutaneous route is labeled.
GLARGINE_INSERT = (
    "衛部菌疫輸字第001011號",
    "a8ff2630e5e691f6841956b8e7daac587bcb9de708d9e19fefc6fd71a16a6c6f",
)
ASPART_INSERT = (
    "衛署菌疫輸字第000823號",
    "561d4d57634109a7e98871756fe71beac3fc7a79b7fa3d9cfc30c38d666783ab",
)
REVIEWED_INJECTION_ROUTES = {
    MITOMYCIN_INSERT: [
        "intravenous",
        "intraarterial",
        "intrapleural",
        "intraperitoneal",
        "intravesical",
    ],
    ASPART_INSERT: ["subcutaneous", "intravenous"],
    GLARGINE_INSERT: ["subcutaneous"],
    EPIRUBICIN_INSERT: ["intravenous", "intravesical"],
    PASIREOTIDE_INSERT: ["subcutaneous"],
    RANIBIZUMAB_INSERT: ["intravitreal"],
    (
        "衛部菌疫輸字第000969號",
        "ba8cd724bbfc0aba8d6dc787f29492ff195bee3cbe920bf52050b7ac78ac6df4",
    ): ["intramuscular", "intradermal"],
    (
        "衛署菌疫輸字第000936號",
        "86dfac627536e8e7aa8e3972702de480ca879e01863db81ed4928793e6a290b5",
    ): ["intravitreal"],
    GLUCAGON_INSERT: ["subcutaneous", "intramuscular", "intravenous"],
    (
        "內衛藥製字第006513號",
        "2afafe30c2c4ec8cd56243df3e04199a2bd618c377fc5b955082f931c3f5ff1a",
    ): ["subcutaneous", "intramuscular", "intravenous"],
}


# Visual page review is bound to BOTH inserts. It does not change text extraction
# results, establish which version is approved, or attest to an interaction.
THIAMINE_PAGES = (
    "e3045e4361366ba008ed9c97cabefc97758a7abbf16b2612b2b756a3d533b36f",
    "b831af566224452f1911294288c545bc653e6ea435222ed3221062f6403497d7",
)
OXYTOCIN_PAGES = (
    "d868efa08f19156913d68a81a91c57ab2eee13a77df2f35c101d3b50706d2cd3",
    "2c259c59d14dff127e6e031470cd4cf162f0fd9a944964ad75801172df02103e",
)


UREA_CREAM = ("A020892343", "衛署藥製字第020892號", "乳膏劑")
UREA_CREAM_HASH = "d132dd40e42f5a6b106c02f192fcb1ea56391378460ca5ebb19cd48971ad7d6c"


def screen_routes(row, product_route, partners, screen):
    """Compare the representative's own route to each study, never the partner's."""
    forms = {
        "錠劑": "oral",
        "膜衣錠": "oral",
        "糖衣錠": "oral",
        "腸溶糖衣錠": "oral",
        "持續性藥效膜衣錠": "oral",
        "持續性藥效錠": "oral",
        "膠囊劑": "oral",
        "腸溶微粒膠囊劑": "oral",
        "注射劑": "injection",
        "乾粉注射劑": "injection",
        "凍晶注射劑": "injection",
        "注射液劑": "injection",
        "軟膠囊劑": "oral",
        "顆粒劑": "oral",
        "眼用液劑": "ophthalmic",
        "點眼液劑": "ophthalmic",
        "點眼懸液劑": "ophthalmic",
        "軟膏劑": "topical",
        "乳膏劑": "topical",
        "外用凝膠劑": "topical",
        "陰道錠": "vaginal",
        "口腔氣化噴霧劑": "inhaled",
    }
    captures = row["captures"]
    hashes = [c["sha256"] for c in captures]
    # Earlier screens bound a single insert. Bind every version for multi-file products.
    bound = screen.get("source_sha256s", [screen.get("source_sha256")])
    pending = row.get("retrieval_pending")
    missing = product_route == "unavailable"
    unresolved = product_route == "identity_unresolved"
    if missing or unresolved:
        identity = ROOT / "identity-114.json"
        exemplar = read(identity)["exemplars"][row["code"]]
        if unresolved:
            if (
                row["permit"] is not None
                or row["identity"] not in {"permit_not_unique", "no_locator"}
                or (row["identity"] == "no_locator" and exemplar.get("locator"))
                or exemplar["status"] != row["identity"]
                or "permit" in exemplar
                or "inserts" in exemplar
                or row["form"] != exemplar["form"]
            ):
                raise ValueError("Unbound unresolved permit")
        elif exemplar.get("inserts") != [] or (row["permit"], row["form"]) != (
            exemplar["permit"],
            exemplar["form"],
        ):
            raise ValueError("Unbound missing insert")
        if (
            pending
            or captures
            or set(screen) != {"code", "studies", "source_sha256s", "identity_sha256"}
            or screen["identity_sha256"] != SHA(identity)
        ):
            raise ValueError("Unbound missing insert")
    elif "identity_sha256" in screen:
        raise ValueError("Unexpected missing insert evidence")
    if pending and (
        captures
        or product_route != "pending"
        or set(screen) != {"code", "source_sha256s", "attempt_sha256", "studies"}
        or screen["attempt_sha256"] != pending["receipt_sha256"]
    ):
        raise ValueError("Invalid pending route screen")
    if (
        (not unresolved and not row.get("permit"))
        or (
            not pending
            and not missing
            and not unresolved
            and (forms.get(row["form"]) != product_route or not captures)
        )
        or screen.get("code") != row["code"]
        or hashes != bound
        or ("source_sha256" in screen and "source_sha256s" in screen)
    ):
        raise ValueError("Route screen needs the original product and insert")
    allowed = {product_route}
    if product_route == "inhaled":
        if (row["code"], row["permit"], hashes) != (
            "BC23074163",
            "衛署藥輸字第023074號",
            ["ab90eff1ad1c5fe2418e419bf1eee1597bbacff374883b94411e1df48a15a8ed"],
        ):
            raise ValueError("Unreviewed inhaler")
        from pharmacy_mcp.domain.models.ddi import FENOTEROL_DEVICES

    site_limits = {}
    if row["code"] == "KC00197248":
        if (
            row["permit"],
            row["form"],
            row["ingredient"],
            product_route,
            hashes,
            screen.get("injection_route"),
        ) != (
            "衛署菌疫輸字第000197號",
            "注射劑",
            "ALBUMIN HUMAN 250 MG/ML",
            "injection",
            ["7c734f0f96940500d2e2e9924cd4eb6e3e0e51a6ef5d4d38ecb5bf1ecfd83489"],
            "intravenous",
        ):
            raise ValueError("Changed albumin injection strength or source")
        site_limits = {
            "clinical_transfer": False,
            "strength_pct": 25,
            "locator": "1, 3, 7",
            "source_sha256": hashes[0],
            "limits": "僅核對靜脈途徑。20% 研究與本品濃度不同，第 7 節配伍限制不能確認藥效或混合相容性。",
        }
    if product_route == "topical":
        # Only reviewed skin preparations. The form alone does not rule out mucosal use.
        reviewed = {
            ADAPALENE_GEL: ADAPALENE_GEL_HASH,
            UREA_CREAM: UREA_CREAM_HASH,
            (
                "AC44649321",
                "衛署藥製字第044649號",
                "乳膏劑",
            ): "42e22c30732269be1a60893001711f9298907717f1e7cbbf551bcba46d56b3a1",
            (
                "AC19616321",
                "衛署藥製字第019616號",
                "軟膏劑",
            ): "bad4f5147bbbed22abdf90ee4f4bfe456512323132ac12859164ff1173471243",
            (
                "AC37622323",
                "衛署藥製字第037622號",
                "外用凝膠劑",
            ): "12b539630c918407dc621ba7af455d29459e50af27349499d7692209100796e8",
            (
                "BC20230343",
                "衛署藥輸字第020230號",
                "軟膏劑",
            ): "b798c4e644aad919e5579d368712f89a602b4e6e0dc4d874d929d861ed615f01",
            (
                "AC49670343",
                "衛署藥製字第049670號",
                "乳膏劑",
            ): "204eafd431f8802d2ad7ee7d9fd11ea7639833f2cba998ff59f9abded0825797",
        }
        digest = reviewed.get((row["code"], row["permit"], row["form"]))
        if not digest or hashes != [digest]:
            raise ValueError("Unreviewed skin preparation")
        if digest == UREA_CREAM_HASH:
            if row["ingredient"] != "UREA 100 MG/GM":
                raise ValueError("Changed urea strength")
            site_limits = {
                "clinical_transfer": False,
                "excluded_sites": ["eye", "periocular", "mucosa"],
                "locator": "3.4.7–3.4.8",
                "source_sha256": digest,
            }
        allowed = {"cutaneous"}
        product_route = "cutaneous"
    by_use = None
    visual = screen.get("visual_pages")
    if visual is not None and row["code"] == "NC10004212":
        if (
            product_route != "injection"
            or row["form"] != "注射劑"
            or row["permit"] != "內衛藥製字第010004號"
            or row["ingredient"]
            != "THIAMINE HCL (=THIAMINE CHLORIDE HYDROCHLORIDE) 50 MG/ML"
            or tuple(hashes) != THIAMINE_PAGES
            or any(c["scope"] != "pdf_permit_unverified" for c in captures)
            or visual
            != [
                {"sha256": digest, "page": 1, "locator": locator}
                for digest, locator in zip(
                    THIAMINE_PAGES,
                    ("組成、用法用量、包裝及證號", "成分、用法用量、包裝及證號"),
                    strict=True,
                )
            ]
            or set(screen)
            != {
                "code",
                "source_sha256s",
                "studies",
                "visual_pages",
                "indication_routes",
            }
        ):
            raise ValueError("Unbound thiamine visual review")
        by_use = {
            "historical_label_only": [
                "subcutaneous",
                "intramuscular",
                "intravenous",
                "intrathecal",
            ]
        }
        allowed = set(by_use["historical_label_only"])
        visual_limits = "兩份原圖同列 010004 號。第一份標示 100 mg/2 mL，第二份明列鹽酸鹽 50 mg/mL。保留歷史文字，不確認現行核准途徑、製劑等同或安全性。"
    elif visual is not None:
        if (
            product_route != "injection"
            or row["code"] != "AC33873229"
            or row["permit"] != "衛署藥製字第033873號"
            or row["ingredient"] != "OXYTOCIN 10 IU/ML"
            or tuple(hashes) != OXYTOCIN_PAGES
            or visual
            != [
                {"sha256": digest, "page": 1, "locator": "用法用量 2、3 及注意事項 2"}
                for digest in OXYTOCIN_PAGES
            ]
            or set(screen)
            != {
                "code",
                "source_sha256s",
                "studies",
                "visual_pages",
                "indication_routes",
            }
        ):
            raise ValueError("Unbound visual injection review")
        by_use = {
            "general_administration": ["subcutaneous", "intramuscular", "intravenous"],
            "labor_induction_or_augmentation": ["intravenous"],
        }
        allowed = set(by_use["general_administration"])
        visual_limits = "兩版均為 10 IU/mL，包裝記載不同。誘發或刺激分娩限靜脈輸液。未確定核准版次或產後試驗的劑量及速率適用性。"
    elif product_route == "injection":
        detail = screen.get("injection_route")
        multi = screen.get("injection_routes")
        key = (row["permit"], screen.get("administration_sha256"))
        if key == MITOMYCIN_INSERT:
            if (
                row["form"] != "凍晶注射劑"
                or row["code"] != "BC28315229"
                or row["ingredient"] != "MITOMYCIN C 10 MG"
            ):
                raise ValueError("Unbound mitomycin routes")
        elif row["form"] == "凍晶注射劑" and (
            row["code"] != "KC00969214"
            or REVIEWED_INJECTION_ROUTES.get(key) != ["intramuscular", "intradermal"]
        ):
            raise ValueError("Unbound vaccine routes")
        if row["form"] == "注射液劑" and key not in (
            RANIBIZUMAB_INSERT,
            PASIREOTIDE_INSERT,
        ):
            raise ValueError("Unreviewed liquid injection route")
        routes = REVIEWED_INJECTION_ROUTES.get(key)
        by_use = REVIEWED_INDICATION_ROUTES.get(key)

        if (
            (
                routes is None
                and (
                    multi is not None or detail not in ("intramuscular", "intravenous")
                )
            )
            or (routes is not None and (multi != routes or detail is not None))
            or len(captures) != 1
            or not screen.get("administration_sha256")
            or screen["administration_sha256"]
            != captures[0].get("section_sha256", {}).get("3")
        ):
            raise ValueError("Unbound injection route")
        if routes:
            allowed = set(routes)
            if len(routes) == 1:
                product_route = routes[0]
        else:
            product_route = detail
            allowed = {detail}
    if screen.get("indication_routes") != by_use:
        raise ValueError("Missing or altered indication-specific routes")
    # Index each PMID once even if multiple arms of one study are eligible.
    expected = {p for ids in partners.values() for p in ids}
    studies = screen["studies"]
    if studies.keys() != expected or not expected:
        raise ValueError("Incomplete route screen")
    out = {}
    combined_routes = {
        "oral_and_intravenous": {"oral", "intravenous"},
        "oral_and_transdermal": {"oral", "transdermal"},
    }
    for pid, item in studies.items():
        route = item["route"]
        if (
            pid == "21239519"
            and row["code"] == "AC13985209"
            and route != "oral_and_transdermal"
        ):
            raise ValueError("Check both testosterone routes")
        if pid == "6689446" and route != "ophthalmic":
            raise ValueError("Pupil response study requires ophthalmic exposure")
        if (
            set(item) != {"route", "basis"}
            or route
            not in {
                "oral",
                "ophthalmic",
                "cutaneous",
                "transdermal",
                "vaginal",
                "rectal",
                "intramuscular",
                *combined_routes,
                "oromucosal",
                "intravenous",
                "intravitreal",
                "intravesical",
                "intracoronary",
                "intragastric",
                "intraarterial",
                "inhaled",
                "intranasal",
                "intraurethral",
                "intrathecal",
                "perineural",
                "intracavernosal",
                "subcutaneous",
                "unknown",
            }
            or not item["basis"].strip()
        ):
            raise ValueError("Invalid study route")
        out[pid] = {
            **item,
            "partners": sorted(k for k, ids in partners.items() if pid in ids),
            "status": "unknown"
            if pending or missing or unresolved or route == "unknown"
            else "mixed_routes"
            if allowed.intersection(combined_routes.get(route, ()))
            else "same_route"
            if route in allowed
            else "different_route",
        }
        if product_route == "inhaled":
            device = FENOTEROL_DEVICES.get(pid, "unknown")
            if device != "unknown" and route != "inhaled":
                raise ValueError("Inconsistent inhalation route")
            out[pid].update(
                product_device="pressurized_metered_dose",
                study_device=device,
                device_status="unknown" if device == "unknown" else "different_device",
                clinical_transfer=False,
            )
        if by_use:
            matches = {
                indication: "unknown"
                if route == "unknown"
                else "mixed_routes"
                if combined_routes.get(route, set()).intersection(routes_for_use)
                else "same_route"
                if route in routes_for_use
                else "different_route"
                for indication, routes_for_use in by_use.items()
            }
            out[pid]["route_status_by_indication"] = matches
            if len(set(matches.values())) > 1:
                out[pid]["status"] = "depends_on_indication"
    return {
        **site_limits,
        **({"indication_routes": by_use, "clinical_transfer": False} if by_use else {}),
        **(
            {
                "visual_pages": visual,
                "limits": visual_limits,
            }
            if visual
            else {}
        ),
        "product_route": product_route,
        "studies": out,
        "scope": "identity_unresolved"
        if unresolved
        else "missing_insert_link"
        if missing
        else "retrieval_pending"
        if pending
        else "route_only",
        **(
            {"clinical_transfer": False, "identity_sha256": screen["identity_sha256"]}
            if missing or unresolved
            else {}
        ),
        **({"product_routes": sorted(allowed)} if len(allowed) > 1 else {}),
    }


def extend_review(document, cache=None, batch="r2", *, replay=None):
    """Replay the full r2 review and subsequent changed-product deltas."""
    return _extend_review(document, cache, batch, replay or _CohortReplay())


def _extend_review(document, cache, batch, replay):
    patch, path, _ = locations(batch)
    seats, studies, snapshot = replay.load(batch)
    index = read(path)
    pending, retries = pending_inserts(batch, seats, replay, cache)
    delta = index["records"]
    if batch == "r2":
        prior_path = ADJUDICATION
        previous, notes = adjudicate(read(prior_path), cache)
    elif batch in PREVIOUS:
        predecessor = PREVIOUS[batch]
        prior_path = locations(predecessor)[2]
        previous, notes = _extend_review(read(prior_path), cache, predecessor, replay)
        if index["records"].keys() != changed_products(seats, studies, batch, replay):
            raise ValueError("Incomplete product delta")
        index["records"] = previous["records"] | index["records"]
    else:
        raise ValueError("Unsupported extension")
    # Prior receipts were validated on the recursive pass. A study update
    # must preserve them byte for byte without creating a second timeout.
    carried = {
        k: r["retrieval_pending"]
        for k, r in previous["records"].items()
        if k in delta and "retrieval_pending" in r
    }
    if (
        carried.keys() & pending.keys()
        or {
            k: r["retrieval_pending"]
            for k, r in delta.items()
            if "retrieval_pending" in r
        }
        != pending | carried
    ):
        raise ValueError("Unbound pending insert")
    records = index["records"]
    if (
        document["index_sha256"] != SHA(path)
        or document["prior_sha256"] != SHA(prior_path)
        or index["patch_sha256"] != SHA(patch)
        or index["snapshot"] != snapshot
        or records.keys() != targets(seats, batch)
        or not previous["records"].keys() <= records.keys()
    ):
        raise ValueError("Stale extension")
    identities = replay.exemplars
    additions = document["seats"]
    if not additions.keys() <= records.keys():
        raise ValueError("Unknown addition")
    for k, row in records.items():
        prior = previous["records"].get(k)
        note = notes["seats"].get(k)
        captures = row["captures"]
        if row["code"] != seats[k]["example_code"] or row["name"] != seats[k]["name"]:
            raise ValueError("Changed representative")
        if k in pending:
            attempt = pending[k]
            if (
                prior
                or captures
                or row["permit"] != attempt["permit"]
                or row["form"] != identities[row["code"]]["form"]
                or additions.get(k, {}).get("route") != "pending"
            ):
                raise ValueError("Changed pending insert")
        if prior and (
            any(row[field] != prior[field] for field in prior if field != "captures")
            or [c["sha256"] for c in captures]
            != [c["sha256"] for c in prior["captures"]]
        ):
            raise ValueError("Changed prior product")
        hits = {p for c in captures for p in c["hits"]}
        known = note["pairs"].keys() | note["withheld"].keys() if note else set()
        # An earlier label match can become disputed when a second study appears.
        # Only reopen links on the same frozen section with the original PMID.
        reopened = (
            note["pairs"].keys() & studies[row["name"]]["held"].keys()
            if note
            else set()
        )
        if reopened:
            for partner in reopened:
                link = note["pairs"][partner]
                if (
                    link["pmid"] not in studies[row["name"]]["held"][partner]
                    or link.get("locator") != "7"
                    or len(captures) != 1
                    or not link.get("section_sha256")
                    or link["section_sha256"]
                    != captures[0].get("section_sha256", {}).get("7")
                ):
                    raise ValueError("Unbound reopened link")
            known -= reopened
        if not known <= hits or (k in additions) != bool(not prior or hits - known):
            raise ValueError("Changed addition scope")
        if k not in additions:
            continue
        case = additions[k]
        stops = case.get("withheld", {})
        if (
            not case["next_step"]
            or case["pairs"].keys() & stops.keys()
            or case["pairs"].keys() | stops.keys() != hits - known
        ):
            raise ValueError("Missing review")
        if not reopened <= stops.keys():
            raise ValueError("Missing renewed dispute")
        if (
            prior
            and not case["pairs"]
            and len(captures) == 1
            and captures[0]["scope"] == "pdf_text"
        ):
            # Append a newly disputed PDF hit without replacing older links.
            if (
                not note
                or case["route"] != note["route"]
                or not stops
                or set(case) != {"route", "next_step", "pairs", "withheld"}
            ):
                raise ValueError("Invalid PDF extension")
            for p, stop in stops.items():
                if (
                    stop.get("status") != "unresolved"
                    or not stop.get("reason")
                    or not stop.get("next_step")
                    or not stop.get("pmids")
                    or stop["pmids"] != studies[row["name"]]["held"].get(p)
                    or not stop.get("section_sha256")
                    or stop["section_sha256"]
                    not in {
                        link.get("section_sha256")
                        for link in note["pairs"].values()
                        if link.get("locator") == "【藥物交互作用】"
                    }
                ):
                    raise ValueError("Unbound PDF dispute")
                if cache:
                    path = cache / f"{k}-1.txt"
                    section = pdf_interactions(path.read_text(encoding="utf8"))
                    if (
                        SHA(path.with_suffix(".raw")) != captures[0]["sha256"]
                        or hashlib.sha256(section.encode()).hexdigest()
                        != stop["section_sha256"]
                        or p not in terms(section, [p])
                    ):
                        raise ValueError("Wrong disputed PDF section")
            note["withheld"].update(stops)
            continue
        # New disputes on a previously reviewed HTML label must pass the same
        # product, route and section checks as a mixed addition below.
        if not case["pairs"] and not prior:
            if (
                not {"pairs", "next_step", "route"}
                <= case.keys()
                <= {"pairs", "next_step", "route", "withheld"}
                or case["route"]
                not in (
                    "pending",
                    "unavailable",
                    "identity_unresolved",
                    "topical",
                    "oral",
                    "injection",
                    "inhaled",
                    "vaginal",
                    "ophthalmic",
                    "intrauterine",
                    "intranasal",
                )
                or ((case["route"] == "intranasal") != (row["form"] == "鼻用懸液劑"))
                or (case["route"] == "intrauterine" and row["form"] != "子宮內避孕器")
                or (
                    case["route"] == "vaginal" and row["form"] not in {"栓劑", "陰道錠"}
                )
                or (
                    case["route"] == "ophthalmic"
                    and row["form"] not in {"點眼液劑", "眼用液劑", "點眼懸液劑"}
                )
                or (
                    not row["permit"]
                    and case["route"] not in ("pending", "identity_unresolved")
                )
            ):
                raise ValueError("Invalid stop")
            for p, stop in stops.items():
                if not stop["pmids"] or not stop["reason"] or not stop["next_step"]:
                    raise ValueError("Incomplete stop")
                evidence = studies[row["name"]]
                if case["route"] == "intranasal":
                    # An inhaled combination mentioned in a nasal label may
                    # describe a different route, population and endpoint.
                    locator = stop.get("locator")
                    if (
                        stop["status"] != "route_mismatch"
                        or len(captures) != 1
                        or locator not in ("7", "11")
                        or p not in captures[0].get("section_hits", {}).get(locator, [])
                        or stop["pmids"] != evidence["after"].get(p)
                        or any(
                            not stop.get(field)
                            or stop[field]
                            != captures[0].get("section_sha256", {}).get(section)
                            for field, section in (
                                ("section_sha256", locator),
                                ("composition_sha256", "1"),
                                ("administration_sha256", "3"),
                            )
                        )
                    ):
                        raise ValueError("Unbound nasal label or study")
                elif stop["status"] == "route_mismatch":
                    if (
                        case["route"] != "topical"
                        or row["form"] != "軟膏劑"
                        or len(captures) != 1
                        or p not in captures[0].get("section_hits", {}).get("7", [])
                        or stop["pmids"] != evidence["after"].get(p)
                    ):
                        raise ValueError("Unbound route mismatch")
                elif stop["status"] in {"multiple_versions", "registry_warning"}:
                    cancelled = bool(identities[row["code"]].get("cancelled"))
                    if (
                        len(captures) < 2
                        or cancelled != (stop["status"] == "registry_warning")
                        or not any(
                            c["scope"] == "pdf_text" and p in c["hits"]
                            for c in captures
                        )
                        or not any(
                            c["scope"] in {"pdf_no_text", "pdf_permit_unverified"}
                            for c in captures
                        )
                        or stop["pmids"] != evidence["after"].get(p)
                    ):
                        raise ValueError("Unbound PDF stop")
                elif stop["status"] == "prodrug_unverified":
                    # The word boundary in “adefovir dipivoxil” is not proof
                    # of the formulation administered in the study.
                    sections = stop.get("section_sha256", {})
                    if (
                        row["permit"] != "衛署藥輸字第024469號"
                        or row["form"] != "膜衣錠"
                        or case["route"] != "oral"
                        or identities[row["code"]]["ingredients"]
                        != ["ENTECAVIR MONOHYDRATE"]
                        or len(captures) != 1
                        or captures[0]["sha256"]
                        != "7b4001fedafc308fa24694beea2e1c96b895d88b941e62e992c0fd9d25a7523c"
                        or sections != captures[0].get("section_sha256")
                        or sections.keys() != {"1", "3", "7", "11"}
                        or p != "adefovir"
                        or stop.get("label_term") != "adefovir dipivoxil"
                        or any(
                            p not in captures[0]["section_hits"].get(loc, [])
                            for loc in ("7", "11")
                        )
                        or stop["pmids"] != evidence["after"].get(p)
                    ):
                        raise ValueError("Unbound prodrug review")
                elif stop["status"] == "product_unverified":
                    if (
                        row["identity"] != "review"
                        or "ingredient" not in identities[row["code"]]["flags"]
                        or len(captures) < 2
                        or any(
                            c["scope"] != "pdf_text" or p not in c["hits"]
                            for c in captures
                        )
                        or stop["pmids"] != evidence["after"].get(p)
                    ):
                        raise ValueError("Unbound product stop")
                elif stop["status"] != "unresolved" or stop["pmids"] != evidence[
                    "held"
                ].get(p):
                    raise ValueError("Unbound unresolved study")
            notes["seats"][k] = {**case, "withheld": stops}
            continue
        # An earlier injection label can acquire a new hit from an eye-drop trial.
        # Keep the valid older comparisons, but never accept this hit as a new link.
        if row["code"] == "AC00480209" and "guanethidine" in hits - known:
            verify_eye_trial_stop(row, case, studies[row["name"]]["after"])
        for partner, stop in stops.items():
            if row["code"] == "AC00480209" and partner == "guanethidine":
                continue
            if stop.get("status") == "background_regimen":
                if (
                    not stop.get("reason")
                    or not stop.get("next_step")
                    or not stop.get("pmids")
                    or stop["pmids"] != studies[row["name"]]["after"].get(partner)
                    or len(captures) != 1
                    or stop.get("locator") != "11"
                    or partner not in captures[0].get("section_hits", {}).get("11", [])
                    or partner in captures[0].get("section_hits", {}).get("7", [])
                    or not stop.get("section_sha256")
                    or stop["section_sha256"] != captures[0]["section_sha256"]["11"]
                ):
                    raise ValueError("Unbound background regimen")
                continue
            if (
                stop.get("status") != "unresolved"
                or not stop.get("reason")
                or not stop.get("next_step")
                or not stop.get("pmids")
                or stop["pmids"] != studies[row["name"]]["held"].get(partner)
                or len(captures) != 1
                or partner not in captures[0].get("section_hits", {}).get("7", [])
                or not stop.get("section_sha256")
                or stop["section_sha256"] != captures[0]["section_sha256"]["7"]
            ):
                raise ValueError("Unbound mixed review")

        if note and note.get("ingredient_review"):
            case = {**case, "ingredient_review": note["ingredient_review"]}
        if note and note.get("title_review"):
            case = {**case, "title_review": note["title_review"]}
        validate_case(k, row, case, identities[row["code"]], cache)
        if not note:
            note = {
                "pairs": {},
                "withheld": {},
                "route": case["route"],
                "next_step": case["next_step"],
            }
            notes["seats"][k] = note
            if "ingredient_review" in case:
                note["ingredient_review"] = case["ingredient_review"]
            if "title_review" in case:
                note["title_review"] = case["title_review"]
        if (
            note["route"] == "pending"
            and not note["pairs"]
            and not note["withheld"]
            and case["route"] == "oral"
            and case.get("ingredient_review")
            and not identities[row["code"]].get("cancelled")
        ):
            # validate_case has checked both composition and administration hashes.
            note.update(
                route=case["route"],
                ingredient_review=case["ingredient_review"],
                next_step=case["next_step"],
            )
        for partner in reopened:
            del note["pairs"][partner]
        note["withheld"].update(stops)
        if note["route"] != case["route"]:
            raise ValueError("Changed prior route")
        if note.get("label_locator") and note["label_locator"] != case["locator"]:
            del note["label_locator"]
        for p, link in case["pairs"].items():
            ids = studies[row["name"]]["after"].get(p)
            if captures[0]["scope"] == "pdf_text":
                if link["locator"] != case["locator"] or (
                    batch not in ("r2", "r3", "r4")
                    and link.get("section_sha256") != case["section_sha256"]
                ):
                    raise ValueError("Unbound PDF section")
            elif batch not in ("r2", "r3", "r4"):
                if (
                    link["locator"] not in ("7", "11")
                    or not link.get("section_sha256")
                    or link["section_sha256"]
                    != captures[0]["section_sha256"].get(link["locator"])
                ):
                    raise ValueError("Unbound label section")
            elif link["locator"] != case["locator"]:
                raise ValueError("Unbound section or study")
            if (
                not ids
                or link["pmids"] != ids
                or link["pmid"] not in ids
                or not link["limits"]
                or link["status"]
                not in ("source_difference", "direction_only", "different_conditions")
                or (
                    captures[0]["scope"] != "pdf_text"
                    and p not in captures[0]["section_hits"].get(link["locator"], [])
                )
            ):
                raise ValueError("Unbound section or study")
            note["pairs"][p] = link
    if BATCHES.index(batch) >= BATCHES.index("s18b"):
        from pharmacy_mcp.domain.models.ddi import NHI_STUDY_NAMES

        for link in NHI_STUDY_NAMES:
            seat = link["seat"]
            row = records[seat]
            identity = identities[row["code"]]
            if (
                studies[row["name"]].get("name_match") != link
                or row["name"].casefold() != link["term"]
                or row["code"] != link["code"]
                or row["permit"] != link["permit"]
                or identity.get("ingredients") != [link["registered"]]
                or len(row["captures"]) != 1
                or row["captures"][0]["section_sha256"].get(link["section"])
                != link["section_sha256"]
            ):
                raise ValueError("Unbound study name")
            notes["seats"][seat]["name_match"] = dict(link, clinical_transfer=False)
    from pharmacy_mcp.domain.models.ddi import REGISTRY_NAMES

    for start, link, exemplars in REGISTRY_NAMES:
        if BATCHES.index(batch) < BATCHES.index(
            start.split("-")[1].removesuffix("b") + "b"
        ):
            continue
        for seat, (code, permit, form) in exemplars.items():
            # Ingredient aliases can be verified before the third partner.
            # The product index only includes seats meeting its threshold.
            if seat not in records:
                candidate = seats[seat]
                if (
                    candidate["after"] >= 3
                    or candidate["name"].casefold() != link["term"]
                    or candidate["example_code"] != code
                    or studies[candidate["name"]].get("name_match") != link
                    or identities[code].get("ingredients") != [link["registered"]]
                    or identities[code].get("permit") != permit
                    or identities[code].get("form") != form
                    or identities[code].get("cancelled") != []
                    or replay.identity_sha != link["identity_sha256"]
                ):
                    raise ValueError("Unbound incomplete seat")
                continue
            row = records[seat]
            product = identities[code]
            if (
                replay.identity_sha != link["identity_sha256"]
                or row["name"].casefold() != link["term"]
                or studies[row["name"]].get("name_match") != link
                or (row["code"], row["permit"], row["form"]) != (code, permit, form)
                or product["ingredients"] != [link["registered"]]
                or product["cancelled"]
            ):
                raise ValueError("Unbound ingredient registration")
            notes["seats"][seat]["name_match"] = dict(link, clinical_transfer=False)
    if BATCHES.index(batch) >= BATCHES.index("u19b"):
        from pharmacy_mcp.domain.models.ddi import D_PENICILLAMINE_NAME as stereo

        seat = stereo["seat"]
        row = records[seat]
        if (
            row["code"] != stereo["code"]
            or row["permit"]
            or row["captures"]
            or row["identity"] != stereo["permit_status"]
            or row["name"].casefold() != stereo["term"]
            or studies[row["name"]].get("name_match") != stereo
            or SHA(ROOT / "u19-stereo.json") != stereo["source_sha256"]
        ):
            raise ValueError("Unbound NHI stereochemistry")
        notes["seats"][seat]["name_match"] = dict(stereo, clinical_transfer=False)
    if BATCHES.index(batch) >= BATCHES.index("u23b"):
        from pharmacy_mcp.domain.models.ddi import RIBOFLAVIN_NAME as historic

        seat = historic["seat"]
        row = records[seat]
        product = identities[historic["code"]]
        if (
            row["code"] != historic["code"]
            or row["permit"] != historic["permit"]
            or product["cancelled"] != historic["cancelled"]
            or product["ingredients"] != [historic["registered"]]
            or [c["sha256"] for c in row["captures"]] != [historic["pdf_sha256"]]
            or row["name"].casefold() != historic["term"]
            or studies[row["name"]].get("name_match") != historic
            or SHA(ROOT / "u23-name.json") != historic["source_sha256"]
            or notes["seats"][seat]["pairs"]
        ):
            raise ValueError("Unbound historical insert")
        notes["seats"][seat]["name_match"] = dict(historic, clinical_transfer=False)
    screens = document.get("route_screens", {})
    if not screens.keys() <= records.keys():
        raise ValueError("Unknown route screen")
    if BATCHES.index(batch) >= BATCHES.index("s15b") and not (
        records.keys() - previous["records"].keys() <= screens.keys()
    ):
        raise ValueError("Missing new product route screen")
    for key, row in records.items():
        review = notes["seats"][key]
        evidence = studies[row["name"]]
        verify_current_links(review, evidence)
        if key in screens:
            review["route_screen"] = screen_routes(
                row, review["route"], evidence["after"], screens[key]
            )
        elif "route_screen" in review:
            old_arms = {
                pid: set(v["partners"])
                for pid, v in review["route_screen"]["studies"].items()
            }
            if {(pid, k) for pid, names in old_arms.items() for k in names} != {
                (pid, k) for k, ids in evidence["after"].items() for pid in ids
            }:
                raise ValueError("Changed studies require renewed route screen")
    append_attempts(notes, records, retries)
    return index, {"index_sha256": document["index_sha256"], "seats": notes["seats"]}


ACCESS_LOGS = (
    ("r9c-access.json", "r9c-receipts.json"),
    ("s10b-access.json", "s10-receipts.json"),
    ("s11c-access.json", "s11c-receipts.json"),
    ("s20-access.json", "s20-receipts.json"),
)


def withheld_access(name, review):
    """Return access receipts only for papers still held on this specific pair."""
    result = {}
    disputed = {
        tuple(sorted((name.casefold(), partner))): partner
        for partner, stop in review["withheld"].items()
        if stop["status"] == "unresolved"
    }
    if not disputed:
        return result
    for path, receipt in ACCESS_LOGS:
        log = read(ROOT / path)
        partner = disputed.get(tuple(log["pair"]))
        if partner is None:
            continue
        receipts = ROOT / receipt
        if log["receipts_sha256"] != SHA(receipts):
            raise ValueError("Stale access receipt")
        search = read(receipts)[log["search"]]
        if not log["papers"].keys() <= set(search["pmids"]):
            raise ValueError("Unretrieved access record")
        for pmid in review["withheld"][partner]["pmids"]:
            if pmid in log["papers"]:
                result.setdefault(partner, {}).setdefault(pmid, []).append(
                    {
                        **log["papers"][pmid],
                        "search": log["search"],
                        "search_observed": search["observed"],
                    }
                )
    return result


def _registry_review():
    """Return only a separate, version-bound authority review for a frozen gap."""
    path = ROOT / "registry-114-s13b.json"
    document = read(path)
    notes = read(ROOT / "registry-114-s13b-review.json")
    labels = document["labels"]
    patch = locations("s13b")[0]
    if (
        document["identity_sha256"] != SHA(ROOT / "identity-114.json")
        or document["clinical_transfer"] is not False
        or notes["registry_sha256"] != SHA(path)
        or labels["through"] != "s13b"
        or labels["patch_sha256"] != SHA(patch)
        or labels["snapshot"] != read(patch)["snapshot"]
        or labels["records"].keys() != notes["notes"].keys()
    ):
        raise ValueError("Unbound registry follow-up")
    return document, notes


def registry_follow_up(code):
    return _registry_follow_up(code, *_registry_review())


def _registry_follow_up(code, document, notes):
    labels = document["labels"]
    row = document["records"].get(code)
    if not row:
        return None
    source = labels["records"].get(code)
    note = notes["notes"].get(code)
    if source and (
        source["status"] != row["status"]
        or source["candidate_permit"] != row["candidate"]["permit"]
        or not note["context"]
        or note["mentions"].keys() != source["mentions"].keys()
        or any(not v for v in note["mentions"].values())
    ):
        raise ValueError("Unbound candidate label or mention")
    return {
        "snapshot": labels["snapshot"],
        "status": row["status"],
        "locator": row["locator"],
        "direct_permits": row["direct"],
        "ingredient": row["ingredient"],
        "form": row["form"],
        "warnings": row["warnings"],
        "next_step": row["next_step"],
        "label_review": source,
        "notes": note,
        "clinical_transfer": False,
    }


def compare_names(seat, identity):
    """Compare source strings without inferring equivalent salts, esters or mixtures."""
    ingredients = identity.get("ingredients", [])
    if not ingredients:
        state = "no_registered_name"
    elif len(ingredients) != 1:
        state = "multiple_registered_names"
    elif ingredients[0] == seat["name"]:
        state = "literal_match"
    else:
        state = "different_text"
    return {
        "code": seat["example_code"],
        "ranked_name": seat["name"],
        "registered_names": ingredients,
        "status": state,
        "identity": identity["status"],
        "clinical_transfer": False,
    }


def name_audit():
    """Audit all ranked slots including the ones without an eligible study."""
    from collections import Counter

    path = ROOT / "progress-114.json"
    identity = ROOT / "identity-114.json"
    prior = read(path)
    if (
        prior["identity_sha256"] != SHA(identity)
        or len(prior["seats"]) != prior["counts"]["seats"]["n"]
    ):
        raise ValueError("Changed name audit denominator")
    items = read(identity)["exemplars"]
    rows = {
        key: compare_names(v, items[v["example_code"]])
        for key, v in prior["seats"].items()
    }
    return {
        "scope": "literal_names_only",
        "cohort_sha256": SHA(path),
        "identity_sha256": SHA(identity),
        "slots": len(rows),
        "counts": dict(Counter(r["status"] for r in rows.values())),
        "review": {
            key: r
            for key, r in rows.items()
            if r["status"] != "literal_match" or r["identity"] != "concordant_fields"
        },
    }


def retry_plan(batch=LATEST):
    index, notes = extend_review(read(locations(batch)[2]), batch=batch)
    return {
        key: {
            **notes["seats"][key].get("attempt_history", [row["retrieval_pending"]])[
                -1
            ],
            "next_step": notes["seats"][key]["next_step"],
        }
        for key, row in index["records"].items()
        if "retrieval_pending" in row
    }


# Frozen timeouts are part of the original route review. Later downloads supply
# an independent reading queue, never extra reviewed partners or approved versions.
RECOVERY = ROOT / "s77-recovery.json"
RECOVERY_SHA256 = "78ac33f6a1d3e66a87b50857a6d6d39c7e04d34c4b99399ab58cc3e83977beb9"


PRINTED = ROOT / "s79-pages.json"
PRINTED_SHA256 = "9f48f1b55c5f1271f419ef8afccc421a4e0366bdcf732ab95c35d2306361fa72"


def printed_readings(rows, document):
    """Bind readings to original PDF bytes. Keep the extraction state unchanged."""
    if (
        document["recovery_sha256"] != RECOVERY_SHA256
        or document["scope"] != "printed_sections_only"
        or document["clinical_transfer"] is not False
        or document["credit"] is not False
        or document["approved_label_version"] is not None
    ):
        raise ValueError("Invalid printed reading scope")
    expected = {}
    for key, row in rows.items():
        hashes = set()
        for part in row["files"]:
            if part["action"] == "quarantine_response":
                continue
            if part["scope"] in {"pdf_no_text", "pdf_permit_unverified", "pdf_text"}:
                hashes.add(part["capture"]["sha256"])
            if part["scope"] == "attachment_index":
                for digest, group in part["attachments_by_sha256"].items():
                    if not group["copies"] or any(
                        copy["sha256"] != digest for copy in group["copies"]
                    ):
                        raise ValueError("Changed PDF attachment")
                    hashes.add(digest)
        if hashes:
            expected[key] = hashes
    if document["records"].keys() != expected.keys():
        raise ValueError("Unexpected printed products")
    readings = {}
    for key, hashes in expected.items():
        entry = document["records"][key]
        if (
            any(entry[k] != rows[key][k] for k in ("code", "permit"))
            or entry["readings"].keys() != hashes
        ):
            raise ValueError("Changed printed product or version")
        for reading in entry["readings"].values():
            if (
                not reading["pages"]
                or any(type(p) is not int or p < 1 for p in reading["pages"])
                or not all(
                    reading[field].strip()
                    for field in (
                        "ingredient",
                        "route",
                        "locator",
                        "assessment",
                        "limits",
                    )
                )
            ):
                raise ValueError("Missing printed page or limits")
        readings[key] = {k: v for k, v in document.items() if k != "records"} | {
            "by_sha256": entry["readings"]
        }
    return readings


def recovered_rows():
    if SHA(RECOVERY) != RECOVERY_SHA256:
        raise ValueError("Changed TFDA recovery")
    data = read(RECOVERY)
    if (
        data["review_sha256"] != SHA(locations(data["batch"])[2])
        or data["credit"]
        or data["clinical_transfer"]
    ):
        raise ValueError("Invalid TFDA recovery basis")
    reading = ROOT / "s77-reading.json"
    if (
        SHA(reading)
        != "ee1b55980672428b71eb932ad926188229764e9f376f11db2248fdf5787266ae"
    ):
        raise ValueError("Changed TFDA reading")
    notes = read(reading)
    if (
        notes["recovery_sha256"] != RECOVERY_SHA256
        or notes["credit"]
        or notes["clinical_transfer"]
    ):
        raise ValueError("Invalid TFDA reading basis")
    for key, note in notes["records"].items():
        row = data["records"][key]
        if row["code"] != note["code"]:
            raise ValueError("Wrong TFDA product")
        row["reading"] = note
    if SHA(PRINTED) != PRINTED_SHA256:
        raise ValueError("Changed printed readings")
    for key, sections in printed_readings(data["records"], read(PRINTED)).items():
        data["records"][key]["printed_sections"] = sections
    return data["records"]


def match_recovery(previous, row):
    if row is None or row["prior_receipt_sha256"] != previous["receipt_sha256"]:
        return False
    if any(row[k] != previous[k] for k in ("code", "permit")) or [
        part["source"] for part in row["files"]
    ] != previous.get("sources", [previous.get("source")]):
        raise ValueError("Changed recovery identity")
    return True


def follow_up_plan():
    original = retry_plan()
    recovered = recovered_rows()
    return {
        key: old
        for key, old in original.items()
        if not match_recovery(old, recovered.get(key))
        or any(r["scope"] == "timeout" for r in recovered[key]["files"])
    }


def apply_recovery(result, rows):
    previous = result.get("retrieval_pending")
    if not previous:
        return result
    row = rows.get(result["seat"])
    if not match_recovery(previous, row):
        return result
    result["download_follow_up"] = row
    if any(r["scope"] == "timeout" for r in row["files"]):
        return result
    result["prior_timeout"] = result.pop("retrieval_pending")
    result["sources"] = [
        r["capture"] for r in row["files"] if r["action"] != "quarantine_response"
    ]
    result["route_screen"] = {
        **result["route_screen"],
        "scope": "awaiting_route_review",
    }
    result["prior_next_step"] = result["next_step"]
    if "printed_sections" in row:
        result["next_step"] = (
            "依原頁紀錄追核准版次及研究條件，勿把下列印刷欄位當作已核准的產品配對。"
        )
        return result
    result["next_step"] = (
        "核實每份附件的證號、成分、版次、給藥途徑與研究條件。未核前不得將詞彙命中當作產品交互作用。"
    )
    return result


def lookup(code):
    return lookup_many([code])[code]


def lookup_many(codes):
    """Validate the frozen chain once per request. Never reuse a previous run."""
    requested = dict.fromkeys(codes)
    if not requested:
        raise ValueError("Expected at least one NHI code")
    replay = _CohortReplay()
    index, notes = extend_review(
        read(locations(LATEST)[2]), batch=LATEST, replay=replay
    )
    seats, studies, snapshot = replay.load(LATEST)
    registry = _registry_review()
    by_code = {}
    for key, seat in seats.items():
        code = seat["example_code"]
        if code in by_code:
            raise ValueError("Expected one exact NHI exemplar code in this review")
        by_code[code] = key
    recovered = recovered_rows()
    output = {}
    for code in requested:
        key = by_code.get(code)
        if key is None:
            raise ValueError("Expected one exact NHI exemplar code in this review")
        follow = _registry_follow_up(code, *registry)
        reviewed = key in index["records"]
        if reviewed and index["records"][key]["code"] != code:
            raise ValueError("Changed NHI code in product review")
        if reviewed or follow or code == "KC00197248":
            result = _product_result(
                code, [key] if reviewed else [], index, notes, replay.exemplars, follow
            )
        else:
            result = {
                "code": code,
                "evidence_scope": "ranked_name_only",
                "clinical_transfer": False,
                "approved_label_version": None,
            }
        seat = seats[key]
        study = studies[seat["name"]]
        if not reviewed:
            result["ranked_gap"] = _ranked_gap(
                key, seat, study, replay.exemplars[code], snapshot
            )
        else:
            result["ranked_evidence"] = _ranked_evidence(
                key, seat, study, snapshot, result
            )
        if reviewed and study["held"]:
            # A product review can list only a subset of disputed research.
            # Keep name-level holds visible once a slot leaves the gap queue.
            result["ranked_holds"] = _ranked_holds(study)
        output[code] = apply_recovery(result, recovered)
    return output


def _ranked_evidence(key, seat, study, snapshot, result):
    """Link counted names to research without inferring a product match."""
    direct, held = study["after"], study["held"]
    if (
        len(direct) != seat["after"]
        or len(direct) < 3
        or direct.keys() & held.keys()
        or not all(direct.values())
        or not all(held.values())
    ):
        raise ValueError("Inconsistent ranked evidence")
    screens = result.get("route_screen", {}).get("studies", {})
    pending = {}
    for (partner, pid), state in _arm_states(study).items():
        if state != "counted":
            continue
        screen = screens.get(pid)
        if not screen or partner not in screen["partners"]:
            reason = "arm_not_screened"
        elif screen["route"] == "unknown":
            reason = "study_route_unknown"
        elif screen["status"] == "unknown":
            reason = "product_comparison_pending"
        else:
            continue
        pending.setdefault(pid, {})[partner] = reason
    return {
        "seat": key,
        "snapshot": snapshot,
        "direct_by_name": direct,
        "pending_routes": pending,
        "clinical_transfer": False,
    }


def pending_routes(products):
    """Share one reading task across codes. Keep each arm and direction separate."""
    papers = {}
    reviewed = arms = 0
    for code, row in products.items():
        if "ranked_evidence" not in row:
            continue
        reviewed += 1
        evidence = row["ranked_evidence"]
        for pid, partners in evidence["pending_routes"].items():
            papers.setdefault(pid, {})[code] = {
                "seat": evidence["seat"],
                "partners": partners,
            }
            arms += len(partners)
    return {
        "batch": LATEST,
        "scope": "reviewed_ranked_names_only",
        "clinical_transfer": False,
        "reviewed_codes": reviewed,
        "pending_arms": arms,
        "paper_count": len(papers),
        "papers": dict(
            sorted(papers.items(), key=lambda item: (-len(item[1]), int(item[0])))
        ),
    }


def _ranked_holds(study):
    """A held partner is neither a label match nor a qualifying partner."""
    held = study["held"]
    return {
        "held_by_name": held,
        "next": study["next"],
        "credit": False,
        "clinical_transfer": False,
    }


def _ranked_gap(key, seat, study, identity, snapshot):
    """Report name-level evidence, never a product claim or a verified insert."""
    direct = study["after"]
    held = study["held"]
    if (
        len(direct) != seat["after"]
        or len(direct) >= 3
        or direct.keys() & held.keys()
        or identity["status"] != seat["identity"]
        or not all(direct.values())
        or not all(held.values())
    ):
        raise ValueError("Inconsistent ranked evidence gap")
    return {
        "seat": key,
        "snapshot": snapshot,
        "identity": compare_names(seat, identity),
        "direct_by_name": direct,
        "held_by_name": held,
        "partners_needed": 3 - len(direct),
        "next": study["next"],
        "product_review": "below_three_partners",
        "clinical_transfer": False,
    }


def ranked_gaps(batch, needed):
    """Export an exact-code worklist without repeatedly opening the product chain."""
    replay = _CohortReplay()
    seats, studies, snapshot = replay.load(batch)
    patch = locations(batch)[0]
    path = ROOT / f"triage-114-{batch}.json"
    queue = read(path)
    if (
        queue["scope"] != "reading_leads_only"
        or queue["snapshot"] != snapshot
        or queue["patch_sha256"] != SHA(patch)
        or queue["through"] != read(patch)["through"]
        or needed not in (1, 2, 3)
    ):
        raise ValueError("Mismatched reading queue")
    records = {}
    remaining = {key: row for key, row in seats.items() if row["after"] < 3}
    pending = {key for row in queue["records"].values() for key in row["seats"]}
    if (
        set(remaining) != pending
        or len(remaining) != queue["seats"]
        or sum(len(row["seats"]) for row in queue["records"].values()) != len(remaining)
    ):
        raise ValueError("Incomplete reading queue")
    for key, seat in remaining.items():
        code = seat["example_code"]
        gap = _ranked_gap(
            key, seat, studies[seat["name"]], replay.exemplars[code], snapshot
        )
        group = queue["records"].get(seat["name"], {})
        if (
            key not in group.get("seats", [])
            or group["needed"] != gap["partners_needed"]
        ):
            raise ValueError("Changed reading priority")
        if needed == gap["partners_needed"]:
            if code in records:
                raise ValueError("Duplicate NHI representative")
            records[code] = gap
    return {
        "scope": "ranked_names_only",
        "clinical_transfer": False,
        "credit": False,
        "through": queue["through"],
        "snapshot": snapshot,
        "inputs": {
            "identity-114.json": replay.identity_sha,
            "progress-114.json": replay.base_sha,
            patch.name: SHA(patch),
            path.name: SHA(path),
        },
        "records": records,
    }


def albumin_route_review(exemplar, cache=None, *, batch="t24b"):
    """Retain post hoc and disputed arms separately from direct evidence."""
    source = ROOT / "t24-albumin.json"
    if (
        SHA(source)
        != "5c6dd4dffa9fbf9af2c5b1040264edd85b6e9aaad2ee7661d2ce83e97a398d4d"
    ):
        raise ValueError("Changed supplemental route review")
    note = read(source)
    row = note["product"]
    if batch not in {"t24b", "t26b"} and batch not in BATCHES[BATCHES.index("t37b") :]:
        raise ValueError("Unreviewed supplemental snapshot")
    progress = read(ROOT / f"progress-114-{batch}.json")
    if batch != "t24b":
        held = progress["evidence"][row["name"]]["held"]
        if held != {"phenylephrine": ["41814182"]}:
            raise ValueError("Changed albumin trial")
        note["context_only"].update(held)
        note["screen"]["studies"]["41814182"] = {
            "route": "intravenous",
            "basis": "5% 人白蛋白預輸後給乳酸林格液。登錄與試驗方法的晶體液時程不符，不能套用 25% 製劑。",
        }
        note["review"]["next_step"] = (
            "依第 7 節核配伍限制。研究包含 5% 和 20% 製劑，未核台灣 25% 製劑的臨床效果。另追 NCT06654687 的時序與計量單位差異。"
        )
    if batch not in {"t24b", "t26b"}:
        review = read(locations("t37b")[2])
        study = review["route_screens"][note["seat"]]["studies"]["38069908"]
        note["screen"]["studies"]["38069908"] = study
        note["review"]["next_step"] = review["seats"][note["seat"]]["next_step"]
    seat = progress["seats"][note["seat"]]
    if (seat["example_code"], seat["name"], exemplar["permit"], exemplar["form"]) != (
        row["code"],
        row["name"],
        row["permit"],
        row["form"],
    ):
        raise ValueError("Changed supplemental product")
    partners = progress["evidence"][row["name"]]["after"]
    if partners.keys() & note["context_only"].keys():
        raise ValueError("Subgroup cannot be counted")
    studies = partners | note["context_only"]
    if cache is not None:
        captures = [
            extract(
                cache / f"{note['seat']}-{n}",
                row["permit"],
                url,
                studies,
                include_pk=True,
                record_stops=True,
            )
            for n, url in enumerate(ATC["links"](exemplar.get("inserts", [])), 1)
        ]
        if captures != row["captures"]:
            raise ValueError("Changed supplemental insert")
    return {
        **row,
        "seat": note["seat"],
        "snapshot": progress["snapshot"],
        "evidence_scope": "supplemental_route_review",
        "clinical_transfer": False,
        "approved_label_version": None,
        "direct_partners": partners,
        "context_only": note["context_only"],
        "route_screen": screen_routes(
            row, note["review"]["route"], studies, note["screen"]
        ),
        "next_step": note["review"]["next_step"],
    }


def _product_result(code, matches, index, notes, exemplars, registry):
    if not matches and code == "KC00197248":
        return albumin_route_review(exemplars[code], batch="t26b")
    records = index["records"]
    if not matches and registry:
        return {
            "code": code,
            "evidence_scope": "registry_follow_up",
            "registry_follow_up": registry,
            "clinical_transfer": False,
            "approved_label_version": None,
        }
    if len(matches) != 1:
        raise ValueError("Expected one exact NHI exemplar code in this review")
    k = matches[0]
    item = records[k]
    review = notes["seats"][k]
    if code == "KC00197248":
        detail = albumin_route_review(exemplars[code], batch=LATEST)
        # Preserve the older context-only arms without mixing them into the direct screen.
        if detail["snapshot"] != index["snapshot"]:
            raise ValueError("Refresh albumin context for changed cohort")
        review = {
            **review,
            "direct_partners": detail["direct_partners"],
            "context_only": detail["context_only"],
            "context_routes": {
                pid: detail["route_screen"]["studies"][pid]
                for ids in detail["context_only"].values()
                for pid in ids
            },
        }
    return {
        "seat": k,
        "snapshot": index["snapshot"],
        "permit": item["permit"],
        "form": item["form"],
        "ingredient": item["ingredient"],
        "code": code,
        "identity": item["identity"],
        "name_screen": compare_names(
            {"name": item["name"], "example_code": code},
            exemplars[code],
        ),
        "registry_warnings": exemplars[code].get("cancelled", []),
        "study_urls": {
            partner: f"https://pubmed.ncbi.nlm.nih.gov/{link['pmid']}/"
            for partner, link in review["pairs"].items()
        },
        "source_followups": followups(k, review),
        "withheld_access": withheld_access(item["name"], review),
        "evidence_scope": "research_only",
        "clinical_transfer": False,
        "approved_label_version": None,
        "sources": [
            {
                field: c[field]
                for field in (
                    "source",
                    "observed",
                    "sha256",
                    "scope",
                    "section_hits",
                    "reviewed_chinese",
                    "reviewed_combination",
                    "reviewed_synonym",
                    "section_sha256",
                )
                if field in c
            }
            for c in item["captures"]
        ],
        **review,
        **(
            {
                "retrieval_pending": review.get(
                    "attempt_history", [item["retrieval_pending"]]
                )[-1]
            }
            if "retrieval_pending" in item
            else {}
        ),
        **({"registry_follow_up": registry} if registry else {}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    build = sub.add_parser("capture")
    build.add_argument("cache", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--batch", choices=BATCHES, default=LATEST)
    ledger = sub.add_parser(
        "timeout-ledger", help="Classify local TFDA download timeouts for review"
    )
    ledger.add_argument("raw", type=Path)
    ledger.add_argument("output", type=Path)
    ledger.add_argument("--batch", choices=PREVIOUS.keys(), required=True)
    query = sub.add_parser("lookup")
    query.add_argument("code")
    sub.add_parser(
        "lookup-many", help="Review exact NHI codes in one snapshot"
    ).add_argument("codes", nargs="+")
    gaps = sub.add_parser(
        "ranked-gaps", help="Group unresolved ranked codes by missing partner count"
    )
    gaps.add_argument("--batch", choices=BATCHES, default=LATEST)
    gaps.add_argument("--needed", type=int, choices=(1, 2, 3), required=True)
    sub.add_parser(
        "pending-routes", help="Group pending route checks on counted partners by PMID"
    )
    sub.add_parser("names")
    sub.add_parser(
        "study-delta", help="List changed study arms and their NHI representatives"
    ).add_argument("--batch", choices=PREVIOUS, default=LATEST)
    sub.add_parser("retry-plan").add_argument(
        "--batch",
        choices=BATCHES,
        help="Show the original frozen queue before follow-up downloads",
    )
    args = parser.parse_args()
    if args.mode == "timeout-ledger":
        report = timeout_ledger(args.raw, args.batch)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print(SHA(args.output))
    elif args.mode == "ranked-gaps":
        try:
            print(
                json.dumps(
                    ranked_gaps(args.batch, args.needed), ensure_ascii=False, indent=2
                )
            )
        except (FileNotFoundError, ValueError) as exc:
            parser.error(str(exc))
    elif args.mode == "pending-routes":
        seats, _, _ = cohort(LATEST)
        products = lookup_many(row["example_code"] for row in seats.values())
        print(json.dumps(pending_routes(products), ensure_ascii=False, indent=2))
    elif args.mode == "names":
        print(json.dumps(name_audit(), ensure_ascii=False, indent=2))
    elif args.mode == "study-delta":
        print(json.dumps(study_delta(args.batch), ensure_ascii=False, indent=2))
    elif args.mode == "retry-plan":
        print(
            json.dumps(
                retry_plan(args.batch) if args.batch else follow_up_plan(),
                ensure_ascii=False,
                indent=2,
            )
        )
    elif args.mode in {"lookup", "lookup-many"}:
        try:
            result = (
                lookup(args.code) if args.mode == "lookup" else lookup_many(args.codes)
            )
            print(json.dumps(result, ensure_ascii=False))
        except ValueError as exc:
            parser.error(str(exc))
    else:
        report = capture(args.cache, args.batch)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
