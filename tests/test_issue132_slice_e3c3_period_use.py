"""Explicit scoped #35 child verification, synthetic mocks only."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from meridian import period_use_reconstruction as period
from meridian.standard_use_reconstruction import (
    ReviewedStandardUseChangedError,
    StandardUseAuthorizationScope,
)


class ScopedPeriodTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scope = StandardUseAuthorizationScope("review", ("student",))
        self.diagnostics = Mock()
        self.reference = Mock()
        self.entry = Mock(result_reference=self.reference, status="calculated")
        self.inputs = Mock(student_id="student", entries=(self.entry,))
        self.child = Mock(reference=self.reference)
        self.loader = Mock(return_value=self.child)
        self.check = Mock()
        patcher = patch.multiple(
            period,
            load_current_standard_proficiency_result=self.loader,
            require_scoped_saved_standard_use=self.check,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def require(self) -> None:
        period.require_scoped_period_use(
            "fictional", self.inputs, scope=self.scope, diagnostics=self.diagnostics
        )

    def test_exact_child_reauthorized(self) -> None:
        self.require()
        self.check.assert_called_once_with(
            "fictional", self.child.snapshot,
            scope=self.scope, diagnostics=self.diagnostics,
        )

    def test_missing_authorizer_blocks_before_child_read(self) -> None:
        self.diagnostics.authorizer = None
        with self.assertRaises(ReviewedStandardUseChangedError):
            self.require()
        self.loader.assert_not_called()

    def test_wrong_student_scope_blocks(self) -> None:
        self.scope = StandardUseAuthorizationScope("review", ("another",))
        with self.assertRaises(ReviewedStandardUseChangedError):
            self.require()
        self.loader.assert_not_called()

    def test_changed_child_selection_blocks(self) -> None:
        self.child.reference = Mock()
        with self.assertRaises(ReviewedStandardUseChangedError):
            self.require()
        self.check.assert_not_called()

    def test_outside_period_not_reauthorized(self) -> None:
        self.entry.status = "period_scope_mismatch"
        self.require()
        self.loader.assert_not_called()

    def test_revocation_propagates(self) -> None:
        self.check.side_effect = ReviewedStandardUseChangedError("stale")
        with self.assertRaises(ReviewedStandardUseChangedError):
            self.require()


if __name__ == "__main__":
    unittest.main()
