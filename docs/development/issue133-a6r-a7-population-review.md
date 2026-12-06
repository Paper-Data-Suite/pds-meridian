# Meridian #133 A6R/A7 — reviewed current-roster reporting

Status: candidate only; source and installed acceptance pending. Core #256 owns durable enrollment history. This branch does not infer historical enrollment or alter producer data.

- Authorize every included current publication exactly as before; check conflicting item IDs before partitioning.
- Unmatched identities require local transient review. Approval binds workspace, class, period/calendar, Grade Item, roster display/identity digest, membership/publication digests and unmatched identities. Reject stale or unnecessary approval; it is not an authorization grant or an enrollment fact.
- Display all unmatched IDs up to a bounded 50-ID review; cancel or unknown attribution must not generate a report. Only current roster evidence contributes to student, standards and item metrics.
- Scope and distinct counts appear in preview summary and report rows. Current roster and review basis are source references; save/planner revalidation uses the same prepared selection.
- Native regression covers unapproved discrepancy, confirmed exclusion, same-count roster change, exports and unchanged workspace. Both wheels run the original two A3 tests plus the shared unapproved roster-mismatch blocker test. Candidate also exercises local review cancellation/confirmation, 28-student report, exact item denominator, authorization denial, same-count roster drift, all excluded/new enrollment and all four exports. A8 must execute these and the broader focused source regression set; source/publication drift and end-to-end menu/planner integration merit additional coverage before closure.
- No new release, Core version change or historical cohort implementation. #134 remains separate.

The existing wheel runner now emits a fresh A8 directory and A8-Summary.json rather than relabeling earlier A4 evidence. Scripted menu retry/cancel tests cover the integrated report-selection controller. Save revalidation rechecks the roster witness before and after rebuilding.

Source format/lint/type checks and Windows execution are pending.
