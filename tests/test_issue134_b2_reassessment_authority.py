"""#134 B2: real native reassessment and authority-drift boundaries."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, WORK
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    NOW,
    TEACHER,
    NativeScenario,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files
from test_issue134_b1_attempt_resolution import _resolver, _select

from meridian.attempt_selection_storage import (
    load_current_attempt_selection_decision,
    select_attempt_selection_decision_revision,
    write_attempt_selection_decision_revision,
)
from meridian.benchmark_attempt_resolution import (
    BenchmarkAttemptAuthorityError,
    _group_attempts,
)
from meridian.evidence import NativePointValue
from meridian.evidence_eligibility_storage import (
    load_current_evidence_eligibility_decision,
    select_evidence_eligibility_revision,
    write_evidence_eligibility_revision,
)
from meridian.grade_item_membership_storage import (
    load_current_grade_item_membership_decision,
    select_grade_item_membership_revision,
    write_grade_item_membership_revision,
)
from meridian.reassessment import (
    AttemptSelectionDecisionReference,
    ReassessmentActor,
    ReassessmentCombination,
    ReassessmentDecision,
    ReassessmentMode,
    ReassessmentPolicy,
    ReassessmentPolicyReference,
    ReplacementRelationship,
)
from meridian.reassessment_storage import (
    select_reassessment_decision_revision,
    select_reassessment_policy_revision,
    write_reassessment_decision_revision,
    write_reassessment_policy_revision,
)

RELATION_POLICY = "synthetic_134_reassessment"


@pytest.fixture
def scenario(tmp_path: Path) -> NativeScenario:
    value = _setup(tmp_path / "synthetic_134_b2")
    rebuild_academic_catalog(value.root)
    return value


def _relationship(
    scenario: NativeScenario, mode: ReassessmentMode
) -> ReassessmentPolicy:
    scope = (scenario.root, WORK.class_id, GRADE_ITEM, WORK)
    upstream = load_current_attempt_selection_decision(*scope, FIRST)
    assert upstream is not None
    a, b = upstream.decision.selected_attempts
    actor = ReassessmentActor("teacher", TEACHER)
    policy = ReassessmentPolicy(
        schema_version="1",
        record_type="meridian_reassessment_policy",
        class_id=WORK.class_id,
        grade_item_id=GRADE_ITEM,
        work=WORK,
        policy_id=RELATION_POLICY,
        policy_revision=1,
        supersedes_revision=None,
        relationship_basis="explicit",
        allowed_modes=("retain", "replace", "combine", "recency"),
        actor=actor,
        rationale=None,
        revised_at=NOW,
    )
    stored = write_reassessment_policy_revision(scenario.root, policy).stored
    select_reassessment_policy_revision(
        *scope, RELATION_POLICY, 1, expected_current_policy_revision=None
    )
    # The recency order is teacher-authored, not inferred by attempt number.
    contributors = (a, b)
    if mode == "replace":
        contributors = (b,)
    elif mode == "recency":
        contributors = (a,)
    decision = ReassessmentDecision(
        schema_version="1",
        record_type="meridian_reassessment_decision",
        class_id=WORK.class_id,
        grade_item_id=GRADE_ITEM,
        work=WORK,
        student_id=FIRST,
        attempt_selection=AttemptSelectionDecisionReference(
            upstream.decision.decision_revision, upstream.decision_sha256
        ),
        policy=ReassessmentPolicyReference(RELATION_POLICY, 1, stored.policy_sha256),
        mode=mode,
        contributing_attempts=contributors,
        replacement_relationships=(
            (ReplacementRelationship(b, (a,)),) if mode == "replace" else ()
        ),
        combinations=(
            (ReassessmentCombination("synthetic_combo", (a, b)),)
            if mode == "combine"
            else ()
        ),
        recency_order=(b, a) if mode == "recency" else (),
        decision_revision=1,
        supersedes_revision=None,
        actor=actor,
        rationale="Explicit synthetic relationship.",
        decided_at=NOW,
    )
    authorized = scenario.prepared.authorized
    write_reassessment_decision_revision(
        scenario.root, decision, authorized_snapshot=authorized
    )
    select_reassessment_decision_revision(
        *scope,
        FIRST,
        1,
        authorized_snapshot=authorized,
        expected_current_decision_revision=None,
    )
    return policy


@pytest.mark.parametrize(
    "mode,sequences,earned",
    [
        ("retain", (1, 2), None),
        ("combine", (1, 2), None),
        ("replace", (2,), 6),
        ("recency", (1,), 0),
    ],
)
def test_real_current_relationship_preserves_explicit_contributors(
    scenario: NativeScenario,
    mode: ReassessmentMode,
    sequences: tuple[int, ...],
    earned: int | None,
) -> None:
    _select(scenario, (1, 2))
    initial = _resolver(scenario).resolve(FIRST)
    assert initial.status == "reassessment_unresolved"
    _relationship(scenario, mode)
    before = _files(scenario.root)
    resolved = _resolver(scenario).resolve(FIRST)
    assert resolved.status == "verified_reassessment"
    assert resolved.reassessment_mode == mode
    assert tuple(a.native.sequence for a in resolved.selected_attempts) == (1, 2)
    actual = tuple(a.native.sequence for a in resolved.contributing_attempts)
    assert actual == sequences
    assert resolved.basis_sha256 != initial.basis_sha256
    assert _resolver(scenario).resolve(FIRST).basis_sha256 == resolved.basis_sha256
    if earned is None:
        assert resolved.reason == "verified_reassessment_requires_report_semantics"
        assert resolved.eligible_items == resolved.related_items == ()
    else:
        assert resolved.reason == "verified_single_contributor"
        assert len(resolved.eligible_items) == 1
        assert resolved.eligible_items[0].value == NativePointValue(earned, 6)
        assert len(resolved.related_items) == 14
    assert _files(scenario.root) == before


def test_reassessment_policy_and_linked_decision_drift(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (1, 2))
    policy = _relationship(scenario, "replace")
    original = _resolver(scenario).resolve(FIRST)
    scope = (scenario.root, WORK.class_id, GRADE_ITEM, WORK)
    revised = replace(policy, policy_revision=2, supersedes_revision=1)
    write_reassessment_policy_revision(scenario.root, revised)
    select_reassessment_policy_revision(
        *scope, RELATION_POLICY, 2, expected_current_policy_revision=1
    )
    before = _files(scenario.root)
    stale = _resolver(scenario).resolve(FIRST)
    assert stale.status == "reassessment_unresolved"
    assert stale.reason == "policy_stale"
    assert stale.basis_sha256 != original.basis_sha256
    assert stale.eligible_items == stale.related_items == ()
    assert _files(scenario.root) == before

    upstream = load_current_attempt_selection_decision(*scope, FIRST)
    assert upstream is not None
    new_decision = replace(
        upstream.decision, decision_revision=2, supersedes_revision=1
    )
    authorized = scenario.prepared.authorized
    write_attempt_selection_decision_revision(
        scenario.root, new_decision, authorized_snapshot=authorized
    )
    select_attempt_selection_decision_revision(
        *scope,
        FIRST,
        2,
        authorized_snapshot=authorized,
        expected_current_decision_revision=1,
    )
    before = _files(scenario.root)
    stale = _resolver(scenario).resolve(FIRST)
    assert stale.status == "reassessment_unresolved"
    assert stale.reason == "attempt_selection_stale"
    assert stale.eligible_items == stale.related_items == ()
    assert _files(scenario.root) == before


def test_same_disposition_new_eligibility_revision_is_stale(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    previous = _resolver(scenario).resolve(FIRST)
    source = scenario.item_sources[1]
    scope = (scenario.root, WORK.class_id, GRADE_ITEM)
    old = load_current_evidence_eligibility_decision(*scope, source)
    assert old is not None
    updated = replace(old.decision, eligibility_revision=2, supersedes_revision=1)
    authorized = scenario.prepared.authorized
    write_evidence_eligibility_revision(
        scenario.root, updated, authorized_snapshot=authorized
    )
    select_evidence_eligibility_revision(
        *scope,
        source,
        2,
        authorized_snapshot=authorized,
        expected_current_eligibility_revision=1,
    )
    before = _files(scenario.root)
    resolved = _resolver(scenario).resolve(FIRST)
    assert resolved.status == "selection_unavailable"
    assert resolved.reason == "eligibility_stale"
    assert resolved.basis_sha256 != previous.basis_sha256
    assert resolved.eligible_items == resolved.related_items == ()
    assert _files(scenario.root) == before


def test_membership_revision_drift_blocks_historical_selection(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    previous = _resolver(scenario).resolve(FIRST)
    scope = (scenario.root, WORK.class_id, GRADE_ITEM, WORK)
    old = load_current_grade_item_membership_decision(*scope)
    assert old is not None
    updated = replace(old.decision, membership_revision=2, supersedes_revision=1)
    write_grade_item_membership_revision(scenario.root, updated)
    select_grade_item_membership_revision(
        *scope, 2, expected_current_membership_revision=1
    )
    before = _files(scenario.root)
    resolved = _resolver(scenario).resolve(FIRST)
    assert resolved.status == "selection_unavailable"
    assert resolved.reason == "membership_stale"
    assert resolved.basis_sha256 != previous.basis_sha256
    assert resolved.eligible_items == resolved.related_items == ()
    assert _files(scenario.root) == before


@pytest.mark.parametrize("corrupt", [False, True])
def test_missing_or_corrupt_review_snapshot_never_rebuilt(
    scenario: NativeScenario, corrupt: bool
) -> None:
    _select(scenario, (2,))
    path = scenario.prepared.authorized.stored.path
    if corrupt:
        path.write_bytes(path.read_bytes() + b" ")
    else:
        path.unlink()
    before = _files(scenario.root)
    if corrupt:
        with pytest.raises(BenchmarkAttemptAuthorityError, match="integrity"):
            _resolver(scenario).resolve(FIRST)
    else:
        resolved = _resolver(scenario).resolve(FIRST)
        assert resolved.status == "selection_unavailable"
        assert resolved.reason == "review_snapshot_unavailable"
        assert resolved.eligible_items == resolved.related_items == ()
    assert _files(scenario.root) == before


def test_native_attempt_target_alias_conflict(scenario: NativeScenario) -> None:
    inventory = scenario.prepared.authorized.stored.snapshot.inventory
    items = tuple(
        item
        for item in inventory.for_student(FIRST)
        if item.result_kind == "attempt_points"
    )
    assert len(items) == 2
    assert _group_attempts(items) is not None
    conflicting = replace(items[1], target=items[0].target)
    assert _group_attempts((items[0], conflicting)) is None
