"""#134 E: live currentness, source drift and immutable planner history."""

from __future__ import annotations

from dataclasses import replace
from io import StringIO
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from pds_core.classes import load_class_roster, write_class_roster
from pds_core.registry_services import (
    PublicationManifestRequest,
    supersede_manifest_revision,
)
from scoreform.academic_result_manifest import (
    RecordSet,
    academic_result_manifest_to_canonical_json_bytes,
)
from scoreform.academic_result_reader import read_academic_result_manifest
from test_issue117_benchmark_plan_menu import ScriptedInput
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, WORK
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    NativeScenario,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files, _metric
from test_issue134_b1_attempt_resolution import _select
from test_issue134_c1_evidence_admission import _response, _restrict
from test_issue134_c2_live_native_statistics import _executor, _selection

import meridian.report_menu_execution as execution
from meridian.attempt_selection_storage import (
    load_current_attempt_selection_decision,
    select_attempt_selection_decision_revision,
    write_attempt_selection_decision_revision,
)
from meridian.benchmark_plan_authoring import _evidence_rows
from meridian.benchmark_plan_notes import load_benchmark_plan_notes
from meridian.benchmark_plan_storage import (
    list_benchmark_plan_revisions,
    load_benchmark_plan_revision,
    load_latest_benchmark_plan_revision,
)
from meridian.menu_benchmark_planner import (
    BenchmarkPlannerMenuServices,
    run_benchmark_planner_menu,
)
from meridian.report_menu_execution import (
    ReportMenuExecutionError,
    ReportMenuPopulationReviewRequired,
    ReportMenuSelectionChangedError,
)

PLAN = f"benchmark_mp1_{GRADE_ITEM}"


@pytest.fixture
def scenario(tmp_path: Path) -> NativeScenario:
    value = _setup(tmp_path / "synthetic_134_e")
    _select(value, (2,))
    rebuild_academic_catalog(value.root)
    return value


def _revise_selection(scenario: NativeScenario, *, change: bool = False) -> None:
    scope = (scenario.root, WORK.class_id, GRADE_ITEM, WORK, FIRST)
    stored = load_current_attempt_selection_decision(*scope)
    assert stored is not None
    decision = stored.decision
    selected = (
        tuple(
            candidate.attempt
            for candidate in decision.candidates
            if candidate.attempt.native.sequence == 1
        )
        if change
        else decision.selected_attempts
    )
    updated = replace(
        decision,
        selected_attempts=selected,
        decision_revision=2,
        supersedes_revision=1,
    )
    authorized = scenario.prepared.authorized
    write_attempt_selection_decision_revision(
        scenario.root, updated, authorized_snapshot=authorized
    )
    select_attempt_selection_decision_revision(
        *scope,
        2,
        authorized_snapshot=authorized,
        expected_current_decision_revision=1,
    )


def _supersede(scenario: NativeScenario) -> NativeScenario:
    manifest = read_academic_result_manifest(scenario.original_data)
    updated = replace(manifest, record_set=RecordSet("academic_results", 2))
    data = academic_result_manifest_to_canonical_json_bytes(updated)
    relative = (
        f"classes/{WORK.class_id}/modules/scoreform/work/{WORK.work_id}/"
        "publications/academic_results/2.json"
    )
    path = scenario.root / relative
    path.write_bytes(data)
    publication = supersede_manifest_revision(
        scenario.root,
        PublicationManifestRequest(
            work=WORK,
            source_record=None,
            publication_kind="academic_result_set",
            capabilities=("points", "question_evidence", "multiple_attempts"),
            record_set_id="academic_results",
            record_set_revision=2,
            manifest_contract_version="scoreform_academic_result_manifest_v1",
            manifest_path=relative,
            academic_work_registration_revision=1,
        ),
        expected_current_publication_id=scenario.publication_id,
    ).publication
    rebuild_academic_catalog(scenario.root)
    return replace(scenario, publication_id=publication.publication_id)


@pytest.mark.parametrize("drift", ("same_selection", "selection", "child", "source"))
def test_stale_preview_rejected_even_when_counts_match(
    scenario: NativeScenario, drift: str
) -> None:
    executor = _executor(scenario)
    selection = _selection()
    original = executor.build(selection)
    executor.revalidate(selection, original)
    if drift == "same_selection":
        _revise_selection(scenario)
    elif drift == "selection":
        _revise_selection(scenario, change=True)
    elif drift == "child":
        _restrict(scenario, _response(scenario, FIRST, "attempt_2"))
    else:
        scenario = _supersede(scenario)
    before = _files(scenario.root)
    current = _executor(scenario)
    revised = current.build(selection)
    assert revised.source_references != original.source_references
    if drift == "same_selection":
        assert revised.rows == original.rows
        assert revised.summary == original.summary
    elif drift == "selection":
        assert _metric(revised, "0/6") == "1"
    elif drift == "source":
        assert _metric(revised, "Students represented in native scores") == "27"
    with pytest.raises(ReportMenuSelectionChangedError):
        current.revalidate(selection, original)
    current.revalidate(selection, revised)
    assert _files(scenario.root) == before


@pytest.mark.parametrize("operation", ("build", "revalidate"))
def test_inflight_revision_change_rejected(
    scenario: NativeScenario, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    executor = _executor(scenario)
    selection = _selection()
    original = executor.build(selection)
    builder = execution.build_current_benchmark_analysis
    mutated = False
    post_change = {}

    def moving_builder(*args, **kwargs):
        nonlocal mutated, post_change
        preview = builder(*args, **kwargs)
        if not mutated:
            _revise_selection(scenario)
            mutated = True
            post_change = _files(scenario.root)
        return preview

    monkeypatch.setattr(execution, "build_current_benchmark_analysis", moving_builder)
    with pytest.raises(ReportMenuSelectionChangedError):
        if operation == "build":
            executor.build(selection)
        else:
            executor.revalidate(selection, original)
    assert mutated
    assert _files(scenario.root) == post_change


def test_no_preview_or_review_authority_blocks_old_report(
    scenario: NativeScenario,
) -> None:
    executor = _executor(scenario)
    selection = _selection()
    preview = executor.build(selection)
    before = _files(scenario.root)
    with pytest.raises(ReportMenuSelectionChangedError, match="preview is required"):
        executor.revalidate(selection)
    with pytest.raises(ReportMenuExecutionError):
        _executor(scenario, review=False).revalidate(selection, preview)
    assert _files(scenario.root) == before


def test_live_planner_review_save_restore_revision_and_stale_confirmation(
    scenario: NativeScenario,
) -> None:
    root = scenario.root
    roster = load_class_roster(root, WORK.class_id)
    write_class_roster(
        root, replace(roster, students=roster.students[:-1]), overwrite=True
    )
    rebuild_academic_catalog(root)
    executor = _executor(scenario)
    selection = _selection()
    before = _files(root)
    with pytest.raises(ReportMenuPopulationReviewRequired) as captured:
        executor.build(selection)
    selection = replace(
        selection, population_review_sha256=captured.value.review.basis_sha256
    )
    preview = executor.build(selection)
    assert _metric(preview, "Published students outside roster (excluded)") == "1"
    assert _metric(preview, "6/6") == "1"
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert _files(root) == before
    post_change = {}

    def run(*answers: str, drift: bool = False) -> str:
        scripted = ScriptedInput(*answers)
        output = StringIO()

        def respond(prompt: str) -> str:
            nonlocal post_change
            answer = scripted(prompt)
            if drift and answer == "SAVE PLAN":
                _revise_selection(scenario)
                post_change = _files(root)
            return answer

        run_benchmark_planner_menu(
            report=preview,
            prepared=selection,
            revalidate=executor.revalidate,
            input_fn=respond,
            output=output,
            services=BenchmarkPlannerMenuServices(workspace_resolver=lambda: root),
        )
        return output.getvalue()

    assert "Nothing was saved" in run(
        "1", "teacher_1", "Cancelled draft", "n", "n", "n", "n", "no", "b"
    )
    assert _files(root) == before
    saved = run(
        "1",
        "teacher_1",
        "Original synthetic plan",
        "n",
        "y",
        "Practice group",
        "1,3",
        "Evidence review",
        "n",
        "y",
        "1",
        "Reading analysis",
        "1,3",
        "Model claim and evidence",
        "2026-10-20",
        "2026-10-25",
        "question_1",
        "standard_synthetic_reading",
        "planned",
        "Initial approach",
        "n",
        "y",
        "Exit ticket",
        "2026-10-25",
        "Review pending",
        "3",
        "standard_synthetic_reading",
        "Small conference",
        "Continue monitoring",
        "",
        "SAVE PLAN",
        "b",
    )
    assert "revision 1 saved" in saved
    first = load_latest_benchmark_plan_revision(root, WORK.class_id, PLAN)
    notes = load_benchmark_plan_notes(root, first)
    assert notes is not None and notes.groups and notes.responses and notes.follow_up
    assert _evidence_rows(first.revision.report) == _evidence_rows(preview)
    assert first.revision.report.source_references == preview.source_references
    assert first.revision.currentness == "unverified"
    after_first = _files(root)
    assert all(after_first.get(key) == digest for key, digest in before.items())
    assert "Original synthetic plan" in run("2", "3", "1", "b")
    assert _files(root) == after_first

    revised = run(
        "4", "n", "Revised synthetic plan", "", "", "", "", "SAVE PLAN", "b"
    )
    assert "revision 2 saved" in revised
    second = load_latest_benchmark_plan_revision(root, WORK.class_id, PLAN)
    second_notes = load_benchmark_plan_notes(root, second)
    assert second_notes == replace(notes, interpretation="Revised synthetic plan")
    assert _evidence_rows(second.revision.report) == _evidence_rows(preview)
    assert list_benchmark_plan_revisions(root, WORK.class_id, PLAN) == (1, 2)
    after_second = _files(root)
    assert all(after_second.get(key) == digest for key, digest in after_first.items())

    output = run(
        "4", "n", "Must not save", "", "", "", "", "SAVE PLAN", drift=True
    )
    assert "Plan could not be saved" in output
    assert post_change and _files(root) == post_change
    assert list_benchmark_plan_revisions(root, WORK.class_id, PLAN) == (1, 2)
    assert load_benchmark_plan_revision(root, WORK.class_id, PLAN, 1) == first
    assert load_latest_benchmark_plan_revision(root, WORK.class_id, PLAN) == second
    assert load_benchmark_plan_notes(root, first) == notes
    assert load_benchmark_plan_notes(root, second) == second_notes
