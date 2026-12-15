"""B2A orchestration tests: mock read ports, never open a workspace."""

from __future__ import annotations

import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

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


def make_ports(stack: ExitStack) -> SimpleNamespace:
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
        status="included", operative_included=True,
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
        stack.enter_context(patch.object(authority, name, mocks[name]))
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


class AuthorityTests(unittest.TestCase):
    def setUp(self) -> None:
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.ports = make_ports(stack)

    def test_current_authority_still_does_not_grant_grade_use(self) -> None:
        ports = self.ports
        result = observe(ports)
        self.assertEqual(result.basis.grade_item, ports.basis.grade_item)
        self.assertEqual(result.basis.membership, ports.basis.membership)
        self.assertEqual(result.basis.eligibility, ports.basis.eligibility)
        self.assertTrue(result.basis.selected_operative)
        self.assertEqual(result.basis.native_use, "unresolved")
        self.assertFalse(
            resolve_effective_use("standards_proficiency", result.basis).permitted
        )
        self.assertEqual(ports.authorizer.authorize.call_count, 2)
        calls = ports.authorizer.authorize.call_args_list
        self.assertEqual(
            {call.args[0].operation for call in calls},
            {"project_evidence", "read_projection_cache"},
        )
        self.assertTrue(
            all(call.args[0].purpose_id == "review_evidence" for call in calls)
        )
        self.assertTrue(
            all(call.args[0].requested_student_ids == (STUDENT,) for call in calls)
        )

    def _invalid_source(self, change: str, reason: str) -> None:
        ports = self.ports
        if change == "denied":
            ports.snapshot.current_projection_authorization = (
                PublicationAuthorizationDecision(
                    False, "fictional_access", "1", ("authorization.denied",)
                )
            )
        elif change == "stale_projection":
            ports.snapshot.assessment.reusable_for_current_use = False
        elif change == "wrong_scope":
            ports.authorization.requested_student_ids = ()
        elif change == "wrong_student":
            ports.item.subject = StudentSubject("other_student")
        else:
            ports.context.current_registration = replace(
                ports.context.current_registration, academic_intent="practice"
            )
        with self.assertRaises(authority.GradeUseAuthorityError) as error:
            observe(ports)
        self.assertEqual(error.exception.code, reason)
        ports.mocks["load_current_grade_item_revision"].assert_not_called()
        ports.mocks["resolve_current_evidence_eligibility"].assert_not_called()

    def test_denied(self) -> None:
        self._invalid_source("denied", "access_denied")

    def test_stale_projection(self) -> None:
        self._invalid_source("stale_projection", "source_changed")

    def test_wrong_scope(self) -> None:
        self._invalid_source("wrong_scope", "source_changed")

    def test_wrong_student(self) -> None:
        self._invalid_source("wrong_student", "student_mismatch")

    def test_changed_intent(self) -> None:
        self._invalid_source("changed_intent", "registration_changed")

    def test_scope_cannot_be_broadened(self) -> None:
        ports = self.ports
        with self.assertRaises(authority.GradeUseAuthorityError) as error:
            authority.load_current_grade_use_authority(
                ROOT, SOURCE, GRADE_ITEM, STUDENT, PERIOD,
                requested_student_ids=("other_student",),
                diagnostics=ports.diagnostics,
            )
        self.assertEqual(error.exception.code, "outside_student_scope")
        ports.mocks["load_authorized_projection_snapshot"].assert_not_called()

    def _drift(self, port: str, values: tuple[object, ...], code: str) -> None:
        ports = self.ports
        ports.mocks[port].side_effect = [
            getattr(ports, value) if isinstance(value, str) else value
            for value in values
        ]
        with self.assertRaises(authority.GradeUseAuthorityError) as error:
            observe(ports)
        self.assertEqual(error.exception.code, code)

    def test_calendar_drift(self) -> None:
        self._drift(
            "get_current_academic_period_calendar_revision", (1, 2),
            "membership_changed",
        )

    def test_grade_item_drift(self) -> None:
        self._drift(
            "load_current_grade_item_revision", ("grade", None),
            "membership_changed",
        )

    def test_membership_drift(self) -> None:
        self._drift(
            "load_current_grade_item_membership_decision", ("membership", None),
            "membership_changed",
        )

    def test_eligibility_drift(self) -> None:
        self._drift(
            "resolve_current_evidence_eligibility", ("eligibility", None),
            "eligibility_changed",
        )

    def test_reauthorization_change_blocks(self) -> None:
        self.ports.authorizer.authorize.side_effect = [
            ACCESS, PublicationAuthorizationDecision(
                False, "fictional_access", "1", ("authorization.denied",)
            )
        ]
        with self.assertRaises(authority.GradeUseAuthorityError) as error:
            observe(self.ports)
        self.assertEqual(error.exception.code, "access_changed")

    def test_missing_eligibility_remains_unresolved(self) -> None:
        self.ports.mocks["resolve_current_evidence_eligibility"].return_value = (
            SimpleNamespace(
                selected=None, status="no_decision", operative_included=False
            )
        )
        result = observe(self.ports)
        self.assertIsNone(result.basis.eligibility)
        self.assertFalse(result.basis.selected_operative)
        self.assertFalse(
            resolve_effective_use("conventional_grade", result.basis).permitted
        )


if __name__ == "__main__":
    unittest.main()
