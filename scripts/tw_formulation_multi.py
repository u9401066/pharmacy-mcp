"""Bind each TFDA insert to two observations. Never assemble a serving across files."""

import argparse
from pathlib import Path

from tw_formulation_pdf import amounts, reconcile
from tw_formulation_scans import pinned
from tw_small_products import check_file

from pharmacy_mcp.domain.models.tw_formulation import (
    MultiBatch,
    MultiFormula,
    MultiStop,
    PdfReference,
    ServingReference,
    rows_digest,
)

BASE = "f1debacd6124926c1ee400f6e7509e7340e5de42893d8a21787206739c3e5a61"
PROOF = "58ade9d602472c6994e630d049ef275cb4c05ac42f6f62b3e339eb5e583b5845"


def evidence(folder, p, note):
    docs = []
    for i, d in enumerate(note["documents"]):
        first, last = [
            check_file(folder / f"{key}-{p}-{i}.pdf", d[key])
            for key in ("first", "latest")
        ]
        if (
            not first.startswith(b"%PDF-")
            or first != last
            or d["page"] != 1
            or d["first"]["observed_at"] >= d["latest"]["observed_at"]
        ):
            raise ValueError("Invalid repeated observation")
        meta = dict(url=d["url"], **d["latest"], observation_sha256=rows_digest([d]))
        if "reason" in note:
            docs.append(PdfReference(**meta))
        else:
            docs.append(
                ServingReference(
                    **meta,
                    printed_permit=d["printed_permit"],
                    heading=d["heading"],
                    variant=d.get("variant"),
                    mg_by_code=amounts(d["ingredients_mg"]),
                )
            )
    common = {
        "documents": docs,
        "url": docs[0].url,
        "document_sha256": docs[0].document_sha256,
        "observed_at": docs[0].observed_at,
        "jurisdiction": "TW",
        "effective_on": None,
        "form": note["form"],
        "rows_sha256": note["rows_sha256"],
        "review": "unreviewed",
        "method": "agent_page_transcription",
    }
    if "reason" in note:
        return MultiStop(
            **common,
            section="PDF p.1",
            reason=note["reason"],
            next_step=note["next_step"],
        )
    marks = (
        [f"EACH TABLET CONTAINS: ({d.variant})" for d in docs]
        if any(d.variant for d in docs)
        else None
    )
    return MultiFormula(
        **common,
        section="PDF p.1 成分",
        scope="shared_active_composition",
        basis=note["basis"],
        mg_by_code=docs[0].mg_by_code,
        marks=marks,
    )


def ledger():
    return pinned("tw-multi-r11-v26.json", PROOF)["permits"]


def verify_multi(folder, batch):
    expected = {p: evidence(folder, p, note) for p, note in ledger().items()}
    if expected != {**batch.permits, **batch.stops}:
        raise ValueError("Changed multi-document evidence")
    print(
        len(batch.permits),
        "matching multi-document formulas,",
        len(batch.stops),
        "stops",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("r4", "r11", "folder", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    batch = reconcile(
        args.r4,
        args.r11,
        args.folder,
        ledger(),
        pinned("tw-profile-gaps-r4-v25.json", BASE),
        "20261214k-formulas",
        "tw-profile/26",
        MultiBatch,
        MultiStop,
        evidence,
    )
    verify_multi(args.folder, batch)
    with args.out.open("x") as f:
        f.write(batch.model_dump_json(indent=2) + "\n")
