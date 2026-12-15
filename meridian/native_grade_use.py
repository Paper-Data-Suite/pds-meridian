"""#132 B2B: native candidate restrictions before academic-use review.

Passing this gate does not establish a contribution. Existing attempt,
reassessment, association, mapping, roster and calculation policies still
apply. No conversion of producer states, metadata or ordinal ratings to
points; no I/O, persistence or consumer adoption.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal, TypeAlias

from meridian.effective_academic_use import (
    EffectiveUseResult,
    UseObservation,
    resolve_effective_use,
)
from meridian.effective_use_authority import CurrentGradeUseAuthority
from meridian.evidence import (
    EvidenceItem,
    NativePointValue,
    NativeScalarValue,
    NativeScaledValue,
    NativeStateValue,
)

GradeUse: TypeAlias = Literal["standards_proficiency", "conventional_grade"]
NativeReason: TypeAlias = Literal[
    "candidate",
    "native_ineligible",
    "individual_subject_required",
    "non_score_state",
    "points_required",
    "native_shape_unsupported",
    "concord_score_not_current",
    "concord_currentness_unverified",
    "local_alignment_required",
    "source_basis_mismatch",
]


@dataclass(frozen=True, slots=True)
class NativeGradeCandidate:
    observation: UseObservation
    reason: NativeReason


@dataclass(frozen=True, slots=True)
class CurrentGradeUseReview:
    """Restriction review, not a reusable admission or final result."""

    authority: CurrentGradeUseAuthority = field(repr=False)
    native: NativeGradeCandidate
    effective: EffectiveUseResult


def assess_native_grade_candidate(
    requested_use: GradeUse, item: EvidenceItem, student_id: str
) -> NativeGradeCandidate:
    """Classify a verified current projection item's native shape.

    Unevaluated native eligibility is not an academic decision. The existing
    canonical #29 and effective-use gates remain necessary.
    """
    if requested_use not in ("standards_proficiency", "conventional_grade"):
        raise ValueError("Expected a supported academic grade use.")
    if not isinstance(item, EvidenceItem):
        raise TypeError("Expected an exact EvidenceItem.")
    if item.subject is None or item.subject.student_id != student_id:
        return NativeGradeCandidate("blocked", "individual_subject_required")
    if item.eligibility.status == "ineligible":
        return NativeGradeCandidate("blocked", "native_ineligible")
    if isinstance(item.value, NativeStateValue):
        return NativeGradeCandidate("blocked", "non_score_state")

    producer = item.provenance.work.module_id
    kind = item.result_kind
    target = item.target
    value = item.value

    if producer == "scoreform":
        if (
            kind == "attempt_points"
            and target.target_kind == "attempt"
            and target.target_id is not None
            and isinstance(value, NativePointValue)
        ):
            return NativeGradeCandidate("allowed", "candidate")
        if requested_use == "conventional_grade":
            return NativeGradeCandidate("blocked", "points_required")
        if (
            kind == "question_correctness"
            and target.target_kind == "question"
            and target.target_id is not None
            and target.parent_target is not None
            and target.parent_target.target_kind == "attempt"
            and target.parent_target.target_id is not None
            and isinstance(value, NativeScalarValue)
            and type(value.value) is bool
        ):
            return NativeGradeCandidate("allowed", "candidate")
        return NativeGradeCandidate("blocked", "native_shape_unsupported")

    if requested_use == "conventional_grade":
        return NativeGradeCandidate("blocked", "points_required")

    if producer == "quillan":
        if (
            isinstance(value, NativeScaledValue)
            and len(target.standard_ids) == 1
            and (
                (
                    kind == "standard_observation_rating"
                    and target.target_kind == "review_unit"
                    and target.target_id is not None
                    and target.parent_target is not None
                    and target.parent_target.target_kind == "submission"
                )
                or (
                    kind == "overall_standard_rating"
                    and target.target_kind == "standard"
                    and target.target_id == target.standard_ids[0]
                )
            )
        ):
            return NativeGradeCandidate("allowed", "candidate")
        return NativeGradeCandidate("blocked", "native_shape_unsupported")

    if producer == "concord":
        if (
            kind not in ("standard_backed_score", "local_score")
            or not isinstance(value, NativeScaledValue)
            or target.target_kind != "core_student"
            or target.target_id != student_id
        ):
            return NativeGradeCandidate("blocked", "native_shape_unsupported")
        states = tuple(
            reference.identifier
            for reference in item.provenance.native.references
            if reference.kind == "score_current_state"
        )
        if states != ("current",):
            if states == ("superseded",):
                return NativeGradeCandidate("blocked", "concord_score_not_current")
            return NativeGradeCandidate(
                "unresolved", "concord_currentness_unverified"
            )
        if kind == "local_score":
            return NativeGradeCandidate("unresolved", "local_alignment_required")
        if len(target.standard_ids) == 1:
            return NativeGradeCandidate("allowed", "candidate")
    return NativeGradeCandidate("blocked", "native_shape_unsupported")


def review_current_grade_use(
    requested_use: GradeUse, authority: CurrentGradeUseAuthority
) -> CurrentGradeUseReview:
    """Combine native restrictions and canonical effective-use observations.

    Consume a fresh loader result within the same review, not as permission
    to write or calculate later. Final consumers must still verify selected
    attempt, mapping, alignment, sibling/duplicate restrictions and currentness.
    Legacy generic policy v1 remains review-required pending qualification
    of a separate exact prior-use witness.
    """
    if requested_use not in ("standards_proficiency", "conventional_grade"):
        raise ValueError("Expected a supported academic grade use.")
    if not isinstance(authority, CurrentGradeUseAuthority):
        raise TypeError("Expected current grade-use authority.")
    item = authority.evidence
    basis = authority.basis
    if (
        item.item_id != basis.source.item_id
        or item.provenance.work != basis.source.work
        or item.provenance.publication_id != basis.source.publication_id
        or item.provenance.registration != basis.publication_registration
    ):
        native = NativeGradeCandidate("unresolved", "source_basis_mismatch")
    else:
        native = assess_native_grade_candidate(
            requested_use, item, authority.student_id
        )
    effective = resolve_effective_use(
        requested_use, replace(basis, native_use=native.observation)
    )
    return CurrentGradeUseReview(authority, native, effective)
