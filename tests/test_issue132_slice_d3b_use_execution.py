"""D3B preparation and recovery boundary tests; no workspace I/O."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import test_issue132_slice_d3_use_batch as fixture
from test_issue132_slice_b_effective_use import make_basis

import meridian.use_decision_execution as execution
from meridian.assessment_eligibility_recovery import (
    BatchEligibilityRecoveryError,
    resume_sealed_eligibility_batch,
)
from meridian.evidence_eligibility_storage import EvidenceEligibilityDependencyError
from meridian.guided_eligibility import (
    GuidedEligibilityDependencies,
    GuidedEligibilityGradeItemChoice,
)
from meridian.guided_projection import GuidedProjectionResult
from meridian.teacher_action_contract import (
    TeacherActionBasis,
    TeacherActionPreview,
    TeacherActionScope,
    TeacherActionTarget,
)
from meridian.teacher_action_guided import PreparedGuidedAction, _identity
from meridian.use_decision_authoring import UseAuthoringReviewError

ROOT = Path("synthetic-not-opened").absolute()


class UseExecutionTests(unittest.TestCase):
    def setUp(self) -> None:
        data = fixture.UseBatchTests()
        data.setUp()
        self.review = data.review
        self.batch = data.build()
        self.plan = self.batch.plans[0]
        self.item = self.plan.items[0]
        self.proposal = next(
            p for p in self.batch.proposals if p.witness == self.item.witness
        )
        digest = self.item.reviewed_candidate_sha256
        assert digest is not None
        source = self.item.source
        target = TeacherActionTarget(
            "eligibility",
            _identity(
                "eligibility", self.plan.class_id, self.plan.grade_item_id,
                source.work.module_id, source.work.work_id,
                source.publication_id, source.item_id,
            ),
            self.proposal.preview.decision.eligibility_revision,
            digest,
            self.item.witness.selected_revision,
            self.item.witness.selected_sha256,
        )
        self.action = Mock(spec=PreparedGuidedAction)
        self.action.preview = TeacherActionPreview(
            "1" * 32, "eligibility",
            TeacherActionScope(
                "a" * 64, self.plan.class_id, self.plan.grade_item_id,
                "2026-2027", self.plan.academic_period_id, "b" * 64, "c" * 64,
            ),
            self.plan.actor, target,
            (TeacherActionBasis("canonical_source", "d" * 64, "e" * 64),),
            digest,
        )
        assignment = self.review.membership.academic_period
        assert assignment is not None
        self.authority = SimpleNamespace(
            basis=replace(
                make_basis(), source=source, eligibility=None,
                selected_operative=False,
            ),
            student_id=self.item.student_id,
            authorized=Mock(),
            period=assignment.period,
            calendar_revision=assignment.calendar_revision,
        )
        self.prepared = GuidedProjectionResult(
            "review_evidence", (), "existing", Mock()
        )
        self.grade = GuidedEligibilityGradeItemChoice(
            self.plan.grade_item_id, "Fictional work",
            "standards_and_conventional", "Fictional work",
        )
        self.context = SimpleNamespace(
            row=SimpleNamespace(source=source, selected_eligibility_revision=None),
            review=SimpleNamespace(
                membership_revision=self.plan.membership_revision,
                academic_period_id=self.plan.academic_period_id,
            ),
        )
        self.ports = {
            "confirm_reviewed_use_batch": Mock(return_value=self.batch),
            "load_current_grade_use_authority": Mock(return_value=self.authority),
            "preview_reviewed_use_decision": Mock(return_value=self.proposal),
            "load_guided_eligibility_context": Mock(return_value=self.context),
        }

    def prepare(self) -> PreparedGuidedAction:
        with patch.multiple(execution, **self.ports):
            return execution.prepare_confirmed_use_batch_item(
                ROOT, self.batch,
                confirmation_sha256=self.batch.confirmation_sha256,
                item_id=self.item.source.item_id,
                fresh_review=self.review, prepared=self.prepared,
                grade_item=self.grade, diagnostics=Mock(),
                dependencies=GuidedEligibilityDependencies(),
            )

    def test_exact_preparation_binding(self) -> None:
        with patch.object(
            execution, "prepare_eligibility_action", return_value=self.action
        ) as prepare:
            self.assertIs(self.prepare(), self.action)
            self.assertEqual(
                prepare.call_args.kwargs["reviewed_candidate_sha256"],
                self.item.reviewed_candidate_sha256,
            )
            self.assertIsNone(prepare.call_args.kwargs["reviewed_selected_sha256"])
            self.assertIs(
                prepare.call_args.args[1].authorized, self.authority.authorized
            )
        self.action.apply.assert_not_called()

    def test_changed_candidate_or_pointer_rejected(self) -> None:
        original = self.action.preview
        for changes in (
            {"candidate_sha256": "f" * 64},
            {"expected_current_revision": 1, "expected_current_sha256": "f" * 64},
            {"revision": 2},
        ):
            with self.subTest(changes=changes):
                self.action.preview = replace(
                    original, target=replace(original.target, **changes)
                )
                with self.assertRaises(UseAuthoringReviewError):
                    execution.validate_use_action_binding(
                        self.plan, self.item, self.proposal, self.action
                    )

    def test_stale_authority_stops_before_preparation(self) -> None:
        self.authority.basis = replace(self.authority.basis, membership=None)
        with patch.object(execution, "prepare_eligibility_action") as prepare:
            with self.assertRaises(UseAuthoringReviewError):
                self.prepare()
            prepare.assert_not_called()

    def test_changed_second_preview_stops_before_preparation(self) -> None:
        self.ports["preview_reviewed_use_decision"].return_value = replace(
            self.proposal,
            preview=replace(
                self.proposal.preview,
                decision=replace(self.proposal.preview.decision, rationale="Changed"),
            ),
        )
        with patch.object(execution, "prepare_eligibility_action") as prepare:
            with self.assertRaises(UseAuthoringReviewError):
                self.prepare()
            prepare.assert_not_called()

    def test_real_canonical_preparer_interlocked(self) -> None:
        with patch(
            "meridian.teacher_action_guided.load_current_grade_item_membership_decision"
        ) as read:
            with self.assertRaises(EvidenceEligibilityDependencyError):
                self.prepare()
            read.assert_not_called()

    def test_scope_change_stops_before_authority_read(self) -> None:
        self.prepared = replace(self.prepared, requested_student_ids=("different",))
        with self.assertRaises(UseAuthoringReviewError):
            self.prepare()
        self.ports["load_current_grade_use_authority"].assert_not_called()

    def test_explicit_recovery_refused_before_reconciliation(self) -> None:
        with patch(
            "meridian.assessment_eligibility_recovery."
            "reconcile_sealed_eligibility_batch"
        ) as reconcile:
            with self.assertRaises(BatchEligibilityRecoveryError):
                resume_sealed_eligibility_batch(
                    ROOT, self.plan, confirmed=True,
                    authorized_loader=Mock(), actor_checker=Mock(),
                )
            reconcile.assert_not_called()
            cancelled = resume_sealed_eligibility_batch(
                ROOT, self.plan, confirmed=False,
                authorized_loader=Mock(), actor_checker=Mock(),
            )
            self.assertEqual(cancelled.stop_reason, "cancelled_without_io")
            reconcile.assert_not_called()


if __name__ == "__main__":
    unittest.main()
