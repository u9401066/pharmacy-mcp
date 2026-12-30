---
name: pharmacy
description: Resolve Taiwan drug permits, ingredients and product history, inspect NHI listings and explain drug interaction evidence. Use for traceable medication facts, including recalls, supply notices and cancellations.
---

A general concept may need no lookup. Use Pharmacy for exact product identity,
dated events, multi-drug comparisons or claims that need source verification.
Tie each finding to its source and endpoint. If evidence is missing, state what
remains unknown and what would resolve it.

A STOP is final for the current evidence. Never ask another model to override it. Automated permit handoffs must use the host-side permit_handoff check or stop. Preserve the full response for source verification.

Start with query_pharmacy. Use one local intent and a public query.
- identify first for identity only, using the Taiwan name or full permit unchanged.
  Report only a permit_only ID. Even one name candidate requires clarification.
  Respect stops, never convert a raw material into a finished medicine.
- appearance with query appearance and context.imprint (optional reverse, shape, color). A trusted local host may supply a precomputed context.photo signature. Never send image files, paths, URLs or base64 to MCP. Do not invent descriptors or paste them into chat. For an authorized local file, the CLI can read the image from stdin with --photo-stdin. See references/query.md. Preserve conflicts, total count and truncation. When catalog.similarity_only is true, explicitly warn that even a sole result can be a different product. Never copy markings from a candidate back into the request. A unique result is still a candidate. STOP and verify the original package, permit and strength separately.
- product for explicit product lists, permit for evidence on an exact permit.
- antibiotic for a verified generic screen. Follow next_cursor via context.cursor
  until exhausted. A zero on page one cannot rule out a later candidate.
- interaction for one ingredient with context.partner for the other.
- tw_core for public TW Core Medication codes. Use query Medication and put
  all public Medication.code.coding entries in context.coding. Never send a
  record or drop a code, version or ATC to bypass a stop. Respect retry_same_query.
- nhi for an exact NHI code. Check freshness via get_nhi_data_status.

For advanced questions supply explicit sources and context without intent.
When readiness is unknown call list_knowledge_sources with one source and check
registered. If tools are deferred search for query_pharmacy by exact name.
Prefer structuredContent. For text-only hosts validate the complete v1 JSON.
Recover truncated content from the host cache or stop. Never reason from a fragment.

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
