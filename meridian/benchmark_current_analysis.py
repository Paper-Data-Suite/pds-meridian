"""Report 9: live, authorized assessment analysis without a ReportingSnapshot.

Boundaries: exact current Grade Item memberships and Core publication catalog;
no SIS changes, inferred attempt selection, or manufactured proficiency. Producer
manifests are read only after a teacher_reporting authorization decision. This
path does not persist a projection cache or alter a student's academic state.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from pds_core.academic_catalog import PublicationCatalogQuery
from pds_core.academic_periods import AcademicPeriodRef
from pds_core.classes import load_class_roster
from pds_core.routing_models import ModuleWorkRef

from meridian.benchmark_analysis import (
    BenchmarkItemObservation,
    BenchmarkNativeObservationFamily,
    BenchmarkNativeScoreFamily,
    BenchmarkQuestionCoverage,
    BenchmarkResultStatus,
    BenchmarkScoreOmission,
    BenchmarkStandardObservation,
    BenchmarkStudentResult,
    compose_benchmark_analysis,
)
from meridian.benchmark_attempt_resolution import BenchmarkAttemptResolver
from meridian.benchmark_native_observations import (
    build_native_observation_families,
    is_current_native_evidence,
)
from meridian.diagnostics import DiagnosticsDependencies
from meridian.evidence import (
    EvidenceInventory,
    EvidenceItem,
    NativePointValue,
    NativeScaledValue,
    NativeStateValue,
)
from meridian.grade_item_membership_storage import (
    list_selected_included_grade_item_memberships,
)
from meridian.grade_item_storage import load_current_grade_item_revision
from meridian.ingestion import (
    PreparedPublicationInvocation,
    PublicationDiscoveryRequest,
    discover_publication_candidates,
    prepare_publication_invocation,
)
from meridian.proficiency_mapping import ProficiencyScaleReference
from meridian.proficiency_mapping_storage import (
    StoredProficiencyScale,
    list_proficiency_scale_ids,
    load_current_proficiency_scale,
    load_proficiency_scale_revision,
)
from meridian.standards_proficiency_storage import (
    load_current_standard_proficiency_result,
)
from meridian.teacher_report import (
    TeacherReportPreview,
    TeacherReportSourceReference,
)

ItemObserver = Callable[
    [dict[str, tuple[EvidenceItem, ...]]], tuple[BenchmarkItemObservation, ...]
]


class CurrentBenchmarkUnavailableError(RuntimeError):
    """Current assessment data could not safely support the selected report."""

    code = "benchmark.current_unavailable"


@dataclass(frozen=True, slots=True)
class BenchmarkPopulationReview:
    """Transient authorized review, not a verified enrollment history."""

    basis_sha256: str
    roster_count: int
    matched_count: int
    unmatched_student_ids: tuple[str, ...]


class BenchmarkPopulationReviewRequired(CurrentBenchmarkUnavailableError):
    """The current-roster population needs explicit review."""

    def __init__(self, review: BenchmarkPopulationReview) -> None:
        super().__init__(
            "Published evidence names a student absent from the Core roster."
        )
        self.review = review


def _population_digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _native_result(item: EvidenceItem) -> bool:
    if item.result_kind == "attempt_points":
        return isinstance(item.value, NativePointValue)
    return (
        is_current_native_evidence(item)
        and item.result_kind
        in {
            "overall_standard_rating",
            "standard_observation_rating",
            "standard_backed_score",
            "local_score",
        }
        and isinstance(item.value, NativeScaledValue)
    )


def _student_results(
    students: tuple[tuple[str, str], ...],
    observed: dict[str, tuple[EvidenceItem, ...]],
    selected_levels: dict[str, set[str]],
    *,
    operative: dict[str, tuple[EvidenceItem, ...]] | None = None,
    comparable_native_scores: bool = True,
) -> tuple[BenchmarkStudentResult, ...]:
    results: list[BenchmarkStudentResult] = []
    for student_id, name in students:
        evidence = observed.get(student_id, ())
        scored = any(_native_result(item) for item in evidence)
        unresolved = any(
            isinstance(item.value, NativeStateValue)
            and item.value.code in {"invalid", "unresolved", "ambiguous"}
            for item in evidence
        )
        missing = any(
            isinstance(item.value, NativeStateValue)
            and item.value.code in {"missing", "missing_result"}
            for item in evidence
        )
        status: BenchmarkResultStatus
        if not evidence:
            status = "not_assessed"
        elif scored:
            status = "valid"
        elif unresolved:
            status = "invalid_unresolved"
        elif missing:
            status = "missing_result"
        else:
            status = "insufficient_evidence"
        native_evidence = (
            operative.get(student_id, ()) if operative is not None else evidence
        )
        attempts = tuple(
            f"{item.value.earned}/{item.value.possible}"
            for item in native_evidence
            if item.result_kind == "attempt_points"
            and isinstance(item.value, NativePointValue)
        )
        # Participation remains observational; scores require one admitted total.
        native_score = (
            attempts[0] if comparable_native_scores and len(attempts) == 1 else None
        )
        levels = selected_levels.get(student_id, set())
        proficiency = next(iter(levels)) if len(levels) == 1 else None
        results.append(
            BenchmarkStudentResult(
                student_id=student_id,
                student_name=name,
                expected=True,
                tested=bool(evidence),
                result_status=status,
                native_score=native_score if status == "valid" else None,
                selected_proficiency=(proficiency if status == "valid" else None),
            )
        )
    return tuple(results)


@dataclass(frozen=True, slots=True)
class BenchmarkPublicationAdmission:
    items: dict[str, tuple[EvidenceItem, ...]]
    basis_sha256: str
    dispositions: tuple[tuple[str, str], ...]


def _admit_publication(
    root: Path,
    grade_item_id: str,
    prepared: PreparedPublicationInvocation,
    inventory: EvidenceInventory,
    diagnostics: DiagnosticsDependencies,
    roster_ids: set[str],
) -> BenchmarkPublicationAdmission:
    # Population review precedes this call. Never resolve former-student state.
    student_ids = sorted(
        {
            item.subject.student_id
            for item in inventory.items
            if item.subject is not None and item.subject.student_id in roster_ids
        }
    )
    resolver = BenchmarkAttemptResolver(
        root, grade_item_id, prepared, inventory, diagnostics
    )
    admitted: dict[str, tuple[EvidenceItem, ...]] = {}
    witnesses: list[tuple[str, str]] = []
    dispositions: list[tuple[str, str]] = []
    for student_id in student_ids:
        result = resolver.admit(student_id)
        admitted[student_id] = result.items
        witnesses.append((student_id, result.basis_sha256))
        dispositions.append((student_id, result.reason))
    return BenchmarkPublicationAdmission(
        admitted,
        _population_digest((resolver.publication_basis_sha256, witnesses)),
        tuple(dispositions),
    )


def _score_omission_reasons(
    students: tuple[BenchmarkStudentResult, ...],
    observed: dict[str, tuple[EvidenceItem, ...]],
    dispositions: dict[str, set[str]],
    *,
    represented_ids: set[str],
) -> tuple[BenchmarkScoreOmission, ...]:
    """Assign each unrepresented observed-valid student exactly one reason."""
    counts: Counter[str] = Counter()
    for student in students:
        if student.result_status != "valid" or student.student_id in represented_ids:
            continue
        reasons = dispositions.get(student.student_id, set())
        evidence = observed.get(student.student_id, ())
        if not any(item.result_kind == "attempt_points" for item in evidence):
            reason = "No native attempt total (other native result type)"
        elif "multiple_observed_attempts" in reasons:
            reason = "Unresolved multiple attempts"
        elif "explicit_none" in reasons:
            reason = "Teacher selected no attempt"
        elif "native_evidence_restricted" in reasons:
            reason = "Restricted native evidence"
        elif "verified_reassessment_requires_report_semantics" in reasons:
            reason = "Multiple contributing performances"
        elif "review_authorization_unavailable" in reasons:
            reason = "Review access unavailable"
        elif "review_snapshot_unavailable" in reasons:
            reason = "Reviewed evidence unavailable"
        elif reasons & {
            "review_snapshot_stale",
            "candidate_set_stale",
            "membership_stale",
            "eligibility_stale",
            "policy_stale",
            "attempt_selection_stale",
        }:
            reason = "Earlier review no longer matches current evidence"
        elif "unsupported_attempt_shape" in reasons:
            reason = "Unsupported attempt evidence"
        elif "no_decision" in reasons:
            reason = "Outstanding review decision"
        else:
            reason = "Unverified or unsupported attempt authority"
        counts[reason] += 1
    return tuple(
        BenchmarkScoreOmission(reason, count)
        for reason, count in sorted(counts.items())
    )


def _complete_question_coverage(
    observed: dict[str, tuple[EvidenceItem, ...]],
    items: tuple[BenchmarkItemObservation, ...],
) -> tuple[BenchmarkQuestionCoverage, ...]:
    """Use the observed question census, not just the admitted response rows."""
    tested: dict[ModuleWorkRef, set[str]] = {}
    questions: dict[tuple[ModuleWorkRef, str], set[str]] = {}
    for student_id, evidence in observed.items():
        for item in evidence:
            work = item.provenance.work
            tested.setdefault(work, set()).add(student_id)
            if item.target.target_kind == "question" and item.target.target_id:
                key = (work, item.target.target_id)
                questions.setdefault(key, set()).add(student_id)
    rows = {item.item_id: item for item in items}
    result: list[BenchmarkQuestionCoverage] = []
    for (work, question_id), subjects in sorted(
        questions.items(),
        key=lambda value: (
            value[0][0].module_id,
            value[0][0].work_id,
            value[0][1],
        ),
    ):
        display = f"{work.work_id} / {question_id}"
        observation = rows.get(display, BenchmarkItemObservation(display, 0, 0))
        count = len(subjects)
        represented = (
            observation.valid_response_count
            + observation.blank_responses
            + observation.ambiguous_responses
        )
        work_tested = len(tested[work])
        result.append(
            BenchmarkQuestionCoverage(
                observation,
                count,
                work_tested,
                count - represented,
                work_tested - count,
            )
        )
    return tuple(result)


def _native_point_families(
    label: str,
    observed: dict[str, tuple[EvidenceItem, ...]],
    admitted: dict[str, tuple[EvidenceItem, ...]],
) -> tuple[tuple[BenchmarkNativeScoreFamily, ...], set[str]]:
    """Group exact possible-point values within one authorized publication."""
    populations: dict[str, set[str]] = {}
    frequencies: dict[str, Counter[str]] = {}
    represented: set[str] = set()
    for student_id, evidence in observed.items():
        for item in evidence:
            if item.result_kind == "attempt_points" and isinstance(
                item.value, NativePointValue
            ):
                possible = str(item.value.possible)
                populations.setdefault(possible, set()).add(student_id)
    for student_id, evidence in admitted.items():
        totals = tuple(
            item.value
            for item in evidence
            if item.result_kind == "attempt_points"
            and isinstance(item.value, NativePointValue)
        )
        if len(totals) != 1:
            continue
        total = totals[0]
        possible = str(total.possible)
        if student_id not in populations.get(possible, set()):
            raise CurrentBenchmarkUnavailableError(
                "Admitted native total has no matching observed family."
            )
        score = f"{total.earned}/{total.possible}"
        frequencies.setdefault(possible, Counter())[score] += 1
        represented.add(student_id)
    families = tuple(
        BenchmarkNativeScoreFamily(
            f"{label} / {possible} possible points",
            len(subjects),
            tuple(sorted(frequencies.get(possible, Counter()).items())),
        )
        for possible, subjects in sorted(populations.items())
    )
    return families, represented


def _publication_observations(
    inventory: EvidenceInventory, roster_ids: set[str]
) -> dict[str, tuple[EvidenceItem, ...]]:
    grouped: dict[str, list[EvidenceItem]] = {}
    for item in inventory.items:
        if item.subject is not None and item.subject.student_id in roster_ids:
            grouped.setdefault(item.subject.student_id, []).append(item)
    return {key: tuple(values) for key, values in grouped.items()}


def build_current_benchmark_analysis(
    workspace_root: str | Path,
    *,
    class_id: str,
    grade_item_id: str,
    target_period: AcademicPeriodRef,
    calendar_revision: int,
    generated_at: datetime,
    diagnostics: DiagnosticsDependencies | None,
    item_observer: ItemObserver,
    population_review_sha256: str | None = None,
) -> TeacherReportPreview:
    """Build a read-only report from current academic authorities, no checkpoint.

    Membership, current publication, runtime reader contract, and publication
    authorization must all hold. An absent current publication yields no observed
    result rather than a fabricated zero. This function makes no cache writes.
    """
    if (
        diagnostics is None
        or diagnostics.authorizer is None
        or diagnostics.producer_registry_state != "available"
        or diagnostics.producer_registry is None
    ):
        raise CurrentBenchmarkUnavailableError(
            "Set up evidence access before generating this benchmark report."
        )
    root = Path(workspace_root).resolve(strict=True)
    grade_item = load_current_grade_item_revision(root, class_id, grade_item_id)
    if grade_item is None or grade_item.revision.status != "active":
        raise CurrentBenchmarkUnavailableError(
            "This assessment is no longer an active Grade Item."
        )
    memberships = tuple(
        membership
        for membership in list_selected_included_grade_item_memberships(
            root, class_id, grade_item_id
        )
        if membership.decision.academic_period is not None
        and membership.decision.academic_period.period == target_period
        and membership.decision.academic_period.calendar_revision == calendar_revision
    )
    if not memberships:
        raise CurrentBenchmarkUnavailableError(
            "Include a published assessment in this Grade Item and marking "
            "period before generating Report 9. A ReportingSnapshot is not needed."
        )
    roster = load_class_roster(root, class_id)
    named_students = tuple(
        (row.student_id, f"{row.first_name} {row.last_name}")
        for row in sorted(roster.students, key=lambda row: row.student_id)
    )
    roster_ids = {student_id for student_id, _ in named_students}
    sources: list[TeacherReportSourceReference] = [
        TeacherReportSourceReference(
            "grade_item_revision",
            f"{grade_item_id}:{grade_item.revision.grade_item_revision}",
            grade_item.revision_sha256,
        )
    ]
    by_student: dict[str, dict[str, EvidenceItem]] = {}
    seen_items: dict[str, EvidenceItem] = {}
    publications: list[tuple[PreparedPublicationInvocation, EvidenceInventory]] = []
    for membership in memberships:
        work = membership.decision.work_reference.work
        sources.append(
            TeacherReportSourceReference(
                "grade_item_membership",
                f"{grade_item_id}:{work.module_id}:{work.work_id}"
                f":{membership.decision.membership_revision}",
                membership.decision_sha256,
            )
        )
        candidates = discover_publication_candidates(
            root,
            PublicationDiscoveryRequest(
                PublicationCatalogQuery(
                    class_id=class_id,
                    module_id=work.module_id,
                    work_id=work.work_id,
                    publication_kind="academic_result_set",
                    state="current",
                    limit=256,
                )
            ),
        ).candidates
        if len(candidates) > 256:
            raise CurrentBenchmarkUnavailableError(
                "Too many current publications; narrow the assessment first."
            )
        for candidate in candidates:
            if candidate.catalog_publication.work != work:
                raise CurrentBenchmarkUnavailableError(
                    "The current publication no longer matches the selected work."
                )
            prepared = prepare_publication_invocation(
                root,
                candidate,
                producer_registry=diagnostics.producer_registry,
                adapter_registry=diagnostics.adapter_registry,
                authorizer=diagnostics.authorizer,
                authorization_purpose_id="teacher_reporting",
                requested_student_ids=(),
                distribution_version_resolver=(
                    diagnostics.distribution_version_resolver
                ),
            )
            referenced = prepared.canonical_context.referenced_registration
            if (
                referenced is None
                or referenced.registration_revision
                != membership.decision.work_reference.registration_revision
            ):
                raise CurrentBenchmarkUnavailableError(
                    "The assessment membership references an older work revision. "
                    "Review its membership before running Report 9."
                )
            published = prepared.canonical_context.publication
            sources.append(
                TeacherReportSourceReference(
                    "publication",
                    published.publication_id,
                    published.manifest_digest,
                )
            )
            inventory = diagnostics.adapter_registry.invoke(
                prepared.projection_request,
                diagnostics.distribution_version_resolver,
                producer_profile=prepared.producer_profile,
            )
            publications.append((prepared, inventory))
            for item in inventory.items:
                previous = seen_items.get(item.item_id)
                if previous is not None and previous != item:
                    raise CurrentBenchmarkUnavailableError(
                        "Conflicting published evidence identities were observed."
                    )
                seen_items[item.item_id] = item
                subject = item.subject
                if subject is not None:
                    per_student = by_student.setdefault(subject.student_id, {})
                    per_student[item.item_id] = item
    unmatched = tuple(sorted(by_student.keys() - roster_ids))
    matched = len(by_student.keys() & roster_ids)
    # Bind the exact population and display names, not unrelated optional fields.
    roster_digest = _population_digest(named_students)
    sources.append(
        TeacherReportSourceReference("current_roster", class_id, roster_digest)
    )
    sources.append(
        TeacherReportSourceReference(
            "benchmark_reporting_scope",
            grade_item_id,
            _population_digest(
                (
                    str(root),
                    class_id,
                    target_period.school_year,
                    target_period.period_id,
                    calendar_revision,
                    grade_item_id,
                    roster_digest,
                )
            ),
        )
    )
    review = BenchmarkPopulationReview(
        _population_digest(
            (
                str(root),
                class_id,
                target_period.school_year,
                target_period.period_id,
                calendar_revision,
                grade_item_id,
                roster_digest,
                sorted(
                    (ref.source_kind, ref.source_id, ref.source_sha256)
                    for ref in sources
                ),
                unmatched,
            )
        ),
        len(roster_ids),
        matched,
        unmatched,
    )
    if population_review_sha256 is not None:
        if not unmatched or population_review_sha256 != review.basis_sha256:
            raise CurrentBenchmarkUnavailableError(
                "The reviewed assessment population changed. Review it again."
            )
    elif unmatched:
        raise BenchmarkPopulationReviewRequired(review)
    if unmatched:
        sources.append(
            TeacherReportSourceReference(
                "benchmark_population_review", grade_item_id, review.basis_sha256
            )
        )
    observed = {
        student_id: tuple(items[key] for key in sorted(items))
        for student_id, items in by_student.items()
        if student_id in roster_ids
    }
    operative_by_student: dict[str, dict[str, EvidenceItem]] = {}
    dispositions: dict[str, set[str]] = {}
    point_families: list[BenchmarkNativeScoreFamily] = []
    native_observation_families: list[BenchmarkNativeObservationFamily] = []
    represented_ids: set[str] = set()
    question_batches: list[tuple[str, tuple[BenchmarkQuestionCoverage, ...]]] = []
    for publication_index, (prepared, inventory) in enumerate(publications, start=1):
        publication_id = prepared.canonical_context.publication.publication_id
        admission = _admit_publication(
            root, grade_item_id, prepared, inventory, diagnostics, roster_ids
        )
        sources.append(
            TeacherReportSourceReference(
                "benchmark_operative_evidence", publication_id, admission.basis_sha256
            )
        )
        for student_id, reason in admission.dispositions:
            dispositions.setdefault(student_id, set()).add(reason)
        for student_id, items in admission.items.items():
            per_student = operative_by_student.setdefault(student_id, {})
            for item in items:
                per_student[item.item_id] = item
        publication_observed = _publication_observations(inventory, roster_ids)
        if not inventory.items:
            continue
        work = inventory.items[0].provenance.work
        label = f"{work.module_id} / {work.work_id} (source {publication_index})"
        families, family_students = _native_point_families(
            label, publication_observed, admission.items
        )
        point_families.extend(families)
        native_observation_families.extend(
            build_native_observation_families(
                label, inventory.items, admission.items, roster_ids
            )
        )
        represented_ids.update(family_students)
        if any(
            evidence_item.target.target_kind == "question"
            for evidence in publication_observed.values()
            for evidence_item in evidence
        ):
            observations = item_observer(admission.items)
            batch = _complete_question_coverage(publication_observed, observations)
            question_batches.append((label, batch))
    operative = {
        student_id: tuple(items[key] for key in sorted(items))
        for student_id, items in operative_by_student.items()
    }
    mixed_native_scores = len(point_families) > 1
    mixed_questions = len(question_batches) > 1
    statistics_notice = (
        "Native results shown separately by source and possible points; "
        "students may appear in multiple families."
        if mixed_native_scores or mixed_questions
        else None
    )
    coverage = tuple(
        replace(
            row,
            observation=replace(
                row.observation, item_id=f"{label} / {row.observation.item_id}"
            ),
        )
        if mixed_questions
        else row
        for label, batch in question_batches
        for row in batch
    )
    question_items = tuple(row.observation for row in coverage)
    standards = tuple(
        sorted(
            {
                standard_id
                for items in operative.values()
                for item in items
                for standard_id in item.target.standard_ids
            }
        )
    )
    level_by_student: dict[str, set[str]] = {}
    scale_refs: set[ProficiencyScaleReference] = set()
    standard_observations: list[BenchmarkStandardObservation] = []
    for standard_id in standards:
        assessed = {
            student_id
            for student_id, items in operative.items()
            if any(standard_id in item.target.standard_ids for item in items)
        }
        counts: dict[str, int] = {}
        calculated_count = 0
        for student_id in roster_ids:
            result = load_current_standard_proficiency_result(
                root, class_id, grade_item_id, student_id, standard_id
            )
            if result is None:
                continue
            scale_refs.add(result.snapshot.target_scale)
            sources.append(
                TeacherReportSourceReference(
                    "standard_proficiency_result",
                    f"{grade_item_id}:{student_id}:{standard_id}:"
                    f"{result.snapshot.result_revision}",
                    result.result_sha256,
                )
            )
            outcome = result.snapshot.outcome
            if outcome.status == "calculated" and outcome.proficiency_level_id:
                level = outcome.proficiency_level_id
                level_by_student.setdefault(student_id, set()).add(level)
                if student_id in assessed:
                    counts[level] = counts.get(level, 0) + 1
                    calculated_count += 1
        summary = (
            "; ".join(f"{level}={count}" for level, count in sorted(counts.items()))
            or "No selected proficiency results"
        )
        standard_observations.append(
            BenchmarkStandardObservation(
                standard_id=standard_id,
                assessed_students=len(assessed),
                valid_results=calculated_count,
                native_summary=summary,
            )
        )
    if len(scale_refs) > 1:
        raise CurrentBenchmarkUnavailableError(
            "The selected Grade Item uses different proficiency scales. "
            "Reconcile the scales before generating this report."
        )
    scale: StoredProficiencyScale | None
    if scale_refs:
        scale_ref = next(iter(scale_refs))
        scale = load_proficiency_scale_revision(
            root, class_id, scale_ref.scale_id, scale_ref.scale_revision
        )
        if scale.scale_sha256 != scale_ref.scale_sha256:
            raise CurrentBenchmarkUnavailableError(
                "The configured proficiency-scale revision changed."
            )
    else:
        available = tuple(
            existing
            for scale_id in list_proficiency_scale_ids(root, class_id)
            if (existing := load_current_proficiency_scale(root, class_id, scale_id))
            is not None
        )
        # Without selected proficiency results there is no authoritative
        # scale to reconcile. Native observations remain usable. Never choose
        # among multiple scales or invent proficiency from native scores.
        scale = available[0] if len(available) == 1 else None
    levels: tuple[str, ...] | None = None
    if scale is not None:
        sources.append(
            TeacherReportSourceReference(
                "proficiency_scale",
                f"{scale.scale.scale_id}:{scale.scale.scale_revision}",
                scale.scale_sha256,
            )
        )
        levels = tuple(level.level_id for level in scale.scale.levels)
    students = _student_results(
        named_students,
        observed,
        level_by_student,
        operative=operative,
        comparable_native_scores=not mixed_native_scores,
    )
    omissions = _score_omission_reasons(
        students, observed, dispositions, represented_ids=represented_ids
    )
    return compose_benchmark_analysis(
        class_id=class_id,
        target_period=target_period,
        calendar_revision=calendar_revision,
        assessment_id=grade_item_id,
        assessment_title=grade_item.revision.title,
        proficiency_levels=levels,
        students=students,
        standards=tuple(standard_observations),
        items=question_items,
        source_references=tuple(sources),
        generated_at=generated_at,
        excluded_student_count=len(unmatched),
        operative_native_statistics=True,
        native_statistics_notice=statistics_notice,
        score_omissions=omissions,
        native_score_families=tuple(point_families) if mixed_native_scores else (),
        represented_native_students=len(represented_ids),
        native_observation_families=tuple(native_observation_families),
        question_coverage=coverage,
    )


__all__ = (
    "BenchmarkPopulationReview",
    "BenchmarkPopulationReviewRequired",
    "CurrentBenchmarkUnavailableError",
    "build_current_benchmark_analysis",
)
