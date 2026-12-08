"""#134 B1: native exact selection and read-only resolver contract."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pds_core.academic_catalog import (
    PublicationCatalogQuery,
    rebuild_academic_catalog,
)
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, RETAKE, STUDENTS, WORK
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    POLICY,
    NativeScenario,
    _decision,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files
from test_issue134_a_native_selection_gap import _authorizer

from meridian.attempt_selection import AttemptSelectionPolicyReference
from meridian.attempt_selection_storage import (
    load_current_attempt_selection_policy,
    select_attempt_selection_decision_revision,
    select_attempt_selection_policy_revision,
    write_attempt_selection_decision_revision,
    write_attempt_selection_policy_revision,
)
from meridian.benchmark_attempt_resolution import (
    BenchmarkAttemptAuthorityError,
    BenchmarkAttemptResolver,
)
from meridian.diagnostics import default_diagnostics_dependencies
from meridian.evidence import EvidenceInventory, NativePointValue
from meridian.ingestion import (
    PublicationDiscoveryRequest,
    discover_publication_candidates,
    prepare_publication_invocation,
)


@pytest.fixture
def scenario(tmp_path: Path) -> NativeScenario:
    value = _setup(tmp_path / "synthetic_134_b")
    rebuild_academic_catalog(value.root)
    return value


def _resolver(
    scenario: NativeScenario, *, review: bool = True, alter: bool = False
) -> BenchmarkAttemptResolver:
    diag = default_diagnostics_dependencies(
        workspace_root=scenario.root, authorizer=_authorizer(scenario, review=review)
    )
    assert diag.producer_registry is not None
    assert diag.authorizer is not None
    candidates = discover_publication_candidates(
        scenario.root,
        PublicationDiscoveryRequest(
            PublicationCatalogQuery(
                class_id=WORK.class_id,
                module_id=WORK.module_id,
                work_id=WORK.work_id,
                publication_kind="academic_result_set",
                state="current",
                limit=256,
            )
        ),
    ).candidates
    assert len(candidates) == 1
    prepared = prepare_publication_invocation(
        scenario.root,
        candidates[0],
        producer_registry=diag.producer_registry,
        adapter_registry=diag.adapter_registry,
        authorizer=diag.authorizer,
        authorization_purpose_id="teacher_reporting",
        distribution_version_resolver=diag.distribution_version_resolver,
    )
    inventory = diag.adapter_registry.invoke(
        prepared.projection_request,
        diag.distribution_version_resolver,
        producer_profile=prepared.producer_profile,
    )
    if alter:
        inventory = EvidenceInventory(
            tuple(
                replace(item, value=NativePointValue(3, 6))
                if item.subject is not None
                and item.subject.student_id == FIRST
                and item.result_kind == "attempt_points"
                else item
                for item in inventory.items
            )
        )
    return BenchmarkAttemptResolver(
        scenario.root, GRADE_ITEM, prepared, inventory, diag
    )


def _select(
    scenario: NativeScenario, sequences: tuple[int, ...], *, current: bool = True
) -> None:
    decision = _decision(scenario)
    if len(sequences) != 1:
        policy = load_current_attempt_selection_policy(
            scenario.root, WORK.class_id, GRADE_ITEM, WORK, POLICY
        )
        assert policy is not None
        revised = replace(
            policy.policy,
            policy_revision=2,
            supersedes_revision=1,
            minimum_selected=0,
            maximum_selected=2,
        )
        stored = write_attempt_selection_policy_revision(scenario.root, revised).stored
        select_attempt_selection_policy_revision(
            scenario.root,
            WORK.class_id,
            GRADE_ITEM,
            WORK,
            POLICY,
            2,
            expected_current_policy_revision=1,
        )
        decision = replace(
            decision,
            policy=AttemptSelectionPolicyReference(POLICY, 2, stored.policy_sha256),
        )
    selected = tuple(
        candidate.attempt
        for candidate in decision.candidates
        if candidate.attempt.native.sequence in sequences
    )
    assert len(selected) == len(sequences)
    decision = replace(decision, selected_attempts=selected)
    authorized = scenario.prepared.authorized
    write_attempt_selection_decision_revision(
        scenario.root, decision, authorized_snapshot=authorized
    )
    if current:
        select_attempt_selection_decision_revision(
            scenario.root,
            WORK.class_id,
            GRADE_ITEM,
            WORK,
            FIRST,
            1,
            authorized_snapshot=authorized,
            expected_current_decision_revision=None,
        )


@pytest.mark.parametrize("sequence,earned", [(1, 0), (2, 6)])
def test_exact_selected_attempt_and_eligible_basis(
    scenario: NativeScenario, sequence: int, earned: int
) -> None:
    _select(scenario, (sequence,))
    before = _files(scenario.root)
    resolver = _resolver(scenario)
    result = resolver.resolve(FIRST)
    assert result.status == "selected_single"
    assert result.observed_attempt_count == 2
    assert result.selected_attempts[0].native.sequence == sequence
    assert len(result.eligible_items) == 1
    assert result.eligible_items[0].value == NativePointValue(earned, 6)
    assert len(result.related_items) == 14
    assert len(result.related_items) > len(result.eligible_items)
    assert resolver.resolve(RETAKE).status == "no_decision"
    single = resolver.resolve(STUDENTS[2])
    assert single.status == "observed_single"
    assert single.eligible_items == ()
    assert len(single.related_items) == 14
    assert _resolver(scenario).resolve(FIRST).basis_sha256 == result.basis_sha256
    assert _files(scenario.root) == before


def test_report_only_grant_and_cross_projection_mismatch(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    before = _files(scenario.root)
    denied = _resolver(scenario, review=False).resolve(FIRST)
    assert denied.status == "selection_unavailable"
    assert denied.reason == "review_authorization_unavailable"
    assert denied.eligible_items == denied.related_items == ()
    with pytest.raises(BenchmarkAttemptAuthorityError, match="evidence differs"):
        _resolver(scenario, alter=True).resolve(FIRST)
    with pytest.raises(BenchmarkAttemptAuthorityError, match="current-roster"):
        _resolver(scenario).resolve("synthetic_outside_roster")
    assert _files(scenario.root) == before


def test_written_not_current_is_not_selected(scenario: NativeScenario) -> None:
    _select(scenario, (2,), current=False)
    before = _files(scenario.root)
    result = _resolver(scenario).resolve(FIRST)
    assert result.status == "no_decision"
    assert result.eligible_items == result.related_items == ()
    assert _files(scenario.root) == before


@pytest.mark.parametrize(
    "sequences,status,reason",
    [
        ((), "selected_none", "explicit_none"),
        ((1, 2), "reassessment_unresolved", "no_decision"),
    ],
)
def test_explicit_none_and_multiple_without_relationship(
    scenario: NativeScenario, sequences: tuple[int, ...], status: str, reason: str
) -> None:
    _select(scenario, sequences)
    before = _files(scenario.root)
    result = _resolver(scenario).resolve(FIRST)
    assert result.status == status
    assert result.reason == reason
    assert result.eligible_items == result.related_items == ()
    assert _files(scenario.root) == before


def test_policy_revision_drift_changes_basis_without_fallback(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    previous = _resolver(scenario).resolve(FIRST)
    policy = load_current_attempt_selection_policy(
        scenario.root, WORK.class_id, GRADE_ITEM, WORK, POLICY
    )
    assert policy is not None
    revised = replace(policy.policy, policy_revision=2, supersedes_revision=1)
    write_attempt_selection_policy_revision(scenario.root, revised)
    select_attempt_selection_policy_revision(
        scenario.root,
        WORK.class_id,
        GRADE_ITEM,
        WORK,
        POLICY,
        2,
        expected_current_policy_revision=1,
    )
    before = _files(scenario.root)
    result = _resolver(scenario).resolve(FIRST)
    assert result.status == "selection_unavailable"
    assert result.reason == "policy_stale"
    assert result.basis_sha256 != previous.basis_sha256
    assert result.eligible_items == result.related_items == ()
    assert _files(scenario.root) == before
