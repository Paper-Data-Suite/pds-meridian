"""D3A exact mixed-scope confirmation: mocked ports; no workspace I/O."""

from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import NOW, make_basis
from test_issue132_slice_c1_use_review import build, sample
from test_issue132_slice_d1_use_transition import witness

import meridian.use_decision_batch as batch
from meridian.assessment_eligibility_execution import (
    _plan_digest,
    execute_batch_eligibility_plan,
)
from meridian.assessment_eligibility_plan import (
    BatchEligibilityReviewPlan,
    BatchEligibilitySelection,
    build_batch_eligibility_plan,
)
from meridian.effective_academic_use import policy_reference_for_scope
from meridian.guided_eligibility import DEFAULT_GUIDED_ELIGIBILITY_POLICIES
from meridian.new_evidence_eligibility_workflow import (
    NewEvidenceEligibilityAuthoringPreview,
)
from meridian.teacher_action_contract import TeacherActionActor
from meridian.use_decision_authoring import ReviewedUseProposal, UseAuthoringReviewError
from meridian.use_decision_transition import UseDecisionTransition

ROOT = Path("synthetic-not-opened")
ACTOR = TeacherActionActor("fictional_teacher", "f" * 64, "saved")


class UseBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.review = build(*sample())
        basis = make_basis()
        assert basis.eligibility is not None
        self.points = replace(
            basis.eligibility,
            source=self.review.rows[0].item.source,
            policy=policy_reference_for_scope("conventional"),
        )
        self.correctness = replace(
            self.points,
            source=self.review.rows[1].item.source,
            policy=policy_reference_for_scope("standards"),
        )
        self.choices = (
            batch.UseBatchChoice(witness(self.points, None), "conventional"),
            batch.UseBatchChoice(witness(self.correctness, None), "standards"),
        )
        self.proposals = tuple(
            ReviewedUseProposal(
                NewEvidenceEligibilityAuthoringPreview(decision, None),
                choice.witness,
                ACTOR,
                UseDecisionTransition("action", "new_decision", choice.scope, None),
            )
            for choice, decision in zip(
                self.choices, (self.points, self.correctness), strict=True
            )
        )
        self.previews = Mock(side_effect=self._preview)

    def _preview(self, root, review, pointer, scope, actor, **kwargs):
        return next(p for p in self.proposals if p.witness == pointer)

    def build(
        self, choices: tuple[batch.UseBatchChoice, ...] | None = None
    ) -> batch.ReviewedUseBatch:
        with patch.object(batch, "preview_reviewed_use_decision", self.previews):
            return batch.build_reviewed_use_batch(
                ROOT,
                self.review,
                self.choices if choices is None else choices,
                ACTOR,
                requested_student_ids=(),
                diagnostics=Mock(),
                decided_at=NOW,
            )

    def test_mixed_scopes_have_exact_disjoint_plans_and_candidate_hashes(self) -> None:
        result = self.build()
        self.assertEqual(len(result.plans), 2)
        self.assertEqual(result.action_count, 2)
        self.assertEqual(
            tuple(p.policy.policy_id for p in result.plans),
            ("teacher_use_standards", "teacher_use_conventional"),
        )
        for plan in result.plans:
            self.assertEqual(_plan_digest(plan), plan.plan_sha256)
            self.assertIsNotNone(plan.items[0].reviewed_candidate_sha256)
        self.assertEqual(result, self.build(tuple(reversed(self.choices))))

    def test_duplicate_choice_rejected_before_read(self) -> None:
        with self.assertRaises(UseAuthoringReviewError):
            self.build((self.choices[0], self.choices[0]))
        self.previews.assert_not_called()

    def test_blocked_proposal_does_not_yield_partial_batch(self) -> None:
        self.proposals = (
            replace(
                self.proposals[0],
                transition=UseDecisionTransition(
                    "blocked", "replacement_required", "conventional", "both"
                ),
            ),
            self.proposals[1],
        )
        with self.assertRaises(UseAuthoringReviewError):
            self.build()

    def test_cancellation_never_refreshes(self) -> None:
        reviewed = self.build()
        with patch.object(batch, "build_reviewed_use_batch") as rebuild:
            result = batch.confirm_reviewed_use_batch(
                ROOT,
                reviewed,
                confirmed=False,
                confirmation_sha256="",
                fresh_review=self.review,
                diagnostics=Mock(),
            )
            self.assertIsNone(result)
            rebuild.assert_not_called()

    def test_confirmation_reproduces_exact_candidate(self) -> None:
        reviewed = self.build()
        with patch.object(batch, "preview_reviewed_use_decision", self.previews):
            result = batch.confirm_reviewed_use_batch(
                ROOT,
                reviewed,
                confirmed=True,
                confirmation_sha256=reviewed.confirmation_sha256,
                fresh_review=self.review,
                diagnostics=Mock(),
            )
        self.assertEqual(result, reviewed)

    def test_changed_candidate_digest_cannot_be_confirmed(self) -> None:
        reviewed = self.build()
        plan = reviewed.plans[0]
        item = replace(plan.items[0], reviewed_candidate_sha256="e" * 64)
        changed = replace(
            reviewed, plans=(replace(plan, items=(item,)), reviewed.plans[1])
        )
        with patch.object(batch, "build_reviewed_use_batch") as rebuild:
            with self.assertRaises(UseAuthoringReviewError):
                batch.confirm_reviewed_use_batch(
                    ROOT,
                    changed,
                    confirmed=True,
                    confirmation_sha256=reviewed.confirmation_sha256,
                    fresh_review=self.review,
                    diagnostics=Mock(),
                )
            rebuild.assert_not_called()

    def test_rebuilt_batch_must_equal_original_review(self) -> None:
        reviewed = self.build()
        with patch.object(
            batch,
            "build_reviewed_use_batch",
            return_value=replace(reviewed, confirmation_sha256="e" * 64),
        ):
            with self.assertRaises(UseAuthoringReviewError):
                batch.confirm_reviewed_use_batch(
                    ROOT,
                    reviewed,
                    confirmed=True,
                    confirmation_sha256=reviewed.confirmation_sha256,
                    fresh_review=self.review,
                    diagnostics=Mock(),
                )

    def test_legacy_hash_and_builder_unchanged(self) -> None:
        choice = self.choices[0]
        plan = build_batch_eligibility_plan(
            self.review.eligibility_review,
            BatchEligibilitySelection(
                (choice.witness.source.item_id,), "included"
            ),
            actor=ACTOR,
            policy=DEFAULT_GUIDED_ELIGIBILITY_POLICIES[0],
            witnesses=(choice.witness,),
        )
        self.assertIsNone(plan.items[0].reviewed_candidate_sha256)
        self.assertEqual(_plan_digest(plan), legacy_digest(plan))
        self.assertEqual(plan.plan_sha256, legacy_digest(plan))

    def test_explicit_plan_cannot_reach_legacy_executor(self) -> None:
        plan = self.build().plans[0]
        with patch(
            "meridian.assessment_eligibility_execution."
            "project_assessment_eligibility_review"
        ) as read:
            outcome = execute_batch_eligibility_plan(
                ROOT,
                plan,
                confirmed=True,
                prepared=Mock(),
                grade_item=Mock(),
                dependencies=Mock(),
            )
            self.assertTrue(outcome.stopped)
            self.assertEqual(outcome.stop_reason, "explicit_use_activation_not_ready")
            self.assertEqual(outcome.verified_current_count, 0)
            read.assert_not_called()


def legacy_digest(plan: BatchEligibilityReviewPlan) -> str:
    """Frozen #125-C digest formula, independent of the new optional field."""
    raw = {
        "review": plan.roster_and_source_sha256,
        "actor": (plan.actor.actor_id, plan.actor.profile_sha256, plan.actor.source),
        "policy": (plan.policy.policy_id, plan.policy.policy_version),
        "membership_sha256": plan.membership_sha256,
        "items": [
            (
                item.source.item_id,
                item.witness.selected_revision,
                item.witness.selected_sha256,
                item.disposition,
                item.reason_codes,
                item.rationale,
                item.replace_existing,
                item.status,
            )
            for item in plan.items
        ],
    }
    return hashlib.sha256(
        json.dumps(
            raw, ensure_ascii=True, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
    ).hexdigest()


if __name__ == "__main__":
    unittest.main()
