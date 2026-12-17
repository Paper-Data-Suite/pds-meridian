"""Saved conventional Grade provenance drift tests; synthetic mocks only."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import SOURCE

from meridian import conventional_use_freshness as freshness
from meridian.conventional_grade import ConventionalGradeProvenanceReference


class SavedConventionalUseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ref = ConventionalGradeProvenanceReference(
            "membership", "member", "a" * 64
        )
        self.basis = Mock(
            class_id=SOURCE.work.class_id, grade_item_id="item",
            grade_item_revision=1, grade_item_revision_sha256="grade",
        )
        self.item = Mock(
            participation=Mock(grade_item=self.basis), provenance=(self.ref,)
        )
        self.inputs = Mock(items=(self.item,), student_id="student")
        self.grade = Mock(
            revision=Mock(
                grade_item_revision=1, status="active", purpose="conventional_grade"
            ),
            revision_sha256="grade",
        )
        self.membership = Mock()
        self.membership.decision.work_reference.registration_revision = 1
        self.registration = Mock(
            work=SOURCE.work, registration_revision=1, lifecycle="active"
        )
        self.member_ref = Mock(return_value=self.ref)
        self.registration_loader = Mock(return_value=self.registration)
        self.grade_loader = Mock(return_value=self.grade)
        patcher = patch.multiple(
            freshness,
            load_current_grade_item_revision=self.grade_loader,
            list_grade_item_membership_work_refs=Mock(return_value=(SOURCE.work,)),
            load_current_grade_item_membership_decision=Mock(
                return_value=self.membership
            ),
            _membership_provenance=self.member_ref,
            load_current_academic_work_registration=self.registration_loader,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def changed(self) -> bool:
        return freshness.saved_conventional_use_basis_changed("fictional", self.inputs)

    def test_matching_metadata_is_not_positive_authorization(self) -> None:
        self.assertFalse(self.changed())

    def test_membership_digest_drift(self) -> None:
        self.member_ref.return_value = ConventionalGradeProvenanceReference(
            "membership", "member", "b" * 64
        )
        self.assertTrue(self.changed())

    def test_registration_changed_even_if_membership_unchanged(self) -> None:
        self.registration.registration_revision = 2
        self.assertTrue(self.changed())

    def test_inactive_work(self) -> None:
        self.registration.lifecycle = "planned"
        self.assertTrue(self.changed())

    def test_archived_grade_item(self) -> None:
        self.grade.revision.status = "archived"
        self.assertTrue(self.changed())

    def test_missing_canonical_registration(self) -> None:
        self.registration_loader.return_value = None
        self.assertTrue(self.changed())

    def test_no_decision_references_does_not_certify_currentness(self) -> None:
        self.item.provenance = ()
        self.assertFalse(self.changed())
        self.grade_loader.assert_not_called()

    def test_changed_attempt_reference(self) -> None:
        attempt = ConventionalGradeProvenanceReference(
            "attempt_selection", "attempt", "a" * 64
        )
        self.item.provenance = (self.ref, attempt)
        with patch.object(
            freshness, "load_current_attempt_selection_decision", return_value=None
        ):
            self.assertTrue(self.changed())


if __name__ == "__main__":
    unittest.main()
