"""E3C1 direct storage guards; mock canonical readers and pointer writers."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from meridian import academic_period_proficiency_storage as period
from meridian import standards_proficiency_storage as standard

ROOT = Path("synthetic-not-opened")


class StandardStorageUseTests(unittest.TestCase):
    def test_new_write_basis_rejects_detected_drift(self) -> None:
        snapshot = Mock()
        with patch.object(standard, "saved_standard_use_basis_changed", return_value=True):
            with self.assertRaises(standard.StandardProficiencyResultDependencyError):
                standard._require_unchanged_saved_use_basis(ROOT, snapshot)

    def test_no_detected_drift_does_not_raise(self) -> None:
        with patch.object(
            standard, "saved_standard_use_basis_changed", return_value=False
        ):
            standard._require_unchanged_saved_use_basis(ROOT, Mock())

    def test_direct_selection_rejects_drift_before_pointer_write(self) -> None:
        target = Mock()
        pointer_writer = Mock()
        guard = Mock(side_effect=standard.StandardProficiencyResultDependencyError("stale"))
        with patch.multiple(
            standard,
            _root=Mock(return_value=ROOT),
            load_standard_proficiency_result_revision=Mock(return_value=target),
            standard_proficiency_result_family_directory=Mock(return_value=ROOT),
            _acquire_lock=Mock(),
            _remove_lock=Mock(),
            _load_result_pointer=Mock(return_value=None),
            _result_pointer=Mock(return_value={"result_revision": 1}),
            _require_unchanged_saved_use_basis=guard,
            _atomic_write_pointer=pointer_writer,
        ):
            with self.assertRaises(standard.StandardProficiencyResultDependencyError):
                standard.select_standard_proficiency_result_revision(
                    ROOT, "class", "item", "student", "standard", 1,
                    expected_current_result_revision=None,
                )
        guard.assert_called_once_with(ROOT, target.snapshot)
        pointer_writer.assert_not_called()

    def test_exact_existing_pointer_is_not_republished(self) -> None:
        pointer = {"result_revision": 1}
        guard = Mock()
        writer = Mock()
        with patch.multiple(
            standard,
            _root=Mock(return_value=ROOT),
            load_standard_proficiency_result_revision=Mock(),
            standard_proficiency_result_family_directory=Mock(return_value=ROOT),
            _acquire_lock=Mock(),
            _remove_lock=Mock(),
            _load_result_pointer=Mock(return_value=pointer),
            _result_pointer=Mock(return_value=pointer),
            _require_unchanged_saved_use_basis=guard,
            _atomic_write_pointer=writer,
        ):
            result = standard.select_standard_proficiency_result_revision(
                ROOT, "class", "item", "student", "standard", 1,
                expected_current_result_revision=1,
            )
        self.assertEqual(result.disposition, "existing")
        guard.assert_not_called()
        writer.assert_not_called()


class PeriodStorageUseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reference = Mock()
        self.entry = Mock(result_reference=self.reference, status="calculated")
        self.snapshot = Mock()
        self.snapshot.inputs.entries = (self.entry,)
        self.child = Mock(reference=self.reference)

    def test_child_drift_blocks(self) -> None:
        with patch.multiple(
            period,
            load_standard_proficiency_result_revision=Mock(return_value=self.child),
            saved_standard_use_basis_changed=Mock(return_value=True),
        ):
            with self.assertRaises(period.AcademicPeriodProficiencyResultDependencyError):
                period._require_unchanged_child_use_basis(ROOT, self.snapshot)

    def test_child_digest_mismatch_blocks(self) -> None:
        self.child.reference = Mock()
        witness = Mock(return_value=False)
        with patch.multiple(
            period,
            load_standard_proficiency_result_revision=Mock(return_value=self.child),
            saved_standard_use_basis_changed=witness,
        ):
            with self.assertRaises(period.AcademicPeriodProficiencyResultDependencyError):
                period._require_unchanged_child_use_basis(ROOT, self.snapshot)
        witness.assert_not_called()

    def test_missing_or_outside_period_does_not_open_child(self) -> None:
        self.entry.status = "period_scope_mismatch"
        loader = Mock()
        with patch.object(period, "load_standard_proficiency_result_revision", loader):
            period._require_unchanged_child_use_basis(ROOT, self.snapshot)
            self.entry.result_reference = None
            self.entry.status = "missing_result"
            period._require_unchanged_child_use_basis(ROOT, self.snapshot)
        loader.assert_not_called()

    def test_direct_selection_rejects_drift_before_pointer_write(self) -> None:
        target = Mock()
        guard = Mock(
            side_effect=period.AcademicPeriodProficiencyResultDependencyError("stale")
        )
        writer = Mock()
        with patch.multiple(
            period,
            _root=Mock(return_value=ROOT),
            load_academic_period_proficiency_result_revision=Mock(return_value=target),
            academic_period_proficiency_result_family_directory=Mock(return_value=ROOT),
            _acquire_lock=Mock(),
            _remove_lock=Mock(),
            _load_result_pointer=Mock(return_value=None),
            _result_pointer=Mock(return_value={"result_revision": 1}),
            _require_unchanged_child_use_basis=guard,
            _atomic_write_pointer=writer,
        ):
            with self.assertRaises(period.AcademicPeriodProficiencyResultDependencyError):
                period.select_academic_period_proficiency_result_revision(
                    ROOT, "class", "2026-2027", "mp1", "student", "standard", 1,
                    expected_current_result_revision=None,
                )
        guard.assert_called_once_with(ROOT, target.snapshot)
        writer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
