"""E2 Standards admission; fictional evidence and mocked canonical readers."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock, patch

from pds_core.academic_work_registrations import AcademicWorkIntent
from test_issue132_slice_b2b_native_use import ATTEMPT, STUDENT, item
from test_issue132_slice_b_effective_use import SOURCE, make_basis

import meridian.standards_evidence_storage as storage
from meridian.effective_academic_use import UsePolicyScope
from meridian.evidence import NativePointValue
from meridian.evidence_eligibility import EvidenceEligibilityPolicyReference
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityResolution,
    StoredEvidenceEligibilityDecision,
)
from meridian.proficiency_mapping import (
    NativeValueMappingOutcome,
    NativeValueMappingProfileReference,
    ProficiencyScaleReference,
)
from meridian.projection_cache import AuthorizedProjectionSnapshot
from meridian.standards_evidence import (
    GradeItemAggregationBasis,
    StandardAggregationInputEntry,
    StandardEvidenceAssociationReference,
    build_standard_aggregation_inputs,
)

ROOT = Path("synthetic-not-opened")
STANDARD = "std_1"
SCALE = ProficiencyScaleReference(SOURCE.work.class_id, "scale_1", 1, "4" * 64)
PROFILE = NativeValueMappingProfileReference(
    SOURCE.work.class_id, "scale_1", "profile_1", 1, "5" * 64
)


class StandardsUseTests(unittest.TestCase):
    def observe(
        self,
        *,
        intent: AcademicWorkIntent = "formative",
        scope: UsePolicyScope = "both",
        earned: int = 6,
        associated: bool = True,
        included: bool = True,
        drift: bool = False,
        access: bool = True,
        legacy: bool = False,
        unknown: bool = False,
    ) -> tuple[StandardAggregationInputEntry, Mock, Mock]:
        basis = make_basis(intent=intent, scope=scope)
        registration = basis.publication_registration
        grade = basis.grade_item
        membership = basis.membership
        decision = basis.eligibility
        assert registration is not None
        assert grade is not None
        assert membership is not None
        assert decision is not None
        if legacy or unknown:
            decision = replace(
                decision,
                policy=EvidenceEligibilityPolicyReference(
                    "teacher_local_eligibility" if legacy else "teacher_use_unknown",
                    "1",
                ),
            )
        row = item(
            "scoreform", "attempt_points", NativePointValue(earned, 6), ATTEMPT
        )
        row = replace(
            row, provenance=replace(row.provenance, registration=registration)
        )
        current = (
            replace(registration, registration_revision=2) if drift else registration
        )
        selected = cast(
            StoredEvidenceEligibilityDecision,
            SimpleNamespace(decision=decision, decision_sha256="b" * 64),
        )
        resolution = EvidenceEligibilityResolution(
            "included" if included else "no_decision",
            selected if included else None,
            decision.source_state, 1, included,
        )
        snapshot = Mock(spec=AuthorizedProjectionSnapshot)
        snapshot.current_context = SimpleNamespace(
            referenced_registration=registration,
            current_registration=registration,
            canonical_state="current_selectable",
        )
        snapshot.stored.snapshot.authorization.requested_student_ids = ()
        snapshot.cache_read_authorization.allowed = access
        snapshot.current_projection_authorization.allowed = access
        snapshot.assessment.reusable_for_current_use = True
        association = StandardEvidenceAssociationReference(
            SOURCE.work.class_id, grade.grade_item_id, SOURCE, STANDARD, 1, "8" * 64
        )
        mapping = Mock(
            return_value=NativeValueMappingOutcome(
                "mapped", PROFILE, SCALE, proficiency_level_id="ready"
            )
        )
        load_profile = Mock(
            return_value=SimpleNamespace(
                profile_sha256=PROFILE.profile_sha256,
                profile=SimpleNamespace(target_scale=SCALE),
            )
        )
        with patch.multiple(
            storage,
            validate_authorized_evidence_source=Mock(return_value=row),
            resolve_current_standard_evidence_association=Mock(
                return_value=SimpleNamespace(
                    status="associated" if associated else "no_decision",
                    reference=association if associated else None,
                )
            ),
            load_current_grade_item_membership_decision=Mock(
                return_value=SimpleNamespace(
                    decision=membership,
                    decision_sha256=decision.membership_revision_sha256,
                )
            ),
            resolve_current_evidence_eligibility=Mock(return_value=resolution),
            load_current_academic_work_registration=Mock(return_value=current),
            load_current_grade_item_revision=Mock(
                return_value=SimpleNamespace(revision=grade)
            ),
            load_mapping_profile_revision=load_profile,
            load_proficiency_scale_revision=Mock(
                return_value=SimpleNamespace(
                    scale_sha256=SCALE.scale_sha256, scale=Mock()
                )
            ),
            map_evidence_item=mapping,
        ):
            candidate = storage.resolve_standard_aggregation_candidate(
                ROOT, SOURCE.work.class_id, grade.grade_item_id, STUDENT, STANDARD,
                storage.StandardAggregationCandidateBinding(SOURCE, snapshot, PROFILE),
            )
        inputs = build_standard_aggregation_inputs(
            GradeItemAggregationBasis(
                grade.class_id, grade.grade_item_id, grade.grade_item_revision,
                membership.grade_item_revision_sha256,
            ),
            STUDENT, STANDARD, SCALE, (candidate,),
        )
        return inputs.entries[0], mapping, load_profile

    def test_non_grade_excludes_without_association_or_include(self) -> None:
        for intent in ("diagnostic", "practice", "feedback_only", "reporting_only"):
            for earned in (0, 6):
                with self.subTest(intent=intent, earned=earned):
                    entry, mapping, load = self.observe(
                        intent=cast(AcademicWorkIntent, intent),
                        earned=earned, associated=False, included=False,
                    )
                    self.assertEqual(
                        entry.exclusion_reason, "eligibility_not_included"
                    )
                    self.assertIsNone(entry.proficiency_level_id)
                    self.assertIsNone(entry.native_state)
                    mapping.assert_not_called()
                    load.assert_not_called()

    def test_explicit_scope_excludes_extreme_values(self) -> None:
        for scope in ("conventional", "non_grade"):
            for earned in (0, 6):
                with self.subTest(scope=scope, earned=earned):
                    entry, mapping, _ = self.observe(
                        scope=cast(UsePolicyScope, scope), earned=earned
                    )
                    self.assertEqual(entry.status, "excluded")
                    self.assertEqual(entry.exclusion_reason, "eligibility_not_included")
                    self.assertIsNone(entry.proficiency_level_id)
                    mapping.assert_not_called()

    def test_compatible_use_preserves_mapping(self) -> None:
        for scope in ("standards", "both"):
            entry, mapping, _ = self.observe(scope=cast(UsePolicyScope, scope))
            self.assertEqual(entry.status, "performance")
            self.assertEqual(entry.proficiency_level_id, "ready")
            mapping.assert_called_once()

    def test_changed_registration_is_unresolved_not_a_rating(self) -> None:
        entry, mapping, _ = self.observe(drift=True)
        self.assertEqual(entry.exclusion_reason, "eligibility_unresolved")
        self.assertIsNone(entry.proficiency_level_id)
        mapping.assert_not_called()

    def test_denied_access_and_unknown_policy_remain_unresolved(self) -> None:
        for access, unknown in ((False, False), (True, True)):
            entry, mapping, _ = self.observe(access=access, unknown=unknown)
            self.assertEqual(entry.exclusion_reason, "eligibility_unresolved")
            mapping.assert_not_called()

    def test_legacy_compatible_registration_preserves_existing_mapping(self) -> None:
        entry, mapping, _ = self.observe(legacy=True)
        self.assertEqual(entry.status, "performance")
        mapping.assert_called_once()


if __name__ == "__main__":
    unittest.main()
