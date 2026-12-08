# #134 D2b — producer-native observation boundaries

Parent: b17a1230b517df2d634326a7b763fc8ba3d29250. Combined D2a/D2b qualification.

Quillan review state, overall standard ratings, review-unit ratings, unrated
states, applicability and evidence-presence flags remain native observation
records. They are not ScoreForm points, question responses, selected academic
proficiency, or ordinal averages. Native scaled values are separated by exact
immutable scale identity including all levels, version and lineage. Scope
includes native result kind, target kind, standard, review-unit sequence and
Concord activity, criterion, session and scoring-scale reference. Individual
student IDs and per-submission unit IDs are not emitted in aggregate labels.
Review-unit frequencies are record counts, not a count of independent students.

Concord native Score current-state metadata must explicitly be current for
individual descriptive admission; historical or unverified Score records
remain observed, but not admitted or counted as current valid scores. Shared
or unassigned Score records appear only in aggregate observed coverage,
separated into current and historical/unverified; no attribution to students,
no disclosure of group score values, and no inferred academic inclusion.
A native non-score state is reported explicitly, never converted to zero.

The existing global native-score coverage describes point totals only.
Separate native observation coverage gives observed/admitted records and
distinct associated roster students within each family; multiple families
may overlap in students. No new persistence or academic writers.
