"""Read-only canonical association coverage for an authorized #34 review.

Association metadata is not a permission grant. Never open a projection
outside the already freshly authorized snapshots supplied by the caller.
Unknown subject identity in a current, unreviewed cache requires review.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from meridian.evidence_eligibility import evidence_source_key
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityDependencyError,
    validate_authorized_evidence_source,
)
from meridian.ingestion import (
    PublicationIngestionError,
    load_canonical_publication_context,
)
from meridian.projection_cache import AuthorizedProjectionSnapshot
from meridian.standards_evidence_storage import (
    StandardsEvidenceStorageError,
    list_standard_evidence_association_identities,
    load_current_standard_evidence_association_decision,
)
from meridian.standards_proficiency import StandardProficiencyResultSnapshot


def current_association_inventory_covered(
    workspace_root: str | Path,
    result: StandardProficiencyResultSnapshot,
    reviewed_keys: frozenset[str],
    snapshots: Mapping[tuple[str, str], AuthorizedProjectionSnapshot],
) -> bool:
    """Check all canonical selected associated identities for this item/standard.

    Exclude verified noncurrent publications and verified other subjects.
    If an unreviewed current source cannot be classified within authorized
    scope, return False without attempting another cache read or revealing
    its identity. New association decisions and previously omitted relevant
    evidence must trigger review, not a silent recalculation.
    """
    try:
        identities = list_standard_evidence_association_identities(
            workspace_root, result.class_id, result.grade_item_id
        )
        for source, standard_id in identities:
            if standard_id != result.standard_id:
                continue
            selected = load_current_standard_evidence_association_decision(
                workspace_root, result.class_id, result.grade_item_id,
                source, standard_id,
            )
            if selected is None or selected.decision.disposition != "associated":
                continue
            if evidence_source_key(source) in reviewed_keys:
                # Exact reviewed rows are re-resolved by the canonical #33 builder.
                continue
            snapshot = snapshots.get((source.publication_id, source.cache_key))
            if snapshot is None:
                context = load_canonical_publication_context(
                    workspace_root, source.publication_id
                )
                if context.publication.work != source.work:
                    return False
                if context.canonical_state != "current_selectable":
                    continue
                registration = context.current_registration
                if (
                    registration is not None
                    and registration == context.referenced_registration
                    and registration.academic_intent
                    in ("diagnostic", "practice", "feedback_only", "reporting_only")
                ):
                    continue
                # No authorized subject observation: never guess or widen scope.
                return False
            if (
                not snapshot.cache_read_authorization.allowed
                or not snapshot.current_projection_authorization.allowed
                or not snapshot.assessment.reusable_for_current_use
            ):
                return False
            item = validate_authorized_evidence_source(source, snapshot)
            if item.subject is not None and item.subject.student_id == result.student_id:
                return False
    except (
        EvidenceEligibilityDependencyError,
        PublicationIngestionError,
        StandardsEvidenceStorageError,
        OSError,
        ValueError,
    ):
        return False
    return True
