"""B2A orchestration tests: mock read ports, never open a workspace."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pds_core.academic_periods import AcademicPeriodRef
from pds_core.publication_records import PublicationRecord

import meridian.effective_use_authority as authority
from meridian.effective_academic_use import resolve_effective_use
from meridian.evidence import StudentSubject
from meridian.ingestion import PublicationAuthorizationDecision

from test_issue132_slice_b_effective_use import NOW, SOURCE, make_basis

STUDENT = "fictional_student"
GRADE_ITEM = "fictional_grade_item"
PERIOD = AcademicPeriodRef(school_year="2026-2027", period_id="mp1")
ROOT = Path("synthetic-not-opened")
ACCESS = PublicationAuthorizationDecision(True, "fictional_access", "1")


@pytest.fixture
def read_ports(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    basis = make_basis()
    pub = PublicationRecord(
        "1", "publication_record", SOURCE.publication_id, SOURCE.work,
        None, "academic_result_set", ("points",), "academic_results", 1,
        "synthetic_manifest_v1",
        "classes/synthetic_class/modules/scoreform/work/fictional_assessment/"
        "exports/manifests/academic_results/1.json",
        "sha256", "a" * 64, NOW, 1, None,
    )
    context = SimpleNamespace(
        publication=pub,
        referenced_registration=basis.publication_registration,
        current_registration=basis.current_registration,
        withdrawal=None,
        canonical_state="current_selectable",
    )
    authorization = SimpleNamespace(
        purpose_id="review_evidence", requested_student_ids=(STUDENT,)
    )
    snapshot = SimpleNamespace(
        current_context=context,
        stored=SimpleNamespace(snapshot=SimpleNamespace(authorization=authorization)),
        assessment=SimpleNamespace(reusable_for_current_use=True),
        cache_read_authorization=ACCESS,
        current_projection_authorization=ACCESS,
    )
    item = SimpleNamespace(
        subject=StudentSubject(STUDENT),
        provenance=SimpleNamespace(registration=basis.publication_registration),
    )
    grade = SimpleNamespace(revision=basis.grade_item)
    membership = SimpleNamespace(decision=basis.membership)
    eligibility = SimpleNamespace(
        selected=SimpleNamespace(decision=basis.eligibility),
        operative_included=True,
    )
    dependencies = SimpleNamespace(
        grade_item=grade, registration=basis.publication_registration
    )
    authorizer = Mock()
    authorizer.authorize.return_value = ACCESS
    diagnostics = SimpleNamespace(
        authorizer=authorizer, producer_registry=object(), adapter_registry=object(),
        distribution_version_resolver=object(),
    )
    mocks = {}
    for name, value in (
        ("load_authorized_projection_snapshot", snapshot),
        ("validate_authorized_evidence_source", item),
        ("get_current_academic_period_calendar_revision", 1),
        ("load_current_grade_item_revision", grade),
        ("load_current_grade_item_membership_decision", membership),
        ("validate_grade_item_membership_dependencies", dependencies),
        ("resolve_current_evidence_eligibility", eligibility),
        ("load_canonical_publication_context", context),
    ):
        mocks[name] = Mock(return_value=value)
        monkeypatch.setattr(authority, name, mocks[name])
    return SimpleNamespace(
        basis=basis, context=context, authorization=authorization, snapshot=snapshot,
        item=item, grade=grade, membership=membership, eligibility=eligibility,
        diagnostics=diagnostics, authorizer=authorizer, mocks=mocks,
    )


def observe(ports: SimpleNamespace) -> authority.CurrentGradeUseAuthority:
    return authority.load_current_grade_use_authority(
        ROOT, SOURCE, GRADE_ITEM, STUDENT, PERIOD,
        requested_student_ids=(STUDENT,), diagnostics=ports.diagnostics,
    )


def test_current_authority_still_does_not_grant_grade_use(
    read_ports: SimpleNamespace,
) -> None:
    result = observe(read_ports)
    assert result.basis.grade_item == read_ports.basis.grade_item
    assert result.basis.membership == read_ports.basis.membership
    assert result.basis.eligibility == read_ports.basis.eligibility
    assert result.basis.selected_operative
    assert result.basis.native_use == "unresolved"
    assert not resolve_effective_use("standards_proficiency", result.basis).permitted
    assert read_ports.authorizer.authorize.call_count == 2
    calls = read_ports.authorizer.authorize.call_args_list
    assert {call.args[0].operation for call in calls} == {
        "project_evidence", "read_projection_cache"
    }
    assert all(call.args[0].purpose_id == "review_evidence" for call in calls)
    assert all(call.args[0].requested_student_ids == (STUDENT,) for call in calls)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("denied", "access_denied"),
        ("stale_projection", "source_changed"),
        ("wrong_scope", "source_changed"),
        ("wrong_student", "student_mismatch"),
        ("changed_intent", "registration_changed"),
    ],
)
def test_invalid_source_stops_before_academic_reads(
    read_ports: SimpleNamespace, change: str, reason: str
) -> None:
    if change == "denied":
        read_ports.snapshot.current_projection_authorization = (
            PublicationAuthorizationDecision(
                False, "fictional_access", "1", ("authorization.denied",)
            )
        )
    elif change == "stale_projection":
        read_ports.snapshot.assessment.reusable_for_current_use = False
    elif change == "wrong_scope":
        read_ports.authorization.requested_student_ids = ()
    elif change == "wrong_student":
        read_ports.item.subject = StudentSubject("other_student")
    else:
        read_ports.context.current_registration = replace(
            read_ports.context.current_registration, academic_intent="practice"
        )
    with pytest.raises(authority.GradeUseAuthorityError) as error:
        observe(read_ports)
    assert error.value.code == reason
    read_ports.mocks["load_current_grade_item_revision"].assert_not_called()
    read_ports.mocks["resolve_current_evidence_eligibility"].assert_not_called()


def test_scope_cannot_be_broadened(
    read_ports: SimpleNamespace,
) -> None:
    with pytest.raises(authority.GradeUseAuthorityError) as error:
        authority.load_current_grade_use_authority(
            ROOT, SOURCE, GRADE_ITEM, STUDENT, PERIOD,
            requested_student_ids=("other_student",),
            diagnostics=read_ports.diagnostics,
        )
    assert error.value.code == "outside_student_scope"
    read_ports.mocks["load_authorized_projection_snapshot"].assert_not_called()


@pytest.mark.parametrize(
    ("port", "values", "code"),
    [
        ("get_current_academic_period_calendar_revision", (1, 2), "membership_changed"),
        ("load_current_grade_item_revision", ("grade", None), "membership_changed"),
        (
            "load_current_grade_item_membership_decision",
            ("membership", None), "membership_changed",
        ),
        (
            "resolve_current_evidence_eligibility",
            ("eligibility", None), "eligibility_changed",
        ),
    ],
)
def test_current_pointer_drift_blocks(
    read_ports: SimpleNamespace, port: str, values: tuple[object, ...], code: str
) -> None:
    read_ports.mocks[port].side_effect = [
        getattr(read_ports, value) if isinstance(value, str) else value
        for value in values
    ]
    with pytest.raises(authority.GradeUseAuthorityError) as error:
        observe(read_ports)
    assert error.value.code == code


def test_reauthorization_change_blocks(read_ports: SimpleNamespace) -> None:
    read_ports.authorizer.authorize.side_effect = [
        ACCESS, PublicationAuthorizationDecision(
            False, "fictional_access", "1", ("authorization.denied",)
        )
    ]
    with pytest.raises(authority.GradeUseAuthorityError) as error:
        observe(read_ports)
    assert error.value.code == "access_changed"


def test_missing_eligibility_remains_unresolved(read_ports: SimpleNamespace) -> None:
    read_ports.mocks["resolve_current_evidence_eligibility"].return_value = None
    result = observe(read_ports)
    assert result.basis.eligibility is None
    assert not result.basis.selected_operative
    assert not resolve_effective_use("conventional_grade", result.basis).permitted
