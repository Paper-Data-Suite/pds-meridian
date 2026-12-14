# ADR 0006 — Separate source intent from effective academic use

**Status:** Proposed for #132 implementation; source-audited Slice A, not installed
qualification. **Date:** 2026-12-14.

**Baseline:** `fede8ad16abc5270cdffdfe055dc35cb10ca8391` / `f088cbca90b5d5f981f8cb26bfbc6fbbddc3b10a`. See the
[Slice A audit and qualification plan](../development/issue132-slice-a-source-intent-audit.md)
and [#132](https://github.com/Paper-Data-Suite/pds-meridian/issues/132).

## Context

Core already owns the six academic work intents. Meridian owns Grade Item
purpose, exact membership, eligibility, attempt interpretation, mapping,
proficiency and Grade. Published evidence may be useful without being a
grading contributor. A current authorized publication and an operative #29
Include are necessary in many existing workflows, but do not alone establish
permission for a particular academic use.

The existing v1 eligibility decision already records an exact source, membership
revision/digest, actor, disposition, policy ID/version, rationale and source
state. Its selected pointer is authoritative. A second eligibility pointer or a
new producer-intent taxonomy would introduce conflicting academic authority.

## Decision to implement and qualify

Use a producer-neutral, typed, read-only effective-use resolver **in addition to**
the existing #29 resolution. Keep source intent and use distinct. Its inputs
must be derived by verified callers, not accepted as untrusted free-text or as
an authorization token. It reports a bounded status and reason for a specific
requested use, with the exact evidence and decision bases needed for revalidation.
It does not authorize access, write a decision, infer an attempt relationship,
map a score, align a Standard, calculate a Grade, or publish a report.

Separate these questions in order:

1. Is the exact source, subject and requested operation/purpose authorized and
   supported? If not, do not display protected evidence.
2. Is the source current for this operation? Preserve historical inspection
   separately; do not promote superseded evidence to a new current contributor.
   Verify the publication-bound registration AND current registration. Missing,
   unknown, contradictory or stale authority blocks new academic use.
3. Does the producer's declared intent permit the requested use? Use the
   public Core enum unchanged. Explicit feedback/report-only restrictions are
   hard ceilings. Practice/diagnostic are non-grade unless separately reviewed
   producer-owned reclassification supplies a new exact compatible basis. An
   ordinary Meridian Include must not perform that reclassification.
4. For a grade/proficiency request, does the exact active Grade Item purpose and
   included current membership permit it? Reporting-only cannot contribute to
   either grade path; conventional-only cannot contribute to proficiency;
   Standards-only cannot contribute to conventional Grade. BOTH is a ceiling,
   not an instruction to use both. Do not turn a purpose mismatch into a zero.
5. Does the selected exact #29 decision expressly permit that use? Honor
   exclusions, pending, unsupported, withdrawn, and stale states. No decision
   cannot mean academic Include. Existing #30/#31, target/subject, association,
   mapping and Grade policy prerequisites remain required after this gate.
6. Enforce the same result in preparation/authoring, apply and new current-use
   consumption; bind it to currentness of downstream selected results.

For non-grade operations, distinguish authorized evidence review, descriptive
reporting and instructional planning. Respect the actual operation-specific
grant, source semantics, existing report-specific restrictions and exact native
selection. No grade-use permission follows from non-grade permission. Do not
make all observation display require a Grade Item or a #29 Include. Existing
Report 9's explicitly descriptive path may admit a single current native
observation without #29, and its existing exclusions/attempt controls still
apply. Do not add a new diagnostic-to-planning calculation under this ticket:
supported planning paths only; explicitly identify unsupported variants.

### Intent/use policy matrix

| Source intent | Review | Descriptive reporting/planning | Standards or conventional contribution |
| --- | --- | --- | --- |
| formative | authorized | supported and authorized | compatible explicit teacher decision required |
| summative | authorized | supported and authorized | compatible explicit teacher decision required |
| diagnostic | authorized | supported and authorized | blocked on current intent; separate repurposing review required |
| practice | authorized | supported and authorized | blocked on current intent; separate repurposing review required |
| feedback_only | authorized feedback | only if exact purpose permits feedback-oriented use | blocked |
| reporting_only | authorized review | descriptive reporting if permitted; no implied planning grant | blocked |
| unknown/conflict | safe metadata/history only as authorized | unresolved unless independently verified | blocked |

Neither an intent label nor a permission grant is a Grade policy. The matrix is
a restriction ceiling, not automatic approval. For Concord evidence-only,
native score availability and producer scoring orientation are a separate
dimension; do not synthesize a Score, group-to-student attribution or Standard.

### Persistence and compatibility

Prefer reusing the existing immutable #29 policy reference. Prototype a closed,
versioned set of use scopes (Standards, conventional, both, non-grade) with
stable policy IDs and version, each defined in one code registry, not arbitrary
strings supplied by the UI. The policy identity plus exact membership and
source revision binds the decision's academic meaning. A narrower scope may
be selected under a BOTH Grade Item; it must never broaden that Grade Item.
No new on-disk schema, per-assessment pointer or runtime policy file in Slice B.
The precise identifier spellings and serialization regression belong to Slice B;
unknown versions/IDs fail closed for new use. If canonical #29 cannot encode an
essential invariant, stop and present the minimal schema proposal with migration
proof rather than invent a parallel current record.

Legacy `teacher_local_eligibility` version `1` means generic teacher review,
not a new use-specific policy. Preserve exact prior records and published
snapshots byte-for-byte. A compatibility path may recognize an existing explicit
teacher inclusion when exact current source and membership, compatible active
Grade Item purpose, and unambiguous prior academic use are verifiable for a
formative/summative registration. It may preserve that existing reviewed scope,
not grant a new broader use. Ambiguous BOTH, unsupported/unknown policy,
non-grade source, missing/stale provenance or a changed intended use requires
targeted review. Prove this against native legacy fixtures before enabling any
compatibility path; absence of a witness is unresolved, not automatic exclusion,
zero or automatic migration. New authoring must use the explicit supported
policy contract; old immutable revisions remain readable for history.

No automatic recalculation, migration or publication. An old selected result
may remain historically visible but must not be asserted to be current-use
eligible if its contributing basis cannot be revalidated. A later registration
revision never rewrites a publication's historical intent. An exact revision
change requires review unless an unchanged-intent compatibility case is
explicitly proven safe; no transfer based solely on a matching title or item ID.

### Consumer adoption and transaction

Enforce permission at canonical use/decision boundaries rather than relying on
menu filters. Retain the existing #29 status and `operative_included` meaning
for historical resolution; expose the new use outcome separately, and require
it at each consuming boundary. The existing #122 receipt/preview/CAS process
must revalidate the exact new use witness before committing. Where a batch has
multiple canonical #29 actions, keep truthful per-item outcomes and recovery;
one human confirmation does not make multiple writes atomic.

Protect persisted #34/#35 and Grade dependencies and their freshness checks.
If a use change invalidates a selected contributor while its result pointer
has not changed, current-use must become unresolved/stale. Do not make
historical snapshots mutable. Preserve descriptive/reporting denominators,
and do not use non-grade material as missing numeric grade evidence or apply a
missing-value zero/weight to an intentionally nonparticipating work.

## Rejected alternatives

- Infer academic permission from a native Score, publication, tagged Standard,
  latest attempt, membership or generic Include alone.
- Treat formative as always non-grade, or summative as always grade.
- Implement producer-specific grading heuristics in each adapter.
- Add an independent current eligibility store, or redefine Core's intent enum.
- Filter non-grade observations out of all reports to make grade calculations
  appear correct.
- Reclassify old source or silently repair/migrate production history.

## Qualification and limits

Pure contract tests first; then canonical storage/consumer tests over fictional
native inputs; then exact installed candidate acceptance using the shared
guarded Synthetic Lab. An unchanged numerical Grade is not sufficient evidence:
compare contributor sets, exclusions/reasons, denominators and provenance.
Historical source/installed gates remain separate. No physical scanning,
production workspace access, release, hosted CI or new dependency floor
authorized by this ADR. No product code changes in Slice A.
