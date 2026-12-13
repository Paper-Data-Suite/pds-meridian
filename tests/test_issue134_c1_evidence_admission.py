"""#134 C1: descriptive facts and exact item restrictions on native evidence."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from test_issue126_slicei1_native_scoreform_29x6 import FIRST, RETAKE, STUDENTS, WORK
from test_issue126_slicei2a_native_correction_current import (
    GRADE_ITEM,
    NativeScenario,
    _setup,
)
from test_issue133_a3_native_scoreform_report9 import _files
from test_issue134_b1_attempt_resolution import _resolver, _select
from test_issue134_b2_reassessment_authority import _relationship

from meridian.evidence import EvidenceItem, NativePointValue
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityStorageReadError,
    list_current_evidence_eligibility_for_items,
    load_current_evidence_eligibility_decision,
    select_evidence_eligibility_revision,
    write_evidence_eligibility_revision,
)


@pytest.fixture
def scenario(tmp_path: Path) -> NativeScenario:
    value = _setup(tmp_path / "synthetic_134_c1")
    rebuild_academic_catalog(value.root)
    return value


def _restrict(
    scenario: NativeScenario, item: EvidenceItem, *, current: bool = True
) -> None:
    scope = (scenario.root, WORK.class_id, GRADE_ITEM)
    template = load_current_evidence_eligibility_decision(
        *scope, scenario.item_sources[0]
    )
    assert template is not None
    source = replace(template.decision.source, item_id=item.item_id)
    decision = replace(
        template.decision,
        source=source,
        disposition="excluded",
        reason_codes=("teacher_excluded",),
        rationale="Synthetic explicit restriction.",
    )
    authorized = scenario.prepared.authorized
    write_evidence_eligibility_revision(
        scenario.root, decision, authorized_snapshot=authorized
    )
    if current:
        select_evidence_eligibility_revision(
            *scope,
            source,
            1,
            authorized_snapshot=authorized,
            expected_current_eligibility_revision=None,
        )


def _response(scenario: NativeScenario, student: str, attempt: str) -> EvidenceItem:
    inventory = scenario.prepared.authorized.stored.snapshot.inventory
    return next(
        item
        for item in inventory.for_student(student)
        if item.target.target_id == "question_1"
        and item.target.parent_target is not None
        and item.target.parent_target.target_id == attempt
        and item.result_kind == "selected_response"
    )


def _question_count(items: tuple[EvidenceItem, ...]) -> int:
    return sum(item.result_kind == "question_correctness" for item in items)


def test_native_selected_correction_admits_descriptive_children(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    before = _files(scenario.root)
    resolver = _resolver(scenario)
    resolved = resolver.resolve(FIRST)
    admitted = resolver.admit(FIRST)
    assert len(resolved.eligible_items) == 1
    assert len(admitted.items) == 14
    assert _question_count(admitted.items) == 6
    assert all(
        item.target.target_id == "attempt_2"
        or (
            item.target.parent_target is not None
            and item.target.parent_target.target_id == "attempt_2"
        )
        for item in admitted.items
    )
    assert admitted.withheld_items == 0
    assert admitted.reason == "verified_selection"
    assert resolver.admit(RETAKE).items == ()
    ordinary = resolver.admit(STUDENTS[2])
    assert len(ordinary.items) == 14
    assert ordinary.reason == "no_decision"
    assert _resolver(scenario).admit(FIRST).basis_sha256 == admitted.basis_sha256
    assert _files(scenario.root) == before


def test_explicit_child_exclusion_withholds_complete_question(
    scenario: NativeScenario,
) -> None:
    _select(scenario, (2,))
    previous = _resolver(scenario).admit(FIRST)
    _restrict(scenario, _response(scenario, FIRST, "attempt_2"))
    before = _files(scenario.root)
    resolver = _resolver(scenario)
    assert resolver.resolve(FIRST).status == "selected_single"
    admitted = resolver.admit(FIRST)
    assert admitted.reason == "native_evidence_restricted"
    assert admitted.withheld_items == 2
    assert len(admitted.items) == 12
    assert _question_count(admitted.items) == 5
    assert not any(item.target.target_id == "question_1" for item in admitted.items)
    assert any(item.value == NativePointValue(6, 6) for item in admitted.items)
    assert admitted.basis_sha256 != previous.basis_sha256
    assert _files(scenario.root) == before


@pytest.mark.parametrize("review", [True, False])
def test_restricted_observed_single_does_not_fall_back_to_correctness(
    scenario: NativeScenario, review: bool
) -> None:
    student = STUDENTS[2]
    _restrict(scenario, _response(scenario, student, "attempt_1"))
    before = _files(scenario.root)
    resolver = _resolver(scenario, review=review)
    assert resolver.resolve(student).status == "observed_single"
    admitted = resolver.admit(student)
    assert admitted.reason == "native_evidence_restricted"
    assert admitted.withheld_items == 2
    assert _question_count(admitted.items) == 5
    assert any(item.value == NativePointValue(5, 6) for item in admitted.items)
    assert _files(scenario.root) == before


def test_unselected_child_restriction_is_not_current(scenario: NativeScenario) -> None:
    _select(scenario, (2,))
    _restrict(scenario, _response(scenario, FIRST, "attempt_2"), current=False)
    before = _files(scenario.root)
    admitted = _resolver(scenario).admit(FIRST)
    assert admitted.withheld_items == 0
    assert _question_count(admitted.items) == 6
    assert _files(scenario.root) == before


def test_excluded_native_total_withholds_observed_single(
    scenario: NativeScenario,
) -> None:
    student = STUDENTS[2]
    inventory = scenario.prepared.authorized.stored.snapshot.inventory
    total = next(
        item
        for item in inventory.for_student(student)
        if item.result_kind == "attempt_points"
    )
    _restrict(scenario, total)
    before = _files(scenario.root)
    admitted = _resolver(scenario).admit(student)
    assert admitted.items == ()
    assert admitted.withheld_items == 14
    assert admitted.reason == "native_evidence_restricted"
    assert _files(scenario.root) == before


@pytest.mark.parametrize("mode,expected", [("replace", 6), ("retain", None)])
def test_reassessment_admission_never_invents_reduction(
    scenario: NativeScenario, mode: str, expected: int | None
) -> None:
    _select(scenario, (1, 2))
    _relationship(scenario, mode)
    before = _files(scenario.root)
    admitted = _resolver(scenario).admit(FIRST)
    if expected is None:
        assert admitted.items == ()
    else:
        assert _question_count(admitted.items) == 6
        assert any(
            item.value == NativePointValue(expected, 6) for item in admitted.items
        )
    assert _files(scenario.root) == before


def test_current_restriction_lookup_exact_scope_and_bound(
    scenario: NativeScenario,
) -> None:
    source = scenario.item_sources[0]
    scope = (scenario.root, WORK.class_id, GRADE_ITEM, WORK)
    before = _files(scenario.root)
    found = list_current_evidence_eligibility_for_items(
        *scope, scenario.publication_id, frozenset({source.item_id})
    )
    assert len(found) == 1
    assert found[0].decision.source == source
    with pytest.raises(EvidenceEligibilityStorageReadError, match="bounded source"):
        list_current_evidence_eligibility_for_items(
            *scope,
            scenario.publication_id,
            frozenset({source.item_id}),
            maximum_source_families=1,
        )
    assert _files(scenario.root) == before
