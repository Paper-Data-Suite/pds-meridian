"""D2 proposal and activation interlock; mocked ports, no workspace I/O."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import NOW, make_basis
from test_issue132_slice_c1_use_review import build, sample
from test_issue132_slice_d1_use_transition import witness

import meridian.use_decision_authoring as authoring
from meridian.effective_academic_use import policy_reference_for_scope
from meridian.evidence_eligibility import EvidenceEligibilityPolicyReference
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityDependencyError,
    require_use_policy_activation_ready,
    write_evidence_eligibility_revision,
)
from meridian.new_evidence_eligibility_workflow import (
    NewEvidenceEligibilityAuthoringPreview,
)
from meridian.teacher_action_contract import TeacherActionActor

ROOT = Path("synthetic-not-opened")
ACTOR = TeacherActionActor("fictional_teacher", "f" * 64, "saved")


class UseAuthoringTests(unittest.TestCase):
    def setUp(self) -> None:
        raw, inventory = sample()
        self.review = build(raw, inventory)
        self.row = self.review.rows[0]
        self.decision = make_basis().eligibility
        assert self.decision is not None
        self.decision = replace(
            self.decision, source=self.row.item.source,
            policy=policy_reference_for_scope("conventional"),
        )
        self.witness = witness(self.decision, None)
        basis = replace(
            make_basis(), source=self.row.item.source, eligibility=None,
            selected_operative=False,
        )
        assignment = self.review.membership.academic_period
        assert assignment is not None
        self.authority = SimpleNamespace(
            basis=basis, evidence=inventory.items[0], authorized=Mock(),
            student_id=self.row.item.student_id, period=assignment.period,
            calendar_revision=assignment.calendar_revision,
        )
        self.preview = Mock(
            return_value=NewEvidenceEligibilityAuthoringPreview(self.decision, None)
        )
        self.loader = Mock(return_value=self.authority)
        self.ports = {
            "bind_reviewed_actor": Mock(return_value=ACTOR),
            "load_current_grade_use_authority": self.loader,
            "project_new_evidence_review": Mock(),
            "preview_new_evidence_eligibility_revision": self.preview,
        }

    def observe(
        self, *, replace_existing: bool = False
    ) -> authoring.ReviewedUseProposal:
        with patch.multiple(authoring, **self.ports):
            return authoring.preview_reviewed_use_decision(
                ROOT, self.review, self.witness, "conventional", ACTOR,
                replace_existing=replace_existing, requested_student_ids=(),
                diagnostics=Mock(), decided_at=NOW,
            )

    def test_proposal_reuses_canonical_preview_and_exact_policy(self) -> None:
        result = self.observe()
        self.assertEqual(result.transition.status, "action")
        self.assertEqual(result.preview.decision, self.decision)
        self.assertEqual(self.preview.call_args.kwargs["policy_id"],
                         "teacher_use_conventional")
        self.assertEqual(self.preview.call_args.kwargs["item_id"],
                         self.row.item.source.item_id)

    def test_changed_membership_stops_before_canonical_preview(self) -> None:
        self.authority.basis = replace(self.authority.basis, membership=None)
        with self.assertRaises(authoring.UseAuthoringReviewError):
            self.observe()
        self.preview.assert_not_called()

    def test_prior_pointer_change_stops_before_canonical_preview(self) -> None:
        self.authority.basis = replace(
            self.authority.basis, eligibility=self.decision,
        )
        with self.assertRaises(authoring.UseAuthoringReviewError):
            self.observe()
        self.preview.assert_not_called()

    def test_changed_native_support_stops_before_canonical_preview(self) -> None:
        with patch.object(
            authoring, "assess_native_grade_candidate",
            return_value=SimpleNamespace(observation="blocked"),
        ):
            with self.assertRaises(authoring.UseAuthoringReviewError):
                self.observe()
        self.preview.assert_not_called()

    def test_canonical_preview_cannot_change_scope(self) -> None:
        self.preview.return_value = NewEvidenceEligibilityAuthoringPreview(
            replace(self.decision, policy=policy_reference_for_scope("both")), None
        )
        with self.assertRaises(authoring.UseAuthoringReviewError):
            self.observe()

    def test_activation_interlock_blocks_all_explicit_versions_before_io(self) -> None:
        for reference in (
            policy_reference_for_scope("standards"),
            policy_reference_for_scope("conventional"),
            policy_reference_for_scope("both"),
            policy_reference_for_scope("non_grade"),
            EvidenceEligibilityPolicyReference("teacher_use_both", "2"),
        ):
            with self.subTest(policy=reference):
                candidate = replace(self.decision, policy=reference)
                with self.assertRaises(EvidenceEligibilityDependencyError):
                    require_use_policy_activation_ready(candidate)
                with self.assertRaises(EvidenceEligibilityDependencyError):
                    write_evidence_eligibility_revision(
                        ROOT, candidate, authorized_snapshot=Mock()
                    )

    def test_legacy_policy_not_interlocked(self) -> None:
        require_use_policy_activation_ready(
            replace(self.decision, policy=EvidenceEligibilityPolicyReference(
                "teacher_local_eligibility", "1"
            ))
        )


if __name__ == "__main__":
    unittest.main()
