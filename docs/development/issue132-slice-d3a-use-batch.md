# #132 D3A — exact mixed-scope batch confirmation

D1/D2 accepted at 3af6a351e907271e6b8c7c944af9bb47006791f3, run labrun-accb3b3e45108136:
55/55 source tests, safe Ruff and guarded Lab custody PASS.

D3A binds explicit per-item choices to D2 canonical candidate previews,
rejects duplicate or blocked choices, and partitions the exact subset by
selected policy scope. No automatic narrowing of BOTH. Existing #125 plans
carry the same actor, roster/source and pointer witnesses, with an optional
reviewed candidate digest per item. Legacy plan digests retain the original
formula when the optional field is absent. New plan digests bind the reviewed
candidate SHA-256; progress link read/seal checks enforce that digest.
A single in-memory envelope binds ordered subplans and requested student
scope. Cancellation has zero I/O. Confirmation requires exact reproduction
of candidate previews with original decision time and fresh authority.
No new persistent record, receipt or eligibility schema.

The old executor explicitly refuses new use-specific plans before writes.
It cannot reproduce the new policy transition or candidate decision time.
D2's canonical storage/selection/restart interlock remains active.

D3B must bind confirmed previews to #122 action preparation and #125
execution/recovery, with immediate per-item authority refresh and no replay
of uncertain actions. Normal activation remains gated on E consumer
enforcement. Legacy use compatibility, reader/consumer integration and
installed native qualification remain open. Per-item D2 reload costs need
measurement. Nine source tests authored, not executed; consolidate with
D3B rather than require another intermediate operator run. No production
workspace access, CI, builds, installs, or releases.
