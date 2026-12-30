# Minimal requests

Call query_pharmacy once per line. Use only public identifiers.

```jsonl
{"query":"clopidogrel","intent":"interaction","context":{"partner":"warfarin"}}
{"query":"普拿疼","intent":"identify"}
{"query":"appearance","intent":"appearance","context":{"imprint":"C75","reverse":"A100"}}
{"query":"衛署藥製字第０４９７１９號","intent":"identify"}
{"query":"普拿疼","intent":"product"}
{"query":"衛署藥製字第049719號","intent":"permit"}
{"query":"ceftazidime","intent":"antibiotic"}
{"query":"A000015421","intent":"nhi"}
{"intent":"tw_core","query":"Medication","context":{"coding":[{"system":"https://twcore.mohw.gov.tw/ig/twcore/CodeSystem/medication-fda-tw","code":"衛署藥輸字第025485號"}]}}
```

Use the following details only for matching evidence fields.

For panel_comparison, report the source-specific amounts and unresolved stop. A null basis is unknown. Do not pool editions or infer equivalent salts, payment status or interactions.

For basis_check, preserve per-gram amounts separately from container sizes. For day/night tablets ask which column applies. Only compare two explicit portions, and keep their interaction results separate.

For registered_salt, cite the detailed prescription and prior_page_stop together. Keep the original spelling. Never use a vitamin class alone to assign a salt or transfer a permit-specific match to another product.

Read glucose_evidence only for metformin. A shared reference label does not transfer this evidence to sitagliptin. Report endogenous glucose production by cohort, with uncertainty. Keep clearance, tracer uptake and subgroup effects separate.

For acetaminophen, keep metabolite_evidence separate from the label and interaction studies. Cite the human CSF finding, animal endpoints and recombinant channel experiment separately. Do not infer a human pain target, product dose, efficacy or interaction from those studies.

For cross-checked permit_imprint records, cite insert_permits and label_permit separately. Keep manufacturer_conflict alongside active_boundary. Do not infer version order or corporate continuity from a matching formula.

Use maleate_check only for the named salt on that permit. Keep dexchlorpheniramine separate. Do not infer product purity or interchangeability. Respect extract_specification even after salt identity is resolved.

Use permit_imprint.printed_names and printed_mg together by code for per-mL amounts. A duplicate PDF adds no independent support. For 衛署藥製字第031698號 retain both the unclear handwriting and the conflicting manufacturer. Do not infer company succession or product interactions.

For 衛署藥製字第038624號 use per-gram label_mg. Keep the eight botanical materials unassessed even when the other four ingredients have interaction results. Do not infer molecular amounts, free-base equivalents or a product-level safety conclusion.

For capsule_variants, use mg_by_code once per capsule. Preserve variant_rows and both prior_package fields. Never add the rows, infer a supplier or transfer the empty shell mass to the product. Stop on a current formulation_stop.

For spelling_check, preserve insert_text, packaging_text and the historical file attribution. Use prior_page_stop for the superseded decision on 衛署藥製字第052586號. Never apply the spelling to another permit. Follow an active formulation_stop even when packaging appears to resolve it.

Read citrate_check as permit-specific name evidence. For 衛署藥輸字第024045號 keep the unresolved global alias separate from the confirmed panel. Six follow-up queries omit tipepidine citrate. For 衛署藥製字第036501號 a separate potassium salt conflict still blocks the whole formulation.

For 衛署藥製字第051525號, read mixture_check.material_records as historical spelling evidence. Keep the cancellation dates with those material permits. Do not infer a supplier, the product’s status, a free base dose or an interaction with another salt.

When column_evidence.scope is printed_columns_only, compare common_mg, day_only_mg, night_only_mg and different_mg once per permit. Preserve basis, stop and next_step. Do not pool columns or infer a zero from a dash. Pheniramine and chlorpheniramine are different ingredients. A salt relationship does not establish a labeled equivalent dose.

For permit 衛署藥製字第041470號, read printed_mg_per_ml separately from interaction_queries. Keep each registered extract code and salt form. A foreign_permit stop means the linked document identifies another permit. Request the matching insert before proceeding.

Keep the tannate mass separate from the free base. A GSRS active moiety link does not establish a dose or interaction. The hesperidin beverage trial is context only. An excipient_letter stop requires the approved active ingredient panel.

A single_flavor_only stop means evidence covers one flavor. Repeated rows alone cannot establish how many flavors exist or whether they share a composition.

When row_assignment is unknown, keep each registered row. Use box_flavors only for packaging. For shared_active_composition, query each common active once. For registration_only, report the stop and do not infer an unreadable digit from another printing.

Keep each variant_rows group separate. Match flavors to documents by index. Identical hashes do not count as independent confirmation. Preserve prior_printing_stop when explaining a corrected reading. Never infer extract mass from a volume.

Pair printings with documents by index. Keep potency separate from mass. Conflicting inserts or missing label ingredients stop formulation inference even when the ingredient counts match. Report which materials have no interaction assessment.

Check panel status and both quantity bases before comparing formulations. Stop on extra ingredients, unresolved spelling or missing unit evidence. Keep form_comparison findings scoped to the study. Never convert a study dose into a product dose or infer interchangeability.

Preserve label_mcg separately from label_mg. In human_metabolism studies report the analyte and route. Do not infer a parent half-life from a breath metabolite or apply injection data to a capsule.

Read endpoint_scope by exact claim and open_questions[].scope_update for later evidence. Keep EU historical warnings distinct from measured effects. Preserve endpoint-specific sample sizes, route, source precision and any regimen discrepancy.

Keep receptor_studies separate from clinical targets. Preserve PET ligand, region, exposure and population. Never equate tracer displacement with occupancy from a different study or infer product stereochemistry from a registry name.

For caffeine and quinolones, inspect kinetic_arm.observation and each endpoint. Reported includes studies with no apparent change. Preserve the probe and comparator. Never use a crossover arm to infer class effects, safety, dose adjustments or therapeutic equivalence.

Use only the source needed. Each line is a separate query_pharmacy request.

```jsonl
{"query":"衛署藥製字第041628號","sources":["tw-graph"],"capabilities":["lifecycle"],"context":{"system":"permit"}}
{"query":"2808000100","sources":["tw-graph"],"context":{"system":"ingredient_code","scope":"listed"},"limit":5}
{"query":"N02BE01","sources":["tw-graph"],"context":{"system":"atc"},"limit":5}
{"query":"00403405","sources":["tw-graph"],"context":{"system":"applicant_ubn","scope":"listed"},"limit":5}
{"query":"clopidogrel","sources":["ddi-evidence"],"capabilities":["interaction"],"context":{"partner":"warfarin"}}
{"query":"A000000001","sources":["tw-nhi"],"capabilities":["reimbursement"]}
```

The last code is synthetic. Use the next cursor with the same query and filters
until it is null. Preserve the snapshot identifier. A notice date may differ
from its effective date. Respect batch boundaries and review the original notice.
For DDI, report the measured endpoint, direction, evidence type and study context.

For organization lookups require tw-organizations/1. Keep leading zeros. Use applicant or manufacturer for exact names. Keep each role, source row and date. Multiple names or changes in a record cannot establish a legal rename, transfer, site closure or effective date.

Taiwan candidate queries require a tw-graph/2 snapshot. Preserve partial status.
Preserve all qualifiers in label_scope. Lists of organisms and infections do not establish individual pairings, susceptibility or treatment suitability.

```jsonl
{"query":"高血壓","sources":["tw-facts"],"context":{"system":"concept","origin":"permit_field","scope":"listed"},"limit":5}
{"query":"衛署藥製字第043330號","sources":["tw-facts"],"context":{"origin":"label","kind":"interaction","section":"7"}}
```

## Taiwan pharmacology

For a five or six ingredient combination require mapped status and the explicit formulation document. Preserve its unit basis, form, component codes and document hash. Report formulation_stop when present. Keep per-ingredient mechanisms separate. A missing pair is an evidence gap. Never estimate a combination effect or convert per gram to per packet.

For antibiotic handoff require a ready downstream decision, active ID and matching generic name. Pass only generic names or national identifiers. Never supply a hospital catalog, patient data or prescription text. Use query_pharmacy and inspect composition_check on every row. Stop on mismatches or uncertain amounts. An ingredient candidate still needs independent form, route, strength and reimbursement checks. Do not rank treatments.

```jsonl
{"query":"J01CR02","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["amoxicillin","clavulanate"]}}
{"query":"A000000001","sources":["tw-nhi"],"context":{"nhi_exact":true,"expected_atc":"J01CR02"}}
```

The second request uses a synthetic code. An absent or conflicting ATC blocks product return. Never fall back to fuzzy matching.

For a compact first pass use the query below. Follow next_cursor with context.cursor on the same view until exhausted. Read each page count separately. Keep composition and formulation stops distinct. On a snapshot-bound name match check follow_up.atc_query and the ATC. For full evidence remove view and cursor and start from the first page. Never interpret antibiotic_name_unresolved as absence.

```jsonl
{"query":"ceftazidime","sources":["tw-graph"],"limit":100,"context":{"system":"antibiotic","scope":"listed","view":"screen"}}
```

For an independent international classification lookup, use an exact curated generic name. Keep the catalog value unchanged. Inspect classification.scope, limitation and stop before each composition_check. A related classification cannot identify a product. No treatment or susceptibility inference.

```jsonl
{"query":"cefiderocol","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
{"query":"aztreonam","sources":["tw-graph"],"context":{"system":"antibiotic","scope":"listed"}}
```

For cefpodoxime, ceftaroline or tedizolid use tw-graph with system=antibiotic and scope=listed. Inspect follow_up.labels for the registered form, activation, target, conditions and cancellation date. Keep classification stops and listed results intact. Counts include secondary ATC codes. History cannot establish present supply. Use system=permit and scope=all to isolate a historical label.

For 衛部藥輸字第026966號 read syringe_evidence.presentations. Keep nominal_units and fill_units separate. Never pass either through vial_mg. For 衛署藥輸字第020144號 match both active amounts together and cite packages only for the returned strength. Keep export_only_rows separate and preserve all composition stops.

For 衛部藥輸字第026737號, keep registered_mg_per_vial separate from active_mg_per_vial. Only the declared active amount belongs in vial_mg. A null package_match means the package is unconfirmed for that strength.

For a permit such as 衛署藥製字第057762號, read vial_evidence.presentations only for label_presentations. Keep each group intact. A stop blocks strength confirmation even if the ingredient is a candidate. Missing observations are unknown.

When an independent source gives the exact active mg per vial, supply all components as positive integers. Read vial_check separately. Only label_strength_match supports citing the section 1.1 presentation. Keep the permit-level stop. Never infer a dose, supply, substitution or reimbursement from the match.

```json
{"query":"J01CR05","sources":["tw-graph"],"context":{"system":"atc","scope":"listed","expected_ingredients":["piperacillin","tazobactam"],"vial_mg":{"piperacillin":2000,"tazobactam":250}}}
```


```jsonl
{"query":"衛署藥製字第049719號","sources":["tw-profile"],"context":{"interactor":"esomeprazole"}}
{"query":"衛署藥製字第049792號","sources":["tw-profile"],"context":{"compare_permit":"衛署藥製字第057940號","interactor":"fostamatinib"}}
```

Read products separately. Use the US label only as a jurisdiction-specific reference. Explain both the shared target and any difference in activation or measured entity. Preserve product restrictions and open questions. Follow a nested DDI cursor using ddi-evidence with its query and context.

## Interaction graph

Check comparison.materials[].registration_match and both codes. A shared name or code alone cannot establish a match. Even same_key leaves molecular composition unknown. Read products[].material_follow_up by material name before citing a target.

For stopped tw-profile products report every follow_up action and unresolved row. Keep package_conflict readings separate by source and unit. Never select a strength by majority or infer a negative interaction from an empty result.

Read statin_table.rows for the two arms at each sampling time. Keep table_unit unknown and report figure axes separately. Flag the conflicting pretreatment durations and leave the narrative percentages unassigned.

For atorvastatin with voriconazole use statin_time_course. The reported 16.89-fold value is a single plasma time point at 24 hours in three patients. Human AUC remains unknown. Never transfer the animal AUC, assign the four metabolite changes to five times or substitute simvastatin. For fluconazole distinguish each statin trial and individual ratios from confidence limits.

When a Taiwan permit has no TFDA 39 row, inspect registration_evidence if present. For 衛署藥製字第034864號 compare the two caffeine codes in candidate_history. Preserve the original code and separate permit numbers. Matching registry names cannot replace a label. Stop at trace_stop and never infer uninterrupted supply, product equivalence or a formulation change date.

In tw-profile, distinguish source_dates.exports[].xml_declared_update from csv_retrieved_at and any product effective date. Stop date claims when scope is unverified. For 衛署藥製字第029862號 read missing_field_evidence under the product. Quote observed_in_each_label separately from registry_gaps. Check excipient_name_check before linking a study. The historical licorice entry cannot establish exposure for a current lot. Keep formulation_stop even when a unit appears in a label.

For licorice, distinguish glycyrrhizin from the studied low glycyrrhizic acid extract. Never use extract mass as constituent dose. A nonsignificant probe result does not establish equivalence.

For prescription_table, use registry_candidates_by_display_row to find every matching TFDA 43 row in components. Preserve nonunique matches, missing units and separate day/night or flavor marks. Never assign the displayed heading to the whole table. Request a specific portion only when supported.

When flavor_evidence is present, cite the exact document and locator. Compare only the listed markers. Report conflicts and missing panels separately. Preserve formulation_stop. Never infer a lot, sum repeated registry rows, assign a draft to a flavor or apply a carton to other versions.

For spelling_check.web_page, quote manufacturer wording separately. Confirm the permit and per-unit basis. Never transfer a listing to another permit based on matching quantities. Preserve formulation_stop even when all quantities agree.

For selected_label_sections_only, distinguish an absent key from no_information_stated. Read differences and all cited headings. Taiwan permit 047884 has a warning in section 5 despite the section 7 statement. Keep the external_context parent and metabolite tables separate from the unnamed trial. Query ddi-evidence with carisoprodol and partner oxycodone for PMID 21840651. Report the placebo contrast, timing and excluded observations. A joint_response does not identify a victim drug or quantify synergy.

For tw-profile, compare 衛署藥製字第048766號 with context.compare_permit 衛署藥製字第015461號. Read each product’s label_precautions.sections with heading, item ordinal, conditions and captures. Both mention anticoagulants. Preserve the different headings and the unresolved mapping. These entries index the whole Taiwan label. Never transfer them to a selected day/night tablet, infer an interaction magnitude or treat an absent entry as clearance.

Query 衛署藥製字第016432號 with tw-profile and read apronalide.reporting_evidence. Table 4 compares event proportions for products with and without AIAU. For skin events cite 132/246 versus 137/478, reported relative risk 1.9, Pearson p < 0.001. Table 2 gives class reporting odds under different reference populations. Do not infer patient incidence, clinical causation, protection or a Taiwan product effect.

For 衛署藥製字第011061號, read each ingredient separately. A study with scope `scanned_pages` cites individual page URLs and hashes in pages, without an abstract. For potassium guaiacolsulfonate cite PMID 20321635 p. 223 for rat respiratory tissue water after injection. The sample sizes on p. 221 belong to other compounds. Keep the human oral effect unknown.

Match each formulation_arms entry to the registered form and its own comparator. For 046732 the threefold total AUC comes from the separate non-micronized experiment. Leave the micronized ratio unknown. For 011061 keep regimen_evidence separate from endpoint_evidence. Several treatments changed together, so the isolated effect remains unknown.

```jsonl
{"query":"衛署藥製字第046732號","sources":["tw-profile"],"context":{"interactor":"magnesium hydroxide"}}
{"query":"衛署藥製字第011061號","sources":["tw-profile"]}
```

For tramadol, query paroxetine and escitalopram separately. Match each PMID to its parent or metabolite, comparator and pain measure. Avoid ranking the drugs by p-value. A missing DOI can accompany a verified PMID and abstract fingerprint.

```jsonl
{"query":"衛署藥製字第056706號","sources":["tw-profile"],"context":{"interactor":"paroxetine"}}
{"query":"tramadol","sources":["ddi-evidence"],"context":{"partner":"escitalopram"}}
```

For chlorzoxazone with midazolam, read oral_auc_strata by dose and cite table 4 separately from the abstract. Keep the same 12 participants across both comparisons. Preserve the exposure window, confidence interval and unresolved discrepancy. Never infer a safe dose threshold.

Read registry_signals even if claims is empty. For noscapine with warfarin, case_signal_only identifies spontaneous reports. Keep jurisdictions and the narrative and table dates separate. Verify the actual body before citing a paper. An API may flag an access notice as full text. A reporting ratio cannot estimate incidence or individual risk. For unknown, stop and verify the search terms. Both return partial.

```jsonl
{"query":"clopidogrel","sources":["ddi-evidence"],"context":{"partner":"repaglinide"}}
{"query":"digoxin","sources":["ddi-evidence"],"context":{"partner":"conivaptan"}}
{"query":"CYP2C8","sources":["ddi-evidence"],"context":{"system":"pathway","role":"inhibitor"}}
{"query":"discordant_results","sources":["ddi-evidence"],"context":{"system":"signal"}}
{"query":"midazolam","sources":["ddi-evidence"],"context":{"system":"compare","axis":"role","partner":"triazolam"}}
{"query":"apixaban","sources":["ddi-evidence"],"context":{"system":"compare","axis":"study","partner":"rivaroxaban"}}
{"query":"24971633","sources":["ddi-evidence"],"context":{"system":"pmid"}}
{"query":"noscapine","sources":["ddi-evidence"],"context":{"partner":"warfarin"}}
{"query":"chlorzoxazone","sources":["ddi-evidence"],"context":{"partner":"midazolam"}}
{"query":"10.18773/austprescr.2012.040","sources":["ddi-evidence"],"context":{"system":"doi"}}
```

Compare drugs only on the requested axis. Read both entities and footnotes for same_role and opposite_modulation. For same_study keep coexposure, regimen, endpoints and uncertainty. Different within-group significance cannot prove between-drug differences. Do not rank replacements or infer equivalent efficacy.

For unresolved signals report both contexts and the open question. Variables are hypotheses. A lead PMID has no verified finding for this pair. Check research_scope and each relation before linking a paper to a label endpoint.

Use claims for reported endpoints. Read the label version, limitations and
study relations. A paper linked by endpoint may have been found independently
of the label bibliography. Keep in vitro, modeled, human PK, surrogate and
clinical outcomes separate. A PMID may link to several claims. Distinguish
abstract checks from full-text review. For missing primary links use PubMed
Search with public substances and endpoint terms when authorized.

Read roles with their entity and footnotes. Paths describe hypotheses only.
Never convert mechanism_only to an observed effect or unknown to safety.
Use next_cursor until null with the same query and context.

Follow extract_input.parent_code to the extract. Never add input_g to the product or assign a molecule or DDI to a botanical input. Keep per_sachet_mg and three_sachets_mg independent. Honor conversion_stop and stop the whole permit on missing_sachet_panel.

In mixture_check, keep salt mass and its declared equivalent on one row. Never add them. Preserve extract ratios without inferring constituent exposure. Stop the whole permit on unit_conflict or herb_spelling.

Keep botanical_check.unit_mg and daily_mg separate. Stop conversion on nonadditive_columns. Compare material names only. A powder with ddi_status not_assessed cannot inherit a constituent’s study or imply safety. Preserve site_role_stop when describing manufacturing records.

Preserve all rows in composition_check cases. Only rows classified as shell_excipient for that specific permit are excluded from active queries. Never infer excipient safety. Stop on amount_conflict and retain each repeated row.

Use preparation_check.basis and parts to distinguish registered_mg from declared_mg. Keep the stated salt and denominator. Exclude excipients from interaction queries. Stop on equivalent_mass.

Keep experimental_evidence separate from clinical targets. Read pack_check for per-pack amounts and stop on extra_label_ingredient. Never map an extract using the isolated compound.

Read oral_unit per tablet or capsule and vial_unit per vial. Keep conflicting amounts in unit_stop separate. Do not apply an oral interaction signal to an injectable product.

Use bare DOI with system doi. Cite exact hits from doi_match. Other papers on the pair provide context. Read case_reports and open_questions[].case_updates together. Count HTML, PDF and Crossref for one DOI once. A case signal cannot establish causality, incidence or exposure ratios.

For drug pairs, read open_questions[].regulatory_update alongside the historical trace. Cite regulatory_reviews separately from PMID research. Preserve analyte, comparison, scale, uncertainty and both snapshot hashes. Never infer clinical event rates from exposure.

### Local photo lookup

Use an authorized, non-identifying JPEG or PNG on a host with the optional images dependency and a verified local TFDA graph plus its matching photo index. Use the user's authorized input file for PHOTO. Read it only on that host.

```sh
pharmacy-query appearance --intent appearance --photo-stdin --limit 3 --format json_compact < "$PHOTO"
```

Add literal markings only if actually observed, for example `--context-json '{"imprint":"C75"}'`. Do not weaken a failed query. A host using MCP directly sends only the local signature in context.photo with query and intent appearance. Keep descriptors out of chat. A missing index, rejected image or conflicting observation ends this lookup. Explain same-file and strength conflicts, missing evidence and truncation. A similar frame or an exact reference cannot confirm the physical drug. Never recommend use, substitution or a FHIR coding from an image.
