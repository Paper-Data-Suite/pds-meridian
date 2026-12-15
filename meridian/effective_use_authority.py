"""#132-B2A: read-only binding of exact current grade-use authority.

This loader deliberately does not grant academic use. It supplies canonical
observations to the B1 restriction gate, with native use still unresolved.
Consumer-specific native admission and write/current-use revalidation follow
in later slices. No new cache, pointer, policy file, or academic record.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pds_core.academic_period_storage import (
    AcademicPeriodCalendarStorageError,
    get_current_academic_period_calendar_revision,
)
from pds_core.academic_periods import AcademicPeriodRef
from pds_core.identifiers import IdentifierValidationError, validate_identifier

from meridian.effective_academic_use import EffectiveUseBasis
from meridian.evidence import EvidenceItem
from meridian.evidence_eligibility import EvidenceSourceReference
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityStorageError,
    resolve_current_evidence_eligibility,
    validate_authorized_evidence_source,
)
from meridian.grade_item_membership_storage import (
    GradeItemMembershipStorageError,
    load_current_grade_item_membership_decision,
    validate_grade_item_membership_dependencies,
)
from meridian.grade_item_storage import (
    GradeItemStorageError,
    load_current_grade_item_revision,
)
from meridian.ingestion import (
    AuthorizationOperation,
    PublicationAuthorizationDecision,
    PublicationAuthorizationError,
    PublicationAuthorizationRequest,
    PublicationIngestionError,
    load_canonical_publication_context,
)
from meridian.projection_cache import (
    AuthorizedProjectionSnapshot,
    ProjectionCacheAuthorizationDeniedError,
    ProjectionCacheError,
    load_authorized_projection_snapshot,
)

if TYPE_CHECKING:
    from meridian.diagnostics import DiagnosticsDependencies

REVIEW_ACCESS_PURPOSE: Final[str] = "review_evidence"


class GradeUseAuthorityError(RuntimeError):
    """Current use cannot be safely observed; not an academic exclusion."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class CurrentGradeUseAuthority:
    """One freshly observed exact basis; never a reusable access token."""

    basis: EffectiveUseBasis = field(repr=False)
    evidence: EvidenceItem = field(repr=False)
    authorized: AuthorizedProjectionSnapshot = field(repr=False)
    student_id: str
    grade_item_id: str
    period: AcademicPeriodRef
    calendar_revision: int


def load_current_grade_use_authority(
    workspace_root: str | Path,
    source: EvidenceSourceReference,
    grade_item_id: str,
    student_id: str,
    period: AcademicPeriodRef,
    *,
    requested_student_ids: tuple[str, ...],
    diagnostics: DiagnosticsDependencies,
) -> CurrentGradeUseAuthority:
    """Read exact source and selected records, then check for observed drift.

    The existing review grant controls access to the exact cached evidence.
    It does not authorize grading. Academic permission must subsequently
    satisfy the use-specific #29 policy, purpose, native consumer semantics
    and all existing calculation dependencies. The caller must supply fresh
    deployment diagnostics and the actual cache scope; a student-restricted
    cache must never be broadened into whole-assignment access.

    This is a read-only observation, not a cross-store lock. A consequential
    action must reload its authority and use the existing exact CAS/receipt
    boundary. Do not keep this object as permission for a later task.
    """
    if not isinstance(source, EvidenceSourceReference) or not isinstance(
        period, AcademicPeriodRef
    ):
        raise GradeUseAuthorityError(
            "invalid_scope", "Select the exact work and period."
        )
    try:
        validate_identifier(grade_item_id)
        validate_identifier(student_id)
        if not isinstance(requested_student_ids, tuple):
            raise ValueError("Expected exact tuple scope.")
        for value in requested_student_ids:
            validate_identifier(value)
        if requested_student_ids != tuple(sorted(set(requested_student_ids))):
            raise ValueError("Expected canonical student scope.")
    except (IdentifierValidationError, ValueError) as error:
        raise GradeUseAuthorityError(
            "invalid_scope", "Select a valid student and Grade Item."
        ) from error
    if requested_student_ids and student_id not in requested_student_ids:
        raise GradeUseAuthorityError(
            "outside_student_scope", "This student is outside the reviewed scope."
        )
    authorizer = diagnostics.authorizer
    producers = diagnostics.producer_registry
    if authorizer is None or producers is None:
        raise GradeUseAuthorityError(
            "access_unavailable", "Evidence access could not be verified."
        )
    root = Path(workspace_root)
    try:
        authorized = load_authorized_projection_snapshot(
            root,
            source.publication_id,
            source.cache_key,
            authorizer=authorizer,
            authorization_purpose_id=REVIEW_ACCESS_PURPOSE,
            requested_student_ids=requested_student_ids,
            producer_registry=producers,
            adapter_registry=diagnostics.adapter_registry,
            distribution_version_resolver=diagnostics.distribution_version_resolver,
        )
    except ProjectionCacheAuthorizationDeniedError as error:
        raise GradeUseAuthorityError(
            "access_denied", "Access to this evidence is not permitted."
        ) from error
    except (
        ProjectionCacheError, PublicationIngestionError, OSError, ValueError
    ) as error:
        raise GradeUseAuthorityError(
            "source_unverified", "Review the current published work again."
        ) from error

    # No Grade Item, membership, or eligibility read before verified access.
    if (
        not authorized.cache_read_authorization.allowed
        or not authorized.current_projection_authorization.allowed
    ):
        raise GradeUseAuthorityError(
            "access_denied", "Access to this evidence is not permitted."
        )
    context = authorized.current_context
    snapshot_scope = authorized.stored.snapshot.authorization
    if (
        snapshot_scope.purpose_id != REVIEW_ACCESS_PURPOSE
        or snapshot_scope.requested_student_ids != requested_student_ids
        or context.publication.work != source.work
        or context.publication.publication_id != source.publication_id
        or context.canonical_state != "current_selectable"
        or not authorized.assessment.reusable_for_current_use
    ):
        raise GradeUseAuthorityError(
            "source_changed", "Published work changed. Review the current work again."
        )
    try:
        item = validate_authorized_evidence_source(source, authorized)
    except (EvidenceEligibilityStorageError, ValueError) as error:
        raise GradeUseAuthorityError(
            "source_unverified", "The exact reviewed evidence could not be verified."
        ) from error
    if item.subject is None or item.subject.student_id != student_id:
        raise GradeUseAuthorityError(
            "student_mismatch",
            "This evidence is not an individual result for the student.",
        )
    if (
        context.referenced_registration is None
        or context.referenced_registration != item.provenance.registration
        or context.current_registration != context.referenced_registration
    ):
        raise GradeUseAuthorityError(
            "registration_changed",
            "The source purpose or registration changed. Review the current work.",
        )

    class_id = source.work.class_id
    try:
        calendar_revision = get_current_academic_period_calendar_revision(
            root, period.school_year
        )
        if calendar_revision is None:
            raise GradeUseAuthorityError(
                "period_unverified", "Select a current academic period."
            )
        grade_item = load_current_grade_item_revision(root, class_id, grade_item_id)
        membership = load_current_grade_item_membership_decision(
            root, class_id, grade_item_id, source.work
        )
        if membership is not None and membership.decision.decision == "included":
            decision = membership.decision
            dependencies = validate_grade_item_membership_dependencies(root, decision)
            assignment = decision.academic_period
            if (
                grade_item is None
                or dependencies.grade_item != grade_item
                or dependencies.registration != context.referenced_registration
                or assignment is None
                or assignment.period != period
                or assignment.calendar_revision != calendar_revision
            ):
                raise GradeUseAuthorityError(
                    "membership_changed",
                    "Review the Grade Item and its assignment to this period.",
                )
        eligibility = (
            resolve_current_evidence_eligibility(
                root, class_id, grade_item_id, source, authorized_snapshot=authorized
            )
            if grade_item is not None and membership is not None
            else None
        )

        # Re-observe exact pointers and the existing access grant at the end.
        # This detects observed drift; later apply/use still requires CAS.
        final_context = load_canonical_publication_context(
            root, source.publication_id
        )
        if final_context != context:
            raise GradeUseAuthorityError(
                "source_changed", "Published work changed during review. Refresh it."
            )
        operations: tuple[
            tuple[AuthorizationOperation, PublicationAuthorizationDecision], ...
        ] = (
            ("read_projection_cache", authorized.cache_read_authorization),
            ("project_evidence", authorized.current_projection_authorization),
        )
        for operation, observed in operations:
            request = PublicationAuthorizationRequest(
                publication=final_context.publication,
                referenced_registration=final_context.referenced_registration,
                withdrawal=final_context.withdrawal,
                canonical_state=final_context.canonical_state,
                operation=operation,
                purpose_id=REVIEW_ACCESS_PURPOSE,
                requested_student_ids=requested_student_ids,
            )
            fresh = authorizer.authorize(request)
            if not fresh.allowed or fresh != observed:
                raise GradeUseAuthorityError(
                    "access_changed", "Evidence access changed. Review it again."
                )
        if (
            load_current_grade_item_revision(root, class_id, grade_item_id)
            != grade_item
            or load_current_grade_item_membership_decision(
                root, class_id, grade_item_id, source.work
            )
            != membership
            or get_current_academic_period_calendar_revision(root, period.school_year)
            != calendar_revision
        ):
            raise GradeUseAuthorityError(
                "membership_changed",
                "The Grade Item or academic period changed. Review it again.",
            )
        if eligibility is not None and resolve_current_evidence_eligibility(
            root, class_id, grade_item_id, source, authorized_snapshot=authorized
        ) != eligibility:
            raise GradeUseAuthorityError(
                "eligibility_changed",
                "The evidence-use decision changed. Review it again.",
            )
    except GradeUseAuthorityError:
        raise
    except (
        AcademicPeriodCalendarStorageError,
        GradeItemStorageError,
        GradeItemMembershipStorageError,
        EvidenceEligibilityStorageError,
        PublicationAuthorizationError,
        PublicationIngestionError,
        OSError,
        ValueError,
    ) as error:
        raise GradeUseAuthorityError(
            "authority_unverified", "Current academic decisions could not be verified."
        ) from error

    selected = eligibility.selected if eligibility is not None else None
    basis = EffectiveUseBasis(
        source=source,
        publication_registration=context.referenced_registration,
        current_registration=context.current_registration,
        source_state="current",
        authorization="allowed",
        # Existing review access is NOT academic-use permission. A later
        # consumer must establish native admission for its requested use.
        native_use="unresolved",
        descriptive_use="unresolved",
        feedback_oriented=False,
        grade_item=grade_item.revision if grade_item is not None else None,
        membership=membership.decision if membership is not None else None,
        eligibility=selected.decision if selected is not None else None,
        selected_operative=(
            eligibility.status == "included" and eligibility.operative_included
            if eligibility is not None
            else False
        ),
    )
    return CurrentGradeUseAuthority(
        basis, item, authorized, student_id, grade_item_id, period, calendar_revision
    )
