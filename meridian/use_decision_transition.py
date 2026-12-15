"""#132 D1: exact prospective #29 decision transitions, without writes.

Compare actual canonical selected and proposed authoring-preview records
against the existing #125 pointer witness. This is not authorization,
native-use admission, execution or recovery.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Literal, TypeAlias

from meridian.assessment_eligibility_plan import BatchEligibilityPointerWitness
from meridian.effective_academic_use import (
    UsePolicyScope,
    scope_for_policy_reference,
)
from meridian.evidence_eligibility import (
    EvidenceEligibilityDecision,
    evidence_eligibility_decision_to_json_bytes,
)

TransitionStatus: TypeAlias = Literal["action", "unchanged", "blocked"]
TransitionReason: TypeAlias = Literal[
    "new_decision",
    "same_reviewed_decision",
    "explicit_replacement",
    "replacement_required",
    "unsupported_policy",
    "unsupported_disposition",
    "teacher_required",
    "source_not_current",
    "basis_changed",
    "selection_changed",
    "history_requires_recovery",
]


@dataclass(frozen=True, slots=True)
class UseDecisionTransition:
    status: TransitionStatus
    reason: TransitionReason
    proposed_scope: UsePolicyScope | None
    previous_scope: UsePolicyScope | None


def classify_use_decision_transition(
    *,
    selected: EvidenceEligibilityDecision | None,
    proposed: EvidenceEligibilityDecision,
    witness: BatchEligibilityPointerWitness,
    replace_existing: bool,
) -> UseDecisionTransition:
    """Classify exact prospective records, never write or select them.

    Callers must obtain records and witnesses from verified canonical readers.
    Matching disposition alone is not a no-op. Intervening unselected
    revisions require recovery, not another authoring attempt. The canonical
    action boundary must separately enforce authorization, currentness,
    actor binding, intent, native use, membership and exact pointers.
    Explicit use policies must not become writable in normal teacher paths
    until downstream consumers enforce their academic meaning.
    """
    if (
        not isinstance(proposed, EvidenceEligibilityDecision)
        or not isinstance(witness, BatchEligibilityPointerWitness)
        or (
            selected is not None
            and not isinstance(selected, EvidenceEligibilityDecision)
        )
        or type(replace_existing) is not bool
    ):
        raise TypeError("Expected exact eligibility preview and pointer witness.")

    scope = scope_for_policy_reference(proposed.policy)
    previous_scope = (
        scope_for_policy_reference(selected.policy) if selected is not None else None
    )

    def result(
        status: TransitionStatus, reason: TransitionReason
    ) -> UseDecisionTransition:
        return UseDecisionTransition(status, reason, scope, previous_scope)

    if scope is None:
        return result("blocked", "unsupported_policy")
    if proposed.actor.kind != "teacher":
        return result("blocked", "teacher_required")
    if proposed.disposition not in ("included", "excluded", "pending", "unsupported"):
        return result("blocked", "unsupported_disposition")
    if (
        proposed.source != witness.source
        or proposed.membership_revision != witness.membership_revision
        or proposed.membership_revision_sha256 != witness.membership_sha256
    ):
        return result("blocked", "basis_changed")
    if (
        proposed.source_state.state != "current"
        or proposed.source_state.head_publication_id
        != proposed.source.publication_id
    ):
        return result("blocked", "source_not_current")

    if selected is None:
        if (
            witness.selected_revision is not None
            or witness.selected_sha256 is not None
        ):
            return result("blocked", "selection_changed")
        if (
            proposed.eligibility_revision != 1
            or proposed.supersedes_revision is not None
        ):
            return result("blocked", "history_requires_recovery")
        return result("action", "new_decision")

    selected_sha256 = hashlib.sha256(
        evidence_eligibility_decision_to_json_bytes(selected)
    ).hexdigest()
    if (
        witness.selected_revision != selected.eligibility_revision
        or witness.selected_sha256 != selected_sha256
    ):
        return result("blocked", "selection_changed")
    if (
        selected.class_id != proposed.class_id
        or selected.grade_item_id != proposed.grade_item_id
        or selected.source != proposed.source
        or selected.membership_revision != proposed.membership_revision
        or selected.membership_revision_sha256 != proposed.membership_revision_sha256
    ):
        return result("blocked", "basis_changed")
    if (
        selected.source_state.state != "current"
        or selected.source_state.head_publication_id != selected.source.publication_id
        or selected.disposition in ("superseded", "withdrawn")
    ):
        return result("blocked", "source_not_current")
    if (
        proposed.eligibility_revision != selected.eligibility_revision + 1
        or proposed.supersedes_revision != selected.eligibility_revision
    ):
        return result("blocked", "history_requires_recovery")
    if (
        selected.disposition == proposed.disposition
        and selected.policy == proposed.policy
        and selected.actor == proposed.actor
        and selected.reason_codes == proposed.reason_codes
        and selected.rationale == proposed.rationale
    ):
        return result("unchanged", "same_reviewed_decision")
    if not replace_existing:
        return result("blocked", "replacement_required")
    return result("action", "explicit_replacement")
