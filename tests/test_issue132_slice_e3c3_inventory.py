"""E3C3 selected association coverage; mock canonical metadata, no files."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import SOURCE

from meridian import standard_use_inventory as inventory
from meridian.evidence_eligibility import evidence_source_key


class CurrentInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = Mock(
            class_id=SOURCE.work.class_id, grade_item_id="grade",
            standard_id="standard", student_id="student",
        )
        self.other = replace(SOURCE, item_id="additional")
        self.identities = Mock(return_value=((SOURCE, "standard"),))
        self.selected = Mock(return_value=Mock(decision=Mock(disposition="associated")))
        self.context = Mock(
            canonical_state="current_selectable",
            publication=Mock(work=SOURCE.work),
        )
        self.context.current_registration = None
        self.context_loader = Mock(return_value=self.context)
        self.item_loader = Mock(return_value=Mock(subject=Mock(student_id="student")))
        self.snapshot = Mock()
        self.snapshot.cache_read_authorization.allowed = True
        self.snapshot.current_projection_authorization.allowed = True
        self.snapshot.assessment.reusable_for_current_use = True
        patcher = patch.multiple(
            inventory,
            list_standard_evidence_association_identities=self.identities,
            load_current_standard_evidence_association_decision=self.selected,
            load_canonical_publication_context=self.context_loader,
            validate_authorized_evidence_source=self.item_loader,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def covered(self, *, authorized: bool = True) -> bool:
        snapshots = {(SOURCE.publication_id, SOURCE.cache_key): self.snapshot}
        return inventory.current_association_inventory_covered(
            "fictional", self.result, frozenset({evidence_source_key(SOURCE)}),
            snapshots if authorized else {},
        )

    def add_association(self) -> None:
        self.identities.return_value = (
            (SOURCE, "standard"), (self.other, "standard")
        )

    def test_existing_reviewed_identity(self) -> None:
        self.assertTrue(self.covered())
        self.item_loader.assert_not_called()

    def test_new_same_student_association_blocks(self) -> None:
        self.add_association()
        self.assertFalse(self.covered())

    def test_other_student_does_not_block(self) -> None:
        self.add_association()
        self.item_loader.return_value.subject.student_id = "different"
        self.assertTrue(self.covered())

    def test_shared_nonstudent_does_not_block(self) -> None:
        self.add_association()
        self.item_loader.return_value.subject = None
        self.assertTrue(self.covered())

    def test_unreviewed_scope_blocks_without_opening_cache(self) -> None:
        self.add_association()
        self.assertFalse(self.covered(authorized=False))
        self.item_loader.assert_not_called()

    def test_superseded_source_does_not_block(self) -> None:
        self.add_association()
        self.context.canonical_state = "superseded"
        self.assertTrue(self.covered(authorized=False))
        self.item_loader.assert_not_called()

    def test_non_grade_current_source_does_not_block(self) -> None:
        self.add_association()
        registration = Mock(academic_intent="practice")
        self.context.current_registration = registration
        self.context.referenced_registration = registration
        self.assertTrue(self.covered(authorized=False))

    def test_unassociated_identity_does_not_block(self) -> None:
        self.add_association()
        self.selected.return_value.decision.disposition = "not_associated"
        self.assertTrue(self.covered(authorized=False))

    def test_corrupt_inventory_blocks(self) -> None:
        self.identities.side_effect = OSError("fictional")
        self.assertFalse(self.covered())


if __name__ == "__main__":
    unittest.main()
