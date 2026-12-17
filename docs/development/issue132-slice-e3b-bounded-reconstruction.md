# #132 E3B — bounded fresh authorized reconstruction

The E3A negative witness cannot certify current use. E3B adds a separate
read-only reconstruction service. It requires an independently reviewed
current bounded candidate inventory, explicit purpose/student scope and
deployment diagnostics/authorizer. Historical result references are never
used to discover or authorize a cache scope. A changed candidate set
(including omitted, added or duplicate source) is stale before cache access.
No widening or retry follows denial.

For the unchanged set, load the canonical current policy and scale, then
reauthorize each distinct publication/cache key through the existing
`load_authorized_projection_snapshot` path, at most once per call. Require
both authorization decisions, reusable current publication, exact scope and
digest. Verify each explicitly supplied mapping against its current selector.
Rebuild #33 inputs through the existing native/eligibility/attempt/association/
mapping resolver and compare against the immutable #34 snapshot using the
existing pure freshness function. No new storage, write, calculation or
historical reinterpretation. Failure/unavailable authority yields stale.

This is a bounded proof, not a comprehensive inventory-discovery service.
The caller must independently enumerate the current reviewed candidate
scope; reusing the old list alone is insufficient. The result is not a
durable authorization token. E3C must connect this service to real authorized
current-inventory acquisition and repeat verification at consequential
preview, confirmation and persistence/selection boundaries. Existing
metadata-only attention must not invent deployment authorization. Saved
Grade/report consumers and E5 legacy/activation remain gated. No claim that
all paths now use positive currentness. Tests use mock loaders and have not
been executed. Consolidate safe Ruff and source/native qualification.
