# Operations and source health

## Local pre-commit

Configure `git config --local core.hooksPath .githooks`, stage the intended files,
then run `git hook run pre-commit`. Follow AGENTS.md for focused checks only.

## Public-source drift

For operational use outside the development checks, `scripts/check_source_health.py`
probes 18 surfaces:

- RxNorm and RxClass
- all seven openFDA drug endpoints
- DailyMed, PubChem, and MedlinePlus Connect
- PubMed, ClinicalTrials.gov, ChEMBL, and Open Targets
- TFDA and NHI official dataset download endpoints

The TFDA and NHI checks validate the response stream without consuming their
large dataset bodies. The command prints one machine-readable JSON report and
returns a non-zero exit status if any probe fails:

```bash
uv run python scripts/check_source_health.py
```

This is availability and API-drift monitoring, not a validation of clinical
content. Investigate a failure before changing query semantics or silently
substituting another source.

## Dataset refresh

The NHI index records source metadata and refresh time in its SQLite metadata
table. Use the MCP tool `get_nhi_data_status` before and after refresh. The
index is built in a temporary database and atomically replaces the prior usable
index only after validation succeeds.

TFDA publishes the permit datasets as ZIP-compressed JSON. The adapter accepts
exactly one JSON member, enforces an uncompressed-size ceiling, and caches the
validated records for seven days.
