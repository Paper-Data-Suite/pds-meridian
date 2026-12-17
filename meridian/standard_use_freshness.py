"""Read-only negative academic-use witness for saved #34 inputs (#132 E3A).

This detects canonical metadata drift; a matching witness does NOT grant access,
prove fresh authorization, or establish complete calculation currentness.
Historical revision reads deliberately do not invoke this guard.
"""

from __future__ import annotations

from pathlib import Path

from meridian.effective_academic_use import scope_for_policy_reference
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityStorageError,
    load_current_evidence_eligibility_decision,
)
from meridian.grade_item_membership_storage import (
    GradeItemMembershipStorageError,
    load_current_grade_item_membership_decision,
)
from meridian.grade_item_storage import (
    GradeItemStorageError,
    load_current_grade_item_revision,
)
from meridian.ingestion import (
    CanonicalPublicationContext,
    PublicationIngestionError,
    load_canonical_publication_context,
)
from meridian.standards_evidence import StandardAggregationInputs


def saved_standard_use_basis_changed(
    workspace_root: str | Path,
    inputs: StandardAggregationInputs,
) -> bool:
    """Detect changed/unverifiable metadata for previously operative entries.

    Never open a manifest, producer result or cached evidence inventory. The
    current publication context is canonical registry metadata only. The
    memoization is bounded to this call, never reused across calculations.
    Existing excluded entries, attempt/mapping drift and fresh access proof
    require further current-input reconstruction; absence of detected drift is
    not a positive current-use determination.
    """
    basis = inputs.grade_item
    entries = tuple(entry for entry in inputs.entries if entry.status != "excluded")
    if not entries:
        return False
    contexts: dict[str, CanonicalPublicationContext] = {}
    try:
        grade = load_current_grade_item_revision(
            workspace_root, basis.class_id, basis.grade_item_id
        )
        if (
            grade is None
            or grade.revision.grade_item_revision != basis.grade_item_revision
            or grade.revision_sha256 != basis.grade_item_revision_sha256
            or grade.revision.status != "active"
            or grade.revision.purpose
            not in ("standards_proficiency", "standards_and_conventional")
        ):
            return True
        for entry in entries:
            source = entry.source
            if source.work.class_id != basis.class_id:
                return True
            context = contexts.get(source.publication_id)
            if context is None:
                context = load_canonical_publication_context(
                    workspace_root, source.publication_id
                )
                contexts[source.publication_id] = context
            registration = context.current_registration
            if (
                context.publication.publication_id != source.publication_id
                or context.publication.work != source.work
                or context.canonical_state != "current_selectable"
                or registration is None
                or registration != context.referenced_registration
                or registration.work != source.work
                or registration.lifecycle not in ("active", "closed")
                or registration.academic_intent not in ("formative", "summative")
            ):
                return True
            membership = load_current_grade_item_membership_decision(
                workspace_root, basis.class_id, basis.grade_item_id, source.work
            )
            ref = entry.membership_reference
            if (
                membership is None
                or ref is None
                or membership.decision.decision != "included"
                or membership.decision.membership_revision != ref.revision
                or membership.decision_sha256 != ref.decision_sha256
                or membership.decision.grade_item_revision != basis.grade_item_revision
                or membership.decision.grade_item_revision_sha256
                != basis.grade_item_revision_sha256
                or membership.decision.work_reference.work != source.work
                or membership.decision.work_reference.registration_revision
                != registration.registration_revision
            ):
                return True
            selected = load_current_evidence_eligibility_decision(
                workspace_root, basis.class_id, basis.grade_item_id, source
            )
            eligibility_ref = entry.eligibility_reference
            if (
                selected is None
                or eligibility_ref is None
                or selected.decision.source != source
                or selected.decision.disposition != "included"
                or selected.decision.eligibility_revision != eligibility_ref.revision
                or selected.decision_sha256 != eligibility_ref.decision_sha256
                or selected.decision.membership_revision != ref.revision
                or selected.decision.membership_revision_sha256 != ref.decision_sha256
                or selected.decision.source_state.state != "current"
                or selected.decision.source_state.head_publication_id
                != source.publication_id
            ):
                return True
            policy = selected.decision.policy
            if policy is not None and policy.policy_id.startswith("teacher_use_"):
                if scope_for_policy_reference(policy) not in ("standards", "both"):
                    return True
    except (
        EvidenceEligibilityStorageError,
        GradeItemMembershipStorageError,
        GradeItemStorageError,
        PublicationIngestionError,
        OSError,
        ValueError,
    ):
        return True
    return False
