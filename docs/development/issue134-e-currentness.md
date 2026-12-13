# #134 E — live currentness and planner persistence

Parent: 21cf2eabbd903960130ae6b98326d83e2f9c8ca7. D2 accepted: 139 passed, no skips.

Bind the exact canonical publication/registration/series state, projection
adapter and reader contract, reporting authorization purpose/scope/policy and
current membership to the aggregate publication witness even when no
current-roster subject is observed. Reuse the immutable projection identity
serialization/key computation without writing any cache or fabricating a
review snapshot. Bind the exact reporting workspace, class, year, period,
calendar revision, Grade Item and roster digest to a separate source reference.
A moved workspace requires fresh report authority; previous saved reports
remain immutable. Current report generation already builds twice and compares
preview digests. Revalidation now requires a benchmark preview and independently
reobserves the report before the final selection witness, detecting in-flight
changes even if counts remain equal. These are read-only optimistic checks,
not a cross-module transactional lock. No academic writers or new dependencies.

The two empty-inventory source-seam tests explicitly stub the admission
boundary; real native publication and planner tests qualify that authority
separately. Exact currentness is a precondition of the existing teacher menu
save and restoration paths. No change to stored plan formats or teacher notes.
