"""Read-only explicit-scope verification of contributing #34 results."""

from __future__ import annotations

from pathlib import Path

from meridian.academic_period_proficiency import (
    AcademicPeriodProficiencyAggregationInputs,
)
from meridian.diagnostics import DiagnosticsDependencies
from meridian.standard_use_reconstruction import (
    ReviewedStandardUseChangedError,
    StandardUseAuthorizationScope,
    require_scoped_saved_standard_use,
)
from meridian.standards_proficiency_storage import (
    StandardProficiencyStorageError,
    load_current_standard_proficiency_result,
)


def require_scoped_period_use(
    workspace_root: str | Path,
    inputs: AcademicPeriodProficiencyAggregationInputs,
    *,
    scope: StandardUseAuthorizationScope,
    diagnostics: DiagnosticsDependencies,
) -> None:
    """Revalidate each relevant exact selected #34 before operative #35 use.

    The caller provides an explicit current authorization scope. No scope
    fallback, new cache writes, history mutation, or automatic recalculation.
    This verifies the supplied bounded Grade Item set, not its completeness.
    """
    if (
        diagnostics.authorizer is None
        or scope.requested_student_ids not in ((), (inputs.student_id,))
    ):
        raise ReviewedStandardUseChangedError(
            "Current evidence authorization is required for period proficiency."
        )
    for entry in inputs.entries:
        reference = entry.result_reference
        if reference is None or entry.status == "period_scope_mismatch":
            continue
        try:
            stored = load_current_standard_proficiency_result(
                workspace_root,
                reference.class_id,
                reference.grade_item_id,
                reference.student_id,
                reference.standard_id,
            )
        except StandardProficiencyStorageError as error:
            raise ReviewedStandardUseChangedError(
                "Current Grade Item proficiency could not be verified."
            ) from error
        if stored is None or stored.reference != reference:
            raise ReviewedStandardUseChangedError(
                "Grade Item proficiency selection changed. Review and recalculate."
            )
        require_scoped_saved_standard_use(
            workspace_root, stored.snapshot, scope=scope, diagnostics=diagnostics
        )
