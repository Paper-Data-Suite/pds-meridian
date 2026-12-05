# Meridian #133 A3 — native Core/ScoreForm Report 9 integration witness

**Branch:** `133-report9-failure-diagnosis`
**Published main base:** `082dab1e6fa2958aaf901cf5d58d748d8051cd8b` (Meridian v0.4.3)
**Gate:** source candidate, local qualification **not yet run**.

## Native integration scope

`tests/test_issue133_a3_native_scoreform_report9.py` deliberately reuses
two *already qualified* public-contract fixtures rather than inventing a new
publication mechanism.

1. `tests/test_issue126_slicei1_native_scoreform_29x6.py` constructs an
   authentic **ScoreForm v0.13.0 native academic-result manifest**, with 29
   synthetic students and 31 actual native attempts (one student has a
   teacher-reviewed 0/6 scan correction represented as 6/6 Attempt 2; a
   different student has two retake observations). It calls public Core
   registration, manifest publication, and academic-catalog services.
2. `scripts/installed_benchmark_helpers.py` creates and **selects** an
   actual Core class metadata/calendar and Meridian Grade Item, included
   period membership and four-level proficiency scale. All writes are inside
   a pytest-owned `tmp_path` synthetic workspace.
3. A real in-memory `TeacherLocalPublicationAuthorizer` grants only
   `project_evidence` / `read_projection_cache`, exact synthetic class,
   ScoreForm producer and exact publication ID, with purpose
   `teacher_reporting`. This is an explicit purpose-scoped test grant;
   no broad permission or actual classroom data.
4. `default_diagnostics_dependencies` discovers the installed Core
   publisher profile and Meridian's actual ScoreForm adapter. The **real**
   `LiveReportMenuExecutor.build/revalidate` calls the unmodified current
   Report 9 builder. No monkeypatch is used in this new test.
5. The test verifies expected/tested/valid 29, 27 reported native 5/6
   scores where two students retain ambiguous native multiple attempts,
   authorized publication references, **no ReportingSnapshot prerequisite**,
   a stable preview digest, and no file mutations after setup. Denying
   `teacher_reporting` must fail closed without changing files or leaking
   the synthetic workspace path.

**Caveat:** The fixture deliberately contains TWO multi-attempt students,
unlike A2's one corrected student. #134 remains responsible for exact
current #30/#31 attempt-selected item statistics; do not treat the native
score omissions as a generation failure or silently select latest/highest.

## Two distinct acceptance levels

### A3 source-level public-integration test

Run pytest on this new test, `tests/test_issue126_slicei1_native_scoreform_29x6.py`
and the A1/A2 regression matrix with Core, ScoreForm and Meridian imports
available; use Ruff lint/format and strict mypy for production changes.
This still may import Meridian source from the checkout. Call it **source
public-integration qualification**, not an official installed release.

### A3 isolated official-wheel qualification (next gate)

Run the same tests in **two separate disposable wheel-only environments**,
with the same synthetic public publication fixture staged outside the source
repository:

- Historical baseline: actual released Meridian v0.4.3 wheel SHA-256
  `4ce73b90202e626f7772b77bdad7a63c1ba1b27709d51d2bebb41b0aaf9f2fed`.
- Unreleased comparison: separately built, individually hashed wheel from
  the exact accepted `133-report9-failure-diagnosis` candidate, **not**
  mislabeled as an official published Meridian release.
- Both: released Core v0.6.7 wheel SHA-256
  `f2e6cc3ce38683a9eb574782a6f61369be0f237ed4d19dd3e6a3fd55596dd0dd`
  and ScoreForm v0.13.0 wheel SHA-256
  `4a4d158fda6e899f1835f3312ca8291622e2b1c7da219b349adf5e88b9b7c9b7`.
- Copy only the necessary fixture/test helper files into a *new* synthetic
  staging location, never execute pytest from a directory containing
  checked-out `meridian/`, and set
  `PDS_REQUIRE_INSTALLED_WHEEL_ORIGINS=1` so the tests refuse
  source-shadowed or wrong-version installations.
- Quarantine HOME, USERPROFILE, APPDATA, LOCALAPPDATA and TEMP/TMP to an
  isolated disposable location. Any report files are written only to
  pytest-owned synthetic tmp paths. Verify all three pinned distributions,
  `pip check`, no source-tree change, and no real workspace discovery.
- Record baseline and candidate results **separately**. Passing the
  published v0.4.3 baseline on the synthetic fixture does not prove the
  original classroom configuration was valid. The current A1 diagnostic
  changes are only in the unreleased comparison wheel.

## Issue closure

An installed replay with public Core/ScoreForm/Meridian contracts provides
stronger integration evidence, but the original real Report 9 failure
still needs an exact reproducible blocker or a justified root-cause
disposition. Do not mark the bug fixed solely because this synthetic
scenario succeeds. Physical paper/real district work is not required
for this read-only synthetic gate.
