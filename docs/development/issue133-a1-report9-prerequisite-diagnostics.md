# Meridian #133 A1 — audited Report 9 prerequisite visibility

**Branch:** `133-report9-failure-diagnosis` from published Meridian v0.4.3
`082dab1e6fa2958aaf901cf5d58d748d8051cd8b`.
**Gate:** focused source qualification pending. This is not an installed-classroom
reproduction of the original failed Report 9.

## Reproduced code-path gap

The v0.4.3 `benchmark_current_analysis.build_current_benchmark_analysis` path
already uses an active Grade Item, a selected included publication membership for
the marking period, an authorized producer reader, the Core class roster, and one
current proficiency scale. It **does not require a ReportingSnapshot** and can
render an assessed/not-assessed preview before student proficiency is calculated.
`tests/test_issue117_benchmark_without_checkpoint.py` covers this source
contract on synthetic data.

However, `LiveReportMenuExecutor.build` caught
`CurrentBenchmarkUnavailableError` under a broad `RuntimeError` guard and
substituted a generic message. `menu_reports._report_detail` then caught and
substituted its own generic failure, including inappropriate advice to choose
another exact checkpoint. Thus a missing Grade Item membership, configured
authorization, current scale, or other known prerequisite could be hidden.

## A1 change and authority boundaries

- The executor recognizes only **exact audited static** Report 9 prerequisite
  messages. It returns `ReportMenuBenchmarkPrerequisiteError` with a stable
  `teacher_reports.benchmark_prerequisite` code. Its constructor refuses
  unreviewed text; it does not expose arbitrary exception `str()` values.
- The teacher Reports menu displays only the bounded, allowlisted error and
  states that no report was generated or saved. All other exceptions retain
  their generic teacher output. The exception chain retains the original
  exception for controlled technical diagnosis, not terminal printing.
- Save-time revalidation uses the same fail-closed recognition boundary.
- Unrelated report families preserve their previous generic behavior.
- No Core workspace or producer write, Grade/attempt/proficiency calculation,
  ScoreForm, or publication protocol changes. No inferred selection of
  highest/newest/native attempts and no fabricated score of zero.

## Qualification

Focused tests: `tests/test_issue133_report9_prerequisite_diagnostics.py`;
regressions: `tests/test_issue117_benchmark_without_checkpoint.py`,
`tests/test_report_menu_execution_adversarial_issue111.py`, and
`tests/test_teacher_reports_menu_issue111.py`.

Expected: reviewed prerequisite messages surface end to end, unknown error text
and hostile paths do not surface, unrelated report families do not begin showing
Report 9 details, save-time refresh preserves currentness, no local data changes.
Apply Ruff and strict mypy plus the relevant existing regression tests.

## Remaining #133 work (not claimed by A1)

1. Reproduce the original classroom failure in a **disposable** synthetic
   29-student / six-question ScoreForm assessment, with an incorrectly scanned
   Attempt 1 and teacher-reviewed corrected Attempt 2; verify Grade Item,
   membership, academic period, publication, authorizer and scale states.
2. Determine the **actual underlying error**. The observed generic error alone
   cannot tell whether it was a missing prerequisite, stale source or a bug.
3. Add an installed official-wheel regression showing a usable preview or an
   accurate, bounded blocking explanation. Do not require a ReportingSnapshot
   or completed individual proficiency decisions.
4. Coordinate #134 separately for question statistics that must respect exact
   #30/#31 operative attempt selection. The v0.4.3 item observer conservatively
   omits a student/work with multiple observed attempt targets; A1 does **not**
   correct that behavior.

**Do not close #133 or merge a release claim based only on this diagnostic slice.**
