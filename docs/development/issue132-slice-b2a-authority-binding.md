# Issue #132 — B2A current authority binding

**Status:** implementation candidate, not qualified. B1 owner receipt
`labrun-5e3de2d2b0b87123-meridian132-b1-source.json` accepted: 10/10
tests, 192 grade and 36 non-grade combinations, changed-file Ruff PASS.
Official runtime (6,739 files), starter and empty workspace preserved.

The first current-use adapter intentionally separates read access from
academic permission. It reuses the existing `review_evidence` cache purpose
for the exact authorized student scope, never broadens a restricted cache,
and then loads current selected Grade Item, exact membership and canonical
#29 eligibility. It verifies the current period calendar, membership
dependencies, exact publication-bound and current registration, exact
individual student, and rereads source/current pointers and authorizer
decisions before returning. This is not an atomic multi-store transaction or
a portable authorization token; actual consumers and #122 actions must
revalidate at use/commit.

The returned B1 basis has native use unresolved. It cannot permit a Grade
or proficiency contribution merely because evidence access was allowed.
B2B must establish consumer-specific native admission and explicit use
scope, including distinction between descriptive reporting and grade
contribution, and prove compatible legacy semantics before any wiring.
No new grant setup, storage schema, migration or production change in B2A.
Existing review authorization is not a substitute for explicit academic
permission. Existing selected decisions and historical records unchanged.

Qualification will be batched with B2B instead of asking the teacher to
repeat B1 or run a small intermediate checkout. Mocked orchestration tests
are not native installed qualification. Preserve the approved guarded Lab
contract. No CI, physical acquisition, new release or Surface changes.
