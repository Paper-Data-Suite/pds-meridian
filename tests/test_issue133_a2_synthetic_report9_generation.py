"""#133 A2: synthetic 29 x 6 ScoreForm Report 9 generation, not real student data.

Exercise the actual current-report builder and item observer with deliberately
synthetic authoritative-source seams. This is not a live ScoreForm installation
or proof of the cause of the historical classroom failure.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from typing import cast

import pytest
from pds_core.academic_periods import AcademicPeriodRef
from pds_core.routing_models import ModuleWorkRef

import meridian.benchmark_current_analysis as current
from meridian.benchmark_current_analysis import (
    CurrentBenchmarkUnavailableError,
    build_current_benchmark_analysis,
)
from meridian.diagnostics import DiagnosticsDependencies
from meridian.evidence import EvidenceItem, NativePointValue, NativeScalarValue
from meridian.proficiency_mapping import ProficiencyScaleReference
from meridian.report_guided_selection import ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuBenchmarkPrerequisiteError,
    ReportMenuExecutionDependencies,
    _benchmark_item_observations,
)
from meridian.teacher_report import TeacherReportPreview

NOW = datetime(2026, 10, 14, 15, tzinfo=UTC)
PERIOD = AcademicPeriodRef("2026-2027", "mp1")
WORK = ModuleWorkRef("scoreform", "class_1", "assessment_1")
STANDARDS = ("RL.TS.11-12.4", "L.VI.11-12.4.D")
TITLE = "Scene, Summary, and Pacing Check"


def _synthetic_attempt(
    student_id: str, attempt_id: str, *, correct: bool
) -> tuple[EvidenceItem, ...]:
    rows: list[EvidenceItem] = []
    for number in range(1, 7):
        question_id = f"q{number}"
        rows.append(
            cast(
                EvidenceItem,
                NS(
                    item_id=f"{student_id}_{attempt_id}_{question_id}",
                    subject=NS(student_id=student_id),
                    provenance=NS(work=WORK),
                    target=NS(
                        target_kind="question",
                        target_id=question_id,
                        parent_target=NS(target_kind="attempt", target_id=attempt_id),
                        standard_ids=(STANDARDS[(number - 1) // 3],),
                    ),
                    result_kind="question_correctness",
                    value=NativeScalarValue(correct),
                ),
            )
        )
    rows.append(
        cast(
            EvidenceItem,
            NS(
                item_id=f"{student_id}_{attempt_id}_total",
                subject=NS(student_id=student_id),
                provenance=NS(work=WORK),
                target=NS(
                    target_kind="attempt",
                    target_id=attempt_id,
                    parent_target=None,
                    standard_ids=(),
                ),
                result_kind="attempt_points",
                value=NativePointValue(6 if correct else 0, 6),
            ),
        )
    )
    return tuple(rows)


def _assessment_rows() -> tuple[EvidenceItem, ...]:
    """28 unambiguous 6/6 students; last has 0/6 then corrected 6/6."""
    rows: list[EvidenceItem] = []
    for index in range(1, 30):
        student_id = f"synthetic_{index:02d}"
        if index == 29:
            rows.extend(_synthetic_attempt(student_id, "attempt_1", correct=False))
            rows.extend(_synthetic_attempt(student_id, "attempt_2", correct=True))
        else:
            rows.extend(_synthetic_attempt(student_id, "attempt_1", correct=True))
    return tuple(rows)


def _install_authorized_source_seams(
    monkeypatch: pytest.MonkeyPatch,
    *,
    membership: bool = True,
    publication: bool = True,
    source_revision: int = 1,
    scale_count: int = 1,
) -> tuple[DiagnosticsDependencies, list[str]]:
    """Isolate real Report 9 analysis from Core/ScoreForm storage and I/O."""
    calls: list[str] = []
    roster = NS(
        students=tuple(
            NS(
                student_id=f"synthetic_{index:02d}",
                first_name="Synthetic",
                last_name=f"{index:02d}",
            )
            for index in range(1, 30)
        )
    )
    grade_item = NS(
        revision=NS(grade_item_revision=1, title=TITLE, status="active"),
        revision_sha256="a" * 64,
    )
    selected = NS(
        decision=NS(
            academic_period=NS(period=PERIOD, calendar_revision=1),
            work_reference=NS(work=WORK, registration_revision=1),
            membership_revision=1,
        ),
        decision_sha256="b" * 64,
    )
    candidate = NS(
        catalog_publication=NS(work=WORK),
        publication_id="pub_11111111111111111111111111111111",
    )
    prepared = NS(
        canonical_context=NS(
            referenced_registration=NS(registration_revision=source_revision),
            publication=NS(
                publication_id=candidate.publication_id,
                manifest_digest="d" * 64,
            ),
        ),
        projection_request=object(),
        producer_profile=object(),
    )
    scale = NS(
        scale=NS(
            scale_id="scale_1",
            scale_revision=1,
            levels=tuple(
                NS(level_id=level)
                for level in ("developing", "approaching", "meeting", "exceeding")
            ),
        ),
        scale_sha256="c" * 64,
    )

    monkeypatch.setattr(
        current, "load_current_grade_item_revision", lambda *_: grade_item
    )
    monkeypatch.setattr(
        current,
        "list_selected_included_grade_item_memberships",
        lambda *_: (selected,) if membership else (),
    )
    monkeypatch.setattr(current, "load_class_roster", lambda *_: roster)
    monkeypatch.setattr(
        current, "load_current_standard_proficiency_result", lambda *_: None
    )
    monkeypatch.setattr(
        current,
        "list_proficiency_scale_ids",
        lambda *_: tuple(f"scale_{n}" for n in range(1, scale_count + 1)),
    )
    monkeypatch.setattr(current, "load_current_proficiency_scale", lambda *_: scale)

    def discover(_root: Path, _request: object) -> object:
        calls.append("discover")
        return NS(candidates=(candidate,) if publication else ())

    def authorize(_root: Path, _candidate: object, **kwargs: object) -> object:
        assert kwargs["authorization_purpose_id"] == "teacher_reporting"
        assert kwargs["requested_student_ids"] == ()
        calls.append("authorize")
        return prepared

    def invoke(*_args: object, **_kwargs: object) -> object:
        calls.append("invoke")
        return NS(items=_assessment_rows())

    monkeypatch.setattr(current, "discover_publication_candidates", discover)
    monkeypatch.setattr(current, "prepare_publication_invocation", authorize)

    def admit(_root, _grade, _prepared, inventory, _diagnostics, roster_ids):
        # Synthetic source seams have no canonical decisions. Do not substitute
        # this fake authority for the real native #134 executor qualification.
        by_student = {}
        for item in inventory.items:
            student_id = item.subject.student_id
            if student_id in roster_ids:
                by_student.setdefault(student_id, []).append(item)
        admitted = {
            student_id: tuple(items)
            for student_id, items in by_student.items()
            if sum(item.result_kind == "attempt_points" for item in items) == 1
        }
        return current.BenchmarkPublicationAdmission(admitted, "e" * 64, ())

    monkeypatch.setattr(current, "_admit_publication", admit)
    diagnostics = cast(
        DiagnosticsDependencies,
        NS(
            authorizer=object(),
            producer_registry_state="available",
            producer_registry=object(),
            adapter_registry=NS(invoke=invoke),
            distribution_version_resolver=lambda _: "0.13.0",
        ),
    )
    return diagnostics, calls


def _build(
    root: Path, diagnostics: DiagnosticsDependencies | None
) -> TeacherReportPreview:
    return build_current_benchmark_analysis(
        root,
        class_id="class_1",
        grade_item_id="grade_1",
        target_period=PERIOD,
        calendar_revision=1,
        generated_at=NOW,
        diagnostics=diagnostics,
        item_observer=_benchmark_item_observations,
    )


def _metric(report: TeacherReportPreview, metric: str) -> str | None:
    rows = [row for row in report.rows if row.values[2] == metric]
    assert len(rows) == 1, f"Expected exactly one row for {metric}"
    return rows[0].values[3]


def test_29_student_correction_still_generates_current_native_preview(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    diagnostics, calls = _install_authorized_source_seams(monkeypatch)
    preview = _build(tmp_path, diagnostics)

    assert preview.report_kind == "benchmark_analysis_instructional_response"
    assert preview.title == "Benchmark Analysis & Instructional Response Planner"
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "29"
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "Not assessed") == "0"
    assert _metric(preview, "6/6") == "28"  # 29th has unresolved native attempts
    assert any(ref.source_kind == "publication" for ref in preview.source_references)
    assert not any(
        ref.source_kind == "reporting_snapshot" for ref in preview.source_references
    )
    assert calls == ["discover", "authorize", "invoke"]
    # No individual proficiency result, ReportingSnapshot, cached projection,
    # Grade, or write is necessary for this *synthetic* current-source preview.
    assert list(tmp_path.iterdir()) == []


def test_item_observer_exposes_separate_134_statistical_gap() -> None:
    observed: dict[str, tuple[EvidenceItem, ...]] = {}
    for index in range(1, 30):
        student_id = f"synthetic_{index:02d}"
        observed[student_id] = (
            _synthetic_attempt(student_id, "attempt_1", correct=False)
            + _synthetic_attempt(student_id, "attempt_2", correct=True)
            if index == 29
            else _synthetic_attempt(student_id, "attempt_1", correct=True)
        )
    counts = _benchmark_item_observations(observed)
    assert len(counts) == 6
    assert all(row.correct_responses == 28 for row in counts)
    assert all(row.incorrect_responses == 0 for row in counts)
    # Do not choose corrected Attempt 2 without #30/#31 current decisions.


@pytest.mark.parametrize(
    "failure, expected",
    (
        ("no_membership", "Include a published assessment"),
        ("stale_membership", "older work revision"),
    ),
)
def test_exact_precondition_failures_block_without_unrelated_writes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    failure: str,
    expected: str,
) -> None:
    diagnostics, calls = _install_authorized_source_seams(
        monkeypatch,
        membership=failure != "no_membership",
        source_revision=2 if failure == "stale_membership" else 1,
    )
    with pytest.raises(CurrentBenchmarkUnavailableError, match=expected):
        _build(tmp_path, diagnostics)
    if failure == "no_membership":
        assert calls == []  # Never discover a publisher for excluded work.
    if failure == "stale_membership":
        assert calls == ["discover", "authorize"]  # No adapter invocation.
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("scale_count", (0, 2))
def test_native_analysis_without_unique_scale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, scale_count: int
) -> None:
    diagnostics, calls = _install_authorized_source_seams(
        monkeypatch, scale_count=scale_count
    )
    preview = _build(tmp_path, diagnostics)
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert _metric(preview, "Students tested") == "29"
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "6/6") == "28"
    assert not any(
        ref.source_kind == "proficiency_scale" for ref in preview.source_references
    )
    assert not any(row.values[2] == "meeting" for row in preview.rows)
    assert calls == ["discover", "authorize", "invoke"]
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("conflicting", (False, True))
def test_referenced_proficiency_scales_still_require_integrity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, conflicting: bool
) -> None:
    diagnostics, _ = _install_authorized_source_seams(monkeypatch, scale_count=0)

    def selected_result(
        _root: Path,
        _class_id: str,
        _grade_item: str,
        student_id: str,
        standard_id: str,
    ) -> object | None:
        if student_id != "synthetic_01":
            return None
        reference = ProficiencyScaleReference(
            "class_1",
            "scale_2" if conflicting and standard_id == STANDARDS[1] else "scale_1",
            1,
            "d" * 64,
        )
        return NS(
            snapshot=NS(
                target_scale=reference,
                result_revision=1,
                outcome=NS(status="calculated", proficiency_level_id="meeting"),
            ),
            result_sha256="e" * 64,
        )

    monkeypatch.setattr(
        current, "load_current_standard_proficiency_result", selected_result
    )
    monkeypatch.setattr(
        current,
        "load_proficiency_scale_revision",
        lambda *_: NS(scale_sha256="f" * 64),
    )
    expected = "different proficiency scales" if conflicting else "revision changed"
    with pytest.raises(CurrentBenchmarkUnavailableError, match=expected):
        _build(tmp_path, diagnostics)
    assert list(tmp_path.iterdir()) == []


def test_no_access_never_reads_source_or_fabricates_zero(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _, calls = _install_authorized_source_seams(monkeypatch)
    with pytest.raises(CurrentBenchmarkUnavailableError, match="evidence access"):
        _build(tmp_path, None)
    assert calls == []
    assert list(tmp_path.iterdir()) == []


def test_no_current_publication_is_unassessed_not_a_zero(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    diagnostics, calls = _install_authorized_source_seams(
        monkeypatch, publication=False
    )
    preview = _build(tmp_path, diagnostics)
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "0"
    assert _metric(preview, "Not assessed") == "29"
    assert _metric(preview, "Students with a valid result") == "0"
    assert calls == ["discover"]
    assert list(tmp_path.iterdir()) == []


def _installed_controller(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    diagnostics: DiagnosticsDependencies,
) -> LiveReportMenuExecutor:
    """Only Core context/currentness discovery is synthetic; executor is real."""
    context = NS(
        root=root,
        class_id="class_1",
        period=NS(
            school_year="2026-2027",
            period_id="mp1",
            calendar_revision=1,
        ),
        identifiers={"grade_item": "grade_1"},
        report_kind="benchmark_analysis_instructional_response",
    )
    monkeypatch.setattr(LiveReportMenuExecutor, "_context", lambda *_: context)
    monkeypatch.setattr(
        LiveReportMenuExecutor, "_selection_witness", lambda *_: "unchanged"
    )
    return LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: root,
            clock=lambda: NOW,
            diagnostics=diagnostics,
        )
    )


def test_guided_executor_builds_actual_29_by_six_current_preview_twice(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    diagnostics, calls = _install_authorized_source_seams(monkeypatch)
    executor = _installed_controller(monkeypatch, tmp_path, diagnostics)
    selection = ReportPreparedSelection("benchmark_analysis_instructional_response", ())
    preview = executor.build(selection)
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "29"
    assert calls == [
        "discover",
        "authorize",
        "invoke",
        "discover",
        "authorize",
        "invoke",
    ]
    executor.revalidate(selection, preview)
    # Both generation and revalidation independently observe authority twice.
    assert calls == ["discover", "authorize", "invoke"] * 4
    assert list(tmp_path.iterdir()) == []


def test_guided_executor_classifies_missing_membership_as_exact_prerequisite(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    diagnostics, calls = _install_authorized_source_seams(monkeypatch, membership=False)
    executor = _installed_controller(monkeypatch, tmp_path, diagnostics)
    selection = ReportPreparedSelection("benchmark_analysis_instructional_response", ())
    with pytest.raises(ReportMenuBenchmarkPrerequisiteError) as caught:
        executor.build(selection)
    assert "Include a published assessment" in str(caught.value)
    assert "A ReportingSnapshot is not needed" in str(caught.value)
    assert isinstance(caught.value.__cause__, CurrentBenchmarkUnavailableError)
    assert calls == []
    assert list(tmp_path.iterdir()) == []
