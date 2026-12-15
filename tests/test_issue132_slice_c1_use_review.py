"""C1 review models: fictional evidence only, no workspace access."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import patch

from test_issue132_slice_b2b_native_use import ATTEMPT, QUESTION, STUDENT, item
from test_issue132_slice_b_effective_use import SOURCE, make_basis

from meridian.assessment_eligibility_review import (
    AssessmentEligibilityException,
    AssessmentEligibilityItem,
    AssessmentEligibilityReview,
    AssessmentEligibilityStudent,
)
from meridian.assessment_use_review import (
    AssessmentUseReview,
    AssessmentUseReviewError,
    build_assessment_use_review,
    preview_assessment_use_scope,
    render_assessment_use_review,
)
from meridian.effective_academic_use import prospective_use_scopes
from meridian.evidence import EvidenceInventory, NativePointValue, NativeScalarValue
from meridian.native_grade_use import NativeGradeCandidate


def sample() -> tuple[AssessmentEligibilityReview, EvidenceInventory]:
    points = item("scoreform", "attempt_points", NativePointValue(6, 6), ATTEMPT)
    correctness = replace(
        item("scoreform", "question_correctness", NativeScalarValue(True), QUESTION),
        item_id="fictional_correctness",
    )
    metadata = replace(
        item("scoreform", "result_origin", NativeScalarValue("manual"), ATTEMPT),
        item_id="fictional_metadata",
    )
    prior = replace(points, item_id="fictional_prior")
    blocked = replace(points, item_id="fictional_blocked")
    inventory = EvidenceInventory((points, correctness, metadata, prior, blocked))
    rows = []
    for value in inventory.items:
        source = replace(SOURCE, item_id=value.item_id)
        previous = value.item_id == prior.item_id
        exception = value.item_id == blocked.item_id
        rows.append(
            AssessmentEligibilityItem(
                source=source,
                student_id=STUDENT,
                evidence_label="Fictional evidence",
                target_kind=value.target.target_kind,
                target_id=value.target.target_id,
                result_kind=value.result_kind,
                eligibility_status="included" if previous else "no_decision",
                selected_eligibility_revision=1 if previous else None,
                selected_eligibility_disposition="included" if previous else None,
                operative_included=previous,
                candidate_for_explicit_review=not previous and not exception,
                exceptions=(
                    AssessmentEligibilityException(
                        "multiple_items_same_native_target",
                        "review-attempts", STUDENT, source,
                    ),
                ) if exception else (),
            )
        )
    review = AssessmentEligibilityReview(
        class_id=SOURCE.work.class_id,
        grade_item_id="fictional_grade_item",
        work=SOURCE.work,
        publication_id=SOURCE.publication_id,
        cache_key=SOURCE.cache_key,
        snapshot_digest=SOURCE.snapshot_digest,
        source_status="current",
        membership_state="included",
        membership_revision=1,
        academic_period_id="mp1",
        academic_period_calendar_revision=1,
        students=(
            AssessmentEligibilityStudent(
                STUDENT, "Fictional Student", "1", tuple(rows), True
            ),
        ),
        shared_items=(),
        unmatched_items=(),
        exceptions=(),
        status_counts=(("eligibility_included", 1), ("eligibility_no_decision", 4)),
        projected_item_count=5,
        candidate_item_count=3,
        coverage_unavailable_student_count=0,
        outside_authorization_scope_count=0,
        class_label="Fictional class",
        assessment_title="Fictional assessment",
    )
    return review, inventory


def build(
    review: AssessmentEligibilityReview,
    inventory: EvidenceInventory,
    *,
    practice: bool = False,
) -> AssessmentUseReview:
    basis = make_basis(intent="practice" if practice else "formative")
    assert basis.publication_registration is not None
    assert basis.grade_item is not None
    assert basis.membership is not None
    if practice:
        inventory = EvidenceInventory(tuple(
            replace(
                value,
                provenance=replace(
                    value.provenance, registration=basis.publication_registration
                ),
            )
            for value in inventory.items
        ))
    return build_assessment_use_review(
        review, inventory,
        publication_registration=basis.publication_registration,
        current_registration=basis.publication_registration,
        grade_item=basis.grade_item,
        membership=basis.membership,
    )


class AssessmentUseTests(unittest.TestCase):
    def test_scope_ceilings(self) -> None:
        for intent in ("formative", "summative", "diagnostic", "practice",
                       "feedback_only", "reporting_only"):
            # Reuse validated model rather than creating a new intent type.
            for purpose, grade_scopes in (
                ("standards_proficiency", ("standards",)),
                ("conventional_grade", ("conventional",)),
                ("standards_and_conventional", ("standards", "conventional", "both")),
                ("reporting_only", ()),
            ):
                with self.subTest(intent=intent, purpose=purpose):
                    basis = make_basis(intent=intent, purpose=purpose)
                    assert basis.publication_registration is not None
                    assert basis.grade_item is not None
                    expected = (
                        grade_scopes if intent in ("formative", "summative") else ()
                    )
                    self.assertEqual(
                        prospective_use_scopes(
                            basis.publication_registration, basis.grade_item
                        ),
                        (*expected, "non_grade"),
                    )

    def test_scope_preview_never_replaces_previous_or_ambiguous_rows(self) -> None:
        source, inventory = sample()
        review = build(source, inventory)
        standards = preview_assessment_use_scope(review, "standards")
        conventional = preview_assessment_use_scope(review, "conventional")
        self.assertEqual(len(standards.new_candidates), 2)
        self.assertEqual(len(conventional.new_candidates), 1)
        self.assertEqual(len(conventional.previous_decisions), 1)
        self.assertEqual(len(conventional.requires_review), 1)
        self.assertEqual(len(conventional.not_candidates), 2)
        self.assertEqual(
            conventional.new_candidates[0].item.source.item_id, SOURCE.item_id
        )
        self.assertEqual(source, review.eligibility_review)

    def test_non_grade_intent_cannot_offer_grading(self) -> None:
        review = build(*sample(), practice=True)
        self.assertEqual(review.available_scopes, ("non_grade",))
        with self.assertRaises(AssessmentUseReviewError):
            preview_assessment_use_scope(review, "both")
        text = render_assessment_use_review(review)
        self.assertIn("Source purpose: Practice", text)
        self.assertIn("does not permit grading", text)
        self.assertIn("saved decisions are unchanged", text)
        self.assertNotIn(SOURCE.publication_id, text)
        self.assertNotIn(SOURCE.item_id, text)

    def test_exact_source_set_and_membership_required(self) -> None:
        review, inventory = sample()
        for changed in (
            replace(review, source_status="superseded"),
            replace(review, membership_revision=2),
            replace(review, cache_key="d" * 64),
            replace(review, projected_item_count=4),
            replace(review, academic_period_calendar_revision=2),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(AssessmentUseReviewError):
                    build(changed, inventory)
        with self.assertRaises(AssessmentUseReviewError):
            build(review, EvidenceInventory(inventory.items[:-1]))

    def test_unresolved_native_scope_requires_review(self) -> None:
        with patch(
            "meridian.assessment_use_review.assess_native_grade_candidate",
            return_value=NativeGradeCandidate("unresolved", "local_alignment_required"),
        ):
            review = build(*sample())
        preview = preview_assessment_use_scope(review, "standards")
        self.assertEqual(len(preview.new_candidates), 0)
        self.assertEqual(len(preview.requires_review), 4)
        self.assertEqual(len(preview.previous_decisions), 1)

    def test_render_is_read_only_and_uses_plain_labels(self) -> None:
        text = render_assessment_use_review(build(*sample()))
        self.assertIn("Fictional assessment", text)
        self.assertIn("Formative assessment", text)
        self.assertIn("Conventional Grades only: 1 new evidence", text)
        self.assertIn("Previously reviewed items: 1", text)
        self.assertIn("No eligibility, proficiency or Grade has been changed", text)
        self.assertNotIn("teacher_use_", text)
        self.assertNotIn(SOURCE.cache_key, text)


if __name__ == "__main__":
    unittest.main()
