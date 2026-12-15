# Issue #132 — D1 exact policy transitions

C-R1 accepted at 308d4d615b4a0e1debaf191afd015b52e24442f7 (owner
run labrun-47a822820a4a6f34, 40/40 tests and Ruff PASS).
D1 is a pure proposal component, not an authoring/activation surface.

The existing #125 _classify_action considers matching disposition and
operative Include unchanged, regardless of selected policy. This cannot
distinguish Include/both from Include/standards. #125 already binds selected
revision/digest and membership revision/digest; #122 binds exact candidate
bytes, actor, expected selection and candidate hash. Reuse these authorities;
no second eligibility store or reinterpretation of historical receipt digests.

D1 compares actual selected and proposed #29 preview records with that
witness. Exact policy, actor, disposition, reasons and rationale distinguish
sameness from explicit replacement. A pointer or membership mismatch,
unsupported policy, lifecycle state, or intervening unselected revision
blocks the proposed transition. Unselected history needs canonical recovery,
not blind authoring. Legacy Include may be explicitly replaced, never silently
upgraded. No changes to existing #125 execution or #122 recovery yet.

## Remaining D gates

- Load previous scope from the exact authorized selected decision, show
  previous and proposed scope and explicit subset; preserve exceptions.
- Revalidate classification, policy scope, intent, native support, registration,
  membership, period, actor, access and current pointer on execution and
  restart. Reuse #125 and #122 preview/apply/readback and recovery.
- Do not offer operative Include/non_grade while old grade consumers treat
  Include as unconditional grading permission. Do not substitute generic
  Exclude that hides authorized descriptive evidence. Normal use-specific
  authoring/activation remains disabled until consumer safeguards are ready;
  isolated synthetic transaction qualification is distinct.
- Existing decisions, historical Grades, reports and records unchanged.
  No new schema, production access, CI, install or release.

Eight source-only regression methods authored. Consolidate with next D
work; do not request an intermediate lint/test operator loop. Retain
accepted C-R1 receipt and safe-Ruff-first practice.
