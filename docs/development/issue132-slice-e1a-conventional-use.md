# #132 E1A — Conventional Grade consumer admission

D3 source baseline accepted at 89e1cc68f41f001fde91235c136f40f26a7860fd, run
labrun-c5c8ac73f0825a4d: 71/71 tests, safe Ruff and Lab custody PASS.

Both conventional and hybrid-conventional assembly use the same
_assemble_policy_item and _assemble_available_work boundaries. Resolve
current Core work registration against exact included membership BEFORE
interpreting missing/unavailable/no supplied evidence. Diagnostic, practice,
feedback-only and reporting-only work becomes not_applicable (the existing
Grade policy contract permits only exclude for this state, never zero).
Unverified, changed or inactive registration is unresolved, not missing.
Non-grade-only signals cannot mask genuinely missing grade-bearing work on
a mixed-work Grade Item. Historical immutable records are untouched.

On available evidence, reject a publication whose bound registration differs
from the current membership registration. At the existing operative-source
boundary, explicit teacher_use_ policies must pass B1 and B2B with the exact
canonical selected decision, current Grade Item, membership, registration,
source state, native result, and supplied authorization scope. Incompatible
point evidence is removed before #30/#31 intersection and point accumulation.
When all point rows are explicitly outside conventional scope, do not demand
a conventional attempt decision or turn metadata into a missing/zero result.
Compatible sources still require existing attempt/reassessment resolution.

E1A is a restriction on the existing authorized-snapshot API, not a fresh
access grant. Legacy policies outside the reserved teacher_use_ namespace
still follow existing operative semantics for exact compatible registration;
verified prior-use compatibility, full fresh authorization, mixed-scope
attempt edge cases, registration drift across saved result freshness, and
native cross-producer qualification remain open. Explicit-use activation
remains interlocked. Do not treat this as complete E1 or enable writes.
No changes to point mathematics, persisted schemas, Grade policy zero
semantics, or historical result snapshots.

Eight additional source tests authored (including 0/6 and 6/6 exclusions,
missing-as-zero policy consequence, mixed-work state, explicit scope and
legacy compatible case). Existing missing/unavailable unit fixtures now
supply a fictional current registration. Tests not yet executed; consolidate
E1/E2 source qualification and later legacy/full suite. No classroom data,
hosted CI, installation, build, or release.
