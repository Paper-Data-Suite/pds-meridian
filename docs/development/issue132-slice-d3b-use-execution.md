# #132 D3B — exact canonical preparation and restart boundary

D3A binds exact mixed-scope candidates to the existing #125 plan. D3B
adds a pre-Apply adapter: reproduce the confirmed batch, refresh exact
authority, repeat the chosen item's D2 preview with the original decision
time, load the exact #122 context, and invoke existing action preparation.
The candidate digest and previous selected digest must match, not merely
the previous revision number. The returned action is checked against the
reviewed plan, policy, source, period, actor and target. No new writer.

The canonical D2 interlock still rejects explicit-use action preparation,
write and selection. #125 recovery also refuses explicit-use resume until
the consuming paths enforce the policies. Progress link reads validate
candidate and previous-pointer digests; explicit-use links require a
reviewed candidate hash. Legacy plan/receipt/link schemas and digests remain
unchanged. Cancellation performs no recovery I/O.

This adapter deliberately refuses a stale whole-batch confirmation after
any earlier selection changes. It is not a multi-item executor; no automatic
replay or resume of unstarted items. Before E enables explicit-use writes,
complete fresh per-item action revalidation after each earlier independent
write, including canonical authority at write/select and restart, and
verify real transaction fault cases. Do not remove interlocks independently.
The existing #125/#122 legacy paths remain available. No menu Apply yet.

Seven source tests authored, including real #122 preparation interlock with
mocked upstream reads, exact target binding, drift and zero-I/O recovery
refusal/cancellation. No native transaction success or runtime performance
claim. Consolidated D3 source gate uses 55 accepted B/C/D1/D2 regressions
plus 9 D3A and 7 D3B; safe Ruff first. No production files, installation,
hosted CI or release.
