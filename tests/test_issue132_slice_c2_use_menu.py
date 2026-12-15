"""C2 preview navigation and canonical read orchestration, synthetic only."""

from __future__ import annotations

import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pds_core.menu_navigation import QuitPDS, ReturnToMainMenu
from test_issue132_slice_c1_use_review import build, sample

import meridian.menu_teacher_assessment_use as menu
from meridian.assessment_use_review import AssessmentUseReviewError
from meridian.guided_projection import GuidedProjectionResult
from meridian.menu_teacher_assessment_eligibility import _choose_source_ids

ROOT = Path("synthetic-not-opened")


class UseMenuTests(unittest.TestCase):
    def _preview(self, responses: list[str], *, practice: bool = False) -> str:
        output = io.StringIO()
        inputs = iter(responses)
        menu.run_assessment_use_preview(
            build(*sample(), practice=practice),
            input_fn=lambda _: next(inputs),
            output=output, clear_fn=lambda: None,
        )
        return output.getvalue()

    def test_preview_and_cancel(self) -> None:
        text = self._preview(["2", "B", "B"])
        self.assertIn("Proposed use: Conventional Grades only", text)
        self.assertIn("New evidence items to review: 1", text)
        self.assertIn("Previous decisions kept: 1", text)
        self.assertIn("Nothing is selected or saved", text)
        self.assertNotIn("teacher_use_", text)

    def test_practice_offers_only_non_grade(self) -> None:
        text = self._preview(["1", "APPLY", "B", "B"], practice=True)
        self.assertIn("Proposed use: Do not count", text)
        self.assertIn("cannot save changes", text)
        self.assertNotIn("Conventional Grades only", text)

    def test_shared_navigation_unwinds(self) -> None:
        for responses, error in (
            (["M"], ReturnToMainMenu),
            (["1", "Q"], QuitPDS),
        ):
            with self.subTest(responses=responses):
                with self.assertRaises(error):
                    self._preview(responses)

    def test_entry_returns_without_batch_selection(self) -> None:
        review, _ = sample()
        handler = Mock()
        output = io.StringIO()
        selected = _choose_source_ids(
            review, input_fn=lambda _: "U", output=output,
            clear_fn=lambda: None, use_review_handler=handler,
        )
        self.assertIsNone(selected)
        handler.assert_called_once_with()
        self.assertIn(
            "U. Review what this assessment may count toward", output.getvalue()
        )

    def test_failed_review_no_private_exception_or_apply(self) -> None:
        output = io.StringIO()
        with patch.object(
            menu, "load_assessment_use_review",
            side_effect=AssessmentUseReviewError("private-internal-path"),
        ):
            menu.open_assessment_use_review(
                ROOT, Mock(), "fictional_grade_item",
                class_label="Fictional class", assessment_title="Fictional work",
                diagnostics=Mock(), input_fn=lambda _: "B",
                output=output, clear_fn=lambda: None,
            )
        text = output.getvalue()
        self.assertIn("Reopen the current assessment", text)
        self.assertNotIn("private-internal-path", text)

    def test_loader_refreshes_exact_scope(self) -> None:
        review, inventory = sample()
        use_review = build(review, inventory)
        publication = inventory.items[0].provenance.publication
        context = SimpleNamespace(
            publication=publication,
            referenced_registration=use_review.registration,
            current_registration=use_review.registration,
            canonical_state="current_selectable",
        )
        grant = SimpleNamespace(allowed=True)
        scope = SimpleNamespace(
            purpose_id="review_evidence",
            requested_student_ids=(review.students[0].student_id,),
        )
        stored = SimpleNamespace(
            cache_key=review.cache_key, snapshot_digest=review.snapshot_digest,
            snapshot=SimpleNamespace(authorization=scope, inventory=inventory),
        )
        authorized = SimpleNamespace(
            current_context=context, stored=stored,
            cache_read_authorization=grant, current_projection_authorization=grant,
            assessment=SimpleNamespace(reusable_for_current_use=True),
        )
        prepared = GuidedProjectionResult(
            "review_evidence", scope.requested_student_ids, "existing", authorized
        )
        grade = SimpleNamespace(revision=use_review.grade_item)
        membership = SimpleNamespace(decision=use_review.membership)
        diagnostics = SimpleNamespace(
            authorizer=Mock(), producer_registry=Mock(), adapter_registry=Mock(),
            distribution_version_resolver=Mock(),
        )
        ports = {
            "load_authorized_projection_snapshot": authorized,
            "load_current_grade_item_revision": grade,
            "load_current_grade_item_membership_decision": membership,
            "validate_grade_item_membership_dependencies": SimpleNamespace(
                grade_item=grade, registration=use_review.registration
            ),
            "get_current_academic_period_calendar_revision": 1,
            "project_assessment_eligibility_review": review,
            "load_canonical_publication_context": context,
        }
        mocks = {name: Mock(return_value=value) for name, value in ports.items()}
        with patch.multiple(menu, **mocks):
            result = menu.load_assessment_use_review(
                ROOT, prepared, "fictional_grade_item",
                class_label="Fictional class", assessment_title="Fictional work",
                diagnostics=diagnostics,
            )
            self.assertEqual(result, use_review)
            call = mocks["load_authorized_projection_snapshot"].call_args
            self.assertEqual(
                call.kwargs["requested_student_ids"], scope.requested_student_ids
            )
            self.assertEqual(
                call.kwargs["authorization_purpose_id"], "review_evidence"
            )
            self.assertEqual(
                mocks["project_assessment_eligibility_review"].call_count, 1
            )
            # Change the exact returned scope. No academic setup reads on denial.
            mocks["load_current_grade_item_revision"].reset_mock()
            scope.requested_student_ids = ()
            with self.assertRaises(AssessmentUseReviewError):
                menu.load_assessment_use_review(
                    ROOT, prepared, "fictional_grade_item",
                    class_label="Fictional class", assessment_title="Fictional work",
                    diagnostics=diagnostics,
                )
            mocks["load_current_grade_item_revision"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
