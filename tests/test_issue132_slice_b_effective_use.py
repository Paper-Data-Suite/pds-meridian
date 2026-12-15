"""Pure #132-B regression; no workspace, profile, files or native I/O."""

from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from typing import cast

from pds_core.academic_periods import AcademicPeriodRef
from pds_core.academic_work_registrations import (
    ACADEMIC_WORK_INTENTS,
    AcademicWorkIntent,
    AcademicWorkRegistration,
)
from pds_core.routing_models import ModuleWorkRef

from meridian.effective_academic_use import (
    ACADEMIC_USES,
    USE_POLICY_SCOPES,
    AcademicUse,
    EffectiveUseBasis,
    UseObservation,
    UsePolicyScope,
    policy_reference_for_scope,
    resolve_effective_use,
    scope_for_policy_reference,
)
from meridian.evidence_eligibility import (
    EvidenceDecisionActor,
    EvidenceEligibilityDecision,
    EvidenceEligibilityPolicyReference,
    EvidenceSourceReference,
    EvidenceSourceStateObservation,
    evidence_eligibility_decision_from_json_bytes,
    evidence_eligibility_decision_to_json_bytes,
)
from meridian.grade_item_memberships import (
    GradeItemAcademicPeriodAssignment,
    GradeItemMembershipDecision,
    grade_item_membership_decision_to_json_bytes,
)
from meridian.grade_items import (
    GRADE_ITEM_PURPOSES,
    GradeItemPurpose,
    GradeItemRevision,
    GradeItemWorkReference,
    grade_item_revision_to_json_bytes,
)

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)
WORK = ModuleWorkRef(
    module_id="scoreform", class_id="synthetic_class", work_id="fictional_assessment"
)
SOURCE = EvidenceSourceReference(
    work=WORK,
    publication_id="pub_" + "a" * 32,
    cache_key="b" * 64,
    snapshot_digest="c" * 64,
    item_id="fictional_result",
)
STANDARDS: AcademicUse = "standards_proficiency"
CONVENTIONAL: AcademicUse = "conventional_grade"


def make_basis(
    intent: AcademicWorkIntent = "formative",
    purpose: GradeItemPurpose = "standards_and_conventional",
    scope: UsePolicyScope = "both",
) -> EffectiveUseBasis:
    registration = AcademicWorkRegistration(
        schema_version="1",
        record_type="academic_work_registration",
        work=WORK,
        registration_revision=1,
        producer_contract_version="1",
        title="Fictional work",
        work_kind="assessment",
        academic_intent=intent,
        lifecycle="active",
        created_at=NOW,
        updated_at=NOW,
        source_records=(),
    )
    grade_item = GradeItemRevision(
        schema_version="1",
        record_type="meridian_grade_item",
        class_id=WORK.class_id,
        grade_item_id="fictional_grade_item",
        grade_item_revision=1,
        supersedes_revision=None,
        title="Fictional work",
        purpose=purpose,
        status="active",
        weighting=None,
        created_at=NOW,
        revised_at=NOW,
    )
    membership = GradeItemMembershipDecision(
        schema_version="1",
        record_type="meridian_grade_item_membership",
        class_id=WORK.class_id,
        grade_item_id=grade_item.grade_item_id,
        grade_item_revision=1,
        grade_item_revision_sha256=hashlib.sha256(
            grade_item_revision_to_json_bytes(grade_item)
        ).hexdigest(),
        work_reference=GradeItemWorkReference(WORK, 1),
        membership_revision=1,
        supersedes_revision=None,
        decision="included",
        academic_period=GradeItemAcademicPeriodAssignment(
            AcademicPeriodRef(school_year="2026-2027", period_id="mp1"), 1
        ),
        actor_id="fictional_teacher",
        rationale=None,
        decided_at=NOW,
    )
    decision = EvidenceEligibilityDecision(
        schema_version="1",
        record_type="meridian_evidence_eligibility_decision",
        class_id=WORK.class_id,
        grade_item_id=grade_item.grade_item_id,
        source=SOURCE,
        membership_revision=1,
        membership_revision_sha256=hashlib.sha256(
            grade_item_membership_decision_to_json_bytes(membership)
        ).hexdigest(),
        eligibility_revision=1,
        supersedes_revision=None,
        disposition="included",
        actor=EvidenceDecisionActor("teacher", "fictional_teacher"),
        policy=policy_reference_for_scope(scope),
        reason_codes=(),
        rationale=None,
        source_state=EvidenceSourceStateObservation(
            state="current",
            head_publication_id=SOURCE.publication_id,
            successor_publication_id=None,
            withdrawn_at=None,
        ),
        decided_at=NOW,
    )
    return EffectiveUseBasis(
        source=SOURCE,
        publication_registration=registration,
        current_registration=registration,
        source_state="current",
        authorization="allowed",
        native_use="allowed",
        descriptive_use="allowed",
        feedback_oriented=False,
        grade_item=grade_item,
        membership=membership,
        eligibility=decision,
        selected_operative=True,
    )


class EffectiveUseTests(unittest.TestCase):
    def test_full_grade_matrix(self) -> None:
        # 6 intents x 4 purposes x 4 scopes x 2 grade uses = 192 cases.
        self.assertEqual(len(ACADEMIC_WORK_INTENTS), 6)
        self.assertEqual(len(GRADE_ITEM_PURPOSES), 4)
        self.assertEqual(len(USE_POLICY_SCOPES), 4)
        purposes = {
            "standards_proficiency": {STANDARDS},
            "conventional_grade": {CONVENTIONAL},
            "standards_and_conventional": {STANDARDS, CONVENTIONAL},
            "reporting_only": set(),
        }
        scopes = {
            "standards": {STANDARDS},
            "conventional": {CONVENTIONAL},
            "both": {STANDARDS, CONVENTIONAL},
            "non_grade": set(),
        }
        for intent in sorted(ACADEMIC_WORK_INTENTS):
            for purpose in sorted(GRADE_ITEM_PURPOSES):
                for scope in USE_POLICY_SCOPES:
                    for use in (STANDARDS, CONVENTIONAL):
                        with self.subTest(
                            intent=intent, purpose=purpose, scope=scope, use=use
                        ):
                            basis = make_basis(
                                cast(AcademicWorkIntent, intent),
                                cast(GradeItemPurpose, purpose),
                                scope,
                            )
                            outcome = resolve_effective_use(use, basis)
                            expected = (
                                intent in {"formative", "summative"}
                                and scopes[scope] <= purposes[purpose]
                                and use in scopes[scope]
                            )
                            self.assertEqual(outcome.permitted, expected)
                            if not expected:
                                self.assertEqual(outcome.status, "blocked")

    def test_non_grade_matrix_without_grade_records(self) -> None:
        # 6 intents x 3 uses x 2 feedback-purpose states = 36 cases.
        for intent in sorted(ACADEMIC_WORK_INTENTS):
            for oriented in (False, True):
                basis = replace(
                    make_basis(cast(AcademicWorkIntent, intent)),
                    grade_item=None,
                    membership=None,
                    eligibility=None,
                    selected_operative=False,
                    feedback_oriented=oriented,
                )
                for use in (
                    "review_evidence",
                    "descriptive_reporting",
                    "instructional_planning",
                ):
                    with self.subTest(intent=intent, oriented=oriented, use=use):
                        expected = use == "review_evidence" or (
                            (intent != "feedback_only" or oriented)
                            and not (
                                intent == "reporting_only"
                                and use == "instructional_planning"
                            )
                        )
                        self.assertEqual(
                            resolve_effective_use(
                                cast(AcademicUse, use), basis
                            ).permitted,
                            expected,
                        )

    def test_permission_first_for_every_use(self) -> None:
        basis = replace(
            make_basis(),
            authorization="blocked",
            publication_registration=None,
        )
        for use in ACADEMIC_USES:
            self.assertEqual(
                resolve_effective_use(use, basis).reason, "authorization_denied"
            )
            self.assertEqual(
                resolve_effective_use(
                    use, replace(basis, authorization="unresolved")
                ).reason,
                "authorization_unverified",
            )

    def test_unverified_currentness_and_native_support(self) -> None:
        basis = make_basis()
        self.assertIsNotNone(basis.current_registration)
        assert basis.current_registration is not None
        self.assertIsNotNone(basis.publication_registration)
        assert basis.publication_registration is not None
        cases = (
            (replace(basis, source_state="withdrawn"), "source_withdrawn"),
            (replace(basis, source_state="withdrawn_superseded"), "source_withdrawn"),
            (replace(basis, source_state="superseded"), "source_not_current"),
            (replace(basis, source_state="unverifiable"), "source_unverified"),
            (replace(basis, current_registration=None), "registration_unverified"),
            (
                replace(
                    basis,
                    current_registration=replace(
                        basis.current_registration, registration_revision=2
                    ),
                ),
                "registration_changed",
            ),
            (
                replace(
                    basis,
                    current_registration=replace(
                        basis.current_registration, academic_intent="practice"
                    ),
                ),
                "registration_changed",
            ),
            (replace(basis, native_use="blocked"), "native_use_unsupported"),
            (replace(basis, native_use="unresolved"), "native_use_unverified"),
        )
        for candidate, reason in cases:
            for use in ACADEMIC_USES:
                with self.subTest(reason=reason, use=use):
                    outcome = resolve_effective_use(use, candidate)
                    self.assertFalse(outcome.permitted)
                    self.assertEqual(outcome.reason, reason)

    def test_descriptive_restrictions_not_generic_grade_inclusion(self) -> None:
        basis = replace(make_basis(), eligibility=None, selected_operative=False)
        self.assertTrue(
            resolve_effective_use("descriptive_reporting", basis).permitted
        )
        self.assertFalse(resolve_effective_use(STANDARDS, basis).permitted)
        for use in ("descriptive_reporting", "instructional_planning"):
            for observation in ("blocked", "unresolved"):
                candidate = replace(
                    basis, descriptive_use=cast(UseObservation, observation)
                )
                self.assertFalse(
                    resolve_effective_use(
                        cast(AcademicUse, use), candidate
                    ).permitted
                )
        self.assertTrue(
            resolve_effective_use(
                "review_evidence", replace(basis, descriptive_use="blocked")
            ).permitted
        )

    def test_exact_grade_and_membership_basis(self) -> None:
        basis = make_basis()
        assert basis.grade_item is not None
        assert basis.membership is not None
        cases = (
            (replace(basis, grade_item=None), "grade_item_missing"),
            (
                replace(basis, grade_item=replace(basis.grade_item, status="archived")),
                "grade_item_inactive",
            ),
            (replace(basis, membership=None), "membership_missing"),
            (
                replace(
                    basis, membership=replace(
                        basis.membership, grade_item_revision_sha256="d" * 64
                    ),
                ),
                "membership_basis_changed",
            ),
            (
                replace(
                    basis, membership=replace(
                        basis.membership, decision="excluded", academic_period=None
                    ),
                ),
                "membership_excluded",
            ),
            (
                replace(
                    basis, membership=replace(
                        basis.membership,
                        work_reference=GradeItemWorkReference(WORK, 2),
                    ),
                ),
                "membership_basis_changed",
            ),
        )
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                outcome = resolve_effective_use(STANDARDS, candidate)
                self.assertFalse(outcome.permitted)
                self.assertEqual(outcome.reason, reason)

    def test_exact_selected_eligibility_basis(self) -> None:
        basis = make_basis()
        assert basis.eligibility is not None
        cases = (
            (replace(basis, eligibility=None), "eligibility_missing"),
            (replace(basis, selected_operative=False), "eligibility_not_operative"),
            (
                replace(
                    basis, eligibility=replace(
                        basis.eligibility, membership_revision_sha256="d" * 64
                    ),
                ),
                "eligibility_basis_changed",
            ),
            (
                replace(
                    basis, eligibility=replace(
                        basis.eligibility,
                        source=replace(SOURCE, cache_key="d" * 64),
                    ),
                ),
                "eligibility_basis_changed",
            ),
            (
                replace(
                    basis, eligibility=replace(
                        basis.eligibility, disposition="excluded",
                        reason_codes=("teacher.excluded",),
                    ),
                ),
                "eligibility_not_included",
            ),
            (
                replace(
                    basis, eligibility=replace(
                        basis.eligibility, disposition="pending",
                        reason_codes=("teacher.pending",),
                    ),
                ),
                "eligibility_not_included",
            ),
            (
                replace(
                    basis, eligibility=replace(
                        basis.eligibility,
                        actor=EvidenceDecisionActor("policy", "fictional_policy"),
                    ),
                ),
                "eligibility_actor_unverified",
            ),
        )
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                outcome = resolve_effective_use(STANDARDS, candidate)
                self.assertFalse(outcome.permitted)
                self.assertEqual(outcome.reason, reason)

    def test_legacy_and_unknown_policy_need_review(self) -> None:
        basis = make_basis()
        assert basis.eligibility is not None
        for reference, reason in (
            (
                EvidenceEligibilityPolicyReference("teacher_local_eligibility", "1"),
                "legacy_policy_review_required",
            ),
            (
                EvidenceEligibilityPolicyReference("teacher_use_both", "2"),
                "policy_unknown",
            ),
            (EvidenceEligibilityPolicyReference("unknown", "1"), "policy_unknown"),
        ):
            candidate = replace(
                basis, eligibility=replace(basis.eligibility, policy=reference)
            )
            for use in (STANDARDS, CONVENTIONAL):
                outcome = resolve_effective_use(use, candidate)
                self.assertEqual(outcome.status, "review_required")
                self.assertEqual(outcome.reason, reason)

    def test_existing_canonical_serialization_unchanged(self) -> None:
        for scope in USE_POLICY_SCOPES:
            basis = make_basis(scope=scope)
            assert basis.eligibility is not None
            original = evidence_eligibility_decision_to_json_bytes(basis.eligibility)
            restored = evidence_eligibility_decision_from_json_bytes(original)
            self.assertEqual(restored, basis.eligibility)
            self.assertEqual(scope_for_policy_reference(restored.policy), scope)
            self.assertEqual(
                evidence_eligibility_decision_to_json_bytes(restored), original
            )
        basis = make_basis()
        assert basis.eligibility is not None
        old = replace(
            basis.eligibility,
            policy=EvidenceEligibilityPolicyReference("teacher_local_eligibility", "1"),
        )
        original = evidence_eligibility_decision_to_json_bytes(old)
        restored = evidence_eligibility_decision_from_json_bytes(original)
        self.assertEqual(
            evidence_eligibility_decision_to_json_bytes(restored), original
        )
        self.assertIsNone(scope_for_policy_reference(restored.policy))

    def test_unknown_requested_use_cannot_default_to_grade(self) -> None:
        with self.assertRaises(ValueError):
            resolve_effective_use(cast(AcademicUse, "unknown"), make_basis())


if __name__ == "__main__":
    unittest.main()
