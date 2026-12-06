# Meridian #133 A2 — bounded synthetic current-Report-9 generation witness

**Branch:** `133-report9-failure-diagnosis`
**Base:** published v0.4.3, `082dab1e6fa2958aaf901cf5d58d748d8051cd8b`
**Status:** remote test candidate committed; focused Windows execution pending

## Why this slice exists

The historical *Scene, Summary, and Pacing Check* Report 9 failure surfaced
only a generic teacher-facing message. A1 established that this can conceal an
exact missing prerequisite but did **not** establish what actually caused the
failure. We must not substitute a hypothesized missing checkpoint, scale,
authorization, or bad ScoreForm scan as its determined root cause.

Existing #117 source tests already prove a checkpoint-free current builder.
Existing #126 H1 tests prove a distinct #134 statistical omission when one
student/work has two observed native attempts. **An omitted question from item
statistics does not, by itself, prevent current report generation.**

## A2 controlled reproduction

`tests/test_issue133_a2_synthetic_report9_generation.py` exercises the
*actual* `build_current_benchmark_analysis` and
`_benchmark_item_observations`, with synthetic outputs at the Core/ScoreForm
storage and authorization seams. The real
`LiveReportMenuExecutor.build/revalidate` paths are also exercised using a
synthetic class/period context and fixed currentness witness. This source-level
test does not require an installed ScoreForm adapter.

Fixture:
- 29 **fictional** student IDs, six fictional ScoreForm questions, two
  Standards `RL.TS.11-12.4` and `L.VI.11-12.4.D`
- 28 students with one 6/6 attempt; student 29 retains 0/6 Attempt 1 and
  teacher-corrected 6/6 Attempt 2, *without fabricated producer-certified
  correction provenance or a presumed operative #30/#31 selection*
- Active Grade Item, exact marking-period membership, synthetic current
  `academic_result_set` publication and authorized `teacher_reporting`
  invocation, 29-member roster, one four-level scale, no recorded
  individual proficiency calculations, no ReportingSnapshot

Expected source result:
- A **usable read-only Report 9 preview** with 29 expected/tested and no
  made-up student proficiency or grades, *not* a generation failure.
- Existing native-score distribution excludes student 29 because two native
  attempts have no selected operative score. Six question-level aggregates
  currently count 28 correct responses, zero incorrect; **#134 owns** the
  later selected Attempt 2 -> 29 correct behavior.
- No local test workspace writes. Test checks read-only invocation ordering and
  that the preview does not pretend to reference a ReportingSnapshot.

Negative matrix, with a bounded explicit result instead of silent defaults:
- Missing selected included Grade Item membership -> explain that the
  assessment must be included in the marking period, no publication access.
- Stale work registration revision -> explain membership must be refreshed,
  do not call the producer adapter.
- Missing or ambiguous current class proficiency scale -> exact actionable
  blocker, not a false Report 9 preview.
- No evidence-access authority -> refuse before publication discovery.
- No current publication -> no selected score, 29 **not assessed**, not
  manufactured zeros.
- Guided executor must preserve an audited prerequisite end to end rather
  than masking it as the historical generic error.

## What this does NOT qualify

This test patches Core/ScoreForm data retrieval and currentness observation
by design. It is a synthetic source integration witness, **not** a published
installed-wheel test, producer-source conformance test, scanned-paper test,
authorized district workspace replay, or diagnosis of the original live error.

A2 exit requires focused pytest, Ruff and mypy under maintainer Windows
environment. The actual live failure remains **undetermined** until a genuine
reproduction captures a safe, exact failure category with a disposition.

## Proposed subsequent gates

1. Compare synthetic Report 9 traces with a **disposable installed official
   Core/ScoreForm/Meridian composition**, with actual producer publication and
   Core authorization semantics. No school records or OneDrive mutation.
2. If necessary, introduce only a privacy-safe **technical failure category**
   or protected trace for unknown exceptions. Never print raw exception chains,
   student identifiers, workstation paths, or producer report payloads.
3. Address demonstrated generation defects inside #133. Preserve #134's
   independent attempt selection/statistical authority boundary.
4. Build a current-source installed regression and teacher-facing end-to-end
   fixture before final #133 acceptance, PR merge, or release conclusion.
