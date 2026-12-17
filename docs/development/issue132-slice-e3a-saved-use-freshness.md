# #132 E3A — negative current-use witness

This is the first bounded implementation step, not a complete E3 solution.
A #34 result embeds exact #33 inputs. Its saved source, membership and
eligibility references do not confer authorization to reload evidence.

The read-only helper checks previously operative entries against current
Grade Item purpose/revision, canonical publication and registration metadata,
membership and selected eligibility digest, and reserved explicit Standards
policy scope. Unknown explicit versions and unavailable metadata are stale.
Canonical publication metadata is memoized only within one call. It never
opens producer evidence or projection cache contents.

New bounded #35 calculation assembly refuses a #34 result when that witness
detects change. Selected #35 freshness marks changed inputs when a matching
#34 selector still has a changed use basis; existing Standards/hybrid Grade
assembly propagates that stale status. Exact historical revision loads are
unchanged. No recalculation, pointer changes or producer writes occur.

A negative result (no detected drift) is NOT proof of authorized current
evidence. E3B must reconstruct the current bounded authorized candidate
inventory, including formerly excluded/new sources, attempt/association/
mapping and policy/scale drift, with fresh permission checks. Metadata-only
attention cannot silently acquire access to protected evidence. Direct storage
selection/write paths and saved conventional/hybrid Grade/report freshness
still require audit and enforcement. Existing legacy compatibility is not a
new grant; E5 remains required. D activation stays interlocked.

Eleven source-only tests authored for the witness. Existing integration tests
must be checked against the strengthened metadata prerequisite. No execution,
full formatting, lint, typing, installed or native qualification asserted.
Consolidate source qualification with the next E3 work; synthetic only.
