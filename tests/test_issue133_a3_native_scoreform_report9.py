"""#133 A3: actual Core/ScoreForm publication drives Meridian's current Report 9.

Reuse #126's synthetic 29-student native ScoreForm manifestation and #117's
public Core/Meridian Grade Item setup. Installed-wheel admission is a separate
isolated-environment gate; ordinary pytest may import the source checkout.
"""

from __future__ import annotations

import hashlib
import importlib
import os
import sysconfig
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pytest
from test_issue126_slicei1_native_scoreform_29x6 import WORK, _manifest, _publish

from meridian.diagnostics import default_diagnostics_dependencies
from meridian.publication_authorization import (
    PublicationAuthorizationGrant,
    TeacherLocalPublicationAuthorizer,
)
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuExecutionDependencies,
    ReportMenuExecutionError,
)
from meridian.teacher_report import TeacherReportPreview
from scripts.installed_benchmark_helpers import (
    _ITEM as GRADE_ITEM,
)
from scripts.installed_benchmark_helpers import (
    setup_installed_benchmark_records,
)

NOW = datetime(2026, 10, 14, 15, tzinfo=UTC)


def _require_installed_origins_when_requested() -> None:
    """The external wheel harness sets an explicit strict provenance gate."""
    if os.environ.get("PDS_REQUIRE_INSTALLED_WHEEL_ORIGINS") != "1":
        return
    purelib = Path(sysconfig.get_path("purelib")).resolve(strict=True)
    for name in ("meridian", "pds_core", "scoreform"):
        module = importlib.import_module(name)
        path = Path(module.__file__).resolve(strict=True)
        assert path.is_relative_to(purelib), (
            f"{name} must resolve from the isolated wheel environment"
        )
    assert version("pds-core") == "0.6.7"
    assert version("scoreform") == "0.13.0"
    assert version("pds-meridian") == "0.4.3"


def _policy(
    root: Path,
    publication_id: str,
    *,
    reporting: bool = True,
) -> TeacherLocalPublicationAuthorizer:
    purpose_ids = ("teacher_reporting",) if reporting else ("review_evidence",)
    return TeacherLocalPublicationAuthorizer(
        root,
        "synthetic_issue133_policy",
        "1",
        (
            PublicationAuthorizationGrant(
                class_id=WORK.class_id,
                operations=("project_evidence", "read_projection_cache"),
                purpose_ids=purpose_ids,
                producer_module_ids=("scoreform",),
                publication_ids=(publication_id,),
                student_ids=(),
            ),
        ),
    )


def _selection() -> ReportPreparedSelection:
    return ReportPreparedSelection(
        "benchmark_analysis_instructional_response",
        (
            ("class", ReportOption(WORK.class_id, "Synthetic class")),
            ("period", ReportOption("mp1", "Marking Period 1")),
            ("grade_item", ReportOption(GRADE_ITEM, "Synthetic six-question check")),
        ),
    )


def _files(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def native_report9(tmp_path: Path) -> tuple[Path, str]:
    _require_installed_origins_when_requested()
    root = tmp_path / "synthetic_issue133_workspace"
    root.mkdir()
    manifest = _manifest()
    publication_id = _publish(root, manifest)
    setup_installed_benchmark_records(
        root, WORK, "Synthetic Six-Question Correction Check"
    )
    return root, publication_id


def _executor(
    root: Path, publication_id: str, *, reporting: bool = True
) -> LiveReportMenuExecutor:
    diagnostics = default_diagnostics_dependencies(
        workspace_root=root,
        authorizer=_policy(root, publication_id, reporting=reporting),
    )
    assert diagnostics.producer_registry_state == "available"
    return LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: root,
            clock=lambda: NOW,
            diagnostics=diagnostics,
        )
    )


def _metric(preview: TeacherReportPreview, name: str) -> str | None:
    matches = [row for row in preview.rows if row.values[2] == name]
    assert len(matches) == 1
    return matches[0].values[3]


def test_real_native_core_scoreform_report9_generates_without_snapshot_or_proficiency(
    native_report9: tuple[Path, str],
) -> None:
    root, publication_id = native_report9
    executor = _executor(root, publication_id)
    selection = _selection()
    original = _files(root)

    preview = executor.build(selection)
    assert preview.report_kind == "benchmark_analysis_instructional_response"
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "29"
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "Not assessed") == "0"
    assert _metric(preview, "5/6") == "27"
    assert all(
        ref.source_kind != "reporting_snapshot" for ref in preview.source_references
    )
    assert any(ref.source_kind == "publication" for ref in preview.source_references)
    assert executor.build(selection).preview_sha256 == preview.preview_sha256
    executor.revalidate(selection, preview)
    assert _files(root) == original


def test_unapproved_teacher_reporting_cannot_generate_or_modify_report(
    native_report9: tuple[Path, str],
) -> None:
    root, publication_id = native_report9
    executor = _executor(root, publication_id, reporting=False)
    original = _files(root)
    with pytest.raises(ReportMenuExecutionError) as result:
        executor.build(_selection())
    assert "synthetic_issue133_workspace" not in str(result.value)
    assert _files(root) == original


def test_population_review_native_report9(
    native_report9: tuple[Path, str],
) -> None:
    """Reproduce A5 with an immutable publication and a changed Core roster."""
    from io import StringIO

    from pds_core.academic_catalog import rebuild_academic_catalog
    from pds_core.classes import load_class_roster, write_class_roster

    from meridian.benchmark_current_analysis import BenchmarkPopulationReviewRequired
    from meridian.menu_reports import _review_population
    from meridian.report_menu_execution import ReportMenuPopulationReviewRequired
    from meridian.teacher_report_render import render_teacher_report

    root, publication_id = native_report9
    roster = load_class_roster(root, WORK.class_id)
    assert len(roster.students) == 29
    # Only the disposable synthetic roster changes; the publication is retained.
    write_class_roster(
        root, replace(roster, students=roster.students[:-1]), overwrite=True
    )
    rebuild_academic_catalog(root)
    executor = _executor(root, publication_id)
    original = _files(root)

    with pytest.raises(ReportMenuPopulationReviewRequired) as result:
        executor.build(_selection())

    assert type(result.value.__cause__) is BenchmarkPopulationReviewRequired
    review = result.value.review
    assert review.roster_count == 28
    assert review.matched_count == 28
    assert review.unmatched_student_ids == (roster.students[-1].student_id,)
    assert _files(root) == original

    output = StringIO()
    assert (
        _review_population(
            result.value,
            _selection(),
            input_fn=lambda _: "b",
            output=output,
            clear_fn=lambda: None,
        )
        is None
    )
    assert review.unmatched_student_ids[0] in output.getvalue()
    assert _files(root) == original
    approved = _review_population(
        result.value,
        _selection(),
        input_fn=lambda _: "1",
        output=output,
        clear_fn=lambda: None,
    )
    assert approved is not None
    assert approved.population_review_sha256 == review.basis_sha256
    preview = executor.build(approved)
    assert _metric(preview, "Students on roster") == "28"
    assert _metric(preview, "Students tested") == "28"
    assert _metric(preview, "5/6") == "26"
    assert _metric(preview, "Published students outside roster (excluded)") == "1"
    assert _metric(preview, "Published students on roster") == "28"
    assert _metric(preview, "Reporting population") == "Current class roster"
    item_rows = [row for row in preview.rows if row.values[2] == "Difficult item"]
    assert item_rows
    assert all("valid_item_responses=26;" in (row.values[4] or "") for row in item_rows)
    executor.revalidate(approved, preview)
    assert _files(root) == original

    # Existing producer authorization is still mandatory after review.
    denied = _executor(root, publication_id, reporting=False)
    with pytest.raises(ReportMenuExecutionError):
        denied.build(approved)
    assert _files(root) == original

    for format_name in ("markdown", "csv", "tsv", "json"):
        rendered = render_teacher_report(preview, format_name)
        assert b"Current class roster" in rendered
        assert roster.students[-1].student_id.encode() not in rendered

    # Same count, different membership must not reuse a reviewed exclusion.
    write_class_roster(
        root, replace(roster, students=roster.students[1:]), overwrite=True
    )
    rebuild_academic_catalog(root)
    changed = _files(root)
    with pytest.raises(ReportMenuExecutionError):
        executor.build(approved)
    with pytest.raises(ReportMenuExecutionError):
        executor.revalidate(approved, preview)
    assert _files(root) == changed


def test_native_report9_unapproved_roster_discrepancy_blocks_both_compositions(
    native_report9: tuple[Path, str],
) -> None:
    """The same real publication/roster mismatch blocks without review."""
    from pds_core.academic_catalog import rebuild_academic_catalog
    from pds_core.classes import load_class_roster, write_class_roster

    from meridian.benchmark_current_analysis import CurrentBenchmarkUnavailableError

    root, publication_id = native_report9
    roster = load_class_roster(root, WORK.class_id)
    write_class_roster(
        root, replace(roster, students=roster.students[:-1]), overwrite=True
    )
    rebuild_academic_catalog(root)
    original = _files(root)
    with pytest.raises(ReportMenuExecutionError) as caught:
        _executor(root, publication_id).build(_selection())
    cause = caught.value.__cause__
    assert isinstance(cause, CurrentBenchmarkUnavailableError)
    assert str(cause) == (
        "Published evidence names a student absent from the Core roster."
    )
    assert _files(root) == original


def test_population_review_all_published_students_excluded(
    native_report9: tuple[Path, str],
) -> None:
    """A new roster member is not assigned zero or historical evidence."""
    from pds_core.academic_catalog import rebuild_academic_catalog
    from pds_core.classes import write_class_roster
    from pds_core.rosters import create_roster

    from meridian.report_menu_execution import ReportMenuPopulationReviewRequired

    root, publication_id = native_report9
    roster = create_roster(
        WORK.class_id,
        (
            {
                "student_id": "new_synthetic_student",
                "first_name": "Synthetic",
                "last_name": "New",
                "period": "1",
            },
        ),
    )
    write_class_roster(root, roster, overwrite=True)
    rebuild_academic_catalog(root)
    original = _files(root)
    executor = _executor(root, publication_id)
    with pytest.raises(ReportMenuPopulationReviewRequired) as caught:
        executor.build(_selection())
    review = caught.value.review
    assert review.roster_count == 1
    assert review.matched_count == 0
    assert len(review.unmatched_student_ids) == 29
    approved = replace(_selection(), population_review_sha256=review.basis_sha256)
    preview = executor.build(approved)
    assert _metric(preview, "Students on roster") == "1"
    assert _metric(preview, "Students tested") == "0"
    assert _metric(preview, "Students with a valid result") == "0"
    assert _metric(preview, "Not assessed") == "1"
    assert _metric(preview, "Published students outside roster (excluded)") == "29"
    assert not any(row.values[2] == "Difficult item" for row in preview.rows)
    assert not any(row.values[1] == "Native score distribution" for row in preview.rows)
    executor.revalidate(approved, preview)
    assert _files(root) == original


def test_native_only_no_scale_report(tmp_path: Path) -> None:
    """Native publication, no proficiency configuration or selected results."""
    from meridian.teacher_report_render import render_teacher_report

    _require_installed_origins_when_requested()
    root = tmp_path / "synthetic_no_scale"
    root.mkdir()
    publication_id = _publish(root, _manifest())
    setup_installed_benchmark_records(
        root, WORK, "Synthetic Native Only", configure_scale=False
    )
    original = _files(root)
    executor = _executor(root, publication_id)
    preview = executor.build(_selection())
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert _metric(preview, "Students tested") == "29"
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "5/6") == "27"
    assert not any(
        ref.source_kind == "proficiency_scale" for ref in preview.source_references
    )
    assert any(row.values[2] == "Difficult item" for row in preview.rows)
    for format_name in ("markdown", "csv", "tsv", "json"):
        rendered = render_teacher_report(preview, format_name)
        assert b"Proficiency analysis" in rendered
        assert b"Not available" in rendered
    executor.revalidate(_selection(), preview)
    assert _files(root) == original


def test_population_review_without_scale_matches_a9(tmp_path: Path) -> None:
    """Real native history, one departure, one new student, no scale."""
    from pds_core.academic_catalog import rebuild_academic_catalog
    from pds_core.classes import load_class_roster, write_class_roster

    from meridian.benchmark_plan_authoring import (
        BenchmarkTeacherAnnotations,
        compose_teacher_benchmark_plan,
    )
    from meridian.report_menu_execution import ReportMenuPopulationReviewRequired

    _require_installed_origins_when_requested()
    root = tmp_path / "synthetic_population_no_scale"
    root.mkdir()
    publication_id = _publish(root, _manifest())
    setup_installed_benchmark_records(
        root, WORK, "Synthetic A9", configure_scale=False
    )
    roster = load_class_roster(root, WORK.class_id)
    departed = roster.students[-1]
    new_student = replace(
        departed, student_id="new_synthetic_student", last_name="New"
    )
    updated = replace(roster, students=(*roster.students[:-1], new_student))
    write_class_roster(root, updated, overwrite=True)
    rebuild_academic_catalog(root)
    original = _files(root)
    executor = _executor(root, publication_id)

    with pytest.raises(ReportMenuPopulationReviewRequired) as caught:
        executor.build(_selection())
    review = caught.value.review
    assert review.roster_count == 29
    assert review.matched_count == 28
    assert review.unmatched_student_ids == (departed.student_id,)
    prepared = replace(_selection(), population_review_sha256=review.basis_sha256)

    preview = executor.build(prepared)
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert _metric(preview, "Reporting population") == "Current class roster"
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "28"
    assert _metric(preview, "Students with a valid result") == "28"
    assert _metric(preview, "Not assessed") == "1"
    assert _metric(preview, "Published students outside roster (excluded)") == "1"
    assert _metric(preview, "5/6") == "26"
    executor.revalidate(prepared, preview)

    # Teacher planning can preserve native-only data without inventing levels.
    drafted = compose_teacher_benchmark_plan(
        preview,
        BenchmarkTeacherAnnotations(interpretation="Synthetic review"),
        roster_student_ids=tuple(student.student_id for student in updated.students),
    )
    assert _metric(drafted, "Proficiency analysis") == "Not available"
    assert _metric(drafted, "Published students outside roster (excluded)") == "1"
    assert drafted.source_references == preview.source_references
    assert _files(root) == original
