"""Class-first guided teacher evidence inbox menu for Issue #110."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO, TypeAlias

from pds_core.academic_catalog import (
    AcademicCatalogError,
    rebuild_academic_catalog,
)
from pds_core.menu_navigation import NavigationChoice, parse_navigation_choice
from pds_core.routing_models import ModuleWorkRef
from pds_core.workspace import WorkspaceRootError, resolve_workspace_root

from meridian.diagnostics import (
    DiagnosticsDependencies,
    DiagnosticsError,
    default_diagnostics_dependencies,
)
from meridian.guided_attempts import GuidedAttemptDependencies
from meridian.guided_eligibility import GuidedEligibilityDependencies
from meridian.guided_grade_items import GuidedGradeItemBridgeDependencies
from meridian.guided_proficiency import GuidedProficiencyDependencies
from meridian.guided_projection import (
    GuidedProjectionAuthorizationDeniedError,
    GuidedProjectionAuthorizationUnavailableError,
    GuidedProjectionCurrentUseBlockedError,
    GuidedProjectionError,
    GuidedProjectionResult,
    GuidedProjectionSelectionStaleError,
    default_guided_projection_dependencies,
    prepare_guided_evidence_projection,
)
from meridian.guided_standards import GuidedStandardsDependencies
from meridian.ingestion import CatalogDiscoveryError, PublicationIngestionError
from meridian.menu_teacher_assessment_discovery import (
    run_teacher_published_assessment_setup,
)
from meridian.menu_teacher_assessment_eligibility import run_assessment_eligibility_menu
from meridian.menu_teacher_attempts import run_guided_attempt_menu
from meridian.menu_teacher_corrections import run_assessment_corrections_menu
from meridian.menu_teacher_eligibility import run_guided_eligibility_menu
from meridian.menu_teacher_standards import run_guided_standard_menu
from meridian.menu_ui import (
    ClearFunction,
    InputFunction,
    clear_screen,
    pause_for_user,
    print_menu_header,
    print_standard_navigation,
    read_choice,
    write_lines,
)
from meridian.teacher_evidence_continuation import (
    TeacherEvidenceContinuation,
    resolve_teacher_evidence_continuation,
)
from meridian.teacher_evidence_inbox import (
    TeacherEvidenceClassGroup,
    TeacherEvidenceInbox,
    TeacherEvidenceInboxError,
    TeacherEvidenceInboxItem,
    load_teacher_evidence_inbox,
)
from meridian.teacher_evidence_review import (
    TeacherEvidenceReview,
    TeacherEvidenceReviewError,
    TeacherEvidenceReviewItem,
    TeacherEvidenceRosterUnavailableError,
    TeacherEvidenceStudentAmbiguityError,
    TeacherEvidenceStudentMissingError,
    project_teacher_evidence_review,
)
from meridian.teacher_session import TeacherSessionContext

WorkspaceResolver: TypeAlias = Callable[[], Path]
TeacherEvidenceInboxLoader: TypeAlias = Callable[
    [Path, DiagnosticsDependencies],
    TeacherEvidenceInbox,
]
GuidedProjectionPreparer: TypeAlias = Callable[
    [Path, ModuleWorkRef, str],
    GuidedProjectionResult,
]
TeacherEvidenceReviewLoader: TypeAlias = Callable[
    [Path, GuidedProjectionResult],
    TeacherEvidenceReview,
]
EligibilityHandler: TypeAlias = Callable[
    [
        Path,
        GuidedProjectionResult,
        TeacherEvidenceReviewItem,
        str,
        TeacherSessionContext,
        InputFunction,
        TextIO,
        ClearFunction,
    ],
    None,
]
AttemptHandler: TypeAlias = EligibilityHandler
StandardsHandler: TypeAlias = EligibilityHandler
AssessmentEligibilityHandler: TypeAlias = Callable[
    [
        Path,
        GuidedProjectionResult,
        TeacherEvidenceInboxItem,
        TeacherSessionContext,
        InputFunction,
        TextIO,
        ClearFunction,
    ],
    None,
]


AssessmentCorrectionsHandler: TypeAlias = AssessmentEligibilityHandler


class _RefreshEvidenceInbox(Exception):
    """Unwind nested guided screens to reload canonical discovery state."""


ContinuationResolver: TypeAlias = Callable[
    [
        Path,
        GuidedProjectionResult,
        TeacherEvidenceReviewItem,
        TeacherSessionContext,
    ],
    TeacherEvidenceContinuation,
]
CatalogRebuilder: TypeAlias = Callable[[Path], object]
PublishedAssessmentSetupHandler: TypeAlias = Callable[
    [
        Path,
        ModuleWorkRef,
        str,
        TeacherSessionContext,
        InputFunction,
        TextIO,
        ClearFunction,
    ],
    None,
]


def _reconcile_session_with_inbox(
    inbox: TeacherEvidenceInbox,
    session: TeacherSessionContext,
) -> None:
    """Clear only publication scope disproven by refreshed inbox evidence."""

    if session.active_class_id is None or session.active_work is None:
        return
    if session.active_publication_id is None:
        return

    group = next(
        (
            candidate
            for candidate in inbox.groups
            if candidate.class_id == session.active_class_id
        ),
        None,
    )
    if group is None:
        return

    work_items = tuple(item for item in group.items if item.work == session.active_work)
    if not work_items:
        return

    if not any(
        item.publication_id == session.active_publication_id for item in work_items
    ):
        session.clear_publication()


def _run_catalog_recovery(
    *,
    root: Path,
    error: CatalogDiscoveryError,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> bool:
    """Offer bounded recovery for Core's disposable publication index."""

    last_error: BaseException = error
    while True:
        clear_fn()
        print_menu_header(output, "Evidence List Needs Attention")
        write_lines(
            output,
            "Meridian could not refresh the available-work index.",
            "Canonical Publication Records remain authoritative.",
            "",
            "1. Rebuild the derived publication index",
            "R. Retry evidence list",
            "T. Technical details",
        )
        print_standard_navigation(output)

        choice = read_choice(input_fn)
        if choice.casefold() == "r":
            return True
        if choice.casefold() == "t":
            clear_fn()
            print_menu_header(output, "Technical Details")
            code = getattr(last_error, "code", type(last_error).__name__)
            write_lines(
                output,
                f"Error code: {code}",
                f"Details: {last_error}",
                "",
                "This view is read-only.",
            )
            pause_for_user(input_fn)
            continue
        if choice == "1":
            try:
                dependencies.catalog_rebuilder(root)
            except (AcademicCatalogError, OSError, ValueError) as rebuild_error:
                last_error = rebuild_error
                clear_fn()
                print_menu_header(output, "Publication Index Recovery Failed")
                write_lines(
                    output,
                    "Meridian could not rebuild the derived publication index.",
                    "Canonical Publication Records were not changed.",
                    "",
                    "Use T on the recovery screen for technical details.",
                )
                pause_for_user(input_fn)
                continue
            clear_fn()
            print_menu_header(output, "Publication Index Rebuilt")
            write_lines(
                output,
                "The derived publication index was rebuilt from canonical state.",
                "The evidence list will now be refreshed.",
            )
            pause_for_user(input_fn)
            return True

        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return False
        write_lines(output, "", "Please choose 1, R, T, B, M, or Q.")
        pause_for_user(input_fn)


@dataclass(frozen=True, slots=True)
class TeacherEvidenceInboxMenuDependencies:
    """Read-only dependencies for the guided Review New Evidence route."""

    workspace_resolver: WorkspaceResolver
    diagnostics: DiagnosticsDependencies
    inbox_loader: TeacherEvidenceInboxLoader
    projection_preparer: GuidedProjectionPreparer
    review_loader: TeacherEvidenceReviewLoader
    eligibility_handler: EligibilityHandler
    attempt_handler: AttemptHandler
    standards_handler: StandardsHandler
    continuation_resolver: ContinuationResolver | None = None
    catalog_rebuilder: CatalogRebuilder = rebuild_academic_catalog
    setup_published_assessment: PublishedAssessmentSetupHandler | None = None
    assessment_eligibility_handler: AssessmentEligibilityHandler | None = None
    assessment_corrections_handler: AssessmentCorrectionsHandler | None = None


def default_teacher_evidence_inbox_menu_dependencies(
    *,
    diagnostics: DiagnosticsDependencies | None = None,
) -> TeacherEvidenceInboxMenuDependencies:
    """Compose the normal read-only inbox discovery boundary."""

    active = diagnostics or default_diagnostics_dependencies()

    projection_dependencies = default_guided_projection_dependencies(diagnostics=active)

    def load(
        root: Path,
        active_diagnostics: DiagnosticsDependencies,
    ) -> TeacherEvidenceInbox:
        return load_teacher_evidence_inbox(root, active_diagnostics)

    def prepare(
        root: Path,
        work: ModuleWorkRef,
        publication_id: str,
    ) -> GuidedProjectionResult:
        return prepare_guided_evidence_projection(
            root,
            work,
            publication_id,
            dependencies=projection_dependencies,
        )

    def load_review(
        root: Path,
        prepared: GuidedProjectionResult,
    ) -> TeacherEvidenceReview:
        return project_teacher_evidence_review(root, prepared)

    eligibility_dependencies = GuidedEligibilityDependencies()
    grade_item_bridge_dependencies = GuidedGradeItemBridgeDependencies()

    def handle_eligibility(
        root: Path,
        prepared: GuidedProjectionResult,
        evidence: TeacherEvidenceReviewItem,
        subject_label: str,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_guided_eligibility_menu(
            workspace_root=root,
            prepared=prepared,
            evidence=evidence,
            subject_label=subject_label,
            session_context=session,
            dependencies=eligibility_dependencies,
            grade_item_bridge_dependencies=grade_item_bridge_dependencies,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
        )

    attempt_dependencies = GuidedAttemptDependencies()

    def handle_attempts(
        root: Path,
        prepared: GuidedProjectionResult,
        evidence: TeacherEvidenceReviewItem,
        subject_label: str,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_guided_attempt_menu(
            workspace_root=root,
            prepared=prepared,
            evidence=evidence,
            subject_label=subject_label,
            session_context=session,
            dependencies=attempt_dependencies,
            eligibility_dependencies=eligibility_dependencies,
            grade_item_bridge_dependencies=grade_item_bridge_dependencies,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
        )

    standards_dependencies = GuidedStandardsDependencies()
    proficiency_dependencies = GuidedProficiencyDependencies(diagnostics=active)

    def handle_standards(
        root: Path,
        prepared: GuidedProjectionResult,
        evidence: TeacherEvidenceReviewItem,
        subject_label: str,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_guided_standard_menu(
            workspace_root=root,
            prepared=prepared,
            evidence=evidence,
            subject_label=subject_label,
            session_context=session,
            dependencies=standards_dependencies,
            eligibility_dependencies=eligibility_dependencies,
            grade_item_bridge_dependencies=grade_item_bridge_dependencies,
            proficiency_dependencies=proficiency_dependencies,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
        )

    def resolve_continuation(
        root: Path,
        prepared: GuidedProjectionResult,
        evidence: TeacherEvidenceReviewItem,
        session: TeacherSessionContext,
    ) -> TeacherEvidenceContinuation:
        return resolve_teacher_evidence_continuation(
            root,
            prepared,
            evidence,
            session,
            eligibility_dependencies=eligibility_dependencies,
            attempt_dependencies=attempt_dependencies,
        )

    def setup_published(
        root: Path,
        work: ModuleWorkRef,
        publication_id: str,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_teacher_published_assessment_setup(
            root,
            work,
            publication_id,
            session,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
            assessment_bridge_dependencies=grade_item_bridge_dependencies,
        )

    def handle_assessment_eligibility(
        root: Path,
        prepared: GuidedProjectionResult,
        inbox_item: TeacherEvidenceInboxItem,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_assessment_eligibility_menu(
            workspace_root=root,
            prepared=prepared,
            class_label=inbox_item.class_label,
            assessment_title=inbox_item.work_title,
            session_context=session,
            dependencies=eligibility_dependencies,
            diagnostics=active,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
        )

    def handle_assessment_corrections(
        root: Path,
        prepared: GuidedProjectionResult,
        inbox_item: TeacherEvidenceInboxItem,
        session: TeacherSessionContext,
        input_fn: InputFunction,
        output: TextIO,
        clear_fn: ClearFunction,
    ) -> None:
        run_assessment_corrections_menu(
            workspace_root=root,
            prepared=prepared,
            class_label=inbox_item.class_label,
            assessment_title=inbox_item.work_title,
            session_context=session,
            dependencies=eligibility_dependencies,
            input_fn=input_fn,
            output=output,
            clear_fn=clear_fn,
        )

    return TeacherEvidenceInboxMenuDependencies(
        workspace_resolver=resolve_workspace_root,
        diagnostics=active,
        inbox_loader=load,
        projection_preparer=prepare,
        review_loader=load_review,
        eligibility_handler=handle_eligibility,
        attempt_handler=handle_attempts,
        standards_handler=handle_standards,
        continuation_resolver=resolve_continuation,
        setup_published_assessment=setup_published,
        assessment_eligibility_handler=handle_assessment_eligibility,
        assessment_corrections_handler=handle_assessment_corrections,
    )


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count} {word}"


def _group_counts(group: TeacherEvidenceClassGroup) -> tuple[int, int]:
    ready = sum(item.actionability == "ready" for item in group.items)
    blocked = len(group.items) - ready
    return ready, blocked


def _render_class_list(
    output: TextIO,
    inbox: TeacherEvidenceInbox,
    session: TeacherSessionContext,
) -> None:
    print_menu_header(output, "Review New Evidence")
    if not inbox.groups:
        write_lines(
            output,
            "No current academic evidence publications were found.",
            "Nothing needs review from the current publication index.",
            "",
            "R. Refresh evidence list",
        )
        print_standard_navigation(output)
        return

    if inbox.ready_count == 0:
        write_lines(
            output,
            "No evidence is ready to review yet.",
            "Blocked evidence remains visible with a reason.",
            "",
        )
    if any(
        item.status_code in {"access_not_configured", "access_not_granted"}
        for item in inbox.items
    ):
        write_lines(
            output,
            "To enable access, return to Main Menu (M) and select A.",
            "",
        )
    write_lines(output, "Choose a class.", "")
    for index, group in enumerate(inbox.groups, start=1):
        ready, blocked = _group_counts(group)
        selected = session.active_class_id == group.class_id
        suffix = " · Current class" if selected else ""
        print(f"{index}. {group.class_label}{suffix}", file=output)
        summary = [
            _plural(len(group.items), "evidence set"),
            f"{ready} ready",
        ]
        if blocked:
            summary.append(f"{blocked} needs attention")
        print(f"   {' · '.join(summary)}", file=output)
    write_lines(output, "", "R. Refresh evidence list")
    print_standard_navigation(output)


def _render_assignment_list(
    output: TextIO,
    group: TeacherEvidenceClassGroup,
    session: TeacherSessionContext,
    *,
    setup_available: bool = False,
) -> None:
    print_menu_header(output, "Review New Evidence")
    write_lines(
        output,
        f"Class: {group.class_label}",
        "Choose evidence to continue.",
        "",
    )
    for index, item in enumerate(group.items, start=1):
        selected = (
            session.active_work == item.work
            and session.active_publication_id == item.publication_id
        )
        suffix = " · Selected for this session" if selected else ""
        print(f"{index}. {item.work_title}", file=output)
        print(
            f"   {item.producer_label} · {item.status_label}{suffix}",
            file=output,
        )
    if setup_available:
        write_lines(
            output,
            "",
            "To set up a Grade Item without opening evidence, use S<number>.",
            "For example, S1 sets up the assessment numbered 1.",
        )
    write_lines(output, "", "R. Refresh evidence list")
    print_standard_navigation(output)


def _status_explanation(item: TeacherEvidenceInboxItem) -> tuple[str, ...]:
    explanations = {
        "refresh_needed": (
            "This evidence changed after the list was discovered.",
            "Return to the evidence list and refresh before using it.",
        ),
        "publication_unavailable": (
            "This evidence source is no longer available in canonical PDS state.",
            "Nothing was opened or changed.",
        ),
        "no_longer_current": (
            "This evidence source is no longer current.",
            "Use a current evidence source instead.",
        ),
        "reader_unavailable": (
            "Meridian does not currently have the required reader installed.",
            "This evidence remains visible, but it cannot be opened safely.",
        ),
        "reader_not_compatible": (
            "The installed reader is not compatible with this evidence.",
            "This evidence remains visible, but it cannot be opened safely.",
        ),
        "not_supported": (
            "Meridian does not support this evidence contract yet.",
            "This evidence remains visible, but it cannot be opened safely.",
        ),
        "compatibility_unavailable": (
            "Meridian could not verify reader compatibility safely.",
            "This evidence remains visible, but it cannot be opened.",
        ),
        "work_title_unavailable": (
            "The assignment name is unavailable from canonical PDS state.",
            "Meridian will not substitute an internal work identifier.",
        ),
        "access_not_configured": (
            "This evidence source is compatible, but access is not configured.",
            "Return to Main Menu (M), then select A. Set Up Evidence Access.",
            "No protected student evidence has been opened.",
        ),
        "access_not_granted": (
            "A configured policy does not grant whole-assignment review access.",
            "Return to Main Menu (M), then select A to review access scope.",
            "No protected student evidence has been opened.",
        ),
        "access_check_unavailable": (
            "Meridian could not verify access with the configured provider.",
            "Check the local authorization configuration before retrying.",
            "No protected student evidence has been opened.",
        ),
        "ambiguous_presentation": (
            "More than one current evidence source has the same visible class,",
            "assignment, and source. Meridian will not ask you to distinguish",
            "them by an internal Publication ID.",
        ),
    }
    return explanations.get(
        item.status_code,
        (
            "This evidence source is not ready for guided review.",
            "Nothing was opened or changed.",
        ),
    )


def _show_blocked_item(
    *,
    root: Path,
    item: TeacherEvidenceInboxItem,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    recoverable = item.status_code in {
        "refresh_needed",
        "publication_unavailable",
        "no_longer_current",
    }
    while True:
        clear_fn()
        print_menu_header(output, "Evidence Not Ready")
        write_lines(
            output,
            f"Class: {item.class_label}",
            f"Assignment: {item.work_title}",
            f"Source: {item.producer_label}",
            f"Status: {item.status_label}",
            "",
            *_status_explanation(item),
            "",
        )
        if recoverable:
            print("1. Rebuild the derived publication index", file=output)
        write_lines(
            output,
            "R. Refresh evidence list",
            "T. Technical details",
        )
        print_standard_navigation(output)

        choice = read_choice(input_fn)
        if choice.casefold() == "r":
            raise _RefreshEvidenceInbox
        if choice.casefold() == "t":
            clear_fn()
            print_menu_header(output, "Technical Details")
            write_lines(
                output,
                f"Publication ID: {item.publication_id}",
                f"Class ID: {item.work.class_id}",
                f"Work ID: {item.work.work_id}",
                f"Producer module: {item.work.module_id}",
                f"Canonical state: {item.canonical_state or 'unavailable'}",
                (f"Canonical error: {item.canonical_error_code or 'none'}"),
                (f"Drift fields: {', '.join(item.drift_fields) or 'none'}"),
                (f"Support reasons: {', '.join(item.support_reason_codes) or 'none'}"),
                "",
                "This view is read-only.",
            )
            pause_for_user(input_fn)
            continue
        if choice == "1" and recoverable:
            try:
                dependencies.catalog_rebuilder(root)
            except (AcademicCatalogError, OSError, ValueError):
                clear_fn()
                print_menu_header(output, "Publication Index Recovery Failed")
                write_lines(
                    output,
                    "Meridian could not rebuild the derived publication index.",
                    "Canonical publication records were not changed by this screen.",
                )
                pause_for_user(input_fn)
                continue
            clear_fn()
            print_menu_header(output, "Publication Index Rebuilt")
            write_lines(
                output,
                "The derived publication index was rebuilt from canonical state.",
                "The evidence list will now be refreshed.",
            )
            pause_for_user(input_fn)
            raise _RefreshEvidenceInbox

        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return
        upper = "1, " if recoverable else ""
        write_lines(
            output,
            "",
            f"Please choose {upper}R, T, B, M, or Q.",
        )
        pause_for_user(input_fn)


def _show_review_failure(
    *,
    item: TeacherEvidenceInboxItem,
    error: TeacherEvidenceReviewError,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    lines: tuple[str, ...]
    if isinstance(error, TeacherEvidenceRosterUnavailableError):
        lines = (
            "The class roster could not be loaded safely.",
            "Review the class roster before continuing.",
        )
    elif isinstance(error, TeacherEvidenceStudentMissingError):
        lines = (
            "Evidence references a student who is not in the current class roster.",
            "Review the class roster before continuing.",
        )
    elif isinstance(error, TeacherEvidenceStudentAmbiguityError):
        lines = (
            "Two roster students cannot be safely distinguished by name",
            "and available class context.",
            "Review the class roster before continuing.",
        )
    else:
        lines = (
            "The authorized evidence could not be presented safely.",
            "No evidence workflow state was changed.",
        )

    clear_fn()
    print_menu_header(output, "Evidence Review Unavailable")
    write_lines(
        output,
        f"Class: {item.class_label}",
        f"Assignment: {item.work_title}",
        f"Source: {item.producer_label}",
        "",
        *lines,
    )
    pause_for_user(input_fn)


def _render_review_summary(
    output: TextIO,
    item: TeacherEvidenceInboxItem,
    review: TeacherEvidenceReview,
    *,
    assessment_eligibility_available: bool = False,
    assessment_corrections_available: bool = False,
) -> tuple[str, ...]:
    print_menu_header(output, "Evidence Review")
    write_lines(
        output,
        f"Class: {item.class_label}",
        f"Assignment: {item.work_title}",
        f"Source: {item.producer_label}",
        "",
        f"Students represented: {review.student_count}",
        f"Evidence rows: {review.evidence_count}",
        f"Shared evidence rows: {review.shared_evidence_count}",
        "",
    )
    actions: list[str] = []
    if review.students:
        actions.append("students")
        print(f"{len(actions)}. Review students", file=output)
    if review.shared_items:
        actions.append("shared")
        print(f"{len(actions)}. Review shared evidence", file=output)
    if assessment_eligibility_available:
        actions.append("assessment_eligibility")
        print(f"{len(actions)}. Review assessment eligibility (batch)", file=output)
    if assessment_corrections_available:
        actions.append("assessment_corrections")
        print(f"{len(actions)}. Review Corrections & Attempts", file=output)
    if not actions:
        print("No evidence rows are available for review.", file=output)
    write_lines(output, "")
    print_standard_navigation(output)
    return tuple(actions)


def _render_item_row(
    output: TextIO,
    number: int,
    item: TeacherEvidenceReviewItem,
) -> None:
    print(f"{number}. {item.evidence_label}", file=output)
    print(
        f"   {item.value_label} · {item.result_kind_label}",
        file=output,
    )
    if item.standard_ids:
        print(
            "   Standards: " + ", ".join(item.standard_ids),
            file=output,
        )


def _show_review_item(
    *,
    root: Path,
    prepared: GuidedProjectionResult,
    item: TeacherEvidenceReviewItem,
    subject_label: str,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    while True:
        continuation = (
            None
            if dependencies.continuation_resolver is None
            else dependencies.continuation_resolver(
                root,
                prepared,
                item,
                session_context,
            )
        )

        clear_fn()
        print_menu_header(output, "Evidence Detail")
        write_lines(
            output,
            f"Student: {subject_label}",
            f"Evidence: {item.evidence_label}",
            f"Result: {item.value_label}",
            f"Type: {item.result_kind_label}",
        )
        if item.standard_ids:
            write_lines(
                output,
                "Standards:",
                *(f"  {standard}" for standard in item.standard_ids),
            )
        else:
            write_lines(output, "Standards: none declared")

        if continuation is not None:
            write_lines(
                output,
                "",
                "Recommended next step:",
                f"C. {continuation.label}",
                f"   {continuation.reason}",
                "",
                "Other available actions:",
            )
        else:
            write_lines(output, "", "Available next steps:")

        actions = ["eligibility"]
        print("1. Review eligibility", file=output)
        if item.student_id is not None:
            actions.append("attempts")
            print("2. Review attempts / reassessment", file=output)
            actions.append("standards")
            print("3. Review Standard association", file=output)
        write_lines(output, "", "R. Refresh current evidence state")
        print_standard_navigation(output)

        choice = read_choice(input_fn)
        if choice.casefold() == "r":
            raise _RefreshEvidenceInbox
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return

        if choice.casefold() == "c" and continuation is not None:
            action = continuation.action
            if action == "refresh":
                raise _RefreshEvidenceInbox
            if action == "finish":
                return
            if action == "eligibility":
                dependencies.eligibility_handler(
                    root,
                    prepared,
                    item,
                    subject_label,
                    session_context,
                    input_fn,
                    output,
                    clear_fn,
                )
                continue
            if action == "attempts":
                dependencies.attempt_handler(
                    root,
                    prepared,
                    item,
                    subject_label,
                    session_context,
                    input_fn,
                    output,
                    clear_fn,
                )
                continue
            dependencies.standards_handler(
                root,
                prepared,
                item,
                subject_label,
                session_context,
                input_fn,
                output,
                clear_fn,
            )
            continue

        if choice == "1":
            dependencies.eligibility_handler(
                root,
                prepared,
                item,
                subject_label,
                session_context,
                input_fn,
                output,
                clear_fn,
            )
            continue
        if choice == "2" and "attempts" in actions:
            dependencies.attempt_handler(
                root,
                prepared,
                item,
                subject_label,
                session_context,
                input_fn,
                output,
                clear_fn,
            )
            continue
        if choice == "3" and "standards" in actions:
            dependencies.standards_handler(
                root,
                prepared,
                item,
                subject_label,
                session_context,
                input_fn,
                output,
                clear_fn,
            )
            continue
        upper = len(actions)
        write_lines(
            output,
            "",
            f"Please choose C, 1-{upper}, R, B, M, or Q.",
        )
        pause_for_user(input_fn)


def _run_evidence_rows(
    *,
    root: Path,
    prepared: GuidedProjectionResult,
    rows: tuple[TeacherEvidenceReviewItem, ...],
    subject_label: str,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    while True:
        clear_fn()
        print_menu_header(output, "Evidence Review")
        write_lines(output, f"Student: {subject_label}", "")
        for index, row in enumerate(rows, start=1):
            _render_item_row(output, index, row)
        write_lines(output, "")
        print_standard_navigation(output)
        choice = read_choice(input_fn)
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return
        if choice.isdigit():
            selected = int(choice)
            if 1 <= selected <= len(rows):
                _show_review_item(
                    root=root,
                    prepared=prepared,
                    item=rows[selected - 1],
                    subject_label=subject_label,
                    dependencies=dependencies,
                    session_context=session_context,
                    input_fn=input_fn,
                    output=output,
                    clear_fn=clear_fn,
                )
                continue
        write_lines(
            output,
            "",
            f"Please choose 1-{len(rows)}, B, M, or Q.",
        )
        pause_for_user(input_fn)


def _run_student_review(
    *,
    root: Path,
    prepared: GuidedProjectionResult,
    review: TeacherEvidenceReview,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    while True:
        clear_fn()
        print_menu_header(output, "Students Represented")
        for index, student in enumerate(review.students, start=1):
            is_selected = session_context.active_student_id == student.student_id
            suffix = " · Current student" if is_selected else ""
            print(f"{index}. {student.display_label}{suffix}", file=output)
            print(
                f"   {_plural(len(student.items), 'evidence row')}",
                file=output,
            )
        write_lines(output, "")
        print_standard_navigation(output)
        choice = read_choice(input_fn)
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return
        if choice.isdigit():
            selected = int(choice)
            if 1 <= selected <= len(review.students):
                student = review.students[selected - 1]
                session_context.select_student(student.student_id)
                _run_evidence_rows(
                    root=root,
                    prepared=prepared,
                    rows=student.items,
                    subject_label=student.display_label,
                    dependencies=dependencies,
                    session_context=session_context,
                    input_fn=input_fn,
                    output=output,
                    clear_fn=clear_fn,
                )
                continue
        write_lines(
            output,
            "",
            f"Please choose 1-{len(review.students)}, B, M, or Q.",
        )
        pause_for_user(input_fn)


def _run_shared_review(
    *,
    root: Path,
    prepared: GuidedProjectionResult,
    review: TeacherEvidenceReview,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    session_context.clear_student()
    _run_evidence_rows(
        root=root,
        prepared=prepared,
        rows=review.shared_items,
        subject_label="Shared / nonstudent evidence",
        dependencies=dependencies,
        session_context=session_context,
        input_fn=input_fn,
        output=output,
        clear_fn=clear_fn,
    )


def _run_teacher_evidence_review(
    *,
    root: Path,
    prepared: GuidedProjectionResult,
    item: TeacherEvidenceInboxItem,
    review: TeacherEvidenceReview,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    while True:
        clear_fn()
        actions = _render_review_summary(
            output,
            item,
            review,
            assessment_eligibility_available=(
                dependencies.assessment_eligibility_handler is not None
            ),
            assessment_corrections_available=(
                dependencies.assessment_corrections_handler is not None
            ),
        )
        choice = read_choice(input_fn)
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return
        if choice.isdigit():
            selected = int(choice)
            if 1 <= selected <= len(actions):
                action = actions[selected - 1]
                if action == "students":
                    _run_student_review(
                        root=root,
                        prepared=prepared,
                        review=review,
                        dependencies=dependencies,
                        session_context=session_context,
                        input_fn=input_fn,
                        output=output,
                        clear_fn=clear_fn,
                    )
                elif action == "shared":
                    _run_shared_review(
                        root=root,
                        prepared=prepared,
                        review=review,
                        dependencies=dependencies,
                        session_context=session_context,
                        input_fn=input_fn,
                        output=output,
                        clear_fn=clear_fn,
                    )
                elif (
                    action == "assessment_eligibility"
                    and dependencies.assessment_eligibility_handler is not None
                ):
                    dependencies.assessment_eligibility_handler(
                        root,
                        prepared,
                        item,
                        session_context,
                        input_fn,
                        output,
                        clear_fn,
                    )
                elif (
                    action == "assessment_corrections"
                    and dependencies.assessment_corrections_handler is not None
                ):
                    dependencies.assessment_corrections_handler(
                        root,
                        prepared,
                        item,
                        session_context,
                        input_fn,
                        output,
                        clear_fn,
                    )
                continue
        if actions:
            message = f"Please choose 1-{len(actions)}, B, M, or Q."
        else:
            message = "Please choose B, M, or Q."
        write_lines(output, "", message)
        pause_for_user(input_fn)


def _show_projection_failure(
    *,
    item: TeacherEvidenceInboxItem,
    error: GuidedProjectionError,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    lines: tuple[str, ...]
    if isinstance(error, GuidedProjectionAuthorizationUnavailableError):
        lines = (
            "Evidence access is not configured for this Meridian process.",
            "Return to Main Menu (M), then select A. Set Up Evidence Access.",
            "No protected evidence was opened.",
        )
    elif isinstance(error, GuidedProjectionAuthorizationDeniedError):
        lines = (
            "Access to this evidence was denied by the configured policy.",
            "Return to Main Menu (M), then select A to review access scope.",
            "No protected evidence was opened.",
        )
    elif isinstance(error, GuidedProjectionSelectionStaleError):
        lines = (
            "This evidence selection is no longer current.",
            "Refresh the evidence list before continuing.",
        )
    elif isinstance(error, GuidedProjectionCurrentUseBlockedError):
        lines = (
            "The prepared evidence is no longer valid for current review.",
            "Refresh the evidence list before continuing.",
        )
    else:
        lines = (
            "This evidence could not be prepared safely.",
            "No evidence workflow state was changed.",
        )

    while True:
        clear_fn()
        print_menu_header(output, "Evidence Not Ready")
        write_lines(
            output,
            f"Class: {item.class_label}",
            f"Assignment: {item.work_title}",
            f"Source: {item.producer_label}",
            "",
            *lines,
            "",
            "R. Refresh evidence list",
            "T. Technical details",
        )
        print_standard_navigation(output)
        choice = read_choice(input_fn)
        if choice.casefold() == "r":
            raise _RefreshEvidenceInbox
        if choice.casefold() == "t":
            clear_fn()
            print_menu_header(output, "Technical Details")
            write_lines(
                output,
                f"Publication ID: {item.publication_id}",
                f"Error code: {error.code}",
                f"Details: {error}",
                "",
                "This view is read-only.",
            )
            pause_for_user(input_fn)
            continue
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return
        write_lines(output, "", "Please choose R, T, B, M, or Q.")
        pause_for_user(input_fn)


def _run_class_evidence_menu(
    *,
    root: Path,
    group: TeacherEvidenceClassGroup,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction,
    output: TextIO,
    clear_fn: ClearFunction,
) -> None:
    while True:
        clear_fn()
        _render_assignment_list(
            output,
            group,
            session_context,
            setup_available=dependencies.setup_published_assessment is not None,
        )
        choice = read_choice(input_fn)
        lowered = choice.casefold()
        if (
            dependencies.setup_published_assessment is not None
            and lowered.startswith("s")
            and 1 < len(lowered) <= 6
            and lowered[1:].isascii()
            and lowered[1:].isdigit()
        ):
            index = int(lowered[1:])
            if not 1 <= index <= len(group.items):
                write_lines(output, "No assessment matches that setup number.")
                pause_for_user(input_fn)
                continue
            item = group.items[index - 1]
            if item.status_code == "ambiguous_presentation":
                write_lines(
                    output,
                    "The assessment display is ambiguous; refresh before setup.",
                )
                pause_for_user(input_fn)
                continue
            dependencies.setup_published_assessment(
                root,
                item.work,
                item.publication_id,
                session_context,
                input_fn,
                output,
                clear_fn,
            )
            continue
        if lowered == "r":
            raise _RefreshEvidenceInbox
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return

        if choice.isdigit():
            selected_index = int(choice)
            if 1 <= selected_index <= len(group.items):
                item = group.items[selected_index - 1]
                if item.actionability == "blocked":
                    _show_blocked_item(
                        root=root,
                        item=item,
                        dependencies=dependencies,
                        input_fn=input_fn,
                        output=output,
                        clear_fn=clear_fn,
                    )
                    continue

                try:
                    prepared = dependencies.projection_preparer(
                        root,
                        item.work,
                        item.publication_id,
                    )
                except GuidedProjectionError as error:
                    _show_projection_failure(
                        item=item,
                        error=error,
                        input_fn=input_fn,
                        output=output,
                        clear_fn=clear_fn,
                    )
                    continue

                try:
                    review = dependencies.review_loader(root, prepared)
                except TeacherEvidenceReviewError as error:
                    _show_review_failure(
                        item=item,
                        error=error,
                        input_fn=input_fn,
                        output=output,
                        clear_fn=clear_fn,
                    )
                    continue

                session_context.select_work(item.work)
                session_context.select_publication(item.publication_id)
                _run_teacher_evidence_review(
                    root=root,
                    prepared=prepared,
                    item=item,
                    review=review,
                    dependencies=dependencies,
                    session_context=session_context,
                    input_fn=input_fn,
                    output=output,
                    clear_fn=clear_fn,
                )
                continue

        write_lines(
            output,
            "",
            f"Please choose 1-{len(group.items)}, R, B, M, or Q.",
        )
        pause_for_user(input_fn)


def run_teacher_evidence_inbox_menu(
    *,
    dependencies: TeacherEvidenceInboxMenuDependencies,
    session_context: TeacherSessionContext,
    input_fn: InputFunction = input,
    output: TextIO | None = None,
    clear_fn: ClearFunction = clear_screen,
) -> None:
    """Run class-first guided Review New Evidence navigation."""

    stream = sys.stdout if output is None else output
    while True:
        try:
            root = dependencies.workspace_resolver()
            inbox = dependencies.inbox_loader(root, dependencies.diagnostics)
        except WorkspaceRootError:
            clear_fn()
            print_menu_header(stream, "Review New Evidence")
            write_lines(
                stream,
                "The Paper Data Suite workspace could not be resolved.",
                "No evidence was opened or changed.",
            )
            pause_for_user(input_fn)
            return
        except CatalogDiscoveryError as error:
            root = dependencies.workspace_resolver()
            if _run_catalog_recovery(
                root=root,
                error=error,
                dependencies=dependencies,
                input_fn=input_fn,
                output=stream,
                clear_fn=clear_fn,
            ):
                continue
            return
        except (
            DiagnosticsError,
            PublicationIngestionError,
            TeacherEvidenceInboxError,
            ValueError,
        ) as error:
            clear_fn()
            print_menu_header(stream, "Review New Evidence")
            write_lines(
                stream,
                "Current evidence could not be listed safely.",
                "No evidence was opened or changed.",
                "",
                "T. Technical details",
            )
            print_standard_navigation(stream)
            choice = read_choice(input_fn)
            if choice.casefold() == "t":
                clear_fn()
                print_menu_header(stream, "Technical Details")
                write_lines(
                    stream,
                    f"Error type: {type(error).__name__}",
                    f"Details: {error}",
                    "",
                    "This view is read-only.",
                )
                pause_for_user(input_fn)
            return

        _reconcile_session_with_inbox(inbox, session_context)

        clear_fn()
        _render_class_list(stream, inbox, session_context)
        choice = read_choice(input_fn)
        if choice.casefold() == "r":
            continue
        navigation = parse_navigation_choice(choice)
        if navigation is NavigationChoice.BACK or choice == "":
            return

        if choice.isdigit():
            selected_index = int(choice)
            if 1 <= selected_index <= len(inbox.groups):
                group = inbox.groups[selected_index - 1]
                session_context.select_class(group.class_id)
                try:
                    _run_class_evidence_menu(
                        root=root,
                        group=group,
                        dependencies=dependencies,
                        session_context=session_context,
                        input_fn=input_fn,
                        output=stream,
                        clear_fn=clear_fn,
                    )
                except _RefreshEvidenceInbox:
                    continue
                continue

        if inbox.groups:
            message = f"Please choose 1-{len(inbox.groups)}, R, B, M, or Q."
        else:
            message = "Please choose R, B, M, or Q."
        write_lines(stream, "", message)
        pause_for_user(input_fn)


__all__ = (
    "TeacherEvidenceInboxMenuDependencies",
    "default_teacher_evidence_inbox_menu_dependencies",
    "run_teacher_evidence_inbox_menu",
)
