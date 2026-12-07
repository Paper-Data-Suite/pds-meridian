"""#134 A: characterize the existing Report 9 omission on real native stores.

Only disposable synthetic data. The gap witness deliberately asserts current
behavior; replace its expectation with positive coverage during implementation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, WORK
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    NativeScenario,
    _save,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files, _metric

from meridian.attempt_selection_storage import resolve_current_attempt_selection
from meridian.diagnostics import default_diagnostics_dependencies
from meridian.projection_cache import (
    ProjectionCacheAuthorizationDeniedError,
    ProjectionCacheAuthorizationError,
    load_authorized_projection_snapshot,
)
from meridian.publication_authorization import (
    PublicationAuthorizationGrant,
    TeacherLocalPublicationAuthorizer,
)
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuExecutionDependencies,
)

NOW = datetime(2026, 11, 21, 15, tzinfo=UTC)


@pytest.fixture
def selected_correction(tmp_path: Path) -> NativeScenario:
    scenario = _setup(tmp_path / "synthetic_issue134")
    decision = _save(scenario)
    assert len(decision.selected_attempts) == 1
    assert decision.selected_attempts[0].native.sequence == 2
    rebuild_academic_catalog(scenario.root)
    return scenario


def _authorizer(
    scenario: NativeScenario, *, review: bool
) -> TeacherLocalPublicationAuthorizer:
    purposes = ("teacher_reporting",)
    if review:
        purposes = ("review_evidence", "teacher_reporting")
    # Match the policy identity used by the existing I1/I2A review snapshot.
    return TeacherLocalPublicationAuthorizer(
        scenario.root,
        "synthetic_policy_126_i1",
        "1",
        (
            PublicationAuthorizationGrant(
                class_id=WORK.class_id,
                operations=("project_evidence", "read_projection_cache"),
                purpose_ids=purposes,
                producer_module_ids=("scoreform",),
                publication_ids=(scenario.publication_id,),
                student_ids=(),
            ),
        ),
    )


def _load_review_snapshot(scenario, *, review, purpose):
    authorizer = _authorizer(scenario, review=review)
    diagnostics = default_diagnostics_dependencies(
        workspace_root=scenario.root, authorizer=authorizer
    )
    assert diagnostics.producer_registry is not None
    original = scenario.prepared.authorized.stored
    return load_authorized_projection_snapshot(
        scenario.root,
        scenario.publication_id,
        original.cache_key,
        authorizer=authorizer,
        authorization_purpose_id=purpose,
        producer_registry=diagnostics.producer_registry,
        adapter_registry=diagnostics.adapter_registry,
        distribution_version_resolver=diagnostics.distribution_version_resolver,
    )


def test_exact_review_snapshot_is_readable_without_cache_write(
    selected_correction: NativeScenario,
) -> None:
    scenario = selected_correction
    before = _files(scenario.root)
    authorized = _load_review_snapshot(scenario, review=True, purpose="review_evidence")
    assert authorized.assessment.reusable_for_current_use
    assert authorized.stored.snapshot_digest == (
        scenario.prepared.authorized.stored.snapshot_digest
    )
    resolved = resolve_current_attempt_selection(
        scenario.root,
        WORK.class_id,
        GRADE_ITEM,
        WORK,
        FIRST,
        authorized_snapshot=authorized,
    )
    assert resolved.status == "selected"
    assert resolved.operative_selection
    assert resolved.selected is not None
    assert tuple(
        attempt.native.sequence
        for attempt in resolved.selected.decision.selected_attempts
    ) == (2,)
    assert _files(scenario.root) == before


def test_report_grant_does_not_authorize_review_cache(
    selected_correction: NativeScenario,
) -> None:
    scenario = selected_correction
    before = _files(scenario.root)
    with pytest.raises(ProjectionCacheAuthorizationDeniedError):
        _load_review_snapshot(scenario, review=False, purpose="review_evidence")
    with pytest.raises(ProjectionCacheAuthorizationError):
        _load_review_snapshot(scenario, review=True, purpose="teacher_reporting")
    assert _files(scenario.root) == before


def test_baseline_report9_omits_even_canonically_selected_correction(
    selected_correction: NativeScenario,
) -> None:
    """Current 31-attempt fixture: 27 ordinary 5/6, two unresolved observations.

    The first student's selection is actually current; the second student's
    genuine retake remains unresolved. Baseline ignores the first selection.
    """
    scenario = selected_correction
    diagnostics = default_diagnostics_dependencies(
        workspace_root=scenario.root,
        authorizer=_authorizer(scenario, review=True),
    )
    executor = LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: scenario.root,
            diagnostics=diagnostics,
            clock=lambda: NOW,
        )
    )
    selection = ReportPreparedSelection(
        "benchmark_analysis_instructional_response",
        (
            ("class", ReportOption(WORK.class_id, "Synthetic class")),
            ("period", ReportOption("mp1", "Marking Period 1")),
            ("grade_item", ReportOption(GRADE_ITEM, "Synthetic correction")),
        ),
    )
    before = _files(scenario.root)
    preview = executor.build(selection)
    assert _metric(preview, "Students on roster") == "29"
    assert _metric(preview, "Students tested") == "29"
    assert _metric(preview, "Students with a valid result") == "29"
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert _metric(preview, "5/6") == "27"
    score_rows = [
        row for row in preview.rows if row.values[1] == "Native score distribution"
    ]
    assert len(score_rows) == 1
    item_rows = [row for row in preview.rows if row.values[2] == "Difficult item"]
    assert item_rows
    assert all(
        "valid_item_responses=27;" in (row.values[4] or "")
        for row in item_rows
    )
    assert any(row.values[3] == "27/27 incorrect (100.0%)" for row in item_rows)
    executor.revalidate(selection, preview)
    assert _files(scenario.root) == before
