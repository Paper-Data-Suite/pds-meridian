# #134 A — authority audit and native gap reproduction

Baseline: d7ec7b2cfeabb30f5782e37dc53c6e8f63e112fe; tree 802e872158b6b58484f6f4e5f8a105ab494a60ed.
No production code or dependency change in A. This document is a proposed
bounded consumer design and source audit; the tests must be executed before
A is accepted. Do not describe the current classroom's omitted result as a
verified correction. Only synthetic fixtures are used.

## Authority findings

- Report 9 prepares an authorized teacher_reporting invocation, reads native
  items and partitions current roster before statistics. It does not write
  a cache or resolve canonical #30 decisions.
- Guided evidence review uses review_evidence, whole-assignment scope ().
  ProjectionCacheIdentity includes purpose, student scope, policy identity,
  canonical source and execution identity. Snapshot bytes include captured_at.
  Neither rebuilding an equivalent inventory nor relabeling a purpose
  recreates the stored digest. A fabricated AuthorizedProjectionSnapshot is
  not a valid alternative.
- load_authorized_projection_snapshot is an existing read-only public API.
  It independently checks read_projection_cache, exact scope marker and
  canonical bytes, then project_evidence, currentness, manifest, adapter and
  reader version. Require reusable_for_current_use explicitly; the object
  alone is not proof. The canonical #30 resolver checks the precise decision
  snapshot, membership, policy, candidate and #29 bases. #31 additionally
  checks the linked #30 revision/digest and relationship policy.
- #29 resolves exact item references; no_decision is not operative Include.
  I2A explicitly includes only the two attempt_points records. No automatic
  inheritance of academic eligibility to children is defined. #30 uses
  eligible items to derive explicit attempt target and native identity.

## B design: exact existing snapshot, independently authorized

Use the current #30 pointer as an untrusted lookup hint, scoped to the
already-authorized current roster student and full work. Validate its
source publication against the current reporting invocation before reading
the exact existing review cache. Require the deployment's actual separate
review_evidence authorization for read and projection, plus independent
teacher_reporting authorization for all data used in the report. Never
mint a grant or call prepare_guided_evidence_projection (it writes cache).
Use load_authorized_projection_snapshot on the exact cache key; compare
digest to decision and verify reusable_for_current_use, full scope,
current work/publication/registration, and projection/native identity.
Cross-check report inventory facts against the exact review snapshot
before consuming any selected evidence. Do not pass cached rows into the
report as a substitute for reporting authorization. Resolve again on
revalidation; deterministic witnesses include operative and unresolved
states, policy/eligibility revisions and exact selected decisions.

For a reporting-only grant, do not silently read a review cache by using
a different purpose. If a current pointer cannot be independently
authorized/verified, do not use it or fall back to a guessed attempt.
Show a bounded safe unresolved/authority diagnostic; genuinely denied
reporting access or integrity conflicts still block report generation.
No scan of unknown cache keys or historical decisions; cache once per
exact reference within a build, not across freshness boundaries.
Absent a pointer, preserve #133 descriptive observed-single behavior
as a separate nonacademic status, while respecting explicit eligibility
restrictions where verifiable. No decision is not a selected attempt.
Written-not-current is not operative; selected-none never falls back.
Audit item-level eligibility on any candidate basis used; unresolved
or unsupported restrictions must not be silently converted to Include.

## C contract proposal: descriptive child facts, not inherited Include

The selected attempt's eligible native total can establish the exact
attempt identity. A report may describe publicly projected question facts
from that same exact authorized attempt without treating them as newly
included academic evidence, ONLY when the report and review projections
agree on the exact item/provenance/target/native attempt identity and
applicable item-specific restrictions have been resolved. Explicit
excluded/pending/unsupported/stale/conflicting item decisions cannot be
overridden by attempt-level Include. Missing item decision must not be
reported as operative #29 Include. If the necessary restriction checks
cannot be proven across the selected source context, omit those facts
with a reason. No cross-snapshot eligibility inference, per-question
teacher ceremony, new eligibility records, or schema change.
This is a proposed report-specific descriptive interpretation, not a
change to #29/#30 academic authority. Qualify positive and negative
child cases in C; document exact admitted state combinations before use.

For multiple #30 selections, call resolve_current_reassessment on the
same verified snapshot and require exact operative #31. A single
unambiguously contributing attempt after an explicit replacement may
be supportable after testing. Retain/combine/recency do not alone
define score/item arithmetic; do not average or choose latest. Label
unsupported multi-contribution cases unavailable until qualified.

## A baseline fixture and independent expectations

H1 29x6 all-correct peers fixture: 28 correct per question now, 29
after verified selected correction. The real I1/I2A fixture has 29
students, 31 attempts: correction 0/6 -> 6/6; unrelated retake 4/6
-> 5/6; 27 peers 5/6. The baseline Report 9 still counts 29 observed
valid, 27 represented (all 5/6); each question has 27 valid responses,
q6 is 27/27 incorrect. After C, expect 28 represented (27 at 5/6,
one at 6/6), questions 1-5 have 28 correct, q6 has 1 correct and
27 incorrect (96.4% incorrect), retake remains unresolved. These
are fixture-derived expectations, not actual classroom claims.

New test_issue134_a_native_selection_gap.py reuses actual I2A #29
and #30 storage/selection, Core and ScoreForm public reader. It
checks read-only exact review cache reload, independent authorization
scope rejection, and real Report 9 executor baseline omission despite
a current canonical selection; checks bytes before/after. H1 negative
characterization remains unchanged. Later C must deliberately update
the baseline gap assertion to positive operative statistics; no
permanent xfail or deletion of the counterexample.

## Qualification / open points

A1 source authority audit complete; A2 new executable baseline witness
committed pending local run. Confirm installed Core/ScoreForm/Meridian
versions in development interpreter; historical #133 was Core 0.6.7,
ScoreForm 0.13.0, Meridian 0.4.3. No new installed-wheel claim yet.
B must refine exact item comparison and witness design; C must qualify
child descriptive admission and conflicting/absent eligibility before
counting any corrected question facts. Multiple-work/producers and
planner integration remain later batches. No actual classroom writes,
new grants, source-based release or full CI rerun for A alone.
