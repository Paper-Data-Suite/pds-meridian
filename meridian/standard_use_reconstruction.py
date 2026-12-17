"""Fresh bounded #34 input reconstruction using deployment authorization (#132 E3B).

The caller must supply the current independently reviewed candidate inventory,
including excluded candidates, and an explicit permitted authorization scope.
A saved result is a comparison witness, never an access grant or inventory
discovery mechanism. This service neither writes caches nor calculates Grades.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from meridian.diagnostics import DiagnosticsDependencies
from meridian.standard_use_inventory import current_association_inventory_covered
from meridian.evidence_eligibility import EvidenceSourceReference, evidence_source_key
from meridian.grade_item_storage import GradeItemStorageError
from meridian.proficiency_mapping import NativeValueMappingProfileReference
from meridian.proficiency_mapping_storage import (
    ProficiencyMappingStorageError,
    load_current_mapping_profile,
    load_current_proficiency_scale,
)
from meridian.projection_cache import (
    AuthorizedProjectionSnapshot,
    ProjectionCacheError,
    load_authorized_projection_snapshot,
)
from meridian.standards_evidence import (
    MAXIMUM_STANDARD_AGGREGATION_CANDIDATES,
)
from meridian.standards_evidence_storage import (
    StandardAggregationCandidateBinding,
    StandardsEvidenceStorageError,
    resolve_standard_aggregation_inputs,
)
from meridian.standards_proficiency import (
    STANDARD_PROFICIENCY_ALGORITHM_VERSION,
    StandardProficiencyResultFreshness,
    StandardProficiencyResultSnapshot,
    assess_standard_proficiency_result_freshness,
)
from meridian.standards_proficiency_storage import (
    StandardProficiencyStorageError,
    load_current_standard_proficiency_policy,
)


@dataclass(frozen=True, slots=True)
class CurrentStandardUseCandidate:
    """One independently reviewed source and explicit selected mapping."""

    source: EvidenceSourceReference
    mapping_profile: NativeValueMappingProfileReference | None


def _changed_inputs() -> StandardProficiencyResultFreshness:
    return StandardProficiencyResultFreshness("stale", ("inputs_changed",))


def assess_bounded_saved_standard_use(
    workspace_root: str | Path,
    result: StandardProficiencyResultSnapshot,
    candidates: tuple[CurrentStandardUseCandidate, ...],
    *,
    authorization_purpose_id: str,
    requested_student_ids: tuple[str, ...],
    diagnostics: DiagnosticsDependencies,
) -> StandardProficiencyResultFreshness:
    """Compare saved inputs with freshly authorized, explicitly bounded inputs.

    The caller, not this function, is responsible for obtaining the complete
    current reviewed scope. This is not a whole-class discovery service.
    Empty student scope means an explicitly requested whole-work scope and is
    still subject to the deployment authorizer. Never widen a denied scope.
    Missing, duplicate, extra or changed candidate identities require review.
    """
    if (
        not authorization_purpose_id
        or requested_student_ids not in ((), (result.student_id,))
        or diagnostics.authorizer is None
        or diagnostics.producer_registry_state != "available"
        or diagnostics.producer_registry is None
        or len(candidates) > MAXIMUM_STANDARD_AGGREGATION_CANDIDATES
    ):
        return _changed_inputs()
    try:
        keys = tuple(evidence_source_key(candidate.source) for candidate in candidates)
        expected = tuple(evidence_source_key(entry.source) for entry in result.inputs.entries)
        if len(set(keys)) != len(keys) or set(keys) != set(expected):
            return _changed_inputs()
        if any(
            candidate.source.work.class_id != result.class_id
            for candidate in candidates
        ):
            return _changed_inputs()

        policy = load_current_standard_proficiency_policy(
            workspace_root, result.class_id, result.policy_reference.policy_id
        )
        scale = load_current_proficiency_scale(
            workspace_root, result.class_id, result.target_scale.scale_id
        )
        if policy is None or scale is None:
            return _changed_inputs()
        if policy.reference != result.policy_reference:
            return StandardProficiencyResultFreshness("stale", ("policy_changed",))
        if scale.reference != result.target_scale:
            return StandardProficiencyResultFreshness("stale", ("scale_changed",))

        snapshots: dict[tuple[str, str], AuthorizedProjectionSnapshot] = {}
        bindings: list[StandardAggregationCandidateBinding] = []
        for candidate in candidates:
            source = candidate.source
            key = (source.publication_id, source.cache_key)
            snapshot = snapshots.get(key)
            if snapshot is None:
                snapshot = load_authorized_projection_snapshot(
                    workspace_root,
                    source.publication_id,
                    source.cache_key,
                    authorizer=diagnostics.authorizer,
                    authorization_purpose_id=authorization_purpose_id,
                    requested_student_ids=requested_student_ids,
                    producer_registry=diagnostics.producer_registry,
                    adapter_registry=diagnostics.adapter_registry,
                    distribution_version_resolver=(
                        diagnostics.distribution_version_resolver
                    ),
                )
                snapshots[key] = snapshot
            if (
                not snapshot.cache_read_authorization.allowed
                or not snapshot.current_projection_authorization.allowed
                or not snapshot.assessment.reusable_for_current_use
                or snapshot.current_context.canonical_state != "current_selectable"
                or snapshot.stored.snapshot_digest != source.snapshot_digest
                or snapshot.stored.cache_key != source.cache_key
                or snapshot.current_context.publication.work != source.work
                or snapshot.current_context.publication.publication_id
                != source.publication_id
                or snapshot.stored.snapshot.authorization.purpose_id
                != authorization_purpose_id
                or snapshot.stored.snapshot.authorization.requested_student_ids
                != requested_student_ids
            ):
                return _changed_inputs()

            profile = candidate.mapping_profile
            if profile is not None:
                if (
                    profile.class_id != result.class_id
                    or profile.scale_id != result.target_scale.scale_id
                ):
                    return _changed_inputs()
                selected = load_current_mapping_profile(
                    workspace_root, profile.class_id, profile.scale_id, profile.profile_id
                )
                if selected is None or selected.reference != profile:
                    return _changed_inputs()
            bindings.append(
                StandardAggregationCandidateBinding(
                    source=source,
                    authorized_snapshot=snapshot,
                    mapping_profile=profile,
                    attempt=None,
                )
            )

        if not current_association_inventory_covered(
            workspace_root, result, frozenset(keys), snapshots
        ):
            return _changed_inputs()

        current = resolve_standard_aggregation_inputs(
            workspace_root,
            result.inputs.grade_item,
            result.student_id,
            result.standard_id,
            scale.reference,
            tuple(bindings),
        )
        return assess_standard_proficiency_result_freshness(
            result,
            current,
            policy.reference,
            scale.reference,
            STANDARD_PROFICIENCY_ALGORITHM_VERSION,
        )
    except (
        GradeItemStorageError,
        ProficiencyMappingStorageError,
        ProjectionCacheError,
        StandardProficiencyStorageError,
        StandardsEvidenceStorageError,
        OSError,
        ValueError,
    ):
        return _changed_inputs()



class ReviewedStandardUseChangedError(RuntimeError):
    """The exact reviewed calculation cannot be authorized again."""


def require_reviewed_standard_use(
    workspace_root: str | Path,
    result: StandardProficiencyResultSnapshot,
    reviewed_bindings: tuple[StandardAggregationCandidateBinding, ...],
    *,
    diagnostics: DiagnosticsDependencies,
) -> None:
    """Reauthorize the explicit live review scope; never infer it from history.

    A single live review supplies the candidate set and one exact authorization
    scope. Mixed scopes require separate review rather than scope widening.
    This validates that bounded review, not undiscovered class-wide sources.
    """
    if not reviewed_bindings:
        raise ReviewedStandardUseChangedError(
            "Review the current evidence before saving proficiency."
        )
    authorization = reviewed_bindings[0].authorized_snapshot.stored.snapshot.authorization
    purpose = authorization.purpose_id
    students = authorization.requested_student_ids
    for binding in reviewed_bindings:
        scope = binding.authorized_snapshot.stored.snapshot.authorization
        if scope.purpose_id != purpose or scope.requested_student_ids != students:
            raise ReviewedStandardUseChangedError(
                "Evidence authorization scopes differ. Review the evidence again."
            )
    candidates = tuple(
        CurrentStandardUseCandidate(binding.source, binding.mapping_profile)
        for binding in reviewed_bindings
    )
    freshness = assess_bounded_saved_standard_use(
        workspace_root,
        result,
        candidates,
        authorization_purpose_id=purpose,
        requested_student_ids=students,
        diagnostics=diagnostics,
    )
    if freshness.status != "current":
        raise ReviewedStandardUseChangedError(
            "Evidence access or calculation inputs changed. Review and recalculate."
        )



@dataclass(frozen=True, slots=True)
class StandardUseAuthorizationScope:
    """Explicitly requested live authorization, not recovered from history."""

    purpose_id: str
    requested_student_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.purpose_id.strip():
            raise ValueError("An authorization purpose is required.")


def require_scoped_saved_standard_use(
    workspace_root: str | Path,
    result: StandardProficiencyResultSnapshot,
    *,
    scope: StandardUseAuthorizationScope,
    diagnostics: DiagnosticsDependencies,
) -> None:
    """Use saved references as a comparison, not a permission grant.

    Independent selected-association coverage is checked after fresh cache
    authorization. No absent mapping is guessed; no scope is widened.
    """
    candidates = tuple(
        CurrentStandardUseCandidate(entry.source, entry.mapping_profile_reference)
        for entry in result.inputs.entries
    )
    freshness = assess_bounded_saved_standard_use(
        workspace_root,
        result,
        candidates,
        authorization_purpose_id=scope.purpose_id,
        requested_student_ids=scope.requested_student_ids,
        diagnostics=diagnostics,
    )
    if freshness.status != "current":
        raise ReviewedStandardUseChangedError(
            "Current evidence access or calculation basis could not be verified. "
            "Review and recalculate before continuing."
        )
