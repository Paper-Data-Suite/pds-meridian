"""#132 D3B: bind reviewed use candidates to existing #122 preparation.

No new writer or restart executor. The canonical use-policy interlock is
intentionally still active. This adapter is not connected to an Apply menu.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

from meridian.assessment_eligibility_execution import _plan_digest
from meridian.assessment_eligibility_plan import (
    BatchEligibilityPlanItem,
    BatchEligibilityReviewPlan,
)
from meridian.assessment_use_review import AssessmentUseReview
from meridian.diagnostics import DiagnosticsDependencies
from meridian.effective_academic_use import policy_reference_for_scope
from meridian.effective_use_authority import (
    REVIEW_ACCESS_PURPOSE,
    load_current_grade_use_authority,
)
from meridian.evidence_eligibility import evidence_eligibility_decision_to_json_bytes
from meridian.guided_eligibility import (
    GuidedEligibilityDependencies,
    GuidedEligibilityGradeItemChoice,
    load_guided_eligibility_context,
)
from meridian.guided_projection import GuidedProjectionResult
from meridian.teacher_action_guided import (
    PreparedGuidedAction,
    _identity,
    prepare_eligibility_action,
)
from meridian.use_decision_authoring import (
    ReviewedUseProposal,
    UseAuthoringReviewError,
    preview_reviewed_use_decision,
)
from meridian.use_decision_batch import (
    ReviewedUseBatch,
    confirm_reviewed_use_batch,
)


def _candidate_digest(proposal: ReviewedUseProposal) -> str:
    return hashlib.sha256(
        evidence_eligibility_decision_to_json_bytes(proposal.preview.decision)
    ).hexdigest()


def validate_use_action_binding(
    plan: BatchEligibilityReviewPlan,
    item: BatchEligibilityPlanItem,
    proposal: ReviewedUseProposal,
    action: PreparedGuidedAction,
) -> None:
    """Reject any #122 preparation that differs from the reviewed candidate."""
    decision = proposal.preview.decision
    preview = action.preview
    target = preview.target
    expected_identity = _identity(
        "eligibility",
        plan.class_id,
        plan.grade_item_id,
        plan.work.module_id,
        plan.work.work_id,
        item.source.publication_id,
        item.source.item_id,
    )
    if (
        item not in plan.items
        or item.status != "action"
        or proposal.transition.status != "action"
        or _plan_digest(plan) != plan.plan_sha256
        or item.witness != proposal.witness
        or proposal.actor != plan.actor
        or decision.source != item.source
        or decision.grade_item_id != plan.grade_item_id
        or decision.policy is None
        or decision.policy.policy_id != plan.policy.policy_id
        or decision.policy.policy_version != plan.policy.policy_version
        or decision.disposition != item.disposition
        or decision.reason_codes != item.reason_codes
        or decision.rationale != item.rationale
        or decision.membership_revision != item.witness.membership_revision
        or decision.membership_revision_sha256 != item.witness.membership_sha256
        or proposal.preview.selected_revision != item.witness.selected_revision
        or item.reviewed_candidate_sha256 != _candidate_digest(proposal)
        or preview.actor != plan.actor
        or preview.kind != "eligibility"
        or preview.scope.class_id != plan.class_id
        or preview.scope.grade_item_id != plan.grade_item_id
        or preview.scope.academic_period_id != plan.academic_period_id
        or target.family != "eligibility"
        or target.identity_sha256 != expected_identity
        or target.revision != decision.eligibility_revision
        or target.candidate_sha256 != item.reviewed_candidate_sha256
        or preview.reviewed_decision_sha256 != item.reviewed_candidate_sha256
        or target.expected_current_revision != item.witness.selected_revision
        or target.expected_current_sha256 != item.witness.selected_sha256
        or not preview.make_current
    ):
        raise UseAuthoringReviewError("Prepared action differs from reviewed use.")


def prepare_confirmed_use_batch_item(
    root: Path,
    reviewed: ReviewedUseBatch,
    *,
    confirmation_sha256: str,
    item_id: str,
    fresh_review: AssessmentUseReview,
    prepared: GuidedProjectionResult,
    grade_item: GuidedEligibilityGradeItemChoice,
    diagnostics: DiagnosticsDependencies,
    dependencies: GuidedEligibilityDependencies,
) -> PreparedGuidedAction:
    """Reproduce the confirmed batch and prepare one exact #122 action.

    This is a pre-Apply adapter, not a batch executor or durable permission.
    It refuses a changed batch (including prior writes), so cannot be used
    to replay the remainder after partial completion. E must qualify fresh
    authorization at write/selection and explicit recovery before activation.
    """
    confirmed = confirm_reviewed_use_batch(
        root,
        reviewed,
        confirmed=True,
        confirmation_sha256=confirmation_sha256,
        fresh_review=fresh_review,
        diagnostics=diagnostics,
    )
    if confirmed is None:
        raise UseAuthoringReviewError("Explicit confirmation is unavailable.")
    matches = tuple(
        (plan, item)
        for plan in confirmed.plans
        for item in plan.items
        if item.source.item_id == item_id
    )
    choices = tuple(
        choice for choice in confirmed.choices
        if choice.witness.source.item_id == item_id
    )
    proposals = tuple(
        proposal for proposal in confirmed.proposals
        if proposal.witness.source.item_id == item_id
    )
    if len(matches) != 1 or len(choices) != 1 or len(proposals) != 1:
        raise UseAuthoringReviewError("Select an exact reviewed action.")
    plan, item = matches[0]
    choice = choices[0]
    proposal = proposals[0]
    decision = proposal.preview.decision
    if (
        item.status != "action"
        or proposal.transition.status != "action"
        or choice.witness != item.witness
        or proposal.witness != item.witness
        or proposal.actor != plan.actor
        or confirmed.actor != plan.actor
        or decision.policy != policy_reference_for_scope(choice.scope)
        or item.reviewed_candidate_sha256 != _candidate_digest(proposal)
        or item.student_id is None
        or grade_item.grade_item_id != plan.grade_item_id
        or prepared.purpose_id != REVIEW_ACCESS_PURPOSE
        or prepared.requested_student_ids != confirmed.requested_student_ids
    ):
        raise UseAuthoringReviewError("Reviewed action or access scope changed.")
    assignment = fresh_review.membership.academic_period
    if assignment is None:
        raise UseAuthoringReviewError("Review the current academic period.")

    authority = load_current_grade_use_authority(
        root,
        item.source,
        plan.grade_item_id,
        item.student_id,
        assignment.period,
        requested_student_ids=confirmed.requested_student_ids,
        diagnostics=diagnostics,
    )
    basis = authority.basis
    old = basis.eligibility
    old_digest = (
        hashlib.sha256(evidence_eligibility_decision_to_json_bytes(old)).hexdigest()
        if old is not None else None
    )
    if (
        basis.authorization != "allowed"
        or basis.source_state != "current"
        or basis.source != item.source
        or basis.publication_registration != fresh_review.registration
        or basis.current_registration != fresh_review.registration
        or basis.grade_item != fresh_review.grade_item
        or basis.membership != fresh_review.membership
        or authority.student_id != item.student_id
        or authority.period != assignment.period
        or authority.calendar_revision != assignment.calendar_revision
        or (old.eligibility_revision if old is not None else None)
        != item.witness.selected_revision
        or old_digest != item.witness.selected_sha256
    ):
        raise UseAuthoringReviewError("The canonical action basis changed.")

    # Repeat the D2 preview after the authority read, with the frozen time.
    refreshed = preview_reviewed_use_decision(
        root,
        fresh_review,
        choice.witness,
        choice.scope,
        confirmed.actor,
        replace_existing=choice.replace_existing,
        requested_student_ids=confirmed.requested_student_ids,
        diagnostics=diagnostics,
        decided_at=confirmed.decided_at,
        rationale=choice.rationale,
    )
    if refreshed != proposal:
        raise UseAuthoringReviewError("Canonical proposal changed before preparation.")
    current = replace(prepared, authorized=authority.authorized)
    context = load_guided_eligibility_context(
        root,
        current,
        grade_item,
        item_id=item_id,
        dependencies=dependencies,
        exact_item_only=True,
    )
    if (
        context.row.source != item.source
        or context.row.selected_eligibility_revision != item.witness.selected_revision
        or context.review.membership_revision != item.witness.membership_revision
        or context.review.academic_period_id != plan.academic_period_id
    ):
        raise UseAuthoringReviewError("The exact item changed before preparation.")

    # This real canonical adapter enforces the D2 activation interlock.
    action = prepare_eligibility_action(
        root,
        current,
        context,
        refreshed.preview,
        confirmed.actor,
        dependencies,
        reviewed_candidate_sha256=item.reviewed_candidate_sha256,
        reviewed_selected_sha256=item.witness.selected_sha256,
    )
    validate_use_action_binding(plan, item, refreshed, action)
    return action
