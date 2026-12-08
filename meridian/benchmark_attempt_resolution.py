"""Read-only Report 9 attempt authority; no statistical admission policy.

One instance belongs to one freshly authorized publication in one report
build. Related items are descriptive candidates, NOT a grant of academic
eligibility or permission to aggregate child facts.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypeAlias

from pds_core.classes import load_class_roster

from meridian.adapters import validate_projected_inventory
from meridian.attempt_selection import (
    AttemptNativeIdentity,
    AttemptObservationReference,
    AttemptProjectionReference,
    AttemptTargetReference,
)
from meridian.attempt_selection_storage import (
    AttemptSelectionStorageError,
    load_current_attempt_selection_decision,
    resolve_current_attempt_selection,
)
from meridian.benchmark_native_observations import is_current_native_evidence
from meridian.diagnostics import DiagnosticsDependencies
from meridian.evidence import EvidenceInventory, EvidenceItem, NativePointValue
from meridian.evidence_eligibility_storage import (
    StoredEvidenceEligibilityDecision,
    list_current_evidence_eligibility_for_items,
    resolve_current_evidence_eligibility,
)
from meridian.evidence_serialization import evidence_inventory_to_dict
from meridian.grade_item_membership_storage import (
    load_current_grade_item_membership_decision,
)
from meridian.ingestion import (
    PreparedPublicationInvocation,
    load_canonical_publication_context,
)
from meridian.projection_cache import (
    AuthorizedProjectionSnapshot,
    ProjectionAuthorizationObservation,
    ProjectionCacheAuthorizationError,
    ProjectionCacheError,
    ProjectionCacheIdentity,
    ProjectionCacheIntegrityError,
    ProjectionExecutionIdentity,
    ProjectionSourceObservation,
    load_authorized_projection_snapshot,
    projection_cache_key,
)
from meridian.reassessment import ReassessmentMode
from meridian.reassessment_storage import (
    ReassessmentStorageError,
    resolve_current_reassessment,
)

AttemptStatus: TypeAlias = Literal[
    "not_observed",
    "not_applicable",
    "observed_single",
    "no_decision",
    "selected_none",
    "selected_single",
    "selection_unavailable",
    "reassessment_unresolved",
    "verified_reassessment",
]
AttemptIdentity: TypeAlias = tuple[AttemptTargetReference, AttemptNativeIdentity]


class BenchmarkAttemptAuthorityError(RuntimeError):
    """A report authority/integrity failure; messages contain no student data."""


@dataclass(frozen=True, slots=True)
class BenchmarkAttemptResolution:
    status: AttemptStatus
    reason: str
    basis_sha256: str
    observed_attempt_count: int
    selected_attempts: tuple[AttemptObservationReference, ...] = field(repr=False)
    eligible_items: tuple[EvidenceItem, ...] = field(repr=False)
    related_items: tuple[EvidenceItem, ...] = field(repr=False)
    contributing_attempts: tuple[AttemptObservationReference, ...] = field(
        default=(), repr=False
    )
    reassessment_mode: ReassessmentMode | None = None


@dataclass(frozen=True, slots=True)
class BenchmarkAdmittedEvidence:
    """Descriptive statistical evidence, not newly included academic evidence."""

    items: tuple[EvidenceItem, ...] = field(repr=False)
    basis_sha256: str
    reason: str
    withheld_items: int


def _identity(item: EvidenceItem) -> AttemptIdentity | None:
    target = item.target
    if target.target_kind == "attempt":
        boundary = AttemptTargetReference(
            "attempt", target.target_id, target.owning_system, target.contract_version
        )
    elif (
        target.parent_target is not None
        and target.parent_target.target_kind == "attempt"
    ):
        parent = target.parent_target
        boundary = AttemptTargetReference(
            "attempt", parent.target_id, parent.owning_system, parent.contract_version
        )
    else:
        return None
    references = tuple(
        ref for ref in item.provenance.native.references if ref.kind == "attempt"
    )
    if len(references) != 1:
        return None
    ref = references[0]
    return boundary, AttemptNativeIdentity(ref.identifier, ref.sequence)


def _group_attempts(
    items: tuple[EvidenceItem, ...],
) -> dict[AttemptIdentity, tuple[EvidenceItem, ...]] | None:
    groups: dict[AttemptIdentity, list[EvidenceItem]] = {}
    by_target: dict[AttemptTargetReference, AttemptNativeIdentity] = {}
    by_native: dict[AttemptNativeIdentity, AttemptTargetReference] = {}
    for item in items:
        identity = _identity(item)
        if identity is None:
            return None
        target, native = identity
        if (
            by_target.setdefault(target, native) != native
            or by_native.setdefault(native, target) != target
        ):
            return None
        groups.setdefault(identity, []).append(item)
    return {key: tuple(values) for key, values in groups.items()}


def _digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


class BenchmarkAttemptResolver:
    """Resolve exact #30/#31 authority without constructing or writing a cache.

    The caller supplies the actual freshly invoked teacher_reporting inventory.
    This is an internal consumer boundary, not an authorization token that can
    be transferred to another report, workspace, or later save.
    """

    def __init__(
        self,
        root: Path,
        grade_item_id: str,
        prepared: PreparedPublicationInvocation,
        inventory: EvidenceInventory,
        diagnostics: DiagnosticsDependencies,
    ) -> None:
        self._root = root.resolve(strict=True)
        self._grade_item_id = grade_item_id
        self._prepared = prepared
        self._diagnostics = diagnostics
        self._publication = prepared.canonical_context.publication
        self._work = self._publication.work
        request = prepared.authorization_request
        if (
            request.purpose_id != "teacher_reporting"
            or request.requested_student_ids
            or diagnostics.authorizer is None
            or diagnostics.producer_registry is None
            or prepared.canonical_context.canonical_state != "current_selectable"
        ):
            raise BenchmarkAttemptAuthorityError(
                "Current whole-assessment reporting authority is required."
            )
        context = load_canonical_publication_context(
            self._root, self._publication.publication_id
        )
        decision = diagnostics.authorizer.authorize(request)
        if (
            context != prepared.canonical_context
            or not decision.allowed
            or decision != prepared.authorization
        ):
            raise BenchmarkAttemptAuthorityError(
                "Reporting source or authorization changed; refresh the report."
            )
        validate_projected_inventory(
            inventory,
            prepared.projection_request,
            prepared.adapter_match.descriptor,
            prepared.producer_reader_version,
        )
        membership = load_current_grade_item_membership_decision(
            self._root, self._work.class_id, grade_item_id, self._work
        )
        registration = context.referenced_registration
        if (
            membership is None
            or membership.decision.decision != "included"
            or registration is None
            or membership.decision.work_reference.registration_revision
            != registration.registration_revision
        ):
            raise BenchmarkAttemptAuthorityError(
                "Current included assessment membership is required."
            )
        self._membership_digest = membership.decision_sha256
        # Reuse the exact projection identity contract as a read-only witness.
        # This constructs neither a review snapshot nor a cache entry.
        identity = ProjectionCacheIdentity(
            schema_version="1",
            source=ProjectionSourceObservation.from_context(context),
            projection=ProjectionExecutionIdentity.from_match(
                prepared.adapter_match, prepared.producer_reader_version
            ),
            authorization=ProjectionAuthorizationObservation.from_prepared(prepared),
        )
        self.publication_basis_sha256 = _digest(
            [projection_cache_key(identity), self._membership_digest]
        )
        self._roster = frozenset(
            row.student_id
            for row in load_class_roster(self._root, self._work.class_id).students
        )
        self._inventory = inventory
        self._restrictions: dict[str, list[StoredEvidenceEligibilityDecision]] | None
        self._restrictions = None
        self._review_cache: dict[
            AttemptProjectionReference, AuthorizedProjectionSnapshot
        ] = {}

    def _load_snapshot(
        self, source: AttemptProjectionReference
    ) -> AuthorizedProjectionSnapshot:
        cached = self._review_cache.get(source)
        if cached is not None:
            return cached
        diag = self._diagnostics
        assert diag.authorizer is not None
        assert diag.producer_registry is not None
        authorized = load_authorized_projection_snapshot(
            self._root,
            source.publication_id,
            source.cache_key,
            authorizer=diag.authorizer,
            authorization_purpose_id="review_evidence",
            requested_student_ids=(),
            producer_registry=diag.producer_registry,
            adapter_registry=diag.adapter_registry,
            distribution_version_resolver=diag.distribution_version_resolver,
        )
        if authorized.stored.snapshot_digest != source.snapshot_digest:
            raise BenchmarkAttemptAuthorityError(
                "Selected review snapshot digest does not match."
            )
        self._review_cache[source] = authorized
        return authorized

    def _current_restrictions(
        self,
    ) -> dict[str, list[StoredEvidenceEligibilityDecision]]:
        if self._restrictions is None:
            selected = list_current_evidence_eligibility_for_items(
                self._root,
                self._work.class_id,
                self._grade_item_id,
                self._work,
                self._publication.publication_id,
                frozenset(
                    item.item_id
                    for item in self._inventory.items
                    if item.subject is not None
                    and item.subject.student_id in self._roster
                ),
            )
            self._restrictions = {}
            for record in selected:
                key = record.decision.source.item_id
                self._restrictions.setdefault(key, []).append(record)
        return self._restrictions

    def admit(self, student_id: str) -> BenchmarkAdmittedEvidence:
        """Admit exact native facts, resolving restrictions before aggregation.

        A selected attempt must have one explicitly eligible native total.
        A single observed attempt can be descriptive without any #30 decision.
        Missing #29 state is never labeled operative academic Include.
        """
        resolution = self.resolve(student_id)
        restrictions = self._current_restrictions()
        witnesses: list[object] = [resolution.basis_sha256]
        items = resolution.related_items
        accepted: dict[str, EvidenceItem] = {}
        basis = (
            resolution.contributing_attempts[0].source_snapshot
            if resolution.contributing_attempts
            and len(resolution.contributing_attempts) == 1
            else None
        )
        eligible_ids = {item.item_id for item in resolution.eligible_items}
        for item in items:
            decisions = restrictions.get(item.item_id, [])
            witnesses.append(
                (
                    item.item_id,
                    [
                        (
                            decision.decision.source.cache_key,
                            decision.decision.source.snapshot_digest,
                            decision.decision_sha256,
                        )
                        for decision in decisions
                    ],
                )
            )
            if (
                item.eligibility.status == "ineligible"
                or len(decisions) > 1
                or not is_current_native_evidence(item)
            ):
                continue
            if not decisions:
                if item.item_id in eligible_ids:
                    raise BenchmarkAttemptAuthorityError(
                        "Current eligibility changed during evidence admission."
                    )
                accepted[item.item_id] = item
                continue
            decision = decisions[0]
            source = decision.decision.source
            source_basis = AttemptProjectionReference(
                source.work,
                source.publication_id,
                source.cache_key,
                source.snapshot_digest,
            )
            if basis is not None and source_basis != basis:
                # Do not transfer an eligibility judgment across snapshots.
                continue
            try:
                authorized = self._load_snapshot(source_basis)
            except ProjectionCacheIntegrityError as error:
                raise BenchmarkAttemptAuthorityError(
                    "Evidence restriction snapshot integrity could not be verified."
                ) from error
            except ProjectionCacheError:
                continue
            if (
                not authorized.assessment.reusable_for_current_use
                or authorized.current_context != self._prepared.canonical_context
            ):
                continue
            reviewed = authorized.stored.snapshot.inventory.for_student(student_id)
            if not any(value == item for value in reviewed):
                raise BenchmarkAttemptAuthorityError(
                    "Current restriction evidence differs from reporting evidence."
                )
            state = resolve_current_evidence_eligibility(
                self._root,
                self._work.class_id,
                self._grade_item_id,
                source,
                authorized_snapshot=authorized,
            )
            if (
                state.selected is None
                or state.selected.decision_sha256 != decision.decision_sha256
            ):
                raise BenchmarkAttemptAuthorityError(
                    "Current eligibility changed during evidence admission."
                )
            witnesses.append((item.item_id, state.status))
            if state.status == "included" and state.operative_included:
                accepted[item.item_id] = item
        if "multiple_attempts" in self._publication.capabilities:
            totals = tuple(
                item
                for item in accepted.values()
                if item.result_kind == "attempt_points"
                and isinstance(item.value, NativePointValue)
                and (basis is None or item.item_id in eligible_ids)
            )
            if len(totals) != 1:
                accepted.clear()
            else:
                # Question facts form one inseparable response bundle.
                # Never count correctness after its response/state was withheld.
                blocked_questions = {
                    item.target
                    for item in items
                    if item.target.target_kind == "question"
                    and item.item_id not in accepted
                }
                accepted = {
                    key: item
                    for key, item in accepted.items()
                    if item.target not in blocked_questions
                    and (
                        item.result_kind != "attempt_points"
                        or item.item_id == totals[0].item_id
                    )
                }
        admitted = tuple(accepted[key] for key in sorted(accepted))
        reason = resolution.reason
        if items and len(admitted) != len(items):
            reason = "native_evidence_restricted"
        witnesses.append((reason, [item.item_id for item in admitted]))
        return BenchmarkAdmittedEvidence(
            admitted, _digest(witnesses), reason, len(items) - len(admitted)
        )

    def resolve(self, student_id: str) -> BenchmarkAttemptResolution:
        if student_id not in self._roster:
            raise BenchmarkAttemptAuthorityError(
                "Attempt review requires a current-roster student."
            )
        items = self._inventory.for_student(student_id)
        groups = _group_attempts(items)
        count = len(groups) if groups is not None else 0
        witness: list[object] = [
            self._work.module_id,
            self._work.class_id,
            self._work.work_id,
            self._grade_item_id,
            student_id,
            self._publication.publication_id,
            self._publication.manifest_digest,
            self._membership_digest,
            self.publication_basis_sha256,
            self._prepared.authorization.policy_id,
            self._prepared.authorization.policy_version,
            evidence_inventory_to_dict(
                EvidenceInventory(tuple(sorted(items, key=lambda item: item.item_id)))
            ),
        ]

        def result(
            status: AttemptStatus,
            reason: str,
            selected: tuple[AttemptObservationReference, ...] = (),
            eligible: tuple[EvidenceItem, ...] = (),
            related: tuple[EvidenceItem, ...] = (),
            contributors: tuple[AttemptObservationReference, ...] = (),
            mode: ReassessmentMode | None = None,
        ) -> BenchmarkAttemptResolution:
            basis = _digest([*witness, status, reason])
            return BenchmarkAttemptResolution(
                status,
                reason,
                basis,
                count,
                selected,
                eligible,
                related,
                contributors,
                mode,
            )

        if not items:
            return result("not_observed", "no_native_evidence")
        if "multiple_attempts" not in self._publication.capabilities:
            return result("not_applicable", "native_non_attempt", related=items)
        if groups is None:
            return result("selection_unavailable", "unsupported_attempt_shape")
        scope = (
            self._root,
            self._work.class_id,
            self._grade_item_id,
            self._work,
            student_id,
        )
        try:
            hint = load_current_attempt_selection_decision(*scope)
        except AttemptSelectionStorageError as error:
            raise BenchmarkAttemptAuthorityError(
                "Current attempt decision could not be verified."
            ) from error
        if hint is None:
            if count == 1:
                # Descriptive candidate only; C must apply item restrictions.
                return result("observed_single", "no_decision", related=items)
            return result("no_decision", "multiple_observed_attempts")
        source = hint.decision.source_snapshot
        witness.extend([hint.decision_sha256, source.cache_key, source.snapshot_digest])
        if (
            source.work != self._work
            or source.publication_id != self._publication.publication_id
        ):
            return result("selection_unavailable", "candidate_set_stale")
        try:
            authorized = self._load_snapshot(source)
        except ProjectionCacheIntegrityError as error:
            raise BenchmarkAttemptAuthorityError(
                "Selected review snapshot integrity could not be verified."
            ) from error
        except ProjectionCacheAuthorizationError:
            return result("selection_unavailable", "review_authorization_unavailable")
        except ProjectionCacheError:
            return result("selection_unavailable", "review_snapshot_unavailable")
        witness.append(authorized.assessment.reason_codes)
        if (
            not authorized.assessment.reusable_for_current_use
            or authorized.current_context != self._prepared.canonical_context
        ):
            return result("selection_unavailable", "review_snapshot_stale")
        # Compare full immutable item values, not just names or attempt numbers.
        reviewed = authorized.stored.snapshot.inventory.for_student(student_id)
        if {item.item_id: item for item in reviewed} != {
            item.item_id: item for item in items
        }:
            raise BenchmarkAttemptAuthorityError(
                "Current reporting evidence differs from selected review evidence."
            )
        try:
            resolved = resolve_current_attempt_selection(
                *scope, authorized_snapshot=authorized
            )
        except AttemptSelectionStorageError as error:
            raise BenchmarkAttemptAuthorityError(
                "Current attempt selection could not be verified."
            ) from error
        if (
            resolved.selected is None
            or resolved.selected.decision_sha256 != hint.decision_sha256
        ):
            raise BenchmarkAttemptAuthorityError(
                "Current attempt decision changed; refresh the report."
            )
        witness.extend(
            [
                resolved.status,
                (
                    resolved.current_policy.policy_sha256
                    if resolved.current_policy is not None
                    else None
                ),
                sorted(
                    (
                        basis.source.item_id,
                        basis.eligibility_revision,
                        basis.eligibility_decision_sha256,
                    )
                    for candidate in resolved.current_candidates
                    for basis in candidate.eligible_evidence
                ),
            ]
        )
        if not resolved.operative_selection:
            return result("selection_unavailable", resolved.status)
        if resolved.status == "selected_none":
            return result("selected_none", "explicit_none")
        if resolved.status != "selected":
            return result("selection_unavailable", resolved.status)
        selected = resolved.selected.decision.selected_attempts
        contributors = selected
        mode: ReassessmentMode | None = None
        if len(selected) > 1:
            try:
                relation = resolve_current_reassessment(
                    *scope, authorized_snapshot=authorized
                )
            except ReassessmentStorageError as error:
                raise BenchmarkAttemptAuthorityError(
                    "Current reassessment could not be verified."
                ) from error
            upstream = relation.attempt_selection.selected
            if upstream is None or upstream.decision_sha256 != hint.decision_sha256:
                raise BenchmarkAttemptAuthorityError(
                    "Attempt selection changed during reassessment review."
                )
            witness.extend(
                [
                    relation.status,
                    relation.selected.decision_sha256 if relation.selected else None,
                    (
                        relation.current_policy.policy_sha256
                        if relation.current_policy
                        else None
                    ),
                ]
            )
            if relation.status != "resolved" or not relation.operative_reassessment:
                return result("reassessment_unresolved", relation.status, selected)
            if relation.selected is None or relation.current_policy is None:
                raise BenchmarkAttemptAuthorityError(
                    "Resolved reassessment authority is incomplete."
                )
            if relation.attempt_selection.current_candidates != (
                resolved.current_candidates
            ):
                raise BenchmarkAttemptAuthorityError(
                    "Attempt eligibility changed during reassessment review."
                )
            mode = relation.selected.decision.mode
            contributors = relation.contributing_attempts
            if not contributors or not set(contributors).issubset(selected):
                raise BenchmarkAttemptAuthorityError(
                    "Resolved reassessment contributors are invalid."
                )
            # Retain and combine preserve multiple distinct performances.
            # A relationship alone never authorizes arithmetic across them.
            if len(contributors) != 1 or mode not in {"replace", "recency"}:
                return result(
                    "verified_reassessment",
                    "verified_reassessment_requires_report_semantics",
                    selected,
                    contributors=contributors,
                    mode=mode,
                )
        if len(contributors) != 1:
            raise BenchmarkAttemptAuthorityError("Selected attempt shape is invalid.")
        chosen = contributors[0]
        related = groups.get((chosen.target, chosen.native))
        candidates = tuple(
            candidate
            for candidate in resolved.current_candidates
            if candidate.attempt == chosen
        )
        if related is None or len(candidates) != 1:
            raise BenchmarkAttemptAuthorityError(
                "Selected attempt does not match exact current evidence."
            )
        ids = {basis.source.item_id for basis in candidates[0].eligible_evidence}
        eligible = tuple(item for item in related if item.item_id in ids)
        if not ids or {item.item_id for item in eligible} != ids:
            raise BenchmarkAttemptAuthorityError(
                "Selected attempt eligibility does not match exact current evidence."
            )
        if mode is not None:
            return result(
                "verified_reassessment",
                "verified_single_contributor",
                selected,
                eligible,
                related,
                contributors,
                mode,
            )
        return result(
            "selected_single",
            "verified_selection",
            selected,
            eligible,
            related,
            contributors,
        )
