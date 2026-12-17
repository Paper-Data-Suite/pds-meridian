"""E3C2 live reviewed-scope authorization; synthetic mocks only."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import SOURCE

from meridian import standard_use_reconstruction as use
from meridian.standards_proficiency import StandardProficiencyResultFreshness


class ReviewedAuthorizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = Mock()
        self.diagnostics = Mock()
        self.binding = Mock(source=SOURCE, mapping_profile=None)
        scope = self.binding.authorized_snapshot.stored.snapshot.authorization
        scope.purpose_id = "review"
        scope.requested_student_ids = ("student",)
        self.check = Mock(
            return_value=StandardProficiencyResultFreshness("current", ())
        )
        patcher = patch.object(use, "assess_bounded_saved_standard_use", self.check)
        patcher.start()
        self.addCleanup(patcher.stop)

    def require(self, *bindings: Mock) -> None:
        use.require_reviewed_standard_use(
            "fictional", self.result, tuple(bindings), diagnostics=self.diagnostics
        )

    def test_live_scope_forwarded_without_widening(self) -> None:
        self.require(self.binding)
        self.check.assert_called_once_with(
            "fictional",
            self.result,
            (use.CurrentStandardUseCandidate(SOURCE, None),),
            authorization_purpose_id="review",
            requested_student_ids=("student",),
            diagnostics=self.diagnostics,
        )

    def test_empty_review_never_authorizes(self) -> None:
        with self.assertRaises(use.ReviewedStandardUseChangedError):
            self.require()
        self.check.assert_not_called()

    def test_mixed_scope_never_authorizes(self) -> None:
        second = Mock()
        scope = second.authorized_snapshot.stored.snapshot.authorization
        scope.purpose_id = "review"
        scope.requested_student_ids = ()
        with self.assertRaises(use.ReviewedStandardUseChangedError):
            self.require(self.binding, second)
        self.check.assert_not_called()

    def test_denial_after_first_review_blocks_later_check(self) -> None:
        self.require(self.binding)
        self.check.return_value = StandardProficiencyResultFreshness(
            "stale", ("inputs_changed",)
        )
        with self.assertRaises(use.ReviewedStandardUseChangedError):
            self.require(self.binding)
        self.assertEqual(self.check.call_count, 2)


if __name__ == "__main__":
    unittest.main()
