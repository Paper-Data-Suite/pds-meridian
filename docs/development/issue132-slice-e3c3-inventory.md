# #132 E3C3 — independent selected association coverage

E3B now checks the canonical selected #33 association inventory in addition
to re-resolving the supplied source set. Correct the existing class-scoped
identity scan: validate each revision-1 identity and actual Grade Item
storage key, then filter by requested Grade Item, rather than treating
valid other Grade Items as corruption.

For the selected Standard, any additional currently associated source must
be reviewed if it belongs to the target student or if subject identity
cannot be verified within already freshly authorized scope. Verified other
students/shared nonstudent observations, noncurrent publications and exact
current non-grade registrations do not introduce a new grade contributor.
No additional cache is opened for discovery, no authorization purpose or
student scope is widened, and no private source identity is returned to
the teacher on failure. Canonical #33 resolution still determines actual
eligibility; the coverage check is deliberately conservative.

Also require an active Grade Item in the E3A witness. Nine new focused
mock tests, packaging checks updated. Tests not run. A current association
in a separate cache not already in the reviewed scope can require review
even if it ultimately belongs to a different student. This is a known
conservative limitation; no automatic broadening. This is selected
association coverage, not discovery of every published producer row.

Standalone historical and #35 positive authorization still need explicit
authorized scope and integration; no claim of completion. Legacy direct
callers remain guarded by E3C1 only. D activation remains interlocked.
