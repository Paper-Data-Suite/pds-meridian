# #134 D2a — separate native point and question families

Parent: b343292d9198aa476874f452501ac0a7c3c248fc (D1 accepted, 97 tests).
Remove C's temporary mixed-publication withholding for point and question
statistics. Each publication's admitted facts go through the existing item
observer independently; when multiple question-bearing sources exist,
display labels distinguish module, work and source ordinal. No merging
question counts by bare work/target ID across publication boundaries.
Point families are separated by publication and native possible-point text.
The represented count in the global participation summary is the union of
students with exactly one admitted total per publication; each separate family
has its own observed/represented count and distribution, with explicitly
overlapping populations across families. Preserve single-family score and
question display contracts. No native-scale averaging or point normalization.
D2b supplies producer-specific scaled-score and non-score reporting. Source
ordinals are display labels, not persistence keys; exact publication witness
remains in the source references. Scope is current authorized observations.
