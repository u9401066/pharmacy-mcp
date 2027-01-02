# Pharmacy MCP · Drug evidence for AI agents

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-00695C.svg)](https://modelcontextprotocol.io/)
[![FHIR R4/R5](https://img.shields.io/badge/FHIR-R4%20%7C%20R5-E34A6F.svg)](https://hl7.org/fhir/)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Documentation](https://img.shields.io/badge/docs-GitHub_Pages-00897B.svg)](https://u9401066.github.io/pharmacy-mcp/)

![Pharmacy MCP Gateway routes one bounded query to FHIR, public APIs, and organization knowledge](docs/assets/pharmacy-mcp-hero.svg)

Pharmacy helps agents trace a Taiwan product to its ingredients, investigate
interaction mechanisms and check what the underlying studies actually measured.
The plugin uses the MCP SDK. CLI, Python and MCP share the same evidence rules.

**1.0.0 local release build.** The agent contract is frozen. Use [the host-side permit check](docs/agent-plugin.md) for automatic handoffs. The research data package has [separate distribution limits](docs/release-candidate.md#rights).

[Four CLI hosts](docs/agent-evaluation.md#ga-hosts) passed 24 controlled handoffs on a concurrent rerun. The shared local model selected on both image counterexamples in every host. Only the separate permit check blocked all eight unsafe proposals. An earlier Cline cold start hit the request limit. These results do not cover the hosts’ default models.

**Start with one lookup.** Call `query_pharmacy` with `{"intent":"interaction","query":"clopidogrel","context":{"partner":"warfarin"}}`. The [plugin](docs/agent-plugin.md#agent-routes) exposes three tools. Eight local intents cover [appearance candidates](docs/appearance.md), permit identification, Taiwan products, permits, antibiotic screening, interaction evidence, NHI codes and [TW Core medication codings](docs/fhir.md#local-coding). Supply explicit sources for advanced queries. Direct server launches retain all 32 tools.

The [Taiwan claims cohort](docs/atc3.md) ranks candidate ingredients by 2025 billed units including bundled payments. It covers 188 ATC level 3 groups, including groups with insufficient data. The first C10A batch adds 10 study pairs from nine PubMed abstracts. The next batch adds 12 pairs and retains discordant digoxin peaks.
The [exemplar audit](docs/architecture/atc3/identity-114.json) links 440 of 459 products to a unique permit and records 428 products with insert links. Product applicability still needs review.
Query silodosin with ketoconazole to compare [two FDA trial tables](docs/atc3.md#s35-fda). Six pairs have separate regulatory observations. They contribute no additional journal coverage.

If an interaction returns `role_scope=endpoint_only`, read the direction alongside the study endpoint. Pair order cannot identify an affected drug. [Replay the study access log](docs/atc3.md#s44-access) to distinguish an access notice from a retrieved article.

[Review candidate methods once per PMID](docs/atc3.md#s45-methods). Use [abstract overlap checks](docs/atc3.md#s46-overlap) to flag possible repeat reports across different PMIDs before counting independent studies. The offline queue checks cached responses and flags conflicting identifiers. Drug names in a search plan do not establish ingredient identity.

Query `pasireotide` with `metformin` to compare [the published glucose response with FDA Table 21](docs/atc3.md#s62b). Use `lookup AB47003221` to separate IV chemotherapy from bladder instillation.

**322/459** slots have three or more research partners. At least one partner is documented for 348 slots. [Query stanozolol and phenformin](docs/atc3.md#u98) by either ingredient, PMID 4555715 or DOI. A nonsignificant difference between active arms does not establish equivalence.

[Cross-check archive descriptions](docs/atc3.md#v02) for missing abstracts and incomplete identifier links.

[Check the corrected search assignments](docs/atc3.md#v07) before using journal request IDs. Hymecromone belongs to A05A-2.

[Replay the Japanese journal search](docs/atc3.md#v05) to see 681 additional identifiers and why 12 source reviews remain outside the coverage count.

Query `bromhexine hcl` with `hydroxychloroquine sulfate` for [a trial exposure warning](docs/atc3.md#v06). Actual co-exposure remains unknown.

[Inspect the difference between a trial protocol and actual exposure](docs/atc3.md#v04). A drug class total cannot give per-drug counts.

[Append methods searches](docs/atc3.md#v03) without rebuilding the evidence graph. Verify the search history by its own digest.

[Review records without a DOI](docs/atc3.md#v01). Check the author list and page range before relying on title matches.

[Rebuild the missing-abstract queue](docs/atc3.md#u99) by DOI or bibliographic fields. The queue preserves empty results and rate-limit retries.

[Match a missing abstract](docs/atc3.md#u97) using journal identifiers, authors and page ranges. Two very similar 1972 titles belong to different reports.

[Screen incoming DOI lists](docs/atc3.md#u96) against archived searches and journal supplements. Inspect ambiguous matches separately before reviewing study design.

Query `tinidazole` with `rifampin` for [a 12-person study](docs/atc3.md#u95). Exposure fell after pretreatment. Keep the 48-hour and extrapolated AUC values separate.

[Verify a publisher abstract](docs/atc3.md#u94) against the DOI record and check its fingerprint. The source check does not grade an interaction.

[Append searches on a fixed graph](docs/atc3.md#u93). The new intake adds 1,155 distinct PMIDs. Only 31 of 4,175 earlier article pages intersected the incoming identifiers. Source conflicts remain quarantined.

Query `levocetirizine` with `montelukast` for [two publications with matching results](docs/atc3.md#u92). Both DOI lookups return one review. The trial count and pooled enrollment remain unknown.

[Recover short PubMed responses](docs/atc3.md#u91) by comparing the full PMID set. Three partial pages lacked the same identifier. All three replacements match their expected sets.

[Replay the bilingual Japanese literature screen](docs/atc3.md#u90). All 13 seats one partner short were searched. Seven responses lacked usable counts and one PDF request returned a subscription page.

[u89](docs/atc3.md#u89) added a DOI-only human tissue study to the frozen PMID series.

Query `serratiopeptidase` with `cefmenoxime` or look up DOI `10.5631/jibirin.79.1745` to see [sampling windows and human controls](docs/atc3.md#u88). The ampicillin table remains disputed. PMID 3525882 now distinguishes enrollment from paired sampling.

[Trace Japanese primary studies](docs/atc3.md#u87) across JaLC and J-STAGE. Five PDFs matched by DOI, volume and first page. A timed-out HTTP 200 file was excluded.

[Recover capped searches by PMID](docs/atc3.md#u86). All eight searches reconciled. Of 1,361 distinct IDs beyond their first pages, 271 were already archived and 1,090 needed retrieval.

[Review the latest 25 reading leads as 17 papers](docs/atc3.md#u85). One title points to a human absorption trial with no accessible results. Keep its direction unknown.

Query `serratiopeptidase` with `cefotiam` to see [tissue exposure and historical Taiwan labeling](docs/atc3.md#u84b). The Taiwan permit is cancelled. Two partners qualify for this ingredient, bringing the one-partner count to 347/459.

[Search by tissue penetration](docs/atc3.md#u83) to find human drug concentration studies missed by interaction-only wording. Check original tables for sign and denominator changes.

[Trace COMPEL from abstract to subgroup](docs/atc3.md#u82). The paper names 18 topiramate starters but reports outcomes by baseline oral prevention. Keep the two populations separate.

[Cross-check a registry link against the paper](docs/atc3.md#u81). Of 191 linked papers, 17 mention a partly overlapping set of trial IDs. Even an exact match needs an arm-level review.

Try `erlotinib` with `fusidic acid` for [posted trial arms](docs/atc3.md#u80). The agent returns the topical regimen and explains why each P value tests a threshold. The drug interaction remains unresolved.

[Find trials with posted results even without a linked paper](docs/atc3.md#u79). Across 13 intervention searches, 305 of 478 registry records lacked a RESULT or DERIVED PMID. Check the actual treatment arms before citing an outcome.

[Check oxytocin trial tables against the abstract](docs/atc3.md#u78). Group C had five reports of nausea. The rescue medication count remains unknown.

[Export only unfinished papers by original page](docs/atc3.md#u77) with `--emit-pending-pages`. Each entry keeps its query, PMID and PMCID. Aggregate QTc results cannot be attributed to an antibiotic subgroup without its outcomes.

[Resume a partial literature review](docs/atc3.md#u76) with repeated `--screen-plan` arguments. The next batch uses `remaining_pmids`. Switching treatments or comparing arms does not establish concurrent exposure.

Query `ritodrine hcl` with `magnesium sulfate` for the [maternal trial](docs/atc3.md#u75b). The neonatal cohort is under `ritodrine` without confirmed salt. The glucose threshold in the betamethasone report does not measure ketoacidosis incidence.

[Find exact query terms in pending papers](docs/atc3.md#u74). Nine PubMed pages cover 872 new records. A name match helps order reading and never proves exposure.

[Compare participant counts across tables](docs/atc3.md#u73). The audit distinguishes randomized and analyzed groups and keeps concurrent exposure unknown when only separate treatment counts are available.

Query `methylergonovine maleate` with `estradiol 17beta` to see [the matched salt and the limits of a coronary challenge](docs/atc3.md#u71b). Changing the partner to `tiapamil` gives a lead with unconfirmed salt identity. Among 459 frozen slots, 346 now have at least one partner and 320 have at least three.

[Audit an eight-arm trial](docs/atc3.md#u70) before packing. Balanced counts do not resolve conflicting treatment labels or missing participant data.

[Trace trial numbers in 40 reports](docs/atc3.md#u69) across the 13 seats missing one partner. Shared numbers flag possible cohort overlap. Registrations alone do not establish a drug interaction.

[Check drug names across article sections](docs/atc3.md#u68). Three reviewed reports have unresolved intervention names. Evidence packing stops for those findings even without an optional preflight file.

[Check whether a publisher actually returned a paper](docs/atc3.md#u67). One PDF request returned a successful HTTP response containing only the abstract page. The importer leaves it out of full-text evidence.

Query `chlorambucil` with `obinutuzumab` to [compare the published median with longer registry follow-up](docs/atc3.md#u66b). The two first-stage CLL11 comparisons share 118 controls. Keep their denominators separate.

[Screen grouped search terms against MEDLINE](docs/atc3.md#u65). Of 164 unique records, 81 already had captures. The other 83 were checked for indexing and publication links without assigning clinical credit.

Query `acetylcysteine` with `diphylline` to [check the comparator and both outcome definitions](docs/atc3.md#u63b). The source points to the publisher PDF and its digest. Random selection does not establish random assignment.

[Find historical terms for uncovered ingredients](docs/atc3.md#u61). Search suggestions remain separate from confirmed ingredient identities. A spelling shared by a drug and a mineral illustrates why review matters.

[Check trial availability](docs/atc3.md#u60) before inferring a salt form. Three records labeled open did not yield the original methods in this retrieval.

Query `neomycin` with `cholestyramine` to [inspect a discrepancy in Table III](docs/atc3.md#u59). The published mean differs from the sum of the component means by 19 mg/day. The salt remains unverified.

[Trace a commentary to its trial](docs/atc3.md#u58). The trial used alternating months of prednisolone and chlorambucil. The follow-up tool keeps both identifiers and flags missing or corrected records.

Query `phentolamine` with `desipramine` to [compare two hormone responses](docs/atc3.md#u56b). Growth hormone fell while the prolactin comparison did not reach significance. The two papers may share participants.

[Review trial arms once per PMID](docs/atc3.md#u56). One study can answer multiple search questions. Separate treatment periods with washout do not establish co-exposure.

[Check title-only records against Crossref](docs/atc3.md#u55). A matching first page can still lead to a different article. The replay preserves withheld identifiers.

[Screen indexed drug roles](docs/atc3.md#u54) before reading trial arms. A derivative, comparator, or internal standard can share an index entry with the drug of interest.

[Trace the fusidic acid signal](docs/atc3.md#u53b) with `levomethadone`. The measured half-life belongs to the probe antipyrine. This signal does not qualify as a third partner.

[Check corrected enrollment](docs/atc3.md#u52) for rituximab with chlorambucil. Query either direction for the original trial and a link to the correction.

[Compare the two D-xylose studies](docs/atc3.md#u51b). Look up `d-xylose` with `neomycin (sulfate)` and then `neomycin`. The single dose and ten-day results have different limits. Neither adds a ranked partner.

[Filter review articles during intake](docs/atc3.md#u50) with `--review-hints`. Follow their references and verify the original study before adding a partner.

[Compare benzonatate with guaifenesin](docs/atc3.md#u49b). One study reports the combination and both single agents during a capsaicin cough challenge. The three comparisons share a single PMID.

[Trace a citation back to its paragraph](docs/atc3.md#u47). Check PMID, DOI and the inline pointer before using a citation to resolve a drug name.

[Reconcile capped clinical trial searches](docs/atc3.md#u46). If a date range still exceeds the page limit, split it again and check each parent count before reading the results.

[Check oxytocin with ketamine](docs/atc3.md#u45b). The query returns both reported means and a warning. The pair stays out of the coverage count.

[Replay 1,644 literature candidates in 17 pages](docs/atc3.md#u44). Check the conflicting oxytocin means in the text and Table 2 before using that study.

[Check ferrous sulfate with mycophenolate mofetil](docs/atc3.md#u43b). Inspect the measured metabolite, both control days and the study population. Keep slow-release and polysaccharide iron products separate. The studies do not establish a dosing interval.

[Find primary reports missed by trial tags](docs/atc3.md#u42). Reuse 58 tagged records and fetch four additional titles. Check the role of each drug in the full text. The iron example shows why a protocol and a pooled analysis can both say 90 and refer to different populations.

[Compare endpoints for levocetirizine and montelukast](docs/atc3.md#u41b). The query separates individual symptoms from total scores and flags inconsistent significance statements. Changing the order of the two drugs retains these limits.

[Screen EU trial records by field](docs/atc3.md#u40). Of 147 national protocols, 29 mention the search term only in eligibility criteria. A registry match alone cannot establish coadministration.

[Check the trial formulation by country](docs/atc3.md#u39). The European register confirms trazodone hydrochloride in two distinct protocols. It also reports 236 participants in the modified analysis and 240 in the safety population for the fixed combination.

[Compare the registry, paper and table populations](docs/atc3.md#u38). For hydralazine and isosorbide dinitrate, the final visit in Table 2 has different group sizes from the six-month results in the text. The query keeps all three denominators visible.

[Check oxytocin with methylergonovine](docs/atc3.md#u37b). The paper reports satisfactory uterine tone and the trial registry labels an outcome unsatisfactory. Keep the conflicting definitions visible and the maleate records separate.

[Reuse archived abstracts before requesting more papers](docs/atc3.md#u36). The 715 registry leads reused 123 abstracts. Eight searches returned all 592 remaining records. One retracted publication is quarantined.

[Try midodrine with pyridostigmine](docs/atc3.md#u35b). The trial randomized 87 people and reported three-month blood pressure results for 65. With `midodrine hcl` the agent receives a study lead only, pending salt confirmation.

[Search registry interventions before a PMID is known](docs/atc3.md#u34). The replay separates explicit names from search expansions and tracks new, changed or removed links. An intervention list alone cannot establish a drug pair.

[Compare published and registered results](docs/atc3.md#u33b). Query epoetin alfa with lenalidomide for the trial ID conflict or denosumab with teriparatide for a dose unit discrepancy. Keep both on hold.

[Review registry links for all 139 open slots](docs/atc3.md#u32). Skip unchanged captures and flag publications predating trial enrollment. A registry reference can point to an earlier study.

[Trace formulation leads back to trial registries](docs/atc3.md#u31b). The published saline control in PMID 21929764 differs from the third intervention in NCT00995839. Both comparisons remain unresolved.

[Check the three priority drugs](docs/atc3.md#u30b). Query `imatinib mesylate` with `chlorambucil` for a single-arm study with conflicting dose units. It remains unresolved and contributes no direct partner.

[Compare reported medians and intervals](docs/atc3.md#u29) in reviewed JATS passages with `--numbers`. PMID 16721369 reports 5.1 and 4.2 months to progression. Keep both values pending clarification.

[Check what was actually randomized](docs/atc3.md#u28b). Query `l-hyoscyamine` with `glucagon` for discretionary rescue use, or `otilonium bromide` with `simethicone` for an untreated control with inconsistent satisfaction percentages.

[Replay the remaining 62 abstract decisions](docs/atc3.md#u27). The check reconstructs both evidence snapshots and rejects a changed abstract, a different ingredient or a missing PMID. A rescue treatment does not establish a controlled interaction.

[Compare six studies of denosumab and teriparatide](docs/atc3.md#u26b). A biopsy trial and a cohort with different treatment timing leave the earlier CTX disagreement open. Check the endpoint and the comparison before interpreting the reported interval.

[Revisit archived abstracts](docs/atc3.md#u25). Use `--gaps` for a frozen list or `--probes` for literal terms. Each PMID gets one reading task. Mentions may identify a control, a measurement or a different salt.

[Compare human challenge outcomes](docs/atc3.md#u24b). Look up `botulinum toxin type a` with `acetylcholine` to separate sweat rate from blood flow. Seven capsaicin reports remain disputed.

[Trace a historical vitamin B2 tablet](docs/atc3.md#u23b). Use `lookup N016796100` to see the permit warning and three research partners. This match excludes riboflavin phosphate sodium.

[Check linked publication notices](docs/atc3.md#u22). PubMed links a reader letter to the permethrin trial. A separate article on lice management has an expression of concern. The trial outcome remains disputed.

[Follow the evidence from 11 incomplete slots](docs/atc3.md#u21b). Query `ritonavir` with `cetirizine` for a measured 42% increase in cetirizine exposure. Neither levocetirizine nor low-dose boosting was tested in this comparison.

[Check archived requests before fetching papers](docs/atc3.md#u20). The intake command groups 18 receipts under 17 PMIDs. Five papers still lack abstracts. Access notices stay outside the evidence graph.

[Check the D isomer](docs/atc3.md#u19b). Use `penicillamine d-` with `zinc`, `hydroxychloroquine` or `probenecid`. All three return human studies. The NHI code X000210100 still has no verified permit or route match.

[Measure the gap to 414 slots](docs/atc3.md#u24b). Reaching 90% requires at least 247 additional partner credits across slots, including 71 slots with no counted partner today. One study may address multiple slots. Search hits earn no credit.

[Check the trazodone study population](docs/atc3.md#u17b). With `gabapentin`, the randomized add-on trial identifies trazodone hydrochloride oral solution. The separate PK study leaves the salt unspecified. The fixed-dose pain trial reports different analysis counts in its abstract and main text.

[Focus archive indexing](docs/atc3.md#u16) on comparison and kinetic terms. A repeatable run across 22 ingredient names requested 281 indexed citations from 3,024 records on the selected pages. Deferred records remain searchable.

[Check the PK comparator](docs/atc3.md#u15b). Ask about `stanozolol` with `cyclosporine` for a population model covariate, or `chlorambucil` with `cladribine` for a historical control with different infusion schedules. Both queries retain uncertainty in either order.

[Check the comparator and denominator](docs/atc3.md#u14b). Query `neomycin` with `niacin`. The add-on analysis includes 14 of 25 patients. Check HDL separately from total cholesterol when switching the partner to `cholestyramine`.

[Compare registered and reported outcomes](docs/atc3.md#u13). Query `growth hormone` with `acipimox` to see how the registered primary outcome differs from the abstract.

[Check substance indexing for archived studies](docs/atc3.md#u12). A registry number belongs to a PubMed heading. Verify the actual formulation and treatment arms separately.

[Retry failed full-text requests](docs/atc3.md#u11) without replacing the first response. Seven retries returned no usable text. Access notices remain unresolved.

[Inspect the 189 new records](docs/atc3.md#u10). All 177 available abstracts have screening notes. Twelve still lack abstracts. Screening does not establish an interaction.

[Resume the abstract queue](docs/atc3.md#u09) with one `--advance` per review batch. Each PMID stays bound to its original abstract and all affected NHI codes.

[Compare total and calculated free cortisol](docs/atc3.md#u08b). Query `growth hormone` with `hydrocortisone`. Check the measured analyte before comparing with `cortisone acetate`.

[Review hormone mentions](docs/atc3.md#u07). Trace a name overlap or thyroid test back to the source before inferring a second exposure.

[Compare hormone formulations](docs/atc3.md#u06b). Query `growth hormone` with `testosterone` or `testosterone enanthate`. Keep oral and transdermal arms separate from the Taiwanese intramuscular cypionate product.

[Check the 11 slots two partners short](docs/atc3.md#u05). The queue groups unfinished abstracts by PMID, with all affected NHI codes. It separates 152 pending abstracts from 12 unavailable abstracts and the studies actually screened.

[Replay full text requests for missing abstracts](docs/atc3.md#u04). Reuse a single response per PMID and keep access notices, incomplete retrieval and study findings separate.

[Recheck all 11 slots one partner short](docs/atc3.md#u03). Reuse six prior searches alongside eight new pages. Of 422 distinct articles, 67 were new and nine lacked abstracts. No new partner qualified.

[Distinguish tracer uptake from treatment outcomes](docs/atc3.md#u02b). Look up `recombinant human thyrotropin` with `iodine-123`. Specifying `thyrotropin alfa` returns only a study lead when the product is unverified.

[Check study species before comparing trial arms](docs/atc3.md#u01). Use `--species-hints --arm-hints` to route mixed or animal leads to manual review. No change to evidence credit.

[Review changed pairs once per PMID](docs/atc3.md#t100). From 1,575 reading leads, 14 new directions required seven articles. Use `--archive-pages` to select six archived searches, then check the overlapping receipts before reading.

[Compare lercanidipine with enalapril](docs/atc3.md#t99b) to see four study periods. Specifying `lercanidipine hydrochloride` returns a formulation lead only. None of the three partner studies verified that salt.

[Trace a trial across two reports](docs/atc3.md#t98). The elderly crossover study randomized 75 people. The original analysis included 62 with four valid recordings. A reanalysis included 66 with at least three. Count the study once.

[Check the drug, formulation and route](docs/atc3.md#t97b) with `lookup-many AC44012329 A020892343 AC00480209`. A skin concentration study used 20% urea ointment. The Taiwan representative is a 10% cream. A glaucoma trial stays separate from the epinephrine injection warning.

[Locate possible single and combined arms](docs/atc3.md#t96) using `--arm-hints`. Replay eight archived pages and start with ten of 63 other abstracts. The offsets support reading only.

[Compare teicoplanin studies](docs/atc3.md#t95b) with `netilmicin` and `posaconazole`. Only the first has both monotherapy arms. A short study in healthy volunteers cannot establish safety.

[Trace two reviews to seven source papers](docs/atc3.md#t94) with two archived search pages. Compare the nasal symptom score across populations and study arms before interpreting individual symptoms.

[See why two ingredients still need a third partner](docs/atc3.md#t93). The latest 66-paper screen separates a nasal challenge from treatment combinations and keeps case reports separate from controlled evidence.

[Replay six evidence checks](docs/atc3.md#t92) against registry records, regulatory documents and trial reports. Two scans require visual review. The German ivabradine and hydroxychloroquine studies still have unresolved protocol differences.

[Trace ivabradine hydrochloride to three studied partners](docs/atc3.md#t91b). Use `lookup BC26097100` to distinguish the two proton pump inhibitors in the Taiwan insert from an experimental capsaicin challenge.

[Replay four trial reviews in one batch](docs/atc3.md#t90). Reuse verified PubMed receipts and PMDA pages across study arms. Missing page references and changed documents stop the replay.

[Check skin and nasal responses to histamine](docs/atc3.md#t89b). The two crossover studies add one partner for levocetirizine dihydrochloride. The other antihistamines were given in separate periods.

[Trace escitalopram oxalate with omeprazole or cimetidine](docs/atc3.md#t88b). Two crossover trials share one PMID. Their product evidence applies only to those two pairs.

[Audit all 283 papers](docs/atc3.md#t87). Full-text checks, preliminary screens and a retraction are tracked separately.

[Find studies without a trial tag](docs/atc3.md#t86). Reconcile every new PMID, then record full-text reviews, abstract screens, holds and remaining work separately.

[Read the four-arm somatropin and pioglitazone trial](docs/atc3.md#t85b). Keep the week 40 CT result separate from testing after washout.

[Check aspirin during darbepoetin alfa treatment](docs/atc3.md#t84b). The abstract and a platelet assay differ in scope. Somatropin with leuprorelin is now limited to an add-on comparison. Neither finding earns direct partner credit.

[Reuse full texts for PubMed intake](docs/atc3.md#t83). Validate both identifiers and the article body before grouping up to 20 previously unseen PMIDs per page. Nine articles were reviewed in one batch.

[Compare somatropin with and without leuprorelin](docs/atc3.md#t82b). The two-year growth rate is descriptive. Early discontinuation prevented a formal comparison of near-adult height.

[Check the original cohort tables](docs/atc3.md#t81). Eight of 20 percentages need denominator clarification. Keep event counts separate from children affected.

[Recheck the ten ingredients one partner short](docs/atc3.md#t80). Each new PMID has a decision for every affected NHI code. Twenty-one new abstracts were read and one letter still needs text.

[Review changed PubMed captures](docs/atc3.md#t79). Five of 228 held papers changed since t03b. The other 223 remain on hold without requiring another reading for this comparison.

[Check local venous responses to norepinephrine bitartrate](docs/atc3.md#t78b). Try `lookup AC59737219` or query `norepinephrine (as bitartrate)` with `venlafaxine`. Four partners have study results. A hand-vein response cannot establish a systemic dose adjustment.

[Compare trial identifiers in abstracts and full texts](docs/atc3.md#t77). Use `--check-registrations` to flag reports for joint reading. A shared identifier never combines outcomes or patient counts.

[Trace counted partners by NHI code](docs/atc3.md#t77a). Use `lookup-many BC24027100 BC25413100 AC33873229` for the three priority drugs. Group outstanding route checks by PMID with `pending-routes`.

[Compare methotrexate evidence](docs/atc3.md#t76b). Stable-dose exposure measurements and nonrandom dose strata answer different questions. Check the formulation before using a study for a Taiwan product.

[Resume trial screening from multiple review batches](docs/atc3.md#t75). Distinguish drug exposure from heart-rate curves and classifier performance. Repeated PMIDs stop the merge.

[Inspect a disputed three-arm trial](docs/atc3.md#t74b) with `python scripts/atc3_product_evidence.py lookup-many NC062711G0 AC36654477`. Both codes retain the same study. A mouth rinse cannot establish effects of eye drops.

[Batch trial records from methods searches](docs/atc3.md#t73). Six searches yielded 1,739 unique papers. The intake queue flags protocols and veterinary trials and keeps a retracted record out of review.

[Keep disputed studies visible after the third partner](docs/atc3.md#t72). Run `python scripts/atc3_product_evidence.py lookup-many BC24027100 BC25413100 AC33873229 NC01796100`. For reviewed slots, `ranked_holds` lists disputed partners by ingredient separately from label findings.

[Compare methyltestosterone with esterified estrogens](docs/atc3.md#t71b). Only the overall three-arm result is reported. Use `lookup NC01796100` to check why a combination study cannot establish the effect of the Taiwanese 10 mg tablet.

[Trace 18 full-text reviews](docs/atc3.md#t70) down to individual rows. The four-arm anaesthesia study separates sore throat incidence, severity and background medication use.

[Recheck the 10 closest NHI slots](docs/atc3.md#t69). Two publication windows recovered 17 records missing from the first dantrolene page. Duplicate and held records remain identifiable.

[Replay eight mixed abstracts](docs/atc3.md#t68) from archived pages without a second read of the selected studies. The records identify which arms still need formulation checks.

[Look up all 459 frozen NHI representatives](docs/atc3.md#t67). For incomplete research, `ranked_gap` separates counted and disputed partners. Export the 14 closest slots with `python scripts/atc3_product_evidence.py ranked-gaps --batch u84b --needed 1`.

[Compare three antihistamines under the same AMP challenge](docs/atc3.md#t66b). All three comparisons share 16 participants. Eye surgery outcomes retain the original unit of analysis.

[Find human trial arms in abstracts that mention laboratory experiments](docs/atc3.md#t65). Keep the original species warning until a reader verifies each comparison.

[Replay missing abstract follow-up](docs/atc3.md#t64). Matching 81 drug directions to 67 papers left 22 new retrieval requests. None returned usable study text.

[Trace the 54% and 69% exposure increases](docs/atc3.md#t63b) for `tolvaptan` with `rosuvastatin`. The Taiwan insert matches the concurrent study. A metabolite identifier remains unresolved.

[See how 55 calcium leads were reviewed](docs/atc3.md#t62). A chromatography column, a salt name and a blood test can look like drug exposures in a text search.

[Check why a trial was withheld](docs/atc3.md#t61). PMID 12700295 is indexed as both randomized and retracted. The publication warning takes precedence.

[Compare insulin infusion rates](docs/atc3.md#t60b) with `methyltestosterone` and `insulin`. The seven-person clamp study found reduced glucose uptake at the higher rate. Keep the separate endogenous response out of that comparison.

[Locate challenge tests without a partner dictionary](docs/atc3.md#t59). Review 113 of 627 abstracts or records first. The offsets identify what to read and carry no interaction credit.

[Check treatment order in a crossover trial](docs/atc3.md#t56). Compare four separate toxicity denominators in PMID 18612156. The trial stopped early and cannot isolate the effect of leucovorin.

[Trace the 40% peak increase to its source](docs/atc3.md#t55b). Query `verapamil` with `prazosin`. The Taiwanese insert gives the percentage. The eight-person study abstract reports only the direction of the peak change.

[Inspect all products behind a ranked ingredient](docs/atc3.md#t54). At t54, 145 incomplete slots covered 1,346 NHI codes. Look up A11H-3 for cancelled registrations or R05D-2 for different salt descriptions.

[Check empty PubMed results before reuse](docs/atc3.md#t53). A broad animal exclusion can remove human records through MeSH expansion. The intake keeps each rejected query and its replacement.

[Separate product labeling from a study](docs/atc3.md#t52b). Query `zinc` with `trientine`, then use `zinc acetate dihydrate` with the same partner. The study does not specify the zinc salt. The product query returns labels only.

[Compare parent and metabolite](docs/atc3.md#t51b). Query `trazodone` with `haloperidol`. Mean m-CPP rose in nine patients. The parent concentration did not increase significantly. The salt was unspecified.

[Prioritize newly indexed papers](docs/atc3.md#t50). A substance heading may describe a derivative or a combined treatment. Read the actual intervention before linking a pair.

[Check a route mismatch](docs/atc3.md#t49b). Query `nicergoline` with `metaraminol`. The seven patients received intravenous nicergoline. The Taiwanese product is a tablet.

[Follow the direction of a publication notice](docs/atc3.md#t48). A retraction points to an article, while a translated title can describe reversal of a drug effect. Both retain their original alerts.

[Trace a citation to the original table](docs/atc3.md#t47). The zinc acetate abstract and Table 2 differ for the once-daily group. Preserve both values until clarified.

[Check a reported response rate](docs/atc3.md#t46b). Query `nifuroxazide` with `mesalamine`. The counts and reported P value need reconciliation. The remission row is a separate endpoint.

[Prioritize unseen studies by title](docs/atc3.md#t45). A match routes a paper to review. For example, nicergoline shares a 21-person subgroup with two other drugs.

[Distinguish switches from concurrent use](docs/atc3.md#t44). Trace the two search directions to one report on 11 people switching from nusinersen to risdiplam.

[Recheck published response counts](docs/atc3.md#t43). Keep the paper’s claim alongside a separate two-sided Fisher test. Stop on damaged denominators.

[Compare primary pain scores with secondary allodynia area](docs/atc3.md#t42b). Query `ivabradine` and `capsaicin`. The hydrochloride query returns a study lead only.

[Verify QTc denominators and muscle injury endpoints](docs/atc3.md#t41b). Distinguish a 20-minute rise from a 30-minute concentration.

[Check radioiodine dosimetry](docs/atc3.md#t40b). Query `thyrotropin alfa` with `radioiodine i-131` to see the age discrepancy and separate 51 patients from 55 treatments.

[Replay recovered articles from the original receipts](docs/atc3.md#t39). Distinguish baseline support, dosing subgroups and treatment strategies.

[Resume the 40 reading pages](docs/atc3.md#t38). Each PMID appears once per batch and keeps all matching queries. Holds and failed downloads remain separate.

[Compare albumin infusion with a measured albumin level](docs/atc3.md#t37b). Query `human albumin` with `piperacillin and tazobactam` as one combination. Check the denominators and Taiwan product strength with `lookup KC00197248`.

[Screen incidental drug mentions](docs/atc3.md#t36). Check exclusions, shared background therapy and planned rescue use before counting a partner.

[Query three study comparisons](docs/atc3.md#t35b). Distinguish titrated vasopressor use from blood levels and retain inconsistent depression scores.

[Follow selected citations to their original studies](docs/atc3.md#t34). Verify explicit PubMed identifiers, check DOI agreement and keep the citing study separate.

[Include recent receipts in literature searches](docs/atc3.md#t33). Reuse pages collected since the last graph snapshot without changing that baseline.

[Replay all 85 article dispositions](docs/atc3.md#t32). Keep table arithmetic, reported differences and adjusted estimates separate.

[Distinguish the registered study from a subsequent trial](docs/atc3.md#t31). Compare the published and posted dose summaries while keeping randomized, treated and analyzed groups separate.

[Recheck four norepinephrine reports](docs/atc3.md#t30). Bind each note to its original article, methods paragraph and outcome location before interpreting route or rescue use.

[Replay five collection pages](docs/atc3.md#t29). The same plan collects and verifies 85 previously unseen publication IDs.

[Compare three denosumab studies](docs/atc3.md#t28b). Inspect treatment history, the add-on comparison and unresolved allocation timing. A difference in spine density cannot settle a bone turnover question.

[Inspect the source phrase](docs/atc3.md#t27). Distinguish a tracer, protein binding and a product formulated without human albumin before counting coadministration.

[Check a trial against its registry](docs/atc3.md#t26b). Query `human albumin` with `phenylephrine` to inspect inconsistent infusion times and dose units. The trial remains unresolved.

[Recover oversized searches by publication year](docs/atc3.md#t25). Reconcile each query against its original results before passing any of its pages to review.

[Trace human albumin across trials](docs/atc3.md#t24b). Compare `tacrolimus`, `furosemide` and `terlipressin` separately. Check the post hoc population and the Taiwanese 25% product before interpreting any result.

[Replay the review queue](docs/atc3.md#t23). Check why a combination study can remain unresolved even when its authors report synergy.

[Check two pupil responses from one report](docs/atc3.md#t22b). Query `urea` with `pilocarpine hcl` or `homatropine hydrobromide`. The Taiwanese skin cream A020892343 explicitly excludes ocular use. Neither study arm applies to that cream.

[Recover capped PubMed pages](docs/atc3.md#t22). Extending 39 searches recovered 641 previously unseen PMIDs. Review the original studies before counting partners.

[Check bisacodyl by study route](docs/atc3.md#t21b). Query `bisacodyl` with `misoprostol` for the rectal experiment. Use `lookup BC256961G0` to see why it cannot establish effects of the Taiwanese oral tablet.

[Prepare a reading batch](docs/atc3.md#t20) with `--draft-notes`. This groups 129 new leads into 81 papers and attaches the prior records for eleven ingredients still one partner short. Each decision requires a source review.

[Compare the reserpine studies](docs/atc3.md#t19b). Query `propranolol` with `reserpine` for a gastric secretion study. The Taiwan insert for AB091021G0 describes a separate cardiovascular warning. Query `sorafenib` with `urea` for three trials with different controls and follow-up windows.

[Replay a capped epoetin search](docs/atc3.md#t19-years). Five date windows yielded 170 hits and 168 unique PMIDs. Check the overlapping records before counting reports.

[Explain short PubMed pages](docs/atc3.md#t19-short). Compare summary IDs with detailed results before retrying. Five follow-up pages retained every earlier article and exposed three summary-only IDs.

[Select archived pages for a new reading batch](docs/atc3.md#t18). The t18 term search returned 181 papers. The 21 newly identified reports were on three archived pages. The other 160 had unchanged sources and candidate pairs.

[Check mitomycin C by route](docs/atc3.md#t17b). Query `mitomycin c` with `sodium bicarbonate` for a discrepancy between the text and Table 4. The urinary concentration and the degradation ratio have separate results. Use `lookup BC28315229` for the Taiwan insert.

[Replay 97 screening decisions](docs/atc3.md#t17-review). Track separate treatment arms, missing abstracts and full-text access separately. Two reports advanced to evidence review.

[Compare archived search-term recoveries](docs/atc3.md#t16-delta). Prioritize 97 of 160 reports for another look. One unchanged abstract acquired a new candidate partner when the vocabulary changed.

[Review the earlier 152 slots](docs/atc3.md#t16). The t16 set of literal partner terms falls short even if every lead qualifies. A separate pass over archived search terms returns 160 reports for 23 slots. All require review.

[Trace conflicting dose units](docs/atc3.md#t15b). Query `cisatracurium` with `remifentanil` for the original study. Specifying `cisatracurium besylate` keeps the pair unknown and points to the disputed source for review.

[Plan missing full-text requests](docs/atc3.md#t14-access) with `--missing-requests`. Replaying the verified screen produces 11 PubMed Search MCP requests. One recovered article separates two androgens into different study arms.

[Check what the drug name refers to](docs/atc3.md#t14). Batch readers can add `--flag-mentions` to `--assay-roles` to locate receptor names, plasma protein binding and silver sulfadiazine. All 31 leads remain available.

[Compare two calcium salts](docs/atc3.md#t13b). Query `zinc gluconate` with `calcium acetate` and `calcium carbonate` separately. The same study found a smaller two-hour serum zinc increment AUC with acetate and no significant difference with carbonate. The Taiwan insert for AC22960100 gives no interaction information.

[Separate overlapping names before reading](docs/atc3.md#t12). The opt-in `--flag-salt-overlap` marks seven cisatracurium leads for identity review and retains all 53 candidates.

[Follow a study without assuming the salt](docs/atc3.md#t11b). Query `cisatracurium besylate` with `dexamethasone`. The pair stays unknown. The optional `formulation_lead` points to PMID 28367286 and flags conflicting arm counts.

[Check for overlapping trial reports](docs/atc3.md#t11). FIREFISH enrolled 62 participants across both parts. The extension followed 55 of them. Counting the publications as separate cohorts would inflate the sample.

[Check why a drug appears in a paper](docs/atc3.md#t10). In PMID 39582498, tinidazole is an internal standard. The reader now recognizes a concentration after the name and preserves the paper for review.

Query `zinc gluconate` with `vitamin d3` to [separate main effects from the interaction test](docs/atc3.md#t09b). With `ferrous sulfate` the study only tested adding zinc. This distinction leaves zinc gluconate one partner short.

[Link a protocol to its results by trial ID](docs/atc3.md#t09). For NCT04641195, 181 participants were randomized, 156 provided endline data and 132 entered the primary outcome analysis. Count each trial once.

[Replay 244 Taiwan contraindication sections](docs/atc3.md#t08). Review each mention in context. Three describe allergy history and one needs route clarification. Only the previously verified AC40042100 warning is served from this review.

[Check section 4 when section 7 is empty](docs/atc3.md#t07b). Taiwan product AC40042100 lists warfarin under contraindications. Query `coq10` with `l-carnitine` to see two four-arm trials and their separate denominators.

[Separate aliases during batch review](docs/atc3.md#t06). Two names can describe one ingredient in a formulation study. The original search hits remain available for inspection.

Query `ubidecarenone` with `warfarin` to review [a case and a dose-adjusted trial together](docs/atc3.md#t05b). The case signals a possible difference. The trial cannot establish fixed-dose safety.

[Find related trials for a case report](docs/atc3.md#t05) with `--compare-cases`. Inspect exposure and control arms before drawing conclusions. Ubiquinone in a muscle biopsy does not establish supplement use.

[Inspect different versions of a PubMed record](docs/atc3.md#t04) before interpreting a discrepancy. A matching snippet leaves the rest of the abstract unverified. All 227 records remain on hold.

Query `nystatin` with `warfarin` to compare [three different INR results](docs/atc3.md#t03b). The discrepancy remains open. For oral iron with tetracycline, check which drug each study measured.

[Reuse frozen search pages across batches](docs/atc3.md#t02). Reviewers can now distinguish a named assay marker from a drug given to patients and revisit studies whose source versions changed.

Query `ambroxol hydrochloride` with `roxithromycin` or `peginterferon alfa-2b` to compare [oral and nebulized studies](docs/atc3.md#t01b). Blood levels below detection cannot support an exposure ratio. Use `lookup AB318961G0` for the Taiwanese tablet.

Query `estazolam` and `antipyrine` for [an interaction study recovered from an older search](docs/atc3.md#s99b). The reported 17-hour mean half-life refers to estazolam. The probe effect size and the Taiwan permit remain unresolved.

[Recheck old PubMed pages when new drug names enter the graph](docs/atc3.md#s99). The reading queue distinguishes an administered probe from an assay marker only after review.

Query `piracetam` with `l-carnitine` for [dose-normalized ratios](docs/atc3.md#s98b). The formulations differ in strength. Only the study comparison is supported, with no estimate of the independent effect of L-carnitine.

[Screen trials listing A, B and their combination](docs/atc3.md#s97) with `--listed`. Check which drugs were actually assigned and whether both single-agent arms existed before counting a partner.

Query `azelaic acid` and `clindamycin` for [two outcomes from one trial](docs/atc3.md#s96b). Both control arms are recorded. Count participants once and keep the 5% trial product separate from the Taiwan 20% cream.

[Replay a batch with a publication hold](docs/atc3.md#s95). The reader checks every capture and keeps the flagged citation visible without emitting assay hints from its abstract.

Query `hydralazine` with `propranolol` to see [how release formulation changes the interpretation](docs/atc3.md#s94b). The agent returns both studies and keeps the question open.

[Check trial arms and denominators](docs/atc3.md#s94). For pilocarpine HCl with diclofenac sodium, the registry compares both arms with diclofenac. Neither P value tests the benefit of adding diclofenac to pilocarpine.

[Replay the reading queue](docs/atc3.md#s93) across 143 new leads. The assay check requires an explicit definition before interpreting “as IS” as an internal standard.

Query `tenapanor` with `cefadroxil` to compare [exposure and peak concentration](docs/atc3.md#s92b). The trial does not establish the hydrate form of the Taiwan capsule.

[Check assay roles](docs/atc3.md#s91) before inferring coadministration. The reading batch highlights the named internal standard and keeps both directions for review.

Query `tinidazole` with `norfloxacin` to inspect [two exposure ratios](docs/atc3.md#s90b). The authors report significant increases, but both 90% intervals include 1. The agent returns a partial result with the open question.

[Recheck unchanged notes](docs/atc3.md#s89) against the current archive. A changed abstract, receipt, publication warning or partner lead triggers fresh review. Norfloxacin exposure with tinidazole remains unresolved.

Query `alfacalcidol` with `raloxifene` for [changes in parathyroid hormone and bone density](docs/atc3.md#s88b). Query `chlorambucil` with `fludarabine` for a toxicity stop and infection counts with different denominators.

[Review changed trial arms](docs/atc3.md#s87) before adding evidence. The latest pass flags 97 of 282 papers for rereading, including one simulation. In PMID 9040452 nitrendipine was a separate comparator.

Try `fenoterol hbr` with `ipratropium bromide` for [three inhalation trials](docs/atc3.md#s86b). Use `lookup BC23074163` to check which studies used a different device. Keep acute asthma and COPD outcomes separate.

[Select archived pages for changed leads](docs/atc3.md#s85). Five pages cover eight new leads. A phase I imatinib study reports inconsistent units for chlorambucil. Do not calculate a dose from that record.

Query `prednisolone acetate` with `ketorolac tromethamine` to reproduce an [unresolved responder count](docs/atc3.md#s84b). The abstract reports 16 of 26 overall, yet its three arms sum to 18 of 26. Both directions retain the discrepancy.

[Find trial arms before identifying the partner](docs/atc3.md#s83). Review 192 candidate papers by PMID across 49 names. A three-arm trial can still involve a multivitamin or a shared background treatment.

Compare `acitretin` and `etanercept` with [both monotherapies](docs/atc3.md#s82b). Check the different dosing schedules before interpreting week 24. Switch the partner to `calcipotriol` for an add-on trial excluded from coverage.

[Replay follow-up](docs/atc3.md#s81) for 11 new leads and seven ingredients missing one partner. The two oxybutynin trials during intravesical BCG treatment used different symptom assessments. Keep the results separate.

Query `griseofulvin` with `clotrimazole` for [site-specific results and both single-drug controls](docs/atc3.md#s80b). Check `lookup AC26563500` before interpreting the route. The Taiwanese vaginal tablet differs from the topical study product.

[Reuse 38 reviewed abstracts](docs/atc3.md#s80) across 23 slots. Reopen a decision when a partner, source page or abstract changes. Publication alerts stop reuse.

Use `python scripts/atc3_product_evidence.py lookup-many BC18215500 B001973421` to inspect [printed sections by PDF hash](docs/atc3.md#s79), including the Taiwan warning for dinoprostone and oxytocin.

Compare `oxytocin` and `dinoprostone` across [three randomized trials](docs/atc3.md#s78b). Use `lookup AC29784100` to see why the new ingredient evidence cannot be assigned to this product.

Query `growth hormone` with `acipimox` for [five studies with different fasting and dosing conditions](docs/atc3.md#s76b). Use `somatropin` with `human insulin` for a separate inconsistency in the reported glucose clamp.

[Collect selected full-text leads](docs/atc3.md#s76) in small PubMed batches. The replay checks the exact identifiers even when the number of results matches. Four unlinked preprints remain separate.

Query `insulin aspart` with `dapagliflozin` for [14 paired intravenous clamps](docs/atc3.md#s75b). The lower glucose infusion rate during hypoglycemia does not establish an insulin dose change. The primary symptom score did not differ significantly.

[Find drug names in full text](docs/atc3.md#s74) and distinguish an intervention from a baseline medication table. A brand mention alone cannot identify the treatment effect.

Query `cisatracurium` with `magnesium sulfate` for a [tenfold dose discrepancy](docs/atc3.md#s73b). With `rocuronium`, compare simultaneous and sequential administration. The trial salts are unconfirmed.

[Reuse archived PubMed searches](docs/atc3.md#s73) by ID. Check overlapping versions and prior alerts before packing a study.

Query `pitolisant hydrochloride` with `midazolam` to [inspect the FDA trial table](docs/atc3.md#s72). The dosing schedule and review disagree. All seven partners remain separate from published-study coverage.

[Check conflicting values in a trial](docs/atc3.md#s71). The single agents and the combination were studied in three different diagnoses.

[Inspect the insulin aspart trial](docs/atc3.md#s70b) with `metformin` or `rosiglitazone`. Both responses share one placebo arm. The doses were titrated, so the result remains `add_on_only`.

[Screen a PubMed batch before packing](docs/atc3.md#s70). Match new PMIDs against the archive and retain retraction notices alongside the affected studies.

[Compare three fusidic acid and rifampicin studies](docs/atc3.md#s69). Check the reference period, dosing frequency and measured compound before comparing estimates. The oral findings do not establish effects for the Taiwan cream.

[Recheck a previous PubMed hit](docs/atc3.md#s68b) with `insulin glargine` and `mk-0941`. A 587-person trial found more hypoglycemia at some doses. The Taiwanese product and strength remain unverified for this trial.

[Trace the conflicting strengths](docs/atc3.md#s67) to two insert PDFs and the 6 g label using the artwork identifiers in `strength_conflicts[].history`. The effective date remains unknown.

Query `clindamycin (phosphate)` with `benzoyl peroxide` for [the 16-week skin study](docs/atc3.md#s66b). The result keeps the 79 randomized and 70 analyzed participants separate. Check `strength_conflicts` for AC37622323 before interpreting the product.

[Screen 83 topical studies](docs/atc3.md#s66) by trial arm. A repeat search reproduced 56 titles and abstracts, including four with endpoints to review.

[Reuse PubMed search terms](docs/atc3.md#s65) to recover leads for 22 of 88 slots. The Taiwan records for AC37622323 disagree on phosphate strength. Keep base equivalents separate and withhold conversion.

[Plan searches by missing partners](docs/atc3.md#s64). Even if every candidate term including unverified variants were usable, 58 more slots would still need fresh leads to reach 414. Repeated articles on one pair count once.

[Replay 83 candidate PMIDs against 15 outstanding slots](docs/atc3.md#s63). Fourteen exclusions still match, 13 papers need study methods and 56 await abstract review. A changed abstract or study arm reopens the decision.

Query `ropinirole` with `levodopa` for [two estimates of the peak change](docs/atc3.md#s60b). The study abstract reports 16% and the US label reports 20%.

[Find search terms in Taiwan inserts](docs/atc3.md#s58) even when a Latin drug name touches Chinese text. A mention may describe background therapy, a warning or a negative study.

Try `duloxetine` with `desipramine` or `paroxetine`. The [affected drug changes](docs/atc3.md#s57-names) between the two studies. Read `name_match` to see the salt spelling used for this pair.

[Check each trial arm](docs/atc3.md#s57) against the registry and the FDA review. For posaconazole, the trial enrolled 23 people, the reported cohort had 17 and the exposure estimates used 16.

[Recover shortened PubMed Search MCP results](docs/atc3.md#s56) from saved sessions. A longer response can reveal a changed formulation or a smaller analysis group.

[Check the trial arms](docs/atc3.md#s55) before quoting a non-inferiority finding. Only the secondary rabies analysis included the same vaccine without immunoglobulin.

[Screen salt spellings](docs/atc3.md#s54-variants) to find studies that used a shorter name. Check which product was administered before using the result.

[Reconcile trial records](docs/atc3.md#s54-trials) before counting participants. In the cannabidiol crossover, 24 observations came from 12 people. The brand remains uncertain.

[Check the administered formulation](docs/atc3.md#s54) before linking a trial. A salt in an assay reference standard does not identify the tablet.

[Group studies by remaining partner count](docs/atc3.md#s53-focus). Eight names still need one partner each. A drug used as an assay standard can produce a misleading search hit.

[Reuse reading notes](docs/atc3.md#s52) across directed leads only after checking the PMID, title, abstract and publication status.

[Compare a paper’s abstract, results and original tables](docs/atc3.md#s51-tables) before using a number. A 24-hour urine study reports two different standard deviations for the same outcome.

[Check publication status](docs/atc3.md#s50-status) against archived PubMed metadata. All 1,456 graph PMIDs have captures. One title triggered a warning. See the [original title review](docs/atc3.md#t49b) for PMID 15481. Later notices and linked corrections still need review.

[Group changed leads by publication](docs/atc3.md#s49-reading) before reviewing them. This batch has 41 directed leads from 22 publications, including one without an abstract.

Compare [registered, enrolled and analyzed counts](docs/atc3.md#s49-enrollment) before reusing a trial denominator. The two reviewed trials lack posted arm results.

Check [Taiwan label warnings and adverse events](docs/atc3.md#s48-warnings) alongside interaction and pharmacokinetics sections. For HYDREA, the warning names didanosine and stavudine. Keep the two- and three-drug observations separate.

Use the [trial arm comparison](docs/atc3.md#s47-arms) to check the same endpoint in a registry and a paper. The six-week mean event counts for naltrexone and placebo appear under opposite arms. This finding remains unresolved.

The [PMID research series](docs/architecture/atc3/progress-114-u84b.json) brings coverage to **320/459** by ingredient name. Query `alectinib hcl` with `rifampin` for [opposite parent and metabolite changes](docs/atc3.md#s57b). Query `inactivated rabies virus` with `human rabies immunoglobulin` for [the matched vaccine arms](docs/atc3.md#s55b). Use `lookup BC27080100` to see why [three methylphenidate studies](docs/atc3.md#s54b) cannot resolve a Taiwanese permit. For [aflibercept](docs/atc3.md#s53b), three partners come from intravenous oncology trials. Use `lookup KC00936248` to see why none applies directly to the intravitreal product.

Query cinnarizine with betahistine, domperidone or dimenhydrinate to inspect [both matched monotherapy controls](docs/atc3.md#s52b). The combined response does not establish synergy or causal direction.

[Compare trichlormethiazide studies](docs/atc3.md#s51b) by querying lisinopril and tolvaptan separately. The latter has unresolved discrepancies. For betahistine, use selegiline to inspect exposure and olanzapine to inspect weight gain.

The preceding batch adds [torsemide and tranexamic acid](docs/atc3.md#s49b). Query torsemide with irbesartan or losartan to compare separate study groups. Use `lookup NC15392100` to see why the intravenous study cannot establish effects of the capsule. The previous batch returns [the HYDREA warning and conflicting pancreatitis findings](docs/atc3.md#s48b) for hydroxyurea with didanosine. Querying zidovudine from the same study keeps its own safety endpoint. The prior batch adds [two more qualifying ingredients](docs/atc3.md#s47b). Intravenous neostigmine methylsulfate findings do not establish eye drop effects. The prior batch links [silodosin and mirabegron](docs/atc3.md#s46b) to adverse events by arm. Separate the male subgroup from the entire analyzed population. See the Taiwan label discrepancy for sildenafil and tadalafil with silodosin. The preceding batch adds a third partner for [atomoxetine (hydrochloride)](docs/atc3.md#s45b). Query dextroamphetamine to inspect the study, its methods and the US formulation label. Both Taiwan insert comparisons remain unverified. Previous work covers [adapalene and acitretin](docs/atc3.md#s44b). Query acitretin with methotrexate to inspect a Taiwanese contraindication alongside a retrospective series. With tetracycline, the insert alone triggers a stop. Previous work covers [benoxinate, calcipotriol and tazarotene](docs/atc3.md#s43b). Query oxybuprocaine with fluorescein for a diagnostic probe. Oral tazarotene data do not establish effects of the cream. The previous batch covers [riluzole and ranibizumab](docs/atc3.md#s42b). Query ranibizumab with acetazolamide to distinguish immediate pressure changes from measurements at 30 minutes. Query riluzole with oxaliplatin for different follow-up windows. Earlier work links [entecavir and griseofulvin](docs/atc3.md#s41b) to four original studies. Query entecavir with vebicorvir for visit-specific denominators or with bepirovirsen for a historical comparison. Use `trial-visits` to replay the registry data. The previous batch covers [pramipexole, dinoprostone and levamisole](docs/atc3.md#s39b). Query PGE2 with histamine for timing effects or with methacholine for unresolved results. The research count includes challenge agents and antigen responses. Use the [reading queue changes](docs/architecture/atc3/reading-changes-s53b.json) to focus on newly flagged comparisons. Earlier work covers [antigen-specific responses and iron and zinc add-on studies](docs/atc3.md#s38b). Query tetanus toxoid with fingolimod to compare week 3 with week 6. Use `intake --receipts` to save verified search records in the same pass. The previous batch covered [three L-carnitine partners from four papers](docs/atc3.md#s37b). The insulin clamp measured total plasma carnitine. The Taiwanese chewable product remains unverified. Compare [four hCG partners and three unresolved comparisons](docs/atc3.md#s36b). An earlier batch covers [one skin challenge study](docs/atc3.md#s35b). Compare [two pancreatin doses and local anesthetic diluents](docs/atc3.md#s34b). See [why the cefixime study cannot establish a same-dose exposure change](docs/atc3.md#s33b). Compare insulin glargine and insulin lispro for [peak concentration and clamp timing](docs/atc3.md#s32b). These observations do not support mixing injections. Query pyridostigmine bromide first with pirenzepine and then with ranitidine to see [two renal clearance comparisons in one paper](docs/atc3.md#s31b). Query carbimazole with theophylline to see why [changing thyroid function](docs/atc3.md#s30b) complicates interpretation. Use `replay-intake` with local captures to check the frozen search history. Query cyanocobalamin with omeprazole to compare protein-bound and free tracers. Query sodium cromoglycate with histamine to check [how the order of administration changes the question](docs/atc3.md#s29b). Neither study establishes an interaction for eye drops. Query mosapride with omeprazole for conflicting values in the abstract and Results. Query temozolomide with oxcarbazepine to see why repeated cycles and metabolite levels need separate interpretation. Imatinib mesylate, tamsulosin HCl and oxytocin have three, three and four supported partners respectively. Query imatinib mesylate with simvastatin to inspect an additional pair withheld because the abstract and discussion report different AUC multiples. All ten supplemental high-risk ingredients and 320 of 459 ranked slots match at least three study partners by name. Product and route applicability still need review.

The [name audit](docs/architecture/atc3/name-audit-114.json) compares all 459 ranked names to frozen registration fields. Run `python scripts/atc3_product_evidence.py names` to reproduce the list. Try `lookup AC13985209` to see the difference between testosterone studies and a testosterone cypionate injection. A literal name match cannot establish clinical equivalence.

The [reading queue](docs/architecture/atc3/triage-114-u84b.json) assigns all 139 remaining slots to a next step. The [follow-up record](docs/architecture/atc3/last-partner-s42b.json) tracked twelve names one partner short at that snapshot. See the current queue for their latest status. The [pooled queue](docs/architecture/atc3/sweep-114-u84b.json) separates reviewed pairs by PMID and abstract hash while retaining other arms for review. Add `--study-details` to the [intake report](docs/atc3.md#s27b) for study designs, endpoints, directions and unresolved signals. Mentions do not count toward coverage.

A [separate review of 19 unmatched NHI codes](docs/architecture/atc3/registry-114-s13b.json) found one additional unique customs match. Try `python scripts/atc3_product_evidence.py lookup BR00091223` for a radiopharmaceutical or `lookup BC26421100` for an unconfirmed oxycodone capsule. Candidate label mentions stay outside product and study counts.

For 320 reviewed slots, use `python scripts/atc3_product_evidence.py lookup BC21914100` in a development checkout. Run `python scripts/atc3_product_evidence.py study-delta --batch u84b` to list changed study arms and every affected representative. Use `lookup-many N004564321 AC56316100 BC21914100` to validate the history once for several exact codes. Use `python scripts/atc3_product_evidence.py retry-plan` for remaining transfers. Add `--batch s76b` for the original 56 timeouts. [All 61 URLs now have responses](docs/atc3.md#s77), including one quarantined PDF with trailing HTML. The original 233 captures remain frozen. The cancelled ointment N004564321 lacks a label link. Its nasal and inhaled studies stay at ingredient level. The [review](docs/atc3.md) separates TFDA label observations, study endpoints and unresolved differences. The [latest review](docs/atc3.md#t99b) retains 290 comparisons, including 27 unresolved source differences. Use `lookup KC00735209` to check glucagon injection routes by indication. Use `lookup AC47473421` to see why five intravascular studies cannot establish effects for atropine eye drops. Use `lookup BC27086100` to separate combination footnotes from drug exposure comparisons. Try `lookup AC46989100` for separate unresolved findings on cimetidine and ketoconazole. Use `lookup BC248774FK` to see why pulmonary studies are withheld for a nasal spray. Only 38 slots have at least three comparisons after excluding these differences. Use `lookup BC23986100` to see a previous match move to the disputed list after new research. Use `lookup BC22712221` to see a chemotherapy sequence effect and a separate dispute about verapamil. Use `lookup AB47516100` to see how reversing the order of two medicines limits interpretation. Use `lookup BC25289209` for an injection with both linked and withheld studies or `lookup BB26414100` for a safety attribution discrepancy. Use `lookup A024390100` for an example of a cancelled registration. Use `lookup BC26536100` for five partners across two label sections or `lookup BC25021100` for an unresolved formulation. Use `lookup BC23346329` to see why systemic tacrolimus data are withheld for an ointment. Use `lookup BC26968100` for five partners found in the pharmacokinetics section. Use `lookup AC373441G0` to see why the aspirin and methotrexate studies are withheld. A missing match never establishes safety.

The [research handoff](docs/simulation-handoff.md) starts with observed interaction evidence. Two concurrent synthetic PK queries matched all eight reference concentrations. The host checked the scope of existing Lean 4 results and kept the numerical results separate from observed evidence. The plugin does not launch external models.

Match public Taiwan imprints with `{"intent":"appearance","query":"appearance","context":{"imprint":"C75","reverse":"A100"}}`. Photo features are optional and local. Never identify a pill or recommend its use from appearance.

[Taiwan r12 image coverage](docs/appearance.md#large-results) rose from 6,656 to 6,734 of 6,878 eligible links (97.91%). Of 222 oversized images, 78 yielded verified local features and 144 transfers remained incomplete. Only audit metadata is public. The index requires separate setup.

RC2 returned STOP in 370 MCP calls. All 78 same-source thumbnails retrieved their source row first after indexing. The top three included other permits in 45 cases. In 50 paired cases, adding independently verified markings reduced that count from 18 to zero. Two unseen products had a single wrong candidate in the old index. Always check the package independently.

[Original photo protocol and cross-device study](docs/capture-study.md) include a private manifest schema and a proposed 52-image pilot. Synthetic cases verify the workflow. Real device accuracy remains unknown.

[Previous tablet image checks](docs/appearance.md#tablet-results) cover 631 indexed references from 546 Taiwan listings. Two strengths shared an identical file. The plugin suppresses conflicting candidates even when one imprint matches. Only audit metadata is published. The optional local index requires separate setup.

[Taiwan tablet cases and row-level appearance evidence](docs/appearance.md#tablet-plan) cover lists of colors and images without assigning them to particular sides. Conflicting imprints, dimensions, shapes and score lines stay unresolved.

[Local image retrieval checks](docs/appearance.md#visual-cases) cover 64 TFDA records, 63 accepted and 51 distinct files. The optional SqueezeNet experiment returned out-of-group candidates and remains offline. Only metadata and audit results are distributed.

[Taiwan appearance conflicts](docs/appearance.md#conflicts) cover 346 groups. Even a one-row answer flags differences in registered forms and TFDA ingredient codes across all matches.

[Why a matching photo can leave two products](docs/appearance.md#replay) shows a real PL T20 collision. A photo outside the test library would have ranked an unrelated product first without a distance cutoff.

For a permit check use `{"intent":"identify","query":"衛署藥製字第０４９７１９號"}`. A name alone never selects a permit. See [TW Core export limits and HL7 validation](docs/fhir.md#identity-export).

[Four-host identity experiment](docs/agent-evaluation.md#identity-replay) compares supported answers, abstentions and model tokens under a constrained local model. Four questions cannot establish a reduction in clinical error rates.

[Host replay](docs/agent-evaluation.md#host-replay) covers Codex, Cline, OpenCode and OpenClaw with fixed calls. See the [search roadmap](ROADMAP.md#search-path) for index and medical format decisions.

[What belongs in a shared drug knowledge base?](docs/agent-evaluation.md#knowledge-scope) Prioritize traceable facts that change an answer across tools. See how formulation differences and the antibiotic catalog guide that choice.

[Does a change in cough reflex mean patients cough less?](docs/curation.md#endpoint-evidence) Compare 003241 and 003809. Separate provoked cough, spontaneous symptoms and mucus clearance. The studies cannot rank the two drugs.

[Can an agent tell an observed interaction from a prediction?](docs/architecture/ddi-evidence.md#registry-signals) Follow Taiwan permit 001535 to noscapine. Two human probe results, Swedish and Norwegian reports and two models answer different questions. The Swedish source disagrees on day five versus day six. Both readings remain visible.

[Why does the abstract say twofold while the table says 2.50?](docs/architecture/ddi-evidence.md#dose-strata) Query chlorzoxazone with midazolam. Compare both dose groups and the observation window before quoting a number.

[Does lower active metabolite exposure mean less pain relief?](docs/architecture/ddi-evidence.md#tramadol) Follow permit 056706 through two human crossover trials. The parent drug and metabolite can move in opposite directions, and pain responses depend on the test.

[Can a label answer a question when ingredient mapping stops?](docs/curation.md#label-precautions) Compare Taiwan permits 048766 and 015461. Both mention anticoagulants, under different instructions. Version 90 indexes 518 entries across 43 labels and preserves the unresolved ingredient issues. [Version 91](docs/curation.md#selected-sections) adds selected sections from the six remaining electronic labels in this cohort. On 047884, section 7 states that no information is available, yet section 5 carries a warning. Compare the [separate crossover study](docs/architecture/ddi-evidence.md#psychomotor).

[Which paper supports the 120-person trial on permit 047884?](docs/architecture/ddi-evidence.md#unnamed-trial) Ten candidates checked so far. The original study remains unidentified. [Six inserts repeat the figures](docs/architecture/ddi-evidence.md#tolton-history) and preserve the same conflicting statements about accumulation.

[Do 7.58 and 1.9 describe the same signal?](docs/curation.md#reporting-signals) Query Taiwan permit 016432. Version 89 separates class reporting odds from ten apronalide strata in a Japanese reporting study. Patient incidence remains unknown. Read the [historical case series](docs/curation.md#historical-case-series) separately.

[Metabolic probes](docs/architecture/ddi-evidence.md#noscapine) distinguish measured ratios from warfarin predictions. [Taiwan v88](docs/curation.md#scanned-endpoints) links all 2,472 fixed permit–ingredient pairs to original research. The last 67 links come from one rat experiment. Human efficacy remains unknown.

[Can agents transfer a result between formulations?](docs/architecture/ddi-evidence.md#formulation-arms) Query 046732 to separate two glyburide experiments. Query 011061 to see why a combination trial cannot identify one ingredient’s effect.

[Replay the endpoint queries](docs/curation.md#scanned-endpoints) for 491 affected permits and 171 unresolved permits. Among the 491, 409 have an ingredient linked to human research in this batch.

[Which hits cannot establish human exposure?](docs/architecture/audits/tw-20261214-animal-followup-r12-v88.json) Inspect two historical searches with no exact hits and a laboratory study that used the drug as an internal standard.

[Do these two p-values compare the drugs?](docs/curation.md#isomer-evidence) Compare 049170 and 003241. Both reported PET comparisons use placebo. Keep the direct comparison unknown and isolate stereoisomer experiments from human evidence.

[How many ingredients link to research?](docs/curation.md#scanned-endpoints) Among 2,472 fixed permit–ingredient pairs awaiting target review, study links increased from 1,671 to 2,472. Conflicting findings remain separate.

[What does a blank prescription field mean?](docs/curation.md#grouped-prescription) Permit 049170 has seven blank row markers. A single TFDA table heading and two insert versions explicitly give the per-capsule basis for all eight ingredients. The original fields remain blank.

Querying 049170 with warfarin links acetaminophen to four studies. The 300 mg strength is per capsule. Daily exposure and the other seven interactions remain unknown. [Replay the download record](docs/curation.md#unchanged-exports) against the ten TFDA exports and NHI CSV.

[Does the linked PDF belong to this permit?](docs/curation.md#azole-history) A TFDA history link under injectable 026698 opens a PDF printed with 026308, a cancelled tablet permit. The shared ingredient code cannot resolve this discrepancy. Agents can inspect both registrations, package markings and source fingerprints.

[Where does the insert describe the mechanism?](docs/curation.md#itraconazole-solutions) Two Taiwan itraconazole inserts report no information in section 10.1. Section 10.2 and earlier PDFs describe an in vitro effect. Agents can distinguish oral solution, IV concentrate and mixed solution. Four of five permits now resolve.

[When should an agent stop?](docs/curation.md#label-conflicts) For permit 027096, eight amounts agree but the old capsule insert says “per tablet”. For 046615, two printed labels name a different manufacturer from the register. Both queries return the sources and withhold interaction inferences.

[Look up a recall by its original product or holder](docs/organization-history.md#recall-names). The r12 local index preserves all 1,718 TFDA notice titles. A match identifies a notice and its scope.

[Resolve a five-ingredient capsule](docs/curation.md#registered-formula). For permit 017299, compare the two detailed prescriptions with the original PDF and keep the electronic spelling discrepancy visible.

[Does a missing payment entry rule out an ingredient?](docs/curation.md#payment-comparisons) Taiwan permit 022197 lists acetaminophen in its insert. Five reimbursement periods omit it. Agents can cite both sources and keep the question open.

[Compare 20 US Aciphex documents](docs/architecture/ddi-evidence.md#aciphex) and see why a tenfold discrepancy in the study description remains unresolved.

[Trace a Taiwan permit to an ablation trial](docs/architecture/ddi-evidence.md#ablation). The interaction graph links 128 papers. [Two studies with explicit UFH exposure](docs/architecture/ddi-evidence.md#ufh) separate postoperative bleeding from a 30-day major bleeding endpoint. Neither isolates the additional risk attributable to UFH. The source package includes a [Table 3 check](docs/architecture/ddi-evidence.md#verify-table-3) and an [offline check of the two UFH cohorts](docs/architecture/ddi-evidence.md#verify-ufh-cohorts).

[Mechanism integrity](docs/curation.md#mechanism-integrity) covers the ordered file names and every byte of the pinned batches, including when replaying earlier results.

Use `uv sync --locked` from Git. For offline deployment keep the [two verified wheels](docs/release-candidate.md#evidence) together. The application pins the local `pharmacy-mcp-evidence` package by version and by the contents of every record file. Neither package includes the Taiwan database.

The evidence wheel and its source distribution share the [version 5 archive](docs/curation.md#profile-archive). Use the batch reader to recover the original bytes. The application source distribution also uses this index for 22 reconciliation files. The bundled mock formulary and trusted formulas use this reader too. Explicit local file paths still take precedence. The same archive includes the baseline profiles, vial data, antibiotic names and ATC references. The source distribution also retains a lossless history of gaps and formula reviews.

**When to use it.** A general pharmacology explanation can stand on its own.
Use Pharmacy when the answer depends on an exact permit, a dated product event,
a comparison across drugs or conflicting studies. Preserve uncertainty when
a mapping or endpoint is missing.

**Data readiness.** The [phase 4 handoff](evals/phase4/readiness.md) distinguishes installed evidence from local Taiwan indexes. The [completeness check](docs/curation.md) reports incomplete coverage. Taiwan indexes require a separate local build.

**Does the plugin improve answers?** The [controlled replay](docs/agent-evaluation.md#identity-replay) compared two plugin versions on four identity questions. The benefit over using no plugin remains unverified. Our
[Agent evaluation plan](docs/agent-evaluation.md) compares the same tasks with
and without Pharmacy, tracking accuracy, omissions, citation support, safe
stopping and cost. See the [maintenance roadmap](ROADMAP.md).

[Taiwan FHIR integration](docs/fhir.md) covers TW Core medication codes, host-scoped patient searches and shared query limits. The integration tests use real HTTP on loopback with synthetic records. Preserve `context.nhi_exact=true` for a local read-only NHI lookup. Multiple distinct active records stop identification. Hospital authorization and capacity remain unverified.
Linux workers can share a fixed number of query slots on one host. See [deployment and limits](docs/fhir.md#同主機多程序共用名額).
Trusted hosts can bind a site code map to an individual grant. Version-specific Medication reads require explicit permission and advertised vread support.

[Phase 1](evals/README.md) has 100 candidates across nine categories with separate source locators and scoring criteria. [Scoring and readiness](evals/phase1/readiness.md) document the pending independent review and controlled runs.
See the [phase 2 handoff](evals/phase2/readiness.md) for independent source review and per-task checks.

[Same amount, different salts](docs/curation.md#panel-comparisons). For 034818, the TFDA registry and insert report dextromethorphan hydrobromide. All five NHI periods list the hydrochloride. Both say 10 mg. Keep the discrepancy open.

[What changes between day and night tablets?](docs/curation.md#formula-basis) Permit 049524 lists chlorpheniramine maleate only at night. Select a column before querying interactions. For granules under 020125, compare amounts per gram and keep container sizes separate.

[Check NHI name collisions](docs/source-discovery.md#nhi-title-leads). Compare payment periods and previous permit identifiers before interpreting a name match. The worklist cannot approve a mapping.

[Prioritize mechanism research](docs/curation.md#target-followup) by counting overlapping permits and checking which receptor studies, label sections and conflicting findings are already available.

[Interaction follow-up](docs/architecture/ddi-evidence.md#current-follow-up) links 15 open questions to the next evidence needed. Nine have supplementary sources. [Two study ID searches](docs/architecture/audits/ddi-20261214-study-ids.json) returned 21 records only after broadening. Both questions remain open.

[Did TFDA return a label?](docs/source-discovery.md#missing-insert-links) All 30 unresolved permits without an insert link returned a search form with HTTP 200. The control returned a product page.

[Historical insert inventory](docs/curation.md#history-inventory) covers all 182 unresolved permits in v66. Three of 89 PDF links repeat a file for the same permit.

[What can an agent verify when a drug has no listed match?](docs/antibiotic-handoff.md#antibiotic-follow-up) Evidence 2026.12.15.7 revisits all 30 baseline gaps. Seven Taiwanese labels document five drugs, including three prodrugs. Activation, targets and cancellation dates remain separate from ingredient matching.

[Evidence 2026.12.15.6](docs/antibiotic-handoff.md#vials-and-syringes) adds 11 vial presentations and separates three syringe labels from their actual fills. Of 82 antibiotic entries, 53 have ingredient candidates, seven have label observations only and 22 have neither.

[Evidence 2026.12.15.5](docs/antibiotic-handoff.md#meropenem-hydrate) separates meropenem trihydrate mass from active strength. The 1 g package supports only that presentation.

**What can a downstream agent reuse?** [Three tablet labels](docs/antibiotic-handoff.md#tablet-evidence) separate per-tablet active amounts from registered salt mass and other strengths on the same label. [Replay the permit and mismatch cases](docs/antibiotic-handoff.md#tablet-replay) offline. [Evidence 2026.12.15.4](docs/antibiotic-handoff.md#vial-discovery) finds Taiwan ingredient candidates for 45 of 82 active antibiotics using catalog ATC codes and 53 with independent classifications. That edition had six additional entries with label observations only. Use vial_evidence to inspect intact presentations and stop on conflicting units. The [antibiotic handoff](docs/antibiotic-handoff.md) preserves ingredients, forms, units and missing fields. [Study links](docs/architecture/ddi-evidence.md#azole-statin) cover 131 of 138 interaction pairs. [Eight endpoints lack evidence and seven discrepancies remain open](docs/architecture/audits/ddi-20261215-actions-azole-statin.json). Count pairs, endpoints and discrepancies separately.

[Historical ingredient names](docs/curation.md#material-names) can help resolve spelling discrepancies. Cancelled permits provide historical names only. A shared code cannot establish a current supplier or an equivalent dose.

[Screen Taiwan antibiotic permits](docs/antibiotic-handoff.md#screen) with `tw-graph` and `view=screen`. Ceftazidime has one ingredient candidate on the second page of five results per page. Its strength remains unresolved.

[Can two products list the same material under different codes?](docs/curation.md#material-keys) The Taiwan snapshot has three such names. Compare the registration codes and evidence scope before using a study. Molecular composition remains unknown. Read `material_follow_up` by name alongside the original `materials` record.

[Why does a permit lookup stop?](docs/curation.md#profile-followup) Inspect `follow_up.actions` for each unresolved permit. For 衛署藥製字第016367號 the insert lists 5 mg of caffeine per tablet and the carton lists 15 mg. The agent cites both and leaves the strength unresolved.

[Did both atorvastatin metabolites fall at every sampling time?](docs/architecture/ddi-evidence.md#statin-table) Table 1 shows higher values with voriconazole at hour zero and lower values at the four later times. The figure and table disagree on pretreatment duration.

[What does 16.89-fold measure?](docs/architecture/ddi-evidence.md#azole-statin) Evidence 2026.12.15.3 separates five plasma sampling times in three patients from an animal AUC. Four additional azole–statin pairs bring the graph to 131/138 linked pairs. All seven earlier gaps remain open.

[Which registered names can an agent verify without a label?](docs/curation.md#registry-names) Evidence 2026.12.15.2 checks 167 rows for 26 permits. Four of nine possible historical links differ in ingredient codes. Keep each product separate.

[What can an agent verify about a missing unit?](docs/curation.md#missing-fields) Taiwan permit 029862 lists 2.49 with a blank registry unit. The label prints 2.49 mg per mL. A historical insert also lists a licorice excipient absent from the electronic list. Evidence 2026.12.15.1 keeps the documents separate and leaves the registry unchanged.

[Does the licorice preparation matter?](docs/architecture/ddi-evidence.md#licorice) Evidence package 2026.12.14.95 adds six pairs from three human studies. It keeps the low glycyrrhizic acid extract separate from glycyrrhizin and products of unknown composition.

[Can two factor Xa inhibitors share a study estimate?](docs/architecture/ddi-evidence.md#hypericum) Compare the human study of rivaroxaban with St John’s wort and the class warning for apixaban. Keep the measured exposure with its original drug and extract.

[December 14–15 export check at 23:58–00:00 UTC](docs/curation.md#export-dates) matched all ten TFDA files to r12 and the 225,124-row NHI index to r2. [Evidence package 2026.12.14.94](docs/curation.md#prescription-tables) compares 343 rows across 49 Taiwan permits. The portal shows a day heading for 048683, but only the night tablet has a matching diphenhydramine row. Query the two portions separately.

[Version notes](docs/evidence-history.md#english) · [Open permits](docs/architecture/audits/tw-profile-gaps-r4-v94.json) · [Restore source records](docs/curation.md#固定分母驗收) · [Organization changes](docs/organization-history.md) · [Source discovery](docs/source-discovery.md)

Interaction lookups expose `open_questions` with reasons and next steps. A linked study may still leave an endpoint unanswered.

The [build hook](docs/curation.md#release-compression) checks every wheel member and the entire source tar before replacing an archive. Installed clients still read standard ZIP and gzip files.

The source package includes the r12 v94 case and endpoint reports and the v4 antibiotic replay baselines. Earlier reports remain in Git and on the documentation site.

[Package quickstart](PACKAGE.md) · [繁體中文](README.zh-TW.md) · [Documentation](https://u9401066.github.io/pharmacy-mcp/) · [Architecture](ARCHITECTURE.md) · [Connector guide](docs/connectors.md)

[Agent plugin, local snapshots and lifecycle evidence](docs/agent-plugin.md) · Codex and Claude Code

[Interaction mechanism graph](docs/architecture/ddi-evidence.md) · Use `ddi-evidence` to investigate interactions, conflicting findings and drug comparisons. Comparisons describe pharmacology and study context. Clinical review is pending. See the [two workstreams](ROADMAP.md).

[Taiwan pharmacology profiles](docs/agent-plugin.md#tw-profile) link exact permits to ingredient mechanisms, P0 interaction studies, local product events and versioned US references. Use the explicit `tw-profile` source with a local tw-graph/2 snapshot. Uncertain product mappings stop interpretation.

[Component mapping](docs/architecture/audits/tw-profile-gaps-r4-v2.json) improved from 237 to 276 complete mappings in a fixed cohort of 276 permits. The [372-permit cohort](docs/architecture/audits/tw-profile-gaps-r4-v3.json) improved from 357 to 372. The [1,402-permit cohort](docs/architecture/audits/tw-profile-gaps-r4-v94.json) rose from 657 at the [v4 baseline](docs/architecture/audits/tw-profile-gaps-r4-v4.json) to 1,231 (87.80%), leaving 171 open. This only counts listed ingredients. It does not measure clinical validation, market coverage or completeness of interaction studies.

[Taiwan structured search](docs/agent-plugin.md) uses the optional `tw-facts` source for indexed, unreviewed permit mappings and label observations. The [coverage report](docs/architecture/audits/tw-20261214-r5.json) separates links from extracted records.

[1.0.0 release checks](docs/release-candidate.md) · Local wheel and source build, data boundaries and migration steps.

> **1.0 prerelease:** reference data only. It is not medical advice and does not
> replace a pharmacist, physician, or validated clinical decision-support system.

## What the gateway guarantees

| Guarantee | Runtime behavior |
|---|---|
| One agent entry point | `query_pharmacy` accepts one local intent or explicit sources. The full server also supports capability routing. |
| Bounded parallelism | Operators control provider count, concurrency, timeout, payload size, and result limits; callers cannot widen them. |
| Scope | Medication orders are handled outside this project. FHIR access remains read-only. A mock formulary is bundled. Legacy renal rules are excluded. |
| Stable machine output | The full server’s 32 tools and the plugin’s three tools return strict `QueryResponse` v1.0 `structuredContent`; JSON and Markdown are deterministic views. |
| Partial success | One failed or unsupported provider cannot erase successful results from the others. |
| Evidence provenance | Provider payloads, source references, warnings, typed errors, execution policy, and document locators stay separate. |
| Hospital-safe boundaries | FHIR is read-only; paths, SQL, endpoints, URLs, resources, and projected fields are operator-allowlisted. |

## Architecture at a glance

![Pharmacy MCP clients, gateway layers, providers, response envelope, and trust boundary](docs/assets/pharmacy-mcp-architecture.svg)

The gateway resolves compatible providers before starting work, rejects a
query that exceeds the configured provider budget, then runs accepted providers
through a semaphore. A timeout starts only after a provider obtains an execution
slot, so queue time is not misreported as an upstream timeout.

```mermaid
flowchart LR
    A["MCP client"] --> Q["query_pharmacy"]
    Q --> R{"Resolve sources<br/>and capabilities"}
    R -->|"over budget"| X["Fail closed<br/>no upstream calls"]
    R -->|"accepted"| S["Bounded semaphore"]

    subgraph P["Independent providers"]
        P1["Public APIs"]
        P2["TFDA / NHI"]
        P3["Hospital FHIR"]
        P4["SOAP / WCF"]
        P5["Files / SQL / vector / web"]
    end

    S --> P1
    S --> P2
    S --> P3
    S --> P4
    S --> P5
    P1 --> M["Preserve payloads + provenance"]
    P2 --> M
    P3 --> M
    P4 --> M
    P5 --> M
    M --> O["QueryResponse v1.0<br/>ok · partial · error"]
```

## Knowledge and API coverage

| Surface | Included adapters and behavior |
|---|---|
| Drug identity and labels | RxNorm/RxClass, all seven openFDA drug surfaces, DailyMed, PubChem, MedlinePlus Connect |
| Evidence discovery | PubMed, ClinicalTrials.gov, ChEMBL, Open Targets |
| Taiwan | TFDA permits, official NHI monthly drug items, price/ATC/effective dates, coverage rules, terminology |
| Hospital interoperability | FHIR R4/R5 medication, inventory and supply, with grant-scoped read-only TW Core medication histories |
| Organization knowledge | PDF, DOC/DOCX, CSV, XLS/XLSX, Markdown, text, read-only SQLite, vector gateway, fixed HTTPS pages |
| PK/DDI | Trusted formula catalog, concentration-time estimates, mechanistic CYP inhibition screening, validation fixtures |
| Licensed catalog | DrugBank, FDB, and Micromedex remain discoverable as `license_required`; they are never scraped or presented as enabled without a license |

`list_knowledge_sources` is the runtime source of truth for capabilities,
registration state, credential requirements, and implementation status. The
[coverage matrix](docs/coverage-matrix.md) and [data-source catalog](docs/data-sources.md)
show the executable evidence behind each surface. Source checks are operator-run. Scheduled workflows are disabled.

## FHIR-aligned hospital queries

The FHIR adapter targets common medication workflows without forcing unlike
resources into a lossy universal record. Standard FHIR resources are returned
as their original JSON objects, preserving core fields, `meta.profile`,
`extension`, and hospital-defined keys. The common MCP layer standardizes the
query and response envelope—not the clinical resource itself.

| Intent | FHIR resources | Guardrail |
|---|---|---|
| Identity and formulary | `Medication`, `MedicationKnowledge` | Configurable resource allowlist; bounded search results |
| TW Core medication histories | MedicationRequest, MedicationDispense, MedicationStatement | Read-only with a trusted grant. Reject patient IDs from tools. |
| R5 inventory | `InventoryItem`, `InventoryReport` | Capability-specific query; unsupported resources become warnings |
| R4 supply fallback | `SupplyDelivery`, optionally `SupplyRequest` | Server-advertised support can be compared before rollout |

```mermaid
flowchart TD
    C["inspect_fhir_server"] --> M["GET [base]/metadata"]
    M --> CS["CapabilityStatement"]
    CS --> D["Compare version, resources,<br/>interactions, search params, profiles"]
    D --> G{"Configured resource supported?"}
    G -->|"yes"| Q["Read-only FHIR search"]
    G -->|"no"| W["Compatibility warning"]
    Q --> B{"Bundle.type = searchset<br/>and resourceType matches?"}
    B -->|"yes"| K["Preserve complete FHIR JSON"]
    B -->|"no"| W
    K --> E["QueryResponse + FHIR provenance"]
```

Set `PHARMACY_MCP_FHIR_BASE_URL` to register the adapter, then call
`inspect_fhir_server` to compare the live server contract with the configured
resource set. Bearer credentials are loaded from `SecretStr` settings and are
never accepted as MCP arguments or returned in tool output. See
[FHIR and inventory](docs/fhir.md).

## Citation-ready documents, SQL, and internal APIs

Organization connectors expose a narrow retrieval capability rather than a
general file, database, or network client:

- File search is restricted to configured roots and supported formats. Every
  match includes an opaque stable document ID, extracted-text SHA-256, exact
  half-open character span, line range, and surrounding snippet.
- `read_knowledge_document` resolves only that document ID and returns at most
  50,000 characters. Search and read share the same file limit. Their metadata
  omits local paths. Use the document ID and hash to cite a revision.
- SQLite opens with `mode=ro` and uses administrator-declared tables, search
  columns, output columns, and bound values—never caller SQL.
- Vector gateways receive only the query, limit, and explicit vector filters;
  patient context is not forwarded.
- Web retrieval uses fixed credential-free HTTPS URLs, no redirects, SSRF
  checks, and byte limits.
- SOAP/WCF is a generic configured provider with TLS verification, safe XML
  parsing, snapshot caching, record/byte limits, and search/output field
  allowlists. Real internal contracts stay outside the repository.

```mermaid
sequenceDiagram
    participant A as Agent
    participant M as Pharmacy MCP
    participant F as Allowed document roots
    A->>M: query_pharmacy(source=file, query=...)
    M->>F: bounded scan + text extraction
    F-->>M: matching text
    M-->>A: document_id + SHA-256 + line/char locator
    A->>M: read_knowledge_document(document_id, offset, max_chars)
    M->>F: resolve ID inside configured roots
    F-->>M: exact extracted-text span
    M-->>A: bounded content + revision + locator
```

Start with the [organization connector guide](docs/connectors.md). Private API
archives, real endpoints, actions, credentials, and field contracts must remain
in ignored local configuration and must not be copied into commits or packages.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/u9401066/pharmacy-mcp.git
cd pharmacy-mcp
uv sync --locked --all-extras
uv run pharmacy-mcp
```

The same catalog can run over stdio, Streamable HTTP, or ASGI:

```bash
uv run pharmacy-mcp --transport streamable-http --host 127.0.0.1 --port 8000
uvicorn pharmacy_mcp.presentation.server:app --host 127.0.0.1 --port 8000
```

Minimal MCP client configuration:

```json
{
  "mcpServers": {
    "pharmacy": {
      "command": "uv",
      "args": ["run", "pharmacy-mcp"],
      "cwd": "/absolute/path/to/pharmacy-mcp"
    }
  }
}
```

Copy `.env.example` to an ignored `.env` and enable only the connectors needed
by the deployment. The checked-in example uses placeholders exclusively.

## Query examples

A compound MCP query:

```json
{
  "query": "warfarin",
  "capabilities": ["identity", "label", "reimbursement", "formulary"],
  "sources": ["rxnorm", "dailymed", "tw-tfda", "tw-nhi", "local-formulary"],
  "limit": 10,
  "output_format": "json_compact",
  "locale": "zh-TW"
}
```

The authoritative top-level contract is always:

```text
schema_version · status · data · sources · warnings · errors · meta
```

For a shell or non-MCP workflow:

```bash
uv run pharmacy-query warfarin \
  --source local-formulary \
  --capability formulary \
  --format json_compact
```

The Python API exposes the same contract through
`pharmacy_mcp.application.harness.PharmacyHarness`. Agents can load the bundled
`pharmacy-query-contract` prompt and must preserve all seven response fields,
never invent missing clinical facts, and never flatten multiple sources into a
single implied authority. See the [agent harness guide](docs/agent-harness.md)
and [response contract](docs/architecture/response-contract.md).

## Taiwan NHI and hospital setup

TFDA and NHI run independently. The [NHI provider](docs/taiwan-nhi.md)
reads an operator-prepared monthly index by default. Configure hospital
sources through [.env.example](.env.example) and the [FHIR guide](docs/fhir.md).

## Security defaults

| Boundary | Default posture |
|---|---|
| Credentials | Environment-backed `SecretStr`; not accepted as tool parameters |
| FHIR | Read-only, TLS verified, resource allowlist, explicit patient context |
| WCF | Credential-free HTTPS URL, no redirects, defused XML, bounded cached snapshot |
| Files | Configured roots only; no symlinks, traversal, arbitrary paths, or oversized files |
| SQL | SQLite URI `mode=ro`, allowlisted schema projection, bound values |
| Vector/web | Fixed endpoints, SSRF restrictions, bounded outbound and inbound payloads |
| Multi-provider execution | Server-owned provider budget, semaphore, timeout, isolated partial failures |

## Development and verification

```bash
uv sync --locked --extra dev
git config --local core.hooksPath .githooks
# Stage only the intended changes first
git hook run pre-commit
```

[AGENTS.md](AGENTS.md) · [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

Apache License 2.0. Upstream datasets and commercial knowledge bases retain
their own terms, attribution requirements, and clinical-use restrictions.
