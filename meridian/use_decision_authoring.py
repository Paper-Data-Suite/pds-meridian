"""#132 D2: bind a reviewed use proposal to canonical authoring preview.

No persistence or selection. The storage interlock prevents use-specific
activation until all grade consumers enforce the new policy contract.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from meridian.assessment_eligibility_plan import BatchEligibilityPointerWitness
from meridian.assessment_use_review import AssessmentUseReview
from meridian.diagnostics import DiagnosticsDependencies
from meridian.effective_academic_use import (
    UsePolicyScope,
    policy_reference_for_scope,
    prospective_use_scopes,
)
from meridian.effective_use_authority import load_current_grade_use_authority
from meridian.evidence_eligibility import evidence_eligibility_decision_to_json_bytes
from meridian.grade_item_memberships import grade_item_membership_decision_to_json_bytes
from meridian.native_grade_use import GradeUse, assess_native_grade_candidate
from meridian.new_evidence_eligibility_workflow import (
    NewEvidenceEligibilityAuthoringPreview,
    preview_new_evidence_eligibility_revision,
)
from meridian.new_evidence_workflow import project_new_evidence_review
from meridian.teacher_action_contract import TeacherActionActor
from meridian.teacher_action_guided import bind_reviewed_actor
from meridian.use_decision_transition import (
    UseDecisionTransition,
    classify_use_decision_transition,
)

_PREVIOUS = frozenset(
    {
        "previous_included", "previous_excluded", "previous_pending",
        "previous_unsupported",
    }
)
_SCOPE_USES: dict[UsePolicyScope, tuple[GradeUse, ...]] = {
    "standards": ("standards_proficiency",),
    "conventional": ("conventional_grade",),
    "both": ("standards_proficiency", "conventional_grade"),
    "non_grade": (),
}


class UseAuthoringReviewError(ValueError):
    """Prospective action does not match the exact reviewed basis."""


@dataclass(frozen=True, slots=True)
class ReviewedUseProposal:
    """One exact read-only canonical proposal, not an execution token."""

    preview: NewEvidenceEligibilityAuthoringPreview = field(repr=False)
    witness: BatchEligibilityPointerWitness = field(repr=False)
    actor: TeacherActionActor = field(repr=False)
    transition: UseDecisionTransition


def preview_reviewed_use_decision(
    root: Path,
    review: AssessmentUseReview,
    witness: BatchEligibilityPointerWitness,
    scope: UsePolicyScope,
    actor: TeacherActionActor,
    *,
    replace_existing: bool,
    requested_student_ids: tuple[str, ...],
    diagnostics: DiagnosticsDependencies,
    decided_at: datetime,
    rationale: str | None = None,
) -> ReviewedUseProposal:
    """Prepare a single exact item from a reviewed scope; never persist.

    The assessment proposal and witness must be captured before this refresh.
    A batch must bind each exact item and may not silently narrow BOTH or
    override individual exceptions. A non-grade Include describes review
    scope, not grading permission; its activation is deliberately blocked.
    """
    if (
        not isinstance(review, AssessmentUseReview)
        or not isinstance(witness, BatchEligibilityPointerWitness)
        or not isinstance(actor, TeacherActionActor)
        or type(replace_existing) is not bool
        or scope not in review.available_scopes
        or scope not in _SCOPE_USES
    ):
        raise UseAuthoringReviewError("Review an available use and exact evidence.")
    matches = tuple(row for row in review.rows if row.item.source == witness.source)
    if len(matches) != 1:
        raise UseAuthoringReviewError("The evidence is not in this assessment review.")
    row = matches[0]
    item = row.item
    if (
        row.state not in ("new_review_candidate", "previous_decision")
        or item.student_id is None
        or any(issue.code not in _PREVIOUS for issue in item.exceptions)
        or item.selected_eligibility_revision != witness.selected_revision
        or (row.state == "previous_decision")
        != (witness.selected_revision is not None)
    ):
        raise UseAuthoringReviewError("This item needs separate evidence review.")
    assignment = review.membership.academic_period
    if assignment is None:
        raise UseAuthoringReviewError("The reviewed academic period is unavailable.")
    if (
        witness.membership_revision != review.membership.membership_revision
        or witness.membership_sha256
        != hashlib.sha256(
            grade_item_membership_decision_to_json_bytes(review.membership)
        ).hexdigest()
    ):
        raise UseAuthoringReviewError("The reviewed membership changed.")
    if bind_reviewed_actor(
        actor.actor_id, identity_source=actor.source,
        profile_sha256=actor.profile_sha256,
    ) != actor:
        raise UseAuthoringReviewError("Teacher attribution changed.")

    authority = load_current_grade_use_authority(
        root, witness.source, review.grade_item.grade_item_id,
        item.student_id, assignment.period,
        requested_student_ids=requested_student_ids, diagnostics=diagnostics,
    )
    basis = authority.basis
    if (
        basis.authorization != "allowed"
        or basis.source_state != "current"
        or basis.source != witness.source
        or basis.publication_registration != review.registration
        or basis.current_registration != review.registration
        or basis.grade_item != review.grade_item
        or basis.membership != review.membership
        or authority.period != assignment.period
        or authority.calendar_revision != assignment.calendar_revision
        or authority.student_id != item.student_id
        or scope not in prospective_use_scopes(review.registration, review.grade_item)
    ):
        raise UseAuthoringReviewError("Academic setup changed. Reopen the assessment.")

    # Check exact previous policy bytes, not merely the displayed disposition.
    old = basis.eligibility
    old_revision = old.eligibility_revision if old is not None else None
    old_digest = (
        hashlib.sha256(evidence_eligibility_decision_to_json_bytes(old)).hexdigest()
        if old is not None else None
    )
    if (
        old_revision != witness.selected_revision
        or old_digest != witness.selected_sha256
        or (old.disposition if old is not None else None)
        != item.selected_eligibility_disposition
    ):
        raise UseAuthoringReviewError("The selected decision changed. Review it again.")

    grade_uses: tuple[GradeUse, ...] = ("standards_proficiency", "conventional_grade")
    supported = tuple(
        use for use in grade_uses
        if assess_native_grade_candidate(use, authority.evidence, item.student_id)
        .observation == "allowed"
    )
    required = _SCOPE_USES[scope]
    if not supported or not set(required).issubset(supported):
        raise UseAuthoringReviewError(
            "The exact item does not support that use. Review a narrower scope."
        )
    if tuple(supported) != row.native_candidates:
        raise UseAuthoringReviewError("Native evidence support changed.")

    policy = policy_reference_for_scope(scope)
    exact_review = project_new_evidence_review(
        root, witness.source.work.class_id, review.grade_item.grade_item_id,
        authority.authorized, target_item_id=witness.source.item_id,
    )
    preview = preview_new_evidence_eligibility_revision(
        root, exact_review, authority.authorized,
        item_id=witness.source.item_id, disposition="included",
        actor_id=actor.actor_id, policy_id=policy.policy_id,
        policy_version=policy.policy_version, rationale=rationale,
        decided_at=decided_at,
    )
    if (
        preview.selected_revision != witness.selected_revision
        or preview.decision.grade_item_id != review.grade_item.grade_item_id
        or preview.decision.actor.actor_id != actor.actor_id
        or preview.decision.policy != policy
        or preview.decision.disposition != "included"
        or preview.decision.rationale != rationale
    ):
        raise UseAuthoringReviewError("Canonical proposal differs from the review.")
    transition = classify_use_decision_transition(
        selected=old, proposed=preview.decision, witness=witness,
        replace_existing=replace_existing,
    )
    return ReviewedUseProposal(preview, witness, actor, transition)
