"""Verify original PubMed hits, article fingerprints and paired study queries."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from ddi_update import verify_statin

from pharmacy_mcp.domain.models.ddi import DDIFilters
from pharmacy_mcp.domain.models.ddi_batch import EvidenceBatch
from pharmacy_mcp.infrastructure.providers.ddi import load_graph
from pharmacy_mcp.infrastructure.storage.tw_profile_archive import read_batch

BATCH = "20261215-azole-statin"


def read(folder, name, digest):
    raw = (folder / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Changed capture " + name)
    return json.loads(raw)


def verify(folder, audit, batch):
    retrieved = set()
    for code, s in batch.searches.items():
        receipt = audit["retrieval"][code]
        page = read(folder, receipt["capture"], receipt["sha256"])
        meta = page["source_metadata"]["pubmed"]
        attempt = meta["attempts"][0]
        ids = [a["pmid"] for a in page["articles"] if a["retrieval"]["tier"] == "exact"]
        if (
            page["tool"] != "unified_search"
            or page["search_status"]["state"] != "completed"
            or page["search_status"]["failed_sources"]
            or attempt["tier"] != "exact"
            or attempt["status"] != "ok"
            or not attempt["query_executed"]
            or (
                attempt["physical_query"],
                attempt["allocated_limit"],
                attempt["total_available"],
                meta["warnings"],
            )
            != (s.query, s.limit, s.total, s.warnings)
            or s.pmids != ids
            or len(ids) != receipt["original"]
            or len(page["articles"]) - len(ids) != receipt["broadened_not_used"]
        ):
            raise ValueError("Changed search or expanded hit")
        retrieved.update(ids)
    articles = {}
    for filename, row in audit["details"].items():
        detail = read(folder, filename, row["sha256"])
        if (
            detail["tool"] != "fetch_article_details"
            or detail["pmids_requested"] != row["requested"]
            or set(row["requested"]) != {a["pmid"] for a in detail["articles"]}
        ):
            raise ValueError("Changed details")
        for a in detail["articles"]:
            if articles.setdefault(a["pmid"], a) != a:
                raise ValueError("Different versions of one PMID")
    if articles.keys() != retrieved:
        raise ValueError("Incomplete screening")
    for key, p in batch.papers.items():
        entry = articles[key]
        if (p.title, p.doi, p.pmcid, p.abstract_sha256) != (
            entry["title"],
            entry["doi"],
            entry.get("pmc_id") or None,
            sha256(entry["abstract"].encode()).hexdigest(),
        ):
            raise ValueError("Changed abstract")
    file = "PMC10213937.json"
    read(folder, file, audit["fulltext"]["37251310"]["artifact_sha256"])
    (course,) = [
        f.statin_time_course
        for d in batch.decisions
        for f in d.findings
        if f.statin_time_course
    ]
    verify_statin(folder / file, course.model_dump())


def verify_table(folder):
    """Check the publisher PDF and independently parse all 40 Europe PMC cells."""
    import re
    import subprocess
    from xml.etree import ElementTree

    from pharmacy_mcp.domain.models.ddi_pk import StatinTable

    graph = load_graph()
    layer = graph.statin_table
    if not layer:
        raise ValueError("Missing statin supplement")
    data = layer.table
    pdf, xml = data["sources"]
    path = folder / "publisher.pdf"
    raw = (folder / "pmc.xml").read_bytes()
    if (
        sha256(raw).hexdigest() != xml["sha256"]
        or sha256(path.read_bytes()).hexdigest() != pdf["sha256"]
    ):
        raise ValueError("Changed statin article")
    article = ElementTree.fromstring(raw)
    ids = {x.get("pub-id-type"): x.text for x in article.findall(".//article-id")}
    if any(ids.get(k) != data[k] for k in ("pmid", "pmcid", "doi")):
        raise ValueError("Changed article identifiers")
    (t,) = article.findall(".//table-wrap[@id='T1']")
    (fig,) = article.findall(".//fig[@id='F2']")
    captions = data["caption_pretreatment_days"]
    for node, key in [(t, "table1"), (fig, "figure2")]:
        if f"{captions[key]}-day pretreatment" not in "".join(node.itertext()):
            raise ValueError("Changed pretreatment duration")
    rows = [
        [" ".join("".join(c.itertext()).split()) for c in tr]
        for tr in t.findall(".//tr")
    ]
    if rows[:2] != [
        ["Time (h)", "ATO", "2-Hydroxy-ATO", "4-Hydroxy-ATO", "VOR"],
        ["ATO", "VOR + ATO"] * 4,
    ]:
        raise ValueError("Check Table 1 header or arms")
    page = subprocess.run(
        ["pdftotext", "-layout", "-f", "6", "-l", "6", str(path), "-"],
        capture_output=True,
        check=True,
    ).stdout.decode()
    table = page.split("TABLE 1 ", 1)[1].split("than 9.6%", 1)[0]
    if "Time (h) ATO 2-Hydroxy-ATO 4-Hydroxy-ATO VOR" not in " ".join(table.split()):
        raise ValueError("Changed PDF table")
    for row, actual in zip(data["rows"], rows[2:], strict=True):
        printed = [str(row["hour"])]
        for name in (
            "atorvastatin",
            "2-hydroxy-atorvastatin",
            "4-hydroxy-atorvastatin",
            "voriconazole",
        ):
            for arm in ("atorvastatin_alone", "combination"):
                printed.append(row[name][arm])
        if actual != printed or not any(
            " ".join(line.split()) == " ".join(printed) for line in table.splitlines()
        ):
            raise ValueError("Changed hour, cell or arm")
    for values in data["reported_decrease_percent_unassigned"].values():
        if any(not re.search(r"\b" + re.escape(x) + "%", page) for x in values):
            raise ValueError("Changed narrative percentages")
    for arg in StatinTable.pair:
        (claim,) = graph.lookup(
            arg, DDIFilters(partner=next(x for x in StatinTable.pair if x != arg)), 10
        )["claims"]
        (study,) = claim["studies"]
        if study.get("statin_table") != data:
            raise ValueError("Inconsistent paired response")
    print("PMID 37251310 · Table 1 verified, 40 cells, caption conflict retained")


def replay(folder=None):
    batch = EvidenceBatch.model_validate_json(
        read_batch("ddi_batches/" + BATCH + ".json")
    )
    if folder:
        audit = (
            Path(__file__).resolve().parents[1]
            / "docs/architecture/audits/ddi-20261215-azole-statin-sources.json"
        )
        verify(folder, json.loads(audit.read_bytes()), batch)
    graph = load_graph(BATCH)
    for d in batch.decisions:
        a, b = d.pair
        for q, partner in [(a, b), (b, a)]:
            result = graph.lookup(q, DDIFilters(partner=partner), 50)
            if result["truncated"] or set(result["research"]) != {
                f.pmid for f in d.findings
            }:
                raise ValueError("Different study set")
            if not d.findings and not any(
                o["batch"] == BATCH for o in result["open_questions"]
            ):
                raise ValueError("Unresolved question lost")
    return {
        "snapshot": graph.snapshot,
        "pairs": len(batch.decisions),
        "studies": len(batch.papers),
        "open": sum(not d.findings for d in batch.decisions),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path)
    parser.add_argument("--table", type=Path)
    args = parser.parse_args()
    print(replay(args.captures))
    if args.table:
        verify_table(args.table)
