# Issue #132 — Slice A source-intent / permitted-use audit

**Date:** 2026-12-14. **Disposition:** Source review complete for architecture
selection; implementation, executable regression reproduction and installed
qualification pending. No academic records or production files accessed.

## Exact baseline

- Meridian main and feature branch start: `fede8ad16abc5270cdffdfe055dc35cb10ca8391`.
- Tree: `f088cbca90b5d5f981f8cb26bfbc6fbbddc3b10a`; #126 closed, #133/#134 retained.
- `pyproject.toml` requires Core >=0.6.5,<0.7; ScoreForm >=0.13.0,
  Quillan >=0.10.6 and Concord >=0.3.2 are optional public reader floors.
- Current CI uses Core 0.6.6 and Concord 0.3.2. Current shared official
  lab composition has Core 0.6.7, Suite 0.2.0, ScoreForm 0.13.0,
  Quillan 0.10.6, Concord 0.3.4, Meridian official 0.4.3. Do not confuse
  minimum supported releases, CI pins, installed official wheels, or new
  unpublished candidates. Verify exact receipts before use.
- Core's public `academic_work_registrations.py` at v0.6.5, v0.6.6
  and v0.6.7 defines the same six intent values and typed registration
  revision. No dependency-floor change needed merely to read intent.
- Surface is official-release consumer; Claw is development workstation.
  No local checkout or installed classroom modification requested here.

The proposed architectural contract is
[ADR 0006](../decisions/0006-source-intent-and-effective-academic-use.md).

## Findings grounded in current source

Line references below are to the exact baseline above. These are source
observations, not executed reproductions.

| ID | Authority / source observation | Finding and planned action |
| --- | --- | --- |
| F01 | `evidence.py:366-424` | Academic EvidenceProvenance carries exact registration; verifies work and publication-bound revision. Intent is already present. No new producer enum or duplicated source metadata required. Load and compare current registration at use time without rewriting historical provenance. |
| F02 | `assessment_setup_inventory.py:43-127,155-196`; `assessment_setup_choices.py:293` | Setup carries academic_intent, lifecycle and registration revision and checks catalog parity. Read-only discovery is not permission; surface intent and compatible use at the existing setup boundary. |
| F03 | `grade_items.py:23-40`; `grade_item_memberships.py:29-55` | Four Grade Item purposes and separate included/excluded membership, revision and calendar binding already exist. Preserve; purpose is a ceiling. |
| F04 | `evidence_eligibility.py:30-58,715-780`; `evidence_eligibility_storage.py:597-691,1179-1260` | #29 validates exact source, membership, actor/policy and lifecycle. Current resolver computes operative_included from current membership + disposition + source lifecycle; included superseded can be true. It does not evaluate intent, Grade Item purpose or requested use. Keep existing history/status, add an explicit current-use gate. |
| F05 | `guided_eligibility.py:70-86,357-454`; `new_evidence_eligibility_workflow.py:113-212` | Only default policy is generic Teacher review (`teacher_local_eligibility`, version 1). Authoring accepts ID/version and exact row/membership/source; no use-specific semantics in that path. Reuse policy reference, validate new supported scope on canonical paths as well as UI, preserve legacy reader. |
| F06 | `assessment_eligibility_review.py:212-312`; `assessment_eligibility_plan.py:548-583` | Batch exceptions cover currentness, roster, duplicate targets, prior eligibility, membership and replacements. No intent/use gate in these classifiers. Extend exact review witness/blocked reason; preserve #125 cancellation, exception scopes and #126 saved attribution. |
| F07 | `standards_evidence_storage.py:554-658,1170-1270,1415-1489` | Association validates Standard identity and source, not academic use. Aggregation resolves current Grade Item revision, then #29 operative inclusion, mapping and attempt dependencies. The inspected aggregation entry does not gate Grade Item purpose or registration intent. Preserve association/review as a distinct non-consequential step; gate actual proficiency admission, author/selection and revalidation. |
| F08 | `conventional_grade_assembly.py:800-895`; `grade_policy_storage.py:413-451` | Conventional policy dependency validation already rejects nonconventional Grade Item purpose. Assembly intersects operative #29 with attempt scope and counts native points. It does not inspect academic_intent at this admission loop. Preserve purpose guard, add use check and protect against unwanted missing-value coercion. |
| F09 | `academic_period_calculation_assembly_workflow.py:121-305`; `academic_period_attention.py:201-344`; `standards_grade_assembly.py:424-553` | #35 bounded aggregation loads exact #34 result and membership. Selected #35 freshness checks current Grade Item, membership, #34 reference, policy, scale, calendar and algorithm; it does not reopen producer evidence. Standards Grade uses that freshness. A new use restriction with unchanged selected result pointer is a transitive-currentness hazard. Require a verifiable use basis and regression across selected #34/#35/Grade. Do not claim a reproduced incorrect grade yet. |
| F10 | `publication_authorization.py:55-137`; `benchmark_attempt_resolution.py:157-271,300-400` | Grants distinguish operation/purpose/class/producer/publication/student. Report 9 requires teacher_reporting, validates current source and membership, reuses separately authorized review snapshots for exact restrictions. A single current native observation can be descriptive without #29; do not remove it merely because no Grade use exists. Preserve #134 item/attempt denominators and restrictions. Add requested-use boundary without using a report grant as grade permission. |
| F11 | `scoreform_adapter.py:260-355`, `quillan_adapter.py:320-410`, `concord_adapter.py:630-702` | Points, question responses/correctness and origin; native ordinal ratings and non-score states; local vs standard-backed Scores and separate target/provenance, respectively. Do not turn non-score state into zero or local/group evidence into individual Standards score. Adapter capability/ownership remains producer-owned. |

### Consumer adoption census

The audit above identifies the initial integration seams, not proof that every
alternate caller has been exhaustively checked. Before implementation changes
to each seam, trace all production callers, including direct CLI/API and
recovery paths, and add an executable discriminating regression.

| Domain | Primary files / entry point family | Required contract |
| --- | --- | --- |
| Discovery / authorization / caches | assessment_setup_inventory, assessment_setup_choices, guided_projection, projection_cache, publication_authorization, teacher_evidence_inbox | Read authorized metadata and current evidence; never infer Grade authority from projection or grant. |
| Eligibility | guided_eligibility, new_evidence_eligibility_workflow and selection_workflow, assessment_eligibility_review/plan/execution/recovery, exclusions_eligibility_* and evidence_eligibility_storage | Exact supported use policy, use-specific preview/apply/readback and no collateral writes. Check direct write/selection and old recovery as well as batch. |
| Attempt / reassessment | attempt_selection_storage, assessment_attempt_inventory, attempt_resolution_*, menu_teacher_verified_continuation | Keep native attempt decisions distinct. A non-grade attempt may be inspected without becoming a contributor; don't broaden use via selected attempt. |
| Standards | standards_review_workflow, standards_association_* , standards_evidence_storage.resolve_standard_aggregation_inputs, calculation_preview_assembly_workflow, guided_proficiency, calculation_result_persistence/selection_workflow, standards_proficiency_storage | Preserve legitimate review/association, block incompatible actual aggregation and selection/current use. |
| Period / Grades | academic_period_calculation_* / result_*, academic_period_attention, conventional_grade_assembly, standards_grade_assembly, hybrid_grade_assembly, current_grade_preview, effective_grade, grade result stores | Revalidate transitive permitted-use bases, not just selected pointers; no fabricated zero or implicit change. |
| Reports/export | report_menu_execution, benchmark_attempt_resolution, benchmark_native_observations, standards_reporting_cli, teacher_report_cli/output/render, reporting_snapshot*, report_export*, student_grade_justification*, sis_reconciliation_cli | Preserve exact historical provenance and reporting cohort. Distinguish descriptive observations from calculated contributors, reject stale current-grade claims. No automatic export or report write. |
| Planning | planning_signal_workflow, grouping_signal_derivation/preview_projection/export_eligibility, student_proficiency_growth | Verify actual selected source permission and provenance. Do not invent a native diagnostic grouping algorithm or enable unrestricted non-grade exports. |

## Architecture disposition and work breakdown

Use a central typed effective-use result, orthogonal to canonical #29 status.
Do not change `operative_included` globally (that would conflate historic
inclusion, attempt evidence and descriptive report restrictions). Start Slice B
with a pure restriction/permission matrix and typed reasons; add exact
authority-derived input assembly before exposing any new action. Use
the existing versioned #29 policy reference if feasible, not a new pointer.
Prototype and test explicit use scopes, legacy reader compatibility and
consumer-specific use checks; finalize ID spellings only alongside tests.
Explicit purpose = ceiling; generic old Include alone is not a new permission.

| Gate / next slice | First regression to make executable |
| --- | --- |
| A1–A2 / B | All six Core values x all four Grade Item purposes x requested use; unknown, missing, stale, unsupported, no decision, denied grant; exact legacy versus new explicit policy scope. No mutation. |
| A3–A5 / C–D | Native teacher review/apply once, cancel zero writes; both-purpose narrower choice; reject generic Include for feedback/report-only or practice/diagnostic grade, preserve explicit valid formative use; old policy cannot be authored for new use; stale exact source/purpose/actor/intent change fails closed. |
| A6–A9 / E | Same class, identical grade/proficiency contributor set after adding disallowed 0/6 and 6/6, verify allowed formative contributor changes expected result under an existing policy; current correction only; unrated and group/local cases; Report 9 descriptive single attempt without #29, #134 restricted multi-attempt stats, alternate CLI/API parity. |
| A10–A11 / D–E | Revoked/withdrawn, registration change, supersession, stale membership/policy, legacy exact-compatible and ambiguous cases, old selected #34/#35 result pointer unchanged but use basis invalid, before-commit cancel and recovery/no duplicate writes. Preserve historical records. |
| A12–A13 / F–G | Authenticated candidate wheel with real mixed native publications and focused teacher task, exact independent contributor/decision readback, source/runtime/baseline custody. No new release or CI without authorization. |

## Synthetic Lab readiness and exact missing scenario

Registry reviewed at Lab `613868374ab0ef85cb953ca837255526a31b8835`.
The existing verified Windows x64 fixture receipts include:

- `meridian29x6-b2356912f322229d`: 29 learners, 6 questions, two Standards,
  two real publication revisions, correction and retake. Native recipe
  registers ScoreForm as **formative** (build_meridian_fixture.py:196).
- `multiproducer-d924997ee2465c81`: shared class and overlapping learners.
  Its Quillan source is summative (build_quillan_publication_fixture.py:146);
  shared ScoreForm formative (build_multi_producer_fixture.py:80) and Concord
  summative (line 123). Concord's native mixed target fixture is separately
  verified. These are positive and cross-producer starting cases, not
  proof of all intent variants.
- `multiconsumer-0db244b6e6f2d9ea`: authorized mixed-source readback.
  It does not establish #132 academic use enforcement.
- `candidate-bd58ff794969f6fc-ca80d01103990849` is a qualified #126-specific
  runtime. Do not install new code into it or change its sealed receipts.
  Reuse the shared candidate runtime contract for a separately identified
  #132 artifact after source qualification.

**Missing:** diagnostic, practice, feedback_only, reporting_only native
work in the representative mixed-intent scenario; intent revision vs
publication history, exact compatible and ambiguous legacy review, and
grade/proficiency consumer expectations including high and low disallowed
values. Coordinate a small extension against the existing verified shared
fixture (not a second lab), through #151 and Synthetic Lab #1. Prefer native
public producer registration/publication APIs, same fictional overlapping
students, stable expected source and intent counts; include legitimate
positive formative and summative cases, one authorized second class/year
boundary and exact publication-bound vs current intent witness. Do not
manufacture native records, preselect the new candidate's grade decisions,
mutate the source baseline, or require physical acquisition. Unsupported
Concord evidence_only publication remains explicitly blocked under #131.
Fixture generation is a separate later gate, not a blocker for Slice B.

## Safety and validation status

Suite #72 and Meridian #151 current approved guarded local first-party
testing contract governs all candidate execution. No production file access,
even read-only; no inherited real profile or default workspace fallback.
Use explicit synthetic roots, marked disposable clones, isolated profiles and
runtimes, immutable baseline verification; application-level safeguards,
not an OS sandbox. Block or independently restrict unbounded experiments.
No physical scanning required. No new CI, release, dependency migration,
production installation or candidate tests initiated by this audit.

Slice A deliverable is documentation, not product remediation. All A1–A13
acceptance gates remain open for #132. Do not inherit #126 PASS as #132 PASS.
