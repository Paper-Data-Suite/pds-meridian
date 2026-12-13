"""#134 C2: real executor and exact all-correct-peer correction fixture."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import test_issue126_slicei2a_native_correction_current as fixture
from pds_core.academic_catalog import rebuild_academic_catalog
from scoreform.academic_result_manifest import (
    academic_result_manifest_to_canonical_json_bytes,
)
from scoreform.academic_result_reader import read_academic_result_manifest
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, WORK, _attempt, _manifest
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    NOW,
    NativeScenario,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files, _metric
from test_issue134_a_native_selection_gap import _authorizer
from test_issue134_b1_attempt_resolution import _select
from test_issue134_c1_evidence_admission import _response, _restrict

import meridian.report_menu_execution as execution
from meridian.benchmark_analysis import BenchmarkItemObservation
from meridian.diagnostics import default_diagnostics_dependencies
from meridian.evidence import EvidenceItem
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuExecutionDependencies,
    _benchmark_item_observations,
)


def _executor(
    scenario: NativeScenario, *, review: bool = True
) -> LiveReportMenuExecutor:
    diag = default_diagnostics_dependencies(
        workspace_root=scenario.root, authorizer=_authorizer(scenario, review=review)
    )
    return LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: scenario.root,
            diagnostics=diag,
            clock=lambda: NOW,
        )
    )


def _selection() -> ReportPreparedSelection:
    return ReportPreparedSelection(
        "benchmark_analysis_instructional_response",
        (
            ("class", ReportOption(WORK.class_id, "Synthetic class")),
            ("period", ReportOption("mp1", "Marking Period 1")),
            ("grade_item", ReportOption(GRADE_ITEM, "Synthetic correction")),
        ),
    )


def _all_correct_peers() -> bytes:
    manifest = read_academic_result_manifest(_manifest())
    students = tuple(
        row
        if row.student_id == FIRST
        else replace(
            row,
            attempts=(
                _attempt(1, 6, student=row.student_id, origin="plain_paper_manual"),
            ),
        )
        for row in manifest.students
    )
    return academic_result_manifest_to_canonical_json_bytes(
        replace(manifest, students=students)
    )


def test_real_executor_29_by_six_before_after_and_review_denial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Change only synthetic manifest construction, not ingestion or authority.
    monkeypatch.setattr(fixture, "_manifest", _all_correct_peers)
    scenario = _setup(tmp_path / "synthetic_134_h1_native")
    rebuild_academic_catalog(scenario.root)
    observations: list[tuple[BenchmarkItemObservation, ...]] = []

    def observe(
        items: dict[str, tuple[EvidenceItem, ...]],
    ) -> tuple[BenchmarkItemObservation, ...]:
        rows = _benchmark_item_observations(items)
        observations.append(rows)
        return rows

    monkeypatch.setattr(execution, "_benchmark_item_observations", observe)
    selection = _selection()
    executor = _executor(scenario)
    before = _files(scenario.root)
    unresolved = executor.build(selection)
    assert _metric(unresolved, "6/6") == "28"
    assert _metric(unresolved, "Students with a valid result") == "29"
    assert len(observations[-1]) == 6
    assert all(row.correct_responses == 28 for row in observations[-1])
    assert _files(scenario.root) == before

    _select(scenario, (2,))
    before = _files(scenario.root)
    corrected = executor.build(selection)
    assert _metric(corrected, "6/6") == "29"
    assert _metric(corrected, "Students represented in native scores") == "29"
    assert len(observations[-1]) == 6
    assert all(row.correct_responses == 29 for row in observations[-1])
    assert all(row.incorrect_responses == 0 for row in observations[-1])
    assert not any(row.values[2] == "0/6" for row in corrected.rows)
    executor.revalidate(selection, corrected)
    assert _files(scenario.root) == before

    denied_review = _executor(scenario, review=False).build(selection)
    assert _metric(denied_review, "6/6") == "28"
    assert _metric(denied_review, "Students represented in native scores") == "28"
    assert _metric(denied_review, "Review access unavailable") == "1"
    assert any(
        "Verify evidence-review access" in (row.values[5] or "")
        for row in denied_review.rows
    )
    assert all(row.correct_responses == 28 for row in observations[-1])
    assert _files(scenario.root) == before


def test_real_executor_restricted_child_does_not_contaminate_item_count(
    tmp_path: Path,
) -> None:
    scenario = _setup(tmp_path / "synthetic_134_child_report")
    rebuild_academic_catalog(scenario.root)
    _select(scenario, (2,))
    _restrict(scenario, _response(scenario, FIRST, "attempt_2"))
    before = _files(scenario.root)
    executor = _executor(scenario)
    selection = _selection()
    preview = executor.build(selection)
    assert _metric(preview, "6/6") == "1"
    assert _metric(preview, "Students represented in native scores") == "28"
    questions = {
        row.values[1]: row for row in preview.rows if row.values[2] == "Difficult item"
    }
    q1 = questions[f"{WORK.work_id} / question_1"]
    q6 = questions[f"{WORK.work_id} / question_6"]
    assert q1.values[3] == "0/27 incorrect (0.0%)"
    assert q6.values[3] == "27/28 incorrect (96.4%)"
    executor.revalidate(selection, preview)
    assert _files(scenario.root) == before
