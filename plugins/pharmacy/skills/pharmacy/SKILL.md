---
name: pharmacy
description: Resolve Taiwan drug permits, ingredients and product history, inspect NHI listings and explain drug interaction evidence. Use for traceable medication facts, including recalls, supply notices and cancellations.
---

A general concept may need no lookup. Use Pharmacy for exact product identity,
dated events, multi-drug comparisons or claims that need source verification.
Tie each finding to its source and endpoint. If evidence is missing, state what
remains unknown and what would resolve it.

When using the server, call list_knowledge_sources first if readiness is
unknown. Use query_pharmacy with explicit sources and minimal public identifiers.
Do not send patient records, credentials or hospital context. Never install or
refresh datasets from a query. For missing software or snapshots, report the gap.

- Use tw-profile only with exact Taiwan permits. Compare with compare_permit
  or add an English ingredient as interactor. Keep Taiwan candidates and US
  labels separate. Stop at incomplete mapping, unknown route or mismatched form.
- For local TFDA relationships use tw-graph. For payment items use tw-nhi.
  For interactions, comparisons, unresolved differences, pathways, DOI or PMID use ddi-evidence. Never infer therapeutic substitution. Keep claims, study endpoints and shared-path hypotheses separate. See [examples](references/query.md).
- For TW Core NHI lookups keep the returned context (`nhi_exact: true`) and
  use only tw-nhi. Stop on missing, stale or ambiguous results. The effective
  date is the lookup day. Never infer a permit or past coverage from the code.
- Prefer exact identifiers. For ambiguous names show candidates and ask for a
  permit, form or strength. Never collapse salts, combinations or strengths.
- Preserve structuredContent, sources, limitations, dates, errors and warnings.
  Do not infer a discontinuation from a missing listing, lack of reimbursement
  from missing data, or safety from a missing interaction. Label simulation
  separately. Never generate individual treatment or substitution advice.
- For a literature handoff pass only verified ingredient names and public IDs.
  The host manages other plugins. Do not recursively call another agent.

If MCP is unavailable, the installed pharmacy-query CLI has the same v1 envelope.
Read status even when the process exits successfully. Stop on error.

For TW structured candidates explicitly request tw-facts. Keep permit_field
and label origins separate. Report assertion, population, exposure, comparator,
source section and unreviewed status. Unknown never means safe. For authorized
offline curation only, use the [curation steps](references/tw-curation.md).
