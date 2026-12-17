# #132 E3C1 — canonical storage negative-use guard

E3A's read-only metadata witness now guards direct #34 new result writes
and changed result selections under the existing family lock. The #35
writer and changed selector similarly verify each relevant exact upstream
#34 revision/reference and its academic-use metadata. The #35 guard skips
missing results and out-of-period entries. No new current pointer is
published on detected drift. Exact historical reads and existing immutable
byte replay remain unchanged; an already identical pointer is a no-op,
not a fresh certification. Existing CAS and recovery callbacks remain.

This is a negative safety guard, not a positive authorization proof.
An old snapshot is not a deployment authorization grant. The E3B service
must still be wired into independently reviewed authorized inventory
acquisition and operational revalidation. In particular, ordinary #34
commit currently rebuilds using previously supplied authorized bindings,
and ordinary selection has no fresh access callback unless restart recovery
provides one. Do not lift the D interlock. Cross-family concurrency remains
subject to existing optimistic checks; a family lock is not a global
transaction lock. No automatic Grade/proficiency recalculation.

Eight mock-based source tests added for direct guard/selector behavior.
Full historical fixture compatibility, integration execution, Ruff,
format, typing and installed qualification remain outstanding.
