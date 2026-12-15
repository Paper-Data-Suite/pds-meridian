"""B2B synthetic model tests; no workspace reads or writes."""

from __future__ import annotations

import unittest
from dataclasses import replace
from typing import cast

from pds_core.academic_periods import AcademicPeriodRef
from pds_core.publication_records import PublicationRecord

from meridian.effective_use_authority import CurrentGradeUseAuthority
from meridian.evidence import (
    EvidenceEligibility,
    EvidenceItem,
    EvidenceProvenance,
    EvidenceTarget,
    EvidenceTargetIdentity,
    EvidenceValue,
    NativePointValue,
    NativeProvenance,
    NativeReference,
    NativeScalarValue,
    NativeScale,
    NativeScaledValue,
    NativeScaleLevel,
    NativeStateValue,
    ProjectionIdentity,
    StudentSubject,
)
from meridian.evidence_eligibility import EvidenceEligibilityPolicyReference
from meridian.native_grade_use import (
    assess_native_grade_candidate,
    review_current_grade_use,
)
from meridian.projection_cache import AuthorizedProjectionSnapshot
from test_issue132_slice_b_effective_use import NOW, SOURCE, make_basis

STUDENT = "fictional_student"
SCALE = NativeScale(
    "fictional_scale", (NativeScaleLevel("D"), NativeScaleLevel("M"))
)
RATING = NativeScaledValue("M", SCALE)
ATTEMPT = EvidenceTarget("attempt", "attempt_1")
QUESTION = EvidenceTarget(
    "question", "question_1", EvidenceTargetIdentity("attempt", "attempt_1")
)
STANDARD = EvidenceTarget("standard", "std_1", standard_ids=("std_1",))
UNIT = EvidenceTarget(
    "review_unit", "unit_1", EvidenceTargetIdentity("submission"),
    standard_ids=("std_1",),
)
INDIVIDUAL = EvidenceTarget("core_student", STUDENT, standard_ids=("std_1",))


def item(
    producer: str,
    kind: str,
    value: EvidenceValue,
    target: EvidenceTarget,
    *,
    student: str | None = STUDENT,
    current: str | None = "current",
) -> EvidenceItem:
    basis = make_basis()
    assert basis.publication_registration is not None
    work = replace(SOURCE.work, module_id=producer)
    registration = replace(basis.publication_registration, work=work)
    publication = PublicationRecord(
        "1", "publication_record", SOURCE.publication_id, work,
        None, "academic_result_set", ("points",), "academic_results", 1,
        "synthetic_manifest_v1",
        f"classes/synthetic_class/modules/{producer}/work/fictional_assessment/"
        "exports/manifests/academic_results/1.json",
        "sha256", "a" * 64, NOW, 1, None,
    )
    refs = (
        (NativeReference("score_current_state", current),)
        if current is not None
        else (NativeReference("student", STUDENT),)
    )
    provenance = EvidenceProvenance(
        publication, registration, None,
        ProjectionIdentity("synthetic.adapter", "1", "synthetic-reader", "1"),
        NativeProvenance(refs),
    )
    return EvidenceItem(
        SOURCE.item_id, StudentSubject(student) if student is not None else None,
        target, kind, value, provenance,
    )


class NativeGradeUseTests(unittest.TestCase):
    def test_scoreform_native_shapes(self) -> None:
        for kind, value, target, standards, conventional in (
            ("attempt_points", NativePointValue(0, 6), ATTEMPT, True, True),
            ("attempt_points", NativePointValue(6, 6), ATTEMPT, True, True),
            ("question_correctness", NativeScalarValue(False), QUESTION, True, False),
            ("question_correctness", NativeScalarValue(True), QUESTION, True, False),
            ("question_correctness", NativeScalarValue(1), QUESTION, False, False),
            ("result_origin", NativeScalarValue("manual"), ATTEMPT, False, False),
            ("selected_response", NativeScalarValue("A"), QUESTION, False, False),
            (
                "selected_response_state", NativeStateValue("blank"),
                QUESTION, False, False,
            ),
            ("attempt_points", NativePointValue(6, 6), QUESTION, False, False),
        ):
            row = item("scoreform", kind, value, target)
            with self.subTest(kind=kind, value=value):
                self.assertEqual(
                    assess_native_grade_candidate(
                        "standards_proficiency", row, STUDENT
                    ).observation == "allowed", standards,
                )
                self.assertEqual(
                    assess_native_grade_candidate(
                        "conventional_grade", row, STUDENT
                    ).observation == "allowed", conventional,
                )

    def test_quillan_rating_is_not_points(self) -> None:
        for kind, value, target, allowed in (
            ("standard_observation_rating", RATING, UNIT, True),
            ("overall_standard_rating", RATING, STANDARD, True),
            ("standard_observation_rating", NativeStateValue("unrated"), UNIT, False),
            ("standard_applicability", NativeScalarValue(True), UNIT, False),
            ("standard_evidence_presence", NativeScalarValue(True), UNIT, False),
            ("minimum_requirement_status", NativeStateValue("met"), UNIT, False),
        ):
            row = item("quillan", kind, value, target)
            with self.subTest(kind=kind, value=value):
                self.assertEqual(
                    assess_native_grade_candidate(
                        "standards_proficiency", row, STUDENT
                    ).observation == "allowed", allowed,
                )
                self.assertEqual(
                    assess_native_grade_candidate(
                        "conventional_grade", row, STUDENT
                    ).observation, "blocked",
                )

    def test_concord_individual_current_standard_score(self) -> None:
        for kind, current, target, subject, expected in (
            ("standard_backed_score", "current", INDIVIDUAL, STUDENT, "allowed"),
            ("standard_backed_score", "superseded", INDIVIDUAL, STUDENT, "blocked"),
            ("standard_backed_score", None, INDIVIDUAL, STUDENT, "unresolved"),
            ("local_score", "current", INDIVIDUAL, STUDENT, "unresolved"),
            (
                "standard_backed_score", "current",
                EvidenceTarget("group", "group_1"), None, "blocked",
            ),
            ("standard_backed_score", "current", INDIVIDUAL, "other", "blocked"),
        ):
            row = item(
                "concord", kind, RATING, target, student=subject, current=current
            )
            with self.subTest(kind=kind, state=current, target=target, student=subject):
                self.assertEqual(
                    assess_native_grade_candidate(
                        "standards_proficiency", row, STUDENT
                    ).observation, expected,
                )
                self.assertEqual(
                    assess_native_grade_candidate(
                        "conventional_grade", row, STUDENT
                    ).observation, "blocked",
                )

    def test_native_ineligibility_cannot_be_overridden(self) -> None:
        row = replace(
            item("scoreform", "attempt_points", NativePointValue(6, 6), ATTEMPT),
            eligibility=EvidenceEligibility(
                "ineligible", "synthetic_policy", "1", ("native.excluded",)
            ),
        )
        self.assertEqual(
            assess_native_grade_candidate(
                "conventional_grade", row, STUDENT
            ).reason, "native_ineligible",
        )

    def test_effective_use_review_does_not_infer_legacy_or_non_grade(self) -> None:
        basis = make_basis()
        row = item("scoreform", "attempt_points", NativePointValue(6, 6), ATTEMPT)
        assert basis.eligibility is not None
        assert basis.publication_registration is not None
        authority = CurrentGradeUseAuthority(
            replace(basis, native_use="unresolved"),
            row, cast(AuthorizedProjectionSnapshot, None), STUDENT,
            "fictional_grade_item",
            AcademicPeriodRef(school_year="2026-2027", period_id="mp1"), 1,
        )
        self.assertTrue(
            review_current_grade_use(
                "conventional_grade", authority
            ).effective.permitted
        )
        legacy = replace(
            basis.eligibility,
            policy=EvidenceEligibilityPolicyReference("teacher_local_eligibility", "1"),
        )
        result = review_current_grade_use(
            "conventional_grade",
            replace(authority, basis=replace(authority.basis, eligibility=legacy)),
        )
        self.assertEqual(result.effective.reason, "legacy_policy_review_required")
        changed = replace(basis.publication_registration, academic_intent="practice")
        non_grade = replace(
            authority,
            basis=replace(
                authority.basis,
                publication_registration=changed, current_registration=changed,
            ),
            evidence=replace(
                row, provenance=replace(row.provenance, registration=changed)
            ),
        )
        self.assertEqual(
            review_current_grade_use("conventional_grade", non_grade).effective.reason,
            "source_intent_non_grade",
        )
        self.assertFalse(
            review_current_grade_use(
                "conventional_grade",
                replace(authority, evidence=replace(row, item_id="different_item")),
            ).effective.permitted
        )


if __name__ == "__main__":
    unittest.main()
