"""E1 consumer admission tests; fictional model data and mocked readers only."""

from __future__ import annotations

import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Literal, cast
from unittest.mock import Mock, patch

from pds_core.academic_work_registrations import (
    AcademicWorkIntent,
    AcademicWorkRegistration,
)
from test_issue132_slice_b2b_native_use import ATTEMPT, STUDENT, item
from test_issue132_slice_b_effective_use import SOURCE, make_basis

import meridian.conventional_grade_assembly as assembly
from meridian.conventional_grade import (
    ConventionalGradeItemInput,
    ConventionalGradeProvenanceReference,
    _resolve_item_result,
)
from meridian.evidence import EvidenceInventory, NativePointValue
from meridian.evidence_eligibility import EvidenceEligibilityPolicyReference
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityResolution,
    StoredEvidenceEligibilityDecision,
)
from meridian.grade_item_membership_storage import StoredGradeItemMembershipDecision
from meridian.grade_policy import (
    GradePolicyItemParticipation,
    GradePolicyItemReference,
    GradeStateTreatment,
)
from meridian.projection_cache import AuthorizedProjectionSnapshot
from meridian.reassessment_storage import ReassessmentResolution

ROOT = Path("synthetic-not-opened")


class ConventionalUseTests(unittest.TestCase):
    def setUp(self) -> None:
        basis = make_basis()
        assert basis.grade_item is not None
        assert basis.membership is not None
        assert basis.eligibility is not None
        assert basis.publication_registration is not None
        self.basis = basis
        self.registration = basis.publication_registration
        self.grade = basis.grade_item
        self.membership = cast(
            StoredGradeItemMembershipDecision,
            SimpleNamespace(
                decision=basis.membership,
                decision_sha256=basis.eligibility.membership_revision_sha256,
            ),
        )
        self.participation = GradePolicyItemParticipation(
            GradePolicyItemReference(
                self.grade.class_id, self.grade.grade_item_id,
                self.grade.grade_item_revision,
                basis.membership.grade_item_revision_sha256,
            ),
            None, None, Decimal("6"),
        )

    def assemble_missing(
        self,
        registration: AcademicWorkRegistration | None,
        status: Literal["missing", "unavailable", "not_supplied"],
    ) -> ConventionalGradeItemInput:
        assignment = self.membership.decision.academic_period
        assert assignment is not None
        specs = () if status == "not_supplied" else (
            assembly.ConventionalGradeWorkEvidenceSpec(
                self.grade.grade_item_id, SOURCE.work, status
            ),
        )
        with patch.multiple(
            assembly,
            list_grade_item_membership_work_refs=Mock(return_value=(SOURCE.work,)),
            load_current_grade_item_membership_decision=Mock(
                return_value=self.membership
            ),
            load_current_academic_work_registration=Mock(return_value=registration),
            _assemble_available_work=Mock(
                side_effect=AssertionError("No available work should be opened")
            ),
        ):
            return assembly._assemble_policy_item(
                root=ROOT, class_id=self.grade.class_id, student_id=STUDENT,
                target_period=assignment.period,
                calendar_revision=assignment.calendar_revision,
                participation=self.participation, work_evidence=specs,
            )

    def test_non_grade_work_never_becomes_missing_or_zero(self) -> None:
        for intent in ("diagnostic", "practice", "feedback_only", "reporting_only"):
            for status in ("missing", "unavailable", "not_supplied"):
                with self.subTest(intent=intent, status=status):
                    registration = replace(
                        self.registration,
                        academic_intent=cast(AcademicWorkIntent, intent),
                    )
                    result = self.assemble_missing(registration, status)
                    self.assertEqual(result.status, "not_applicable")
                    self.assertIsNone(result.earned)
                    self.assertIsNone(result.possible)
                    self.assertIn("academic_use_non_grade_work", result.reason_codes)
                    treatment = GradeStateTreatment(
                        missing="zero", pending="blocking", incomplete="zero",
                        excused="exclude", excluded="exclude",
                        not_applicable="exclude",
                        insufficient_evidence="blocking", unavailable="blocking",
                        withdrawn="blocking", invalid="blocking", unresolved="blocking",
                    )
                    resolved = _resolve_item_result(result, treatment)
                    self.assertEqual(resolved.action, "exclude")
                    self.assertIsNone(resolved.earned)
                    self.assertIsNone(resolved.possible)

    def test_non_grade_work_cannot_mask_actual_missing_work(self) -> None:
        signals = [
            assembly._StateSignal(
                "not_applicable", "academic_use_non_grade_work", (), False
            ),
            assembly._StateSignal(
                "missing", "work_has_no_student_evidence", (), False
            ),
        ]
        self.assertEqual(assembly._strongest_state(signals, default="missing"),
                         "missing")

    def test_formative_missing_semantics_unchanged(self) -> None:
        result = self.assemble_missing(self.registration, "missing")
        self.assertEqual(result.status, "missing")
        self.assertEqual(result.reason_codes, ("work_has_no_student_evidence",))

    def test_registration_drift_does_not_become_missing(self) -> None:
        for registration in (
            None,
            replace(self.registration, registration_revision=2),
            replace(self.registration, lifecycle="planned"),
        ):
            with self.subTest(registration=registration):
                result = self.assemble_missing(registration, "missing")
                self.assertEqual(result.status, "unresolved")
                self.assertIsNone(result.earned)

    def observe(
        self, earned: int, policy: str, *, allowed: bool = True
    ) -> tuple[
        tuple[
            tuple[assembly._PointObservation, ...],
            tuple[assembly._StateSignal, ...],
            tuple[ConventionalGradeProvenanceReference, ...],
        ],
        Mock,
    ]:
        evidence = item("scoreform", "attempt_points", NativePointValue(earned, 6),
                        ATTEMPT)
        decision = self.basis.eligibility
        assert decision is not None
        decision = replace(
            decision, policy=EvidenceEligibilityPolicyReference(policy, "1")
        )
        selected = cast(
            StoredEvidenceEligibilityDecision,
            SimpleNamespace(decision=decision, decision_sha256="b" * 64),
        )
        resolution = EvidenceEligibilityResolution(
            "included", selected, decision.source_state, 1, True
        )
        snapshot = cast(
            AuthorizedProjectionSnapshot,
            SimpleNamespace(
                current_context=SimpleNamespace(
                    referenced_registration=self.registration,
                    current_registration=self.registration,
                    canonical_state="current_selectable",
                ),
                stored=SimpleNamespace(
                    cache_key=SOURCE.cache_key,
                    snapshot_digest=SOURCE.snapshot_digest,
                    snapshot=SimpleNamespace(
                        source=SimpleNamespace(
                            publication=evidence.provenance.publication
                        ),
                        inventory=EvidenceInventory((evidence,)),
                        authorization=SimpleNamespace(requested_student_ids=()),
                    ),
                ),
                cache_read_authorization=SimpleNamespace(allowed=allowed),
                current_projection_authorization=SimpleNamespace(allowed=allowed),
                assessment=SimpleNamespace(reusable_for_current_use=True),
            ),
        )
        attempts = Mock(
            return_value=assembly._SnapshotResolution(
                snapshot, cast(ReassessmentResolution, SimpleNamespace(
                    status="not_applicable", operative_reassessment=False
                )), frozenset(), (),
            )
        )
        with patch.multiple(
            assembly,
            resolve_current_evidence_eligibility=Mock(return_value=resolution),
            load_current_grade_item_revision=Mock(
                return_value=SimpleNamespace(revision=self.grade)
            ),
            _resolve_snapshot_reassessment=attempts,
        ):
            result = assembly._assemble_available_work(
                root=ROOT, class_id=self.grade.class_id,
                grade_item_id=self.grade.grade_item_id, student_id=STUDENT,
                work=SOURCE.work, membership=self.membership,
                registration=self.registration, snapshots=(snapshot,),
            )
        return result, attempts

    def test_scope_excluded_extreme_scores_never_contribute(self) -> None:
        for policy in ("teacher_use_standards", "teacher_use_non_grade"):
            for earned in (0, 6):
                with self.subTest(policy=policy, earned=earned):
                    (points, signals, _), attempts = self.observe(earned, policy)
                    self.assertEqual(points, ())
                    self.assertEqual({s.state for s in signals}, {"not_applicable"})
                    attempts.assert_not_called()

    def test_compatible_explicit_points_still_reach_attempt_filter(self) -> None:
        for policy in ("teacher_use_conventional", "teacher_use_both"):
            (points, signals, _), attempts = self.observe(6, policy)
            self.assertEqual(tuple(p.value.earned for p in points), (6,))
            self.assertEqual(signals, ())
            attempts.assert_called_once()

    def test_unverified_access_or_unknown_explicit_policy_not_numeric(self) -> None:
        for policy, allowed in (
            ("teacher_use_unknown", True),
            ("teacher_use_conventional", False),
        ):
            (points, signals, _), _ = self.observe(6, policy, allowed=allowed)
            self.assertEqual(points, ())
            self.assertTrue(any(s.state == "unresolved" for s in signals))

    def test_legacy_compatible_points_remain_unchanged_for_now(self) -> None:
        (points, signals, _), attempts = self.observe(6, "teacher_local_eligibility")
        self.assertEqual(tuple(p.value.earned for p in points), (6,))
        self.assertEqual(signals, ())
        attempts.assert_called_once()


if __name__ == "__main__":
    unittest.main()
