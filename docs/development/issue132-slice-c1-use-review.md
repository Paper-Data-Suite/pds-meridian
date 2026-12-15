# #132 C1 — Prospective assessment-use review model

B2-R1 accepted: 295328fc33ed80066ea24eb78edc62262a299d4e, tree
a1be5ed7e5c442cc8612cf60625ec79c833d977e; owner run
labrun-8b19b5eb902f2210, 28/28 source tests and Ruff PASS, guarded Lab
custody and checkout PASS. Full static/build/installed gates remain open.

C1 adds a pure teacher-facing assessment summary and prospective scope
preview over the verified #125 review and native inventory. Reuses B1
scope ceilings and B2B native candidate classification. Verifies exact
source, roster rows, registration, Grade Item digest, membership and period
basis. One bounded inventory pass; no per-student authorization reload loop.
No candidate selection, canonical authoring or activation. Prior decisions
are counted separately and never silently replaced; unverified/shared/ambiguous
rows and non-score metadata remain outside the new candidate count.
The scope labels describe proposed grading use, not a new publication grant.

C1 is not yet wired into the existing menu. C2 must obtain all reader
observations from exact current authorized projection and canonical readers,
provide a clear review/choice and cancellation journey with ordinary
teacher labels, then pass an explicit reviewed proposal to D. Do not
expose an Apply action until canonical action/recovery understands policy
scope, including change of policy while the old disposition is identical.
Existing #125 treats matching disposition as unchanged; D must explicitly
handle policy replacement rather than silently using that shortcut.
Preserve individual exceptions, no second pointer, no new grade writes.
No automatic legacy compatibility. Final native consumer qualification
and #127/#131 dependencies still separate. Source tests authored; consolidate
with C2 rather than request another intermediate operator exercise.
No production workspace access, new CI, installation, or release.
