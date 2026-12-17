"""Negative, read-only witness for saved conventional Grade authority (#132).

The persisted v1 conventional result uses privacy-minimized provenance keys.
Compare its recorded selected decisions against canonical metadata; no producer
or cache reads, no authorization grant, and no automatic recalculation.
"""

from __future__ import annotations

from pathlib import Path

from pds_core.academic_work_registration_storage import (
    AcademicWorkRegistrationStorageError,
    load_current_academic_work_registration,
)

from meridian.attempt_selection_storage import (
    AttemptSelectionStorageError,
    load_current_attempt_selection_decision,
)
from meridian.conventional_grade import (
    ConventionalGradeCalculationInput,
    ConventionalGradeProvenanceReference,
)
from meridian.conventional_grade_assembly import (
    _attempt_selection_provenance,
    _membership_provenance,
    _reassessment_provenance,
)
from meridian.evidence_eligibility import evidence_source_key
from meridian.evidence_eligibility_storage import (
    EvidenceEligibilityDependencyError,
    EvidenceEligibilityStorageError,
    list_evidence_eligibility_sources,
    load_current_evidence_eligibility_decision,
    observe_evidence_source_state,
)
from meridian.grade_item_membership_storage import (
    GradeItemMembershipStorageError,
    list_grade_item_membership_work_refs,
    load_current_grade_item_membership_decision,
)
from meridian.grade_item_storage import (
    GradeItemStorageError,
    load_current_grade_item_revision,
)
from meridian.reassessment_storage import (
    ReassessmentStorageError,
    load_current_reassessment_decision,
)


def saved_conventional_use_basis_changed(
    workspace_root: str | Path,
    inputs: ConventionalGradeCalculationInput,
) -> bool:
    """Detect missing/changed recorded canonical Grade authority.

    Only compare decisions actually recorded in the saved result, including
    those contributing to an exclusion or zero-policy decision. Source-only
    and missing-work provenance cannot positively establish fresh access or
    inventory completeness. Existing full current assembly still must run.
    """
    try:
        for item in inputs.items:
            expected = {
                ref for ref in item.provenance if ref.kind != "source"
            }
            if not expected:
                continue
            basis = item.participation.grade_item
            grade = load_current_grade_item_revision(
                workspace_root, basis.class_id, basis.grade_item_id
            )
            if (
                grade is None
                or grade.revision.grade_item_revision != basis.grade_item_revision
                or grade.revision_sha256 != basis.grade_item_revision_sha256
                or grade.revision.status != "active"
                or grade.revision.purpose
                not in ("conventional_grade", "standards_and_conventional")
            ):
                return True
            observed: set[ConventionalGradeProvenanceReference] = set()
            for work in list_grade_item_membership_work_refs(
                workspace_root, basis.class_id, basis.grade_item_id
            ):
                membership = load_current_grade_item_membership_decision(
                    workspace_root, basis.class_id, basis.grade_item_id, work
                )
                if membership is None:
                    continue
                member_ref = _membership_provenance(membership)
                if member_ref not in expected:
                    continue
                registration = load_current_academic_work_registration(
                    workspace_root, work
                )
                if (
                    registration is None
                    or registration.work != work
                    or registration.registration_revision
                    != membership.decision.work_reference.registration_revision
                    or registration.lifecycle not in ("active", "closed")
                ):
                    return True
                observed.add(member_ref)
                if any(ref.kind == "eligibility" for ref in expected):
                    for source in list_evidence_eligibility_sources(
                        workspace_root, basis.class_id, basis.grade_item_id, work
                    ):
                        selected = load_current_evidence_eligibility_decision(
                            workspace_root, basis.class_id, basis.grade_item_id, source
                        )
                        if selected is None:
                            continue
                        decision = selected.decision
                        ref = ConventionalGradeProvenanceReference(
                            "eligibility",
                            f"{evidence_source_key(source)}:eligibility:"
                            f"{decision.eligibility_revision}",
                            selected.decision_sha256,
                        )
                        if ref not in expected:
                            continue
                        if (
                            decision.source != source
                            or observe_evidence_source_state(workspace_root, source)
                            != decision.source_state
                        ):
                            return True
                        observed.add(ref)
                if any(ref.kind == "attempt_selection" for ref in expected):
                    attempt = load_current_attempt_selection_decision(
                        workspace_root, basis.class_id, basis.grade_item_id,
                        work, inputs.student_id,
                    )
                    if attempt is not None:
                        observed.add(_attempt_selection_provenance(attempt))
                if any(ref.kind == "reassessment" for ref in expected):
                    reassessment = load_current_reassessment_decision(
                        workspace_root, basis.class_id, basis.grade_item_id,
                        work, inputs.student_id,
                    )
                    if reassessment is not None:
                        observed.add(_reassessment_provenance(reassessment))
            if not expected.issubset(observed):
                return True
    except (
        AcademicWorkRegistrationStorageError,
        AttemptSelectionStorageError,
        EvidenceEligibilityDependencyError,
        EvidenceEligibilityStorageError,
        GradeItemMembershipStorageError,
        GradeItemStorageError,
        ReassessmentStorageError,
        OSError,
        ValueError,
    ):
        return True
    return False
