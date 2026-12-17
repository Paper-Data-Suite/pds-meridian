"""E3B bounded freshness service tests; fictional metadata and mock loaders."""

from __future__ import annotations

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from test_issue132_slice_b_effective_use import SOURCE

from meridian import standard_use_reconstruction as reconstruction
from meridian.standards_proficiency import StandardProficiencyResultFreshness


class BoundedStandardUseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = Mock(
            class_id=SOURCE.work.class_id,
            student_id="fictional_student",
            standard_id="standard",
        )
        self.result.inputs.entries = (Mock(source=SOURCE),)
        self.diagnostics = Mock(producer_registry_state="available")
        self.candidate = reconstruction.CurrentStandardUseCandidate(SOURCE, None)
        self.snapshot = Mock()
        self.snapshot.cache_read_authorization.allowed = True
        self.snapshot.current_projection_authorization.allowed = True
        self.snapshot.assessment.reusable_for_current_use = True
        self.snapshot.current_context.canonical_state = "current_selectable"
        self.snapshot.current_context.publication.work = SOURCE.work
        self.snapshot.current_context.publication.publication_id = SOURCE.publication_id
        self.snapshot.stored.snapshot_digest = SOURCE.snapshot_digest
        self.snapshot.stored.cache_key = SOURCE.cache_key
        self.snapshot.stored.snapshot.authorization.purpose_id = "review"
        self.snapshot.stored.snapshot.authorization.requested_student_ids = ()
        self.loader = Mock(return_value=self.snapshot)
        self.policy = Mock(reference=self.result.policy_reference)
        self.scale = Mock(reference=self.result.target_scale)
        self.resolver = Mock()
        self.comparator = Mock(
            return_value=StandardProficiencyResultFreshness("current", ())
        )
        patcher = patch.multiple(
            reconstruction,
            load_current_standard_proficiency_policy=Mock(return_value=self.policy),
            load_current_proficiency_scale=Mock(return_value=self.scale),
            load_authorized_projection_snapshot=self.loader,
            StandardAggregationCandidateBinding=Mock(),
            current_association_inventory_covered=Mock(return_value=True),
            resolve_standard_aggregation_inputs=self.resolver,
            assess_standard_proficiency_result_freshness=self.comparator,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def assess(
        self,
        candidates: tuple[reconstruction.CurrentStandardUseCandidate, ...] | None = None,
        *,
        students: tuple[str, ...] = (),
    ) -> StandardProficiencyResultFreshness:
        return reconstruction.assess_bounded_saved_standard_use(
            "fictional",
            self.result,
            (self.candidate,) if candidates is None else candidates,
            authorization_purpose_id="review",
            requested_student_ids=students,
            diagnostics=self.diagnostics,
        )

    def test_fresh_loader_and_canonical_comparison(self) -> None:
        self.assertEqual(self.assess().status, "current")
        self.loader.assert_called_once()
        self.assertIs(
            self.loader.call_args.kwargs["authorizer"], self.diagnostics.authorizer
        )
        self.resolver.assert_called_once()
        self.comparator.assert_called_once()

    def test_no_authorizer_no_cache_read(self) -> None:
        self.diagnostics.authorizer = None
        self.assertEqual(self.assess().status, "stale")
        self.loader.assert_not_called()

    def test_wrong_student_no_cache_read(self) -> None:
        self.assertEqual(self.assess(students=("another_student",)).status, "stale")
        self.loader.assert_not_called()

    def test_omitted_candidate_no_cache_read(self) -> None:
        self.assertEqual(self.assess(()).status, "stale")
        self.loader.assert_not_called()

    def test_new_candidate_no_cache_read(self) -> None:
        other = replace(SOURCE, item_id="other")
        extra = reconstruction.CurrentStandardUseCandidate(other, None)
        self.assertEqual(self.assess((self.candidate, extra)).status, "stale")
        self.loader.assert_not_called()

    def test_duplicate_candidate_no_cache_read(self) -> None:
        self.assertEqual(self.assess((self.candidate, self.candidate)).status, "stale")
        self.loader.assert_not_called()

    def test_denied_current_projection_never_resolves(self) -> None:
        self.snapshot.current_projection_authorization.allowed = False
        self.assertEqual(self.assess().status, "stale")
        self.resolver.assert_not_called()

    def test_wrong_digest_never_resolves(self) -> None:
        self.snapshot.stored.snapshot_digest = "changed"
        self.assertEqual(self.assess().status, "stale")
        self.resolver.assert_not_called()

    def test_wrong_purpose_never_resolves(self) -> None:
        self.snapshot.stored.snapshot.authorization.purpose_id = "other"
        self.assertEqual(self.assess().status, "stale")
        self.resolver.assert_not_called()

    def test_policy_change_no_cache_read(self) -> None:
        self.policy.reference = Mock()
        self.assertEqual(self.assess().reasons, ("policy_changed",))
        self.loader.assert_not_called()

    def test_input_change_propagates(self) -> None:
        self.comparator.return_value = StandardProficiencyResultFreshness(
            "stale", ("inputs_changed",)
        )
        self.assertEqual(self.assess().status, "stale")

    def test_snapshot_loaded_once_per_scope_per_call(self) -> None:
        other = replace(SOURCE, item_id="other")
        extra = reconstruction.CurrentStandardUseCandidate(other, None)
        self.result.inputs.entries = (Mock(source=SOURCE), Mock(source=other))
        self.assertEqual(self.assess((self.candidate, extra)).status, "current")
        self.loader.assert_called_once()
        self.assess((self.candidate, extra))
        self.assertEqual(self.loader.call_count, 2)


if __name__ == "__main__":
    unittest.main()
