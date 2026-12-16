"""Exact mixed-scope batch preview for #132, without academic writes."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from meridian.assessment_eligibility_execution import _plan_digest
from meridian.assessment_eligibility_plan import (
    BatchEligibilityPointerWitness,
    BatchEligibilityReviewPlan,
    BatchEligibilitySelection,
    BatchItemException,
    build_batch_eligibility_plan,
)
from meridian.assessment_eligibility_review import MAXIMUM_EVIDENCE_ITEMS
from meridian.assessment_use_review import AssessmentUseReview
from meridian.diagnostics import DiagnosticsDependencies
from meridian.effective_academic_use import (
    USE_POLICY_SCOPES,
    UsePolicyScope,
    policy_reference_for_scope,
)
from meridian.evidence_eligibility import evidence_eligibility_decision_to_json_bytes
from meridian.guided_eligibility import GuidedEligibilityPolicyChoice
from meridian.teacher_action_contract import TeacherActionActor
from meridian.use_decision_authoring import (
    ReviewedUseProposal,
    UseAuthoringReviewError,
    preview_reviewed_use_decision,
)


@dataclass(frozen=True, slots=True)
class UseBatchChoice:
    """Exact item and scope; no wildcard or implicit BOTH."""

    witness: BatchEligibilityPointerWitness = field(repr=False)
    scope: UsePolicyScope
    replace_existing: bool = False
    rationale: str | None = None


@dataclass(frozen=True, slots=True)
class ReviewedUseBatch:
    """In-memory confirmation envelope over existing per-policy #125 plans."""

    choices: tuple[UseBatchChoice, ...] = field(repr=False)
    proposals: tuple[ReviewedUseProposal, ...] = field(repr=False)
    plans: tuple[BatchEligibilityReviewPlan, ...] = field(repr=False)
    actor: TeacherActionActor = field(repr=False)
    decided_at: datetime
    requested_student_ids: tuple[str, ...] = field(repr=False)
    confirmation_sha256: str

    @property
    def action_count(self) -> int:
        return sum(plan.action_count for plan in self.plans)


def _confirmation_digest(
    plans: tuple[BatchEligibilityReviewPlan, ...],
    requested_student_ids: tuple[str, ...],
) -> str:
    encoded = json.dumps(
        {
            "plans": [plan.plan_sha256 for plan in plans],
            "requested_student_ids": requested_student_ids,
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_reviewed_use_batch(
    root: Path,
    review: AssessmentUseReview,
    choices: tuple[UseBatchChoice, ...],
    actor: TeacherActionActor,
    *,
    requested_student_ids: tuple[str, ...],
    diagnostics: DiagnosticsDependencies,
    decided_at: datetime,
) -> ReviewedUseBatch:
    """Re-read every chosen item and bind candidate bytes; no writes.

    Unselected rows, prior decisions and exceptions are not automatically
    added. Any blocked proposal prevents confirmation of the entire batch.
    """
    if (
        not isinstance(review, AssessmentUseReview)
        or not isinstance(actor, TeacherActionActor)
        or not isinstance(choices, tuple)
        or not 1 <= len(choices) <= MAXIMUM_EVIDENCE_ITEMS
        or any(not isinstance(choice, UseBatchChoice) for choice in choices)
    ):
        raise UseAuthoringReviewError("Choose a bounded exact evidence subset.")
    if any(
        not isinstance(choice.witness, BatchEligibilityPointerWitness)
        or choice.scope not in USE_POLICY_SCOPES
        or type(choice.replace_existing) is not bool
        for choice in choices
    ):
        raise UseAuthoringReviewError("Review the exact use of each chosen item.")
    ids = tuple(choice.witness.source.item_id for choice in choices)
    if len(set(ids)) != len(ids):
        raise UseAuthoringReviewError("An evidence item cannot have two choices.")
    ordered = tuple(sorted(choices, key=lambda choice: choice.witness.source.item_id))
    proposals = tuple(
        preview_reviewed_use_decision(
            root,
            review,
            choice.witness,
            choice.scope,
            actor,
            replace_existing=choice.replace_existing,
            requested_student_ids=requested_student_ids,
            diagnostics=diagnostics,
            decided_at=decided_at,
            rationale=choice.rationale,
        )
        for choice in ordered
    )
    for choice, proposal in zip(ordered, proposals, strict=True):
        decision = proposal.preview.decision
        if (
            proposal.transition.status not in ("action", "unchanged")
            or proposal.transition.proposed_scope != choice.scope
            or proposal.witness != choice.witness
            or proposal.actor != actor
            or decision.source != choice.witness.source
            or decision.grade_item_id != review.grade_item.grade_item_id
            or decision.actor.kind != "teacher"
            or decision.actor.actor_id != actor.actor_id
            or decision.policy != policy_reference_for_scope(choice.scope)
            or decision.disposition != "included"
            or decision.rationale != choice.rationale
            or decision.decided_at != decided_at
            or proposal.preview.selected_revision != choice.witness.selected_revision
        ):
            raise UseAuthoringReviewError("A chosen item needs a separate review.")
    plans: list[BatchEligibilityReviewPlan] = []
    for scope in USE_POLICY_SCOPES:
        pairs = tuple(
            (choice, proposal)
            for choice, proposal in zip(ordered, proposals, strict=True)
            if choice.scope == scope
        )
        if not pairs:
            continue
        reference = policy_reference_for_scope(scope)
        policy = GuidedEligibilityPolicyChoice(
            scope, reference.policy_id, reference.policy_version
        )
        selection = BatchEligibilitySelection(
            selected_item_ids=tuple(c.witness.source.item_id for c, _ in pairs),
            disposition="included",
            item_exceptions=tuple(
                BatchItemException(
                    item_id=c.witness.source.item_id,
                    disposition="included",
                    rationale=c.rationale,
                    replace_existing=c.replace_existing,
                )
                for c, _ in pairs
            ),
        )
        plan = build_batch_eligibility_plan(
            review.eligibility_review,
            selection,
            actor=actor,
            policy=policy,
            witnesses=tuple(c.witness for c, _ in pairs),
            qualified_policies=(policy,),
        )
        by_id = {c.witness.source.item_id: p for c, p in pairs}
        # D1/D2, rather than the legacy disposition-only shortcut, classify
        # explicit use replacements. Preserve every other reviewed field.
        items = tuple(
            replace(
                item,
                status=by_id[item.source.item_id].transition.status,
                status_reason=by_id[item.source.item_id].transition.reason,
                reviewed_candidate_sha256=hashlib.sha256(
                    evidence_eligibility_decision_to_json_bytes(
                        by_id[item.source.item_id].preview.decision
                    )
                ).hexdigest(),
            )
            for item in plan.items
        )
        candidate = replace(plan, items=items)
        plans.append(replace(candidate, plan_sha256=_plan_digest(candidate)))
    exact_plans = tuple(plans)
    return ReviewedUseBatch(
        ordered,
        proposals,
        exact_plans,
        actor,
        decided_at,
        requested_student_ids,
        _confirmation_digest(exact_plans, requested_student_ids),
    )


def confirm_reviewed_use_batch(
    root: Path,
    reviewed: ReviewedUseBatch,
    *,
    confirmed: bool,
    confirmation_sha256: str,
    fresh_review: AssessmentUseReview,
    diagnostics: DiagnosticsDependencies,
) -> ReviewedUseBatch | None:
    """Cancel without reads, or reproduce exact previews after fresh review.

    An envelope is not permission to apply. Activation remains interlocked
    until the consuming paths are protected and qualified.
    """
    if type(confirmed) is not bool:
        raise UseAuthoringReviewError("An explicit confirmation is required.")
    if not confirmed:
        return None
    if (
        not isinstance(reviewed, ReviewedUseBatch)
        or confirmation_sha256 != reviewed.confirmation_sha256
        or any(_plan_digest(plan) != plan.plan_sha256 for plan in reviewed.plans)
        or _confirmation_digest(reviewed.plans, reviewed.requested_student_ids)
        != confirmation_sha256
    ):
        raise UseAuthoringReviewError("The reviewed choices changed.")
    fresh = build_reviewed_use_batch(
        root,
        fresh_review,
        reviewed.choices,
        reviewed.actor,
        requested_student_ids=reviewed.requested_student_ids,
        diagnostics=diagnostics,
        decided_at=reviewed.decided_at,
    )
    if fresh != reviewed:
        raise UseAuthoringReviewError(
            "Academic setup or evidence changed. Review again."
        )
    return fresh
