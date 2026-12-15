"""#132-B: pure, use-specific interpretation of verified academic authority.

This restriction gate is not a permission grant, a canonical eligibility
resolver, or a grading calculation. Callers must independently load and verify
the exact source, current registration, operation/subject authorization,
native support, selected Grade Item/membership/eligibility and their current
pointers. The supplied observations are not authorization tokens. No I/O,
writes, schema migration, or automatic legacy admission takes place here.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Final, Literal, TypeAlias

from pds_core.academic_work_registrations import AcademicWorkRegistration

from meridian.evidence_eligibility import (
    EvidenceEligibilityDecision,
    EvidenceEligibilityPolicyReference,
    EvidenceSourceLifecycleState,
    EvidenceSourceReference,
)
from meridian.grade_item_memberships import (
    GradeItemMembershipDecision,
    grade_item_membership_decision_to_json_bytes,
)
from meridian.grade_items import GradeItemRevision, grade_item_revision_to_json_bytes

AcademicUse: TypeAlias = Literal[
    "review_evidence",
    "standards_proficiency",
    "conventional_grade",
    "descriptive_reporting",
    "instructional_planning",
]
UsePolicyScope: TypeAlias = Literal[
    "standards", "conventional", "both", "non_grade"
]
UseObservation: TypeAlias = Literal["allowed", "blocked", "unresolved"]
UseStatus: TypeAlias = Literal["permitted", "blocked", "review_required"]
UseReason: TypeAlias = Literal[
    "permitted",
    "authorization_denied",
    "authorization_unverified",
    "source_withdrawn",
    "source_not_current",
    "source_unverified",
    "registration_unverified",
    "registration_changed",
    "registration_inactive",
    "native_use_unsupported",
    "native_use_unverified",
    "source_intent_non_grade",
    "feedback_purpose_required",
    "reporting_only_not_planning",
    "descriptive_use_blocked",
    "descriptive_use_unverified",
    "grade_item_missing",
    "grade_item_inactive",
    "grade_item_purpose_mismatch",
    "membership_missing",
    "membership_excluded",
    "membership_basis_changed",
    "eligibility_missing",
    "eligibility_not_included",
    "eligibility_basis_changed",
    "eligibility_not_operative",
    "eligibility_actor_unverified",
    "legacy_policy_review_required",
    "policy_unknown",
    "policy_scope_exceeds_purpose",
    "policy_scope_disallows_use",
]

ACADEMIC_USES: Final[tuple[AcademicUse, ...]] = (
    "review_evidence",
    "standards_proficiency",
    "conventional_grade",
    "descriptive_reporting",
    "instructional_planning",
)
USE_POLICY_SCOPES: Final[tuple[UsePolicyScope, ...]] = (
    "standards",
    "conventional",
    "both",
    "non_grade",
)
_POLICY_REFERENCES: Final[
    tuple[tuple[UsePolicyScope, EvidenceEligibilityPolicyReference], ...]
] = (
    ("standards", EvidenceEligibilityPolicyReference("teacher_use_standards", "1")),
    (
        "conventional",
        EvidenceEligibilityPolicyReference("teacher_use_conventional", "1"),
    ),
    ("both", EvidenceEligibilityPolicyReference("teacher_use_both", "1")),
    ("non_grade", EvidenceEligibilityPolicyReference("teacher_use_non_grade", "1")),
)
_LEGACY: Final = EvidenceEligibilityPolicyReference(
    "teacher_local_eligibility", "1"
)
_GRADE_USES: Final = frozenset({"standards_proficiency", "conventional_grade"})


def policy_reference_for_scope(
    scope: UsePolicyScope,
) -> EvidenceEligibilityPolicyReference:
    """Return the existing #29 policy-reference shape for an explicit scope."""
    for candidate, reference in _POLICY_REFERENCES:
        if scope == candidate:
            return reference
    raise ValueError("Unknown academic use policy scope.")


def scope_for_policy_reference(
    reference: EvidenceEligibilityPolicyReference | None,
) -> UsePolicyScope | None:
    """Recognize only this closed registry's exact IDs and versions."""
    if not isinstance(reference, EvidenceEligibilityPolicyReference):
        return None
    for scope, candidate in _POLICY_REFERENCES:
        if reference == candidate:
            return scope
    return None


def _scope_uses(scope: UsePolicyScope) -> frozenset[str]:
    if scope == "standards":
        return frozenset({"standards_proficiency"})
    if scope == "conventional":
        return frozenset({"conventional_grade"})
    if scope == "both":
        return _GRADE_USES
    return frozenset()


def _purpose_uses(grade_item: GradeItemRevision) -> frozenset[str]:
    if grade_item.purpose == "standards_proficiency":
        return frozenset({"standards_proficiency"})
    if grade_item.purpose == "conventional_grade":
        return frozenset({"conventional_grade"})
    if grade_item.purpose == "standards_and_conventional":
        return _GRADE_USES
    return frozenset()


def prospective_use_scopes(
    registration: AcademicWorkRegistration, grade_item: GradeItemRevision
) -> tuple[UsePolicyScope, ...]:
    """Intent and purpose ceilings only, not permission to author or grade."""
    if (
        registration.lifecycle not in ("active", "closed")
        or grade_item.status != "active"
        or registration.work.class_id != grade_item.class_id
    ):
        return ()
    ceiling = _purpose_uses(grade_item)
    if registration.academic_intent not in ("formative", "summative"):
        return ("non_grade",)
    return tuple(
        scope for scope in USE_POLICY_SCOPES if _scope_uses(scope) <= ceiling
    )


@dataclass(frozen=True, slots=True)
class EffectiveUseBasis:
    """Caller-observed basis for ONE requested use, not portable authority.

    Both registration values must have been loaded against the exact source
    publication and current work. Authorization and native_use concern the
    specific operation, subject and requested use, not merely read permission.
    For reporting/planning, descriptive_use includes consumer restrictions
    (e.g. Report 9 restrictions and attempt admission). feedback_oriented
    means that the exact consumer purpose supports feedback-only evidence.

    Grade records are current, independently verified selections; the pure
    gate cross-checks their exact relationships. selected_operative comes from
    the existing #29 current resolver, not a UI choice. A missing value never
    grants grade permission. Historical inspection is a separate operation.
    """

    source: EvidenceSourceReference
    publication_registration: AcademicWorkRegistration | None
    current_registration: AcademicWorkRegistration | None
    source_state: EvidenceSourceLifecycleState | Literal["unverifiable"]
    authorization: UseObservation
    native_use: UseObservation
    descriptive_use: UseObservation
    feedback_oriented: bool
    grade_item: GradeItemRevision | None = None
    membership: GradeItemMembershipDecision | None = None
    eligibility: EvidenceEligibilityDecision | None = None
    selected_operative: bool = False


@dataclass(frozen=True, slots=True)
class EffectiveUseResult:
    """One restriction-gate outcome, not final academic contribution."""

    requested_use: AcademicUse
    status: UseStatus
    reason: UseReason
    policy_scope: UsePolicyScope | None = None

    @property
    def permitted(self) -> bool:
        return self.status == "permitted"


def resolve_effective_use(
    requested_use: AcademicUse, basis: EffectiveUseBasis
) -> EffectiveUseResult:
    """Resolve explicit use without changing canonical #29 status or storage."""
    if requested_use not in ACADEMIC_USES:
        raise ValueError("Unknown academic use.")
    if not isinstance(basis, EffectiveUseBasis):
        raise TypeError("Expected an observed EffectiveUseBasis.")

    def result(
        status: UseStatus, reason: UseReason, scope: UsePolicyScope | None = None
    ) -> EffectiveUseResult:
        return EffectiveUseResult(requested_use, status, reason, scope)

    # Authorization first: do not disclose reasons about protected source data.
    if basis.authorization == "blocked":
        return result("blocked", "authorization_denied")
    if basis.authorization != "allowed":
        return result("review_required", "authorization_unverified")
    if basis.source_state in ("withdrawn", "withdrawn_superseded"):
        return result("blocked", "source_withdrawn")
    if basis.source_state == "superseded":
        return result("review_required", "source_not_current")
    if basis.source_state != "current" or not isinstance(
        basis.source, EvidenceSourceReference
    ):
        return result("review_required", "source_unverified")

    published = basis.publication_registration
    current = basis.current_registration
    if not isinstance(published, AcademicWorkRegistration) or not isinstance(
        current, AcademicWorkRegistration
    ):
        return result("review_required", "registration_unverified")
    if published.work != basis.source.work or current != published:
        return result("review_required", "registration_changed")
    if current.lifecycle not in ("active", "closed"):
        return result("blocked", "registration_inactive")
    if basis.native_use == "blocked":
        return result("blocked", "native_use_unsupported")
    if basis.native_use != "allowed":
        return result("review_required", "native_use_unverified")

    if requested_use == "review_evidence":
        return result("permitted", "permitted")
    intent = published.academic_intent
    if requested_use in ("descriptive_reporting", "instructional_planning"):
        if intent == "feedback_only" and basis.feedback_oriented is not True:
            return result("blocked", "feedback_purpose_required")
        if intent == "reporting_only" and requested_use == "instructional_planning":
            return result("blocked", "reporting_only_not_planning")
        if basis.descriptive_use == "blocked":
            return result("blocked", "descriptive_use_blocked")
        if basis.descriptive_use != "allowed":
            return result("review_required", "descriptive_use_unverified")
        return result("permitted", "permitted")

    # For a new academic contribution, only compatible formative or summative
    # work can proceed. A later reviewed reclassification must arrive as a new
    # exact source basis, not as a flag that overrides this ceiling.
    if intent not in ("formative", "summative"):
        return result("blocked", "source_intent_non_grade")

    grade_item = basis.grade_item
    if not isinstance(grade_item, GradeItemRevision):
        return result("review_required", "grade_item_missing")
    if grade_item.status != "active":
        return result("blocked", "grade_item_inactive")
    ceiling = _purpose_uses(grade_item)
    if requested_use not in ceiling:
        return result("blocked", "grade_item_purpose_mismatch")

    membership = basis.membership
    if not isinstance(membership, GradeItemMembershipDecision):
        return result("review_required", "membership_missing")
    if (
        membership.class_id != basis.source.work.class_id
        or grade_item.class_id != membership.class_id
        or grade_item.grade_item_id != membership.grade_item_id
        or grade_item.grade_item_revision != membership.grade_item_revision
        or membership.grade_item_revision_sha256
        != hashlib.sha256(grade_item_revision_to_json_bytes(grade_item)).hexdigest()
        or membership.work_reference.work != basis.source.work
        or membership.work_reference.registration_revision
        != published.registration_revision
    ):
        return result("review_required", "membership_basis_changed")
    if membership.decision != "included":
        return result("blocked", "membership_excluded")

    eligibility = basis.eligibility
    if not isinstance(eligibility, EvidenceEligibilityDecision):
        return result("review_required", "eligibility_missing")
    if (
        eligibility.class_id != membership.class_id
        or eligibility.grade_item_id != membership.grade_item_id
        or eligibility.source != basis.source
        or eligibility.membership_revision != membership.membership_revision
        or eligibility.membership_revision_sha256
        != hashlib.sha256(
            grade_item_membership_decision_to_json_bytes(membership)
        ).hexdigest()
    ):
        return result("review_required", "eligibility_basis_changed")
    if eligibility.disposition == "pending":
        return result("review_required", "eligibility_not_included")
    if eligibility.disposition != "included":
        return result("blocked", "eligibility_not_included")
    if (
        basis.selected_operative is not True
        or eligibility.source_state.state != "current"
        or eligibility.source_state.head_publication_id != basis.source.publication_id
    ):
        return result("review_required", "eligibility_not_operative")
    # No automatic actor/policy inference. Future verified policy-based
    # authoring and legacy compatibility need separate canonical witnesses.
    if eligibility.actor.kind != "teacher":
        return result("review_required", "eligibility_actor_unverified")
    if eligibility.policy == _LEGACY:
        return result("review_required", "legacy_policy_review_required")
    scope = scope_for_policy_reference(eligibility.policy)
    if scope is None:
        return result("review_required", "policy_unknown")
    allowed = _scope_uses(scope)
    if not allowed.issubset(ceiling):
        return result("blocked", "policy_scope_exceeds_purpose", scope)
    if requested_use not in allowed:
        return result("blocked", "policy_scope_disallows_use", scope)
    return result("permitted", "permitted", scope)
