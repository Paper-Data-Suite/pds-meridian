"""#134 D1: observed question census and disjoint score coverage."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from test_issue117_benchmark_plan_menu import ScriptedInput
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, STUDENTS, WORK
from test_issue126_slicei2a_native_correction_current import _setup
from test_issue133_a2_synthetic_report9_generation import _synthetic_attempt
from test_issue133_a3_native_scoreform_report9 import _files, _metric
from test_issue134_b1_attempt_resolution import _select
from test_issue134_c1_evidence_admission import _response, _restrict
from test_issue134_c2_live_native_statistics import _executor, _selection

from meridian.benchmark_analysis import (
    BenchmarkAnalysisError,
    BenchmarkItemObservation,
    BenchmarkQuestionCoverage,
)
from meridian.benchmark_current_analysis import _complete_question_coverage
from meridian.benchmark_plan_authoring import (
    BenchmarkPlanAuthoringError,
    BenchmarkTeacherAnnotations,
    TeacherStandardAssessment,
    compose_teacher_benchmark_plan,
)
from meridian.menu_reports import _show_preview
from meridian.teacher_report_render import render_teacher_report


def test_native_complete_coverage_and_exports(tmp_path: Path) -> None:
    scenario = _setup(tmp_path / "synthetic_134_d1")
    rebuild_academic_catalog(scenario.root)
    _select(scenario, (2,))
    _restrict(scenario, _response(scenario, FIRST, "attempt_2"))
    before = _files(scenario.root)
    executor = _executor(scenario)
    selection = _selection()
    preview = executor.build(selection)
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "Students represented in native scores") == "28"
    assert _metric(preview, "Unresolved multiple attempts") == "1"
    assert _metric(preview, "Question coverage scope") == "6"
    output = StringIO()
    assert not _show_preview(
        preview,
        prepared=selection,
        revalidate=executor.revalidate,
        input_fn=ScriptedInput("b"),
        output=output,
        clear_fn=lambda: None,
    )
    text = output.getvalue()
    assert "Review Corrections & Attempts" in text
    assert "No attempt was chosen automatically." in text
    assert "The difficult-item list is a shortlist." in text
    rows = {
        row.values[1]: row
        for row in preview.rows
        if row.values[2] == "Complete question coverage"
    }
    assert len(rows) == 6
    q1 = rows[f"{WORK.work_id} / question_1"]
    q6 = rows[f"{WORK.work_id} / question_6"]
    assert q1.values[3] == "0/27 incorrect (0.0%)"
    assert q6.values[3] == "27/28 incorrect (96.4%)"
    assert "withheld_or_unresolved=2;" in (q1.values[4] or "")
    assert "withheld_or_unresolved=1;" in (q6.values[4] or "")
    assert all(
        "work_tested=29; observed=29;" in (row.values[4] or "") for row in rows.values()
    )
    assert all(
        "missing_question_observation=0" in (row.values[4] or "")
        for row in rows.values()
    )
    for format_name in ("markdown", "csv", "tsv", "json"):
        rendered = render_teacher_report(preview, format_name)
        assert b"Complete question coverage" in rendered
        assert b"Unresolved multiple attempts" in rendered
        assert b"Open Review Corrections & Attempts" in rendered
        assert b"withheld_or_unresolved=2;" in rendered

    drafted = compose_teacher_benchmark_plan(
        preview,
        BenchmarkTeacherAnnotations(interpretation="Synthetic interpretation."),
        roster_student_ids=STUDENTS,
    )
    assert drafted.source_references == preview.source_references
    drafted_values = tuple(value.values for value in drafted.rows)
    assert all(row.values in drafted_values for row in rows.values())
    with pytest.raises(BenchmarkPlanAuthoringError, match="observed benchmark"):
        compose_teacher_benchmark_plan(
            preview,
            BenchmarkTeacherAnnotations(
                standards=(
                    TeacherStandardAssessment(
                        f"{WORK.work_id} / question_1",
                        "challenging",
                        "Not a standard.",
                        True,
                    ),
                )
            ),
            roster_student_ids=STUDENTS,
        )
    executor.revalidate(selection, preview)
    assert _files(scenario.root) == before


def test_question_census_includes_unrepresented_and_missing() -> None:
    first = _synthetic_attempt("synthetic_01", "attempt_1", correct=True)
    second = _synthetic_attempt("synthetic_02", "attempt_1", correct=True)
    observed = {
        "synthetic_01": first,
        "synthetic_02": tuple(item for item in second if item.target.target_id != "q1"),
    }
    coverage = _complete_question_coverage(observed, ())
    assert len(coverage) == 6
    q1 = next(row for row in coverage if row.observation.item_id.endswith(" / q1"))
    assert q1.work_tested_students == 2
    assert q1.observed_students == q1.withheld_students == q1.missing_students == 1
    assert q1.observation.valid_response_count == 0
    with pytest.raises(BenchmarkAnalysisError, match="do not reconcile"):
        BenchmarkQuestionCoverage(BenchmarkItemObservation("q1", 2, 0), 1, 1, 0, 0)
