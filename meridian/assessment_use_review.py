"""#132-C1: prospective assessment-use review, with no academic action.

Compose the exact authorized #125 view and native inventory once. No per-row
workspace reload, policy activation, attempt selection, or Grade calculation.
This is a proposal surface; the canonical action boundary must re-read all
authorities and exact selected pointers before accepting any proposed change.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from pds_core.academic_work_registrations import AcademicWorkRegistration

from meridian.assessment_eligibility_review import (
    MAXIMUM_EVIDENCE_ITEMS,
    MAXIMUM_ROSTER_STUDENTS,
    AssessmentEligibilityItem,
    AssessmentEligibilityReview,
)
from meridian.effective_academic_use import (
    UsePolicyScope,
    prospective_use_scopes,
)
from meridian.evidence import EvidenceInventory
from meridian.grade_item_memberships import GradeItemMembershipDecision
from meridian.grade_items import GradeItemRevision, grade_item_revision_to_json_bytes
from meridian.native_grade_use import GradeUse, assess_native_grade_candidate

RowState: TypeAlias = Literal[
    "new_review_candidate",
    "previous_decision",
    "requires_review",
    "not_grade_evidence",
]
_GRADE_USES: tuple[GradeUse, ...] = (
    "standards_proficiency", "conventional_grade"
)
_INTENT_LABELS = {
    "formative": "Formative assessment",
    "summative": "Summative assessment",
    "diagnostic": "Diagnostic assessment",
    "practice": "Practice",
    "feedback_only": "Feedback only",
    "reporting_only": "Reporting only",
}
_SCOPE_LABELS = {
    "standards": "Standards proficiency only",
    "conventional": "Conventional Grades only",
    "both": "Standards proficiency and conventional Grades, where supported",
    "non_grade": "Do not count toward proficiency or Grades",
}
_PURPOSE_LABELS = {
    "standards_proficiency": "Standards proficiency",
    "conventional_grade": "Conventional Grades",
    "standards_and_conventional": "Standards proficiency and conventional Grades",
    "reporting_only": "Reporting only",
}


class AssessmentUseReviewError(ValueError):
    """The prospective assessment view could not be bound exactly."""


@dataclass(frozen=True, slots=True)
class AssessmentUseRow:
    item: AssessmentEligibilityItem = field(repr=False)
    state: RowState
    native_candidates: tuple[GradeUse, ...]


@dataclass(frozen=True, slots=True)
class AssessmentUseReview:
    eligibility_review: AssessmentEligibilityReview = field(repr=False)
    registration: AcademicWorkRegistration = field(repr=False)
    grade_item: GradeItemRevision = field(repr=False)
    membership: GradeItemMembershipDecision = field(repr=False)
    rows: tuple[AssessmentUseRow, ...] = field(repr=False)
    available_scopes: tuple[UsePolicyScope, ...]


@dataclass(frozen=True, slots=True)
class AssessmentUseScopePreview:
    scope: UsePolicyScope
    new_candidates: tuple[AssessmentUseRow, ...] = field(repr=False)
    previous_decisions: tuple[AssessmentUseRow, ...] = field(repr=False)
    requires_review: tuple[AssessmentUseRow, ...] = field(repr=False)
    not_candidates: tuple[AssessmentUseRow, ...] = field(repr=False)


def build_assessment_use_review(
    review: AssessmentEligibilityReview,
    inventory: EvidenceInventory,
    *,
    publication_registration: AcademicWorkRegistration,
    current_registration: AcademicWorkRegistration,
    grade_item: GradeItemRevision,
    membership: GradeItemMembershipDecision,
) -> AssessmentUseReview:
    """Pure composition of verified reader observations, never a grant.

    The caller must acquire the authorized current projection and #125
    roster review together, plus the selected current Grade Item/membership
    and registration from canonical readers. A later menu/action must
    revalidate them. Do not use catalog rows or user-entered IDs as authority.
    """
    if (
        not isinstance(review, AssessmentEligibilityReview)
        or not isinstance(inventory, EvidenceInventory)
        or not isinstance(publication_registration, AcademicWorkRegistration)
        or not isinstance(current_registration, AcademicWorkRegistration)
        or not isinstance(grade_item, GradeItemRevision)
        or not isinstance(membership, GradeItemMembershipDecision)
    ):
        raise AssessmentUseReviewError("The reviewed assessment is unavailable.")
    if (
        review.source_status != "current"
        or publication_registration != current_registration
        or current_registration.work != review.work
        or review.class_id != review.work.class_id
        or grade_item.class_id != review.class_id
        or grade_item.grade_item_id != review.grade_item_id
        or membership.class_id != review.class_id
        or membership.grade_item_id != review.grade_item_id
        or membership.grade_item_revision != grade_item.grade_item_revision
        or membership.grade_item_revision_sha256 != hashlib.sha256(
            grade_item_revision_to_json_bytes(grade_item)
        ).hexdigest()
        or membership.work_reference.work != review.work
        or membership.work_reference.registration_revision
        != current_registration.registration_revision
        or membership.membership_revision != review.membership_revision
        or membership.decision != "included"
        or review.membership_state != "included"
        or membership.academic_period is None
        or membership.academic_period.period.period_id != review.academic_period_id
        or membership.academic_period.calendar_revision
        != review.academic_period_calendar_revision
    ):
        raise AssessmentUseReviewError(
            "The published work or Grade Item changed. Review the assessment again."
        )
    scopes = prospective_use_scopes(current_registration, grade_item)
    if not scopes:
        raise AssessmentUseReviewError(
            "This work or Grade Item is no longer active. Review its setup."
        )
    if (
        len(review.students) > MAXIMUM_ROSTER_STUDENTS
        or len(inventory.items) > MAXIMUM_EVIDENCE_ITEMS
        or len(inventory.items) != review.projected_item_count
    ):
        raise AssessmentUseReviewError("Assessment review scope could not be verified.")
    native = {item.item_id: item for item in inventory.items}
    rows: list[AssessmentUseRow] = []
    seen: set[str] = set()

    def add(
        row: AssessmentEligibilityItem, *, within_scope: bool
    ) -> None:
        source = row.source
        item = native.get(source.item_id)
        if (
            item is None
            or source.item_id in seen
            or source.work != review.work
            or source.publication_id != review.publication_id
            or source.cache_key != review.cache_key
            or source.snapshot_digest != review.snapshot_digest
            or item.provenance.work != review.work
            or item.provenance.publication_id != review.publication_id
            or item.provenance.registration != publication_registration
            or (item.subject.student_id if item.subject else None) != row.student_id
            or item.result_kind != row.result_kind
            or item.target.target_kind != row.target_kind
            or item.target.target_id != row.target_id
        ):
            raise AssessmentUseReviewError(
                "Evidence changed during review. Refresh the published work."
            )
        seen.add(source.item_id)
        state: RowState
        candidates: tuple[GradeUse, ...] = ()
        if not within_scope or row.student_id is None:
            state = "requires_review"
        else:
            native_reviews = tuple(
                (use, assess_native_grade_candidate(use, item, row.student_id))
                for use in _GRADE_USES
            )
            candidates = tuple(
                use for use, result in native_reviews
                if result.observation == "allowed"
            )
            if row.selected_eligibility_revision is not None:
                # #125's disposition is not a verified use-specific policy.
                # Preserve every previous decision for explicit review.
                state = "previous_decision"
            elif (
                row.exceptions
                or not row.candidate_for_explicit_review
                or any(
                    result.observation == "unresolved" for _, result in native_reviews
                )
            ):
                state = "requires_review"
            elif not candidates:
                state = "not_grade_evidence"
            else:
                state = "new_review_candidate"
        rows.append(AssessmentUseRow(row, state, candidates))

    student_ids: set[str] = set()
    for student in review.students:
        if student.student_id in student_ids:
            raise AssessmentUseReviewError("The class roster changed during review.")
        student_ids.add(student.student_id)
        for row in student.items:
            if row.student_id != student.student_id:
                raise AssessmentUseReviewError("Student evidence identity changed.")
            add(row, within_scope=student.within_requested_authorization)
    for row in (*review.shared_items, *review.unmatched_items):
        add(row, within_scope=False)
    if seen != set(native):
        raise AssessmentUseReviewError("The reviewed evidence set is incomplete.")
    return AssessmentUseReview(
        review, publication_registration, grade_item, membership, tuple(rows), scopes
    )


def preview_assessment_use_scope(
    review: AssessmentUseReview, scope: UsePolicyScope
) -> AssessmentUseScopePreview:
    """No implicit selection: show exact rows available for later review."""
    if (
        not isinstance(review, AssessmentUseReview)
        or scope not in review.available_scopes
    ):
        raise AssessmentUseReviewError(
            "That use is not available for this assessment's purpose."
        )
    candidates: list[AssessmentUseRow] = []
    previous: list[AssessmentUseRow] = []
    exceptions: list[AssessmentUseRow] = []
    other: list[AssessmentUseRow] = []
    for row in review.rows:
        if row.state == "previous_decision":
            previous.append(row)
        elif row.state == "requires_review":
            exceptions.append(row)
        elif row.state == "new_review_candidate" and (
            scope in ("both", "non_grade")
            or (
                scope == "standards"
                and "standards_proficiency" in row.native_candidates
            )
            or (
                scope == "conventional"
                and "conventional_grade" in row.native_candidates
            )
        ):
            candidates.append(row)
        else:
            other.append(row)
    return AssessmentUseScopePreview(
        scope, tuple(candidates), tuple(previous), tuple(exceptions), tuple(other)
    )


def render_assessment_use_review(review: AssessmentUseReview) -> str:
    """Teacher-readable summary; no technical IDs or automatic actions."""
    if not isinstance(review, AssessmentUseReview):
        raise TypeError("Expected AssessmentUseReview.")
    source = review.eligibility_review
    prior = sum(row.state == "previous_decision" for row in review.rows)
    exceptions = sum(row.state == "requires_review" for row in review.rows)
    lines = [
        "Review Assessment Use",
        f"Class: {source.class_label or 'Current class'}",
        f"Assessment: {source.assessment_title or review.registration.title}",
        f"Source purpose: {_INTENT_LABELS[review.registration.academic_intent]}",
        f"Grade Item: {review.grade_item.title}",
        f"Grade Item purpose: {_PURPOSE_LABELS[review.grade_item.purpose]}",
        "",
        "Available choices for review (not saved decisions):",
    ]
    for scope in review.available_scopes:
        preview = preview_assessment_use_scope(review, scope)
        lines.append(
            f"- {_SCOPE_LABELS[scope]}: "
            f"{len(preview.new_candidates)} new evidence items to review"
        )
    lines.extend((
        "",
        f"Previously reviewed items: {prior}. Their saved decisions are unchanged.",
        f"Items needing separate review: {exceptions}. They are not selected here.",
        (
            f"Students without available evidence: "
            f"{source.coverage_unavailable_student_count}. No zero is assumed."
        ),
        "A candidate is not yet a grading contribution.",
        "No eligibility, proficiency or Grade has been changed.",
    ))
    if review.available_scopes == ("non_grade",):
        if review.registration.academic_intent not in ("formative", "summative"):
            lines.append("The source purpose does not permit grading this work.")
        else:
            lines.append("The Grade Item is for reporting, not grading.")
    return "\n".join(lines)
