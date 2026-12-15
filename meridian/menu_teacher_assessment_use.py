"""#132 C2: read-only assessment-use menu and fresh authority observation.

This route never invokes academic authoring, execution, recovery or Grade
calculation. Returning from it discards the old selection context. The
canonical apply path will be qualified separately in Slice D.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TextIO

from pds_core.academic_period_storage import (
    get_current_academic_period_calendar_revision,
)
from pds_core.menu_navigation import NavigationChoice, parse_navigation_choice

from meridian.assessment_eligibility_review import (
    project_assessment_eligibility_review,
)
from meridian.assessment_use_review import (
    AssessmentUseReview,
    AssessmentUseReviewError,
    build_assessment_use_review,
    preview_assessment_use_scope,
    render_assessment_use_review,
)
from meridian.diagnostics import DiagnosticsDependencies
from meridian.effective_academic_use import UsePolicyScope
from meridian.effective_use_authority import REVIEW_ACCESS_PURPOSE
from meridian.grade_item_membership_storage import (
    load_current_grade_item_membership_decision,
    validate_grade_item_membership_dependencies,
)
from meridian.grade_item_storage import load_current_grade_item_revision
from meridian.guided_projection import GuidedProjectionResult
from meridian.ingestion import load_canonical_publication_context
from meridian.menu_ui import (
    ClearFunction,
    InputFunction,
    print_menu_header,
    print_standard_navigation,
    read_choice,
    write_lines,
)
from meridian.projection_cache import load_authorized_projection_snapshot

_SCOPE_LABELS: dict[UsePolicyScope, str] = {
    "standards": "Standards proficiency only",
    "conventional": "Conventional Grades only",
    "both": "Standards and conventional Grades, where supported",
    "non_grade": "Do not count toward proficiency or Grades",
}


def load_assessment_use_review(
    workspace_root: Path,
    prepared: GuidedProjectionResult,
    grade_item_id: str,
    *,
    class_label: str,
    assessment_title: str,
    diagnostics: DiagnosticsDependencies,
) -> AssessmentUseReview:
    """Reload one exact authorized inventory and selected academic setup.

    The initial menu's discovery state is not permission. Reuse the existing
    review purpose and exact student scope, including a restricted scope.
    No cache generation or per-row authorization loop. This observation is
    not atomic or a permission token for a later academic action.
    """
    carried = prepared.authorized
    if (
        diagnostics.authorizer is None
        or diagnostics.producer_registry is None
        or prepared.purpose_id != REVIEW_ACCESS_PURPOSE
    ):
        raise AssessmentUseReviewError("Evidence access could not be verified.")
    publication = carried.current_context.publication
    authorized = load_authorized_projection_snapshot(
        workspace_root,
        publication.publication_id,
        carried.stored.cache_key,
        authorizer=diagnostics.authorizer,
        authorization_purpose_id=REVIEW_ACCESS_PURPOSE,
        requested_student_ids=prepared.requested_student_ids,
        producer_registry=diagnostics.producer_registry,
        adapter_registry=diagnostics.adapter_registry,
        distribution_version_resolver=diagnostics.distribution_version_resolver,
    )
    context = authorized.current_context
    scope = authorized.stored.snapshot.authorization
    if (
        not authorized.cache_read_authorization.allowed
        or not authorized.current_projection_authorization.allowed
        or scope.purpose_id != REVIEW_ACCESS_PURPOSE
        or scope.requested_student_ids != prepared.requested_student_ids
        or authorized.stored.cache_key != carried.stored.cache_key
        or authorized.stored.snapshot_digest != carried.stored.snapshot_digest
        or context.publication != publication
        or context.canonical_state != "current_selectable"
        or not authorized.assessment.reusable_for_current_use
        or context.referenced_registration is None
        or context.current_registration != context.referenced_registration
    ):
        raise AssessmentUseReviewError(
            "Published work or access changed. Reopen the current assessment."
        )
    work = publication.work
    grade = load_current_grade_item_revision(
        workspace_root, work.class_id, grade_item_id
    )
    membership = load_current_grade_item_membership_decision(
        workspace_root, work.class_id, grade_item_id, work
    )
    if (
        grade is None
        or membership is None
        or membership.decision.decision != "included"
        or membership.decision.academic_period is None
    ):
        raise AssessmentUseReviewError(
            "Review the assessment's Grade Item and academic period first."
        )
    assignment = membership.decision.academic_period
    dependencies = validate_grade_item_membership_dependencies(
        workspace_root, membership.decision
    )
    if (
        dependencies.grade_item != grade
        or dependencies.registration != context.referenced_registration
        or get_current_academic_period_calendar_revision(
            workspace_root, assignment.period.school_year
        ) != assignment.calendar_revision
    ):
        raise AssessmentUseReviewError(
            "The Grade Item or academic period changed. Review its setup."
        )
    review = project_assessment_eligibility_review(
        workspace_root,
        grade_item_id=grade_item_id,
        prepared=replace(prepared, authorized=authorized),
        class_label=class_label,
        assessment_title=assessment_title,
    )
    result = build_assessment_use_review(
        review,
        authorized.stored.snapshot.inventory,
        publication_registration=context.referenced_registration,
        current_registration=context.referenced_registration,
        grade_item=grade.revision,
        membership=membership.decision,
    )
    if (
        load_canonical_publication_context(workspace_root, publication.publication_id)
        != context
        or load_current_grade_item_revision(
            workspace_root, work.class_id, grade_item_id
        ) != grade
        or load_current_grade_item_membership_decision(
            workspace_root, work.class_id, grade_item_id, work
        ) != membership
        or get_current_academic_period_calendar_revision(
            workspace_root, assignment.period.school_year
        ) != assignment.calendar_revision
    ):
        raise AssessmentUseReviewError(
            "Academic setup changed during review. Reopen the assessment."
        )
    return result


def run_assessment_use_preview(
    review: AssessmentUseReview,
    *,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    """Read-only numbered scope exploration; B/M/Q retain Core meanings."""
    while True:
        clear_fn()
        print_menu_header(output, "Review Assessment Use")
        write_lines(output, render_assessment_use_review(review), "")
        write_lines(
            output,
            "Existing decisions have not been checked for their exact grading use.",
            "Choose a use to preview, not to save a decision.",
        )
        for number, scope in enumerate(review.available_scopes, 1):
            write_lines(output, f"{number}. {_SCOPE_LABELS[scope]}")
        print_standard_navigation(output)
        raw = read_choice(input_fn)
        if not raw or parse_navigation_choice(raw) is NavigationChoice.BACK:
            return
        choices = {
            str(number): scope
            for number, scope in enumerate(review.available_scopes, 1)
        }
        selected = choices.get(raw)
        if selected is None:
            write_lines(output, "Choose a listed number, B, M, or Q.")
            raw = read_choice(input_fn, "Enter to review choices again: ")
            if parse_navigation_choice(raw) is NavigationChoice.BACK:
                return
            continue

        preview = preview_assessment_use_scope(review, selected)
        clear_fn()
        print_menu_header(output, "Preview Assessment Use")
        write_lines(
            output,
            f"Proposed use: {_SCOPE_LABELS[selected]}",
            f"New evidence items to review: {len(preview.new_candidates)}",
            f"Previous decisions kept: {len(preview.previous_decisions)}",
            f"Items needing separate review: {len(preview.requires_review)}",
            f"Other items outside this proposal: {len(preview.not_candidates)}",
        )
        if selected == "both":
            write_lines(
                output,
                "Each item can count only for the uses its evidence supports.",
            )
        if selected == "non_grade":
            write_lines(
                output,
                "This preview does not remove any existing inclusion or Grade.",
            )
        write_lines(
            output,
            "",
            "Preview only. Nothing is selected or saved.",
            "No proficiency, Grade or previous report is recalculated.",
        )
        print_standard_navigation(output)
        while True:
            raw = read_choice(input_fn, "B or Enter to return: ")
            if not raw or parse_navigation_choice(raw) is NavigationChoice.BACK:
                break
            write_lines(output, "Choose B, M, or Q. This preview cannot save changes.")


def open_assessment_use_review(
    workspace_root: Path,
    prepared: GuidedProjectionResult,
    grade_item_id: str,
    *,
    class_label: str,
    assessment_title: str,
    diagnostics: DiagnosticsDependencies,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    """Existing assessment menu entry; fail closed with teacher guidance."""
    try:
        review = load_assessment_use_review(
            workspace_root, prepared, grade_item_id,
            class_label=class_label,
            assessment_title=assessment_title,
            diagnostics=diagnostics,
        )
    except Exception:
        # Do not expose private identities, paths or internal exception text.
        clear_fn()
        print_menu_header(output, "Assessment Use — Review Unavailable")
        write_lines(
            output,
            "The published work, its access, or Grade Item could not be verified.",
            "Reopen the current assessment and check its Grade Item setup.",
            "No eligibility or Grade was changed.",
        )
        print_standard_navigation(output)
        parse_navigation_choice(read_choice(input_fn, "Enter or B to return: "))
        return
    run_assessment_use_preview(
        review, input_fn=input_fn, output=output, clear_fn=clear_fn
    )
