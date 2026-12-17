"""Source-only regressions for saved academic-use metadata drift (#132 E3A)."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from meridian import standard_use_freshness as freshness
from meridian.effective_academic_use import policy_reference_for_scope


class SavedUseFreshnessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = Mock()
        self.source.work.class_id = "fictional"
        self.source.publication_id = "publication"
        self.basis = Mock(
            class_id="fictional",
            grade_item_id="item",
            grade_item_revision=1,
            grade_item_revision_sha256="grade",
        )
        self.entry = Mock(
            source=self.source,
            status="performance",
            membership_reference=Mock(revision=1, decision_sha256="membership"),
            eligibility_reference=Mock(revision=1, decision_sha256="eligibility"),
        )
        self.inputs = Mock(grade_item=self.basis, entries=(self.entry,))
        self.grade = Mock(
            revision=Mock(
                grade_item_revision=1, purpose="standards_proficiency", status="active"
            ),
            revision_sha256="grade",
        )
        self.registration = Mock(
            work=self.source.work,
            registration_revision=1,
            lifecycle="active",
            academic_intent="formative",
        )
        self.context = Mock(
            publication=Mock(publication_id="publication", work=self.source.work),
            current_registration=self.registration,
            referenced_registration=self.registration,
            canonical_state="current_selectable",
        )
        self.membership = Mock(
            decision=Mock(
                decision="included",
                membership_revision=1,
                grade_item_revision=1,
                grade_item_revision_sha256="grade",
                work_reference=Mock(
                    work=self.source.work, registration_revision=1
                ),
            ),
            decision_sha256="membership",
        )
        self.eligibility = Mock(
            decision=Mock(
                source=self.source,
                disposition="included",
                eligibility_revision=1,
                membership_revision=1,
                membership_revision_sha256="membership",
                source_state=Mock(state="current", head_publication_id="publication"),
                policy=policy_reference_for_scope("standards"),
            ),
            decision_sha256="eligibility",
        )
        self.grade_loader = Mock(return_value=self.grade)
        self.context_loader = Mock(return_value=self.context)
        self.membership_loader = Mock(return_value=self.membership)
        self.eligibility_loader = Mock(return_value=self.eligibility)
        patcher = patch.multiple(
            freshness,
            load_current_grade_item_revision=self.grade_loader,
            load_canonical_publication_context=self.context_loader,
            load_current_grade_item_membership_decision=self.membership_loader,
            load_current_evidence_eligibility_decision=self.eligibility_loader,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def changed(self) -> bool:
        return freshness.saved_standard_use_basis_changed("fictional", self.inputs)

    def test_unchanged_metadata_not_positive_authorization(self) -> None:
        self.assertFalse(self.changed())

    def test_changed_intent(self) -> None:
        self.registration.academic_intent = "practice"
        self.assertTrue(self.changed())
        self.eligibility_loader.assert_not_called()

    def test_registration_revision_drift(self) -> None:
        self.context.current_registration = Mock()
        self.assertTrue(self.changed())

    def test_publication_no_longer_current(self) -> None:
        self.context.canonical_state = "withdrawn"
        self.assertTrue(self.changed())

    def test_membership_digest_drift(self) -> None:
        self.membership.decision_sha256 = "changed"
        self.assertTrue(self.changed())

    def test_eligibility_digest_drift(self) -> None:
        self.eligibility.decision_sha256 = "changed"
        self.assertTrue(self.changed())

    def test_non_grade_policy_even_if_reference_unchanged(self) -> None:
        self.eligibility.decision.policy = policy_reference_for_scope("non_grade")
        self.assertTrue(self.changed())

    def test_unknown_explicit_policy_version(self) -> None:
        self.eligibility.decision.policy = Mock(policy_id="teacher_use_standards")
        self.assertTrue(self.changed())

    def test_missing_metadata_is_not_current(self) -> None:
        self.context_loader.side_effect = OSError("fictional")
        self.assertTrue(self.changed())

    def test_excluded_entries_do_not_open_source_metadata(self) -> None:
        self.entry.status = "excluded"
        self.assertFalse(self.changed())
        self.context_loader.assert_not_called()
        self.grade_loader.assert_not_called()

    def test_publication_context_reused_within_call_only(self) -> None:
        self.inputs.entries = (self.entry, self.entry)
        self.assertFalse(self.changed())
        self.context_loader.assert_called_once()
        self.assertFalse(self.changed())
        self.assertEqual(self.context_loader.call_count, 2)


if __name__ == "__main__":
    unittest.main()
