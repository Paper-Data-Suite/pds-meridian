# Meridian #133 A6R/A7 — reviewed current-roster reporting

Status: candidate only; source and installed acceptance pending. Core #256 owns durable enrollment history. This branch does not infer historical enrollment or alter producer data.

- Authorize every included current publication exactly as before; check conflicting item IDs before partitioning.
- Unmatched identities require local transient review. Approval binds workspace, class, period/calendar, Grade Item, roster display/identity digest, membership/publication digests and unmatched identities. Reject stale or unnecessary approval; it is not an authorization grant or an enrollment fact.
- Display all unmatched IDs up to a bounded 50-ID review; cancel or unknown attribution must not generate a report. Only current roster evidence contributes to student, standards and item metrics.
- Scope and distinct counts appear in preview summary and report rows. Current roster and review basis are source references; save/planner revalidation uses the same prepared selection.
- Native regression covers unapproved discrepancy, confirmed exclusion, same-count roster change, exports and unchanged workspace. Baseline wheel runs the original two A3 tests; candidate runs these plus the reviewed exclusion regression. A8 must qualify baseline blocker, menu cancellation, source/auth drift, all excluded/new enrollment and exact metric partition.
- No new release, Core version change or historical cohort implementation. #134 remains separate.

Source format/lint/type checks and Windows execution are pending.
