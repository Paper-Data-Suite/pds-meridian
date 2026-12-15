"""D1 prospective use-transition regressions; no workspace I/O."""

from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from typing import cast

from test_issue132_slice_b_effective_use import make_basis

from meridian.assessment_eligibility_plan import BatchEligibilityPointerWitness
from meridian.effective_academic_use import (
    UsePolicyScope,
    policy_reference_for_scope,
)
from meridian.evidence_eligibility import (
    EvidenceEligibilityDecision,
    EvidenceEligibilityPolicyReference,
    evidence_eligibility_decision_to_json_bytes,
)
from meridian.use_decision_transition import (
    UseDecisionTransition,
    classify_use_decision_transition,
)


def decision() -> EvidenceEligibilityDecision:
    value = make_basis().eligibility
    assert value is not None
    return value


def witness(
    proposed: EvidenceEligibilityDecision,
    selected: EvidenceEligibilityDecision | None,
) -> BatchEligibilityPointerWitness:
    return BatchEligibilityPointerWitness(
        proposed.source,
        selected.eligibility_revision if selected is not None else None,
        hashlib.sha256(
            evidence_eligibility_decision_to_json_bytes(selected)
        ).hexdigest() if selected is not None else None,
        proposed.membership_revision,
        proposed.membership_revision_sha256,
    )


def classify(
    selected: EvidenceEligibilityDecision | None,
    proposed: EvidenceEligibilityDecision,
    *,
    replacement: bool = False,
) -> UseDecisionTransition:
    return classify_use_decision_transition(
        selected=selected,
        proposed=proposed,
        witness=witness(proposed, selected),
        replace_existing=replacement,
    )


class UseTransitionTests(unittest.TestCase):
    def test_first_explicit_use_is_new_action(self) -> None:
        result = classify(None, decision())
        self.assertEqual((result.status, result.reason), ("action", "new_decision"))
        self.assertEqual(result.proposed_scope, "both")

    def test_matching_include_is_unchanged_only_with_same_policy(self) -> None:
        old = decision()
        new = replace(old, eligibility_revision=2, supersedes_revision=1)
        self.assertEqual(classify(old, new).status, "unchanged")
        for scope in ("standards", "conventional", "non_grade"):
            with self.subTest(scope=scope):
                proposal = replace(
                    new, policy=policy_reference_for_scope(cast(UsePolicyScope, scope))
                )
                self.assertEqual(
                    classify(old, proposal).reason, "replacement_required"
                )
                result = classify(old, proposal, replacement=True)
                self.assertEqual(
                    (result.status, result.reason),
                    ("action", "explicit_replacement"),
                )
                self.assertEqual(result.previous_scope, "both")
                self.assertEqual(result.proposed_scope, scope)

    def test_legacy_include_requires_deliberate_replacement(self) -> None:
        old = replace(
            decision(),
            policy=EvidenceEligibilityPolicyReference("teacher_local_eligibility", "1"),
        )
        new = replace(decision(), eligibility_revision=2, supersedes_revision=1)
        self.assertEqual(classify(old, new).reason, "replacement_required")
        self.assertEqual(classify(old, new, replacement=True).status, "action")
        self.assertIsNone(classify(old, new, replacement=True).previous_scope)

    def test_same_policy_changed_rationale_requires_review(self) -> None:
        old = decision()
        new = replace(
            old, eligibility_revision=2, supersedes_revision=1,
            rationale="Fictional reviewed reason",
        )
        self.assertEqual(classify(old, new).reason, "replacement_required")
        self.assertEqual(classify(old, new, replacement=True).status, "action")

    def test_unknown_policy_never_becomes_explicit_use(self) -> None:
        new = replace(
            decision(),
            policy=EvidenceEligibilityPolicyReference("teacher_use_both", "2"),
        )
        self.assertEqual(classify(None, new).reason, "unsupported_policy")

    def test_stale_selected_digest_and_membership_block(self) -> None:
        old = decision()
        new = replace(old, eligibility_revision=2, supersedes_revision=1)
        expected = witness(new, old)
        for changed, reason in (
            (replace(expected, selected_sha256="d" * 64), "selection_changed"),
            (replace(expected, membership_sha256="d" * 64), "basis_changed"),
        ):
            with self.subTest(reason=reason):
                result = classify_use_decision_transition(
                    selected=old, proposed=new, witness=changed,
                    replace_existing=True,
                )
                self.assertEqual((result.status, result.reason), ("blocked", reason))

    def test_unselected_history_requires_recovery_not_new_revision(self) -> None:
        old = decision()
        new = replace(old, eligibility_revision=3, supersedes_revision=2)
        self.assertEqual(
            classify(old, new, replacement=True).reason, "history_requires_recovery"
        )
        self.assertEqual(classify(None, new).reason, "history_requires_recovery")

    def test_exact_grade_item_cannot_be_replaced_by_guess(self) -> None:
        old = decision()
        new = replace(
            old, eligibility_revision=2, supersedes_revision=1,
            grade_item_id="different_grade_item",
        )
        self.assertEqual(classify(old, new, replacement=True).reason, "basis_changed")


if __name__ == "__main__":
    unittest.main()
