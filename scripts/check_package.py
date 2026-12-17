"""Validate built Meridian distribution metadata and archive isolation."""

from __future__ import annotations

import argparse
import configparser
import zipfile
from email.message import Message
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

EXPECTED_DISTRIBUTION = "pds-meridian"
EXPECTED_VERSION = "0.4.3"
EXPECTED_SUMMARY = (
    "Teacher-controlled evidence, proficiency, Grades, reporting, and "
    "planning for Paper Data Suite"
)
EXPECTED_CORE_REQUIREMENT = Requirement("pds-core>=0.6.5,<0.7")
EXPECTED_SCOREFORM_EXTRA = Requirement("scoreform>=0.13.0; extra == 'scoreform'")
EXPECTED_QUILLAN_EXTRA = Requirement("quillan>=0.10.6; extra == 'quillan'")
EXPECTED_CONCORD_EXTRA = Requirement("pds-concord>=0.3.2; extra == 'concord'")
EXPECTED_OPERATIONS_ENTRY_POINT_GROUP = "paper_data_suite.module_operations"
EXPECTED_OPERATIONS_ENTRY_POINT = (
    "meridian.pds_operations:get_module_operations_profile"
)
ALLOWED_ENTRY_POINT_GROUPS = frozenset(
    {
        "console_scripts",
        EXPECTED_OPERATIONS_ENTRY_POINT_GROUP,
    }
)
FORBIDDEN_PREFIXES = (
    "tests/",
    "pds_core/",
    "scoreform/",
    "quillan/",
    "concord/",
    "portia/",
    "vitrine/",
    "classes/",
    "registry/",
    "settings/",
    "scripts/",
    ".git/",
    ".venv/",
    "build/",
    "dist/",
)
FORBIDDEN_PARTS = (
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "credentials",
    "implementation_plan",
    "issue-4",
    "issue-5",
)


class PackageValidationError(ValueError):
    """Raised when a built package violates the distribution boundary."""


def _single_member(names: list[str], suffix: str) -> str:
    matches = [name for name in names if name.endswith(suffix)]
    if len(matches) != 1:
        raise PackageValidationError(
            f"Expected exactly one {suffix}, found {len(matches)}."
        )
    return matches[0]


def _metadata(archive: zipfile.ZipFile, names: list[str]) -> Message:
    return BytesParser().parsebytes(
        archive.read(_single_member(names, ".dist-info/METADATA"))
    )


def _entry_points(
    archive: zipfile.ZipFile, names: list[str]
) -> configparser.ConfigParser:
    member = _single_member(names, ".dist-info/entry_points.txt")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(archive.read(member).decode("utf-8"))
    return parser


def _runtime_requirements(metadata: Message) -> list[Requirement]:
    requirements = [
        Requirement(item) for item in (metadata.get_all("Requires-Dist") or [])
    ]
    return [requirement for requirement in requirements if requirement.marker is None]


def _scoreform_requirements(metadata: Message) -> list[Requirement]:
    requirements = [
        Requirement(item) for item in (metadata.get_all("Requires-Dist") or [])
    ]
    return [
        requirement for requirement in requirements if requirement.name == "scoreform"
    ]


def _quillan_requirements(metadata: Message) -> list[Requirement]:
    requirements = [
        Requirement(item) for item in (metadata.get_all("Requires-Dist") or [])
    ]
    return [
        requirement for requirement in requirements if requirement.name == "quillan"
    ]


def _concord_requirements(metadata: Message) -> list[Requirement]:
    requirements = [
        Requirement(item) for item in (metadata.get_all("Requires-Dist") or [])
    ]
    return [
        requirement for requirement in requirements if requirement.name == "pds-concord"
    ]


def validate_wheel(path: str | Path) -> None:
    """Validate metadata, intended files, and deliberately absent entry points."""
    wheel = Path(path)
    try:
        with zipfile.ZipFile(wheel) as archive:
            names = archive.namelist()
            corrupt_member = archive.testzip()
            if corrupt_member is not None:
                raise PackageValidationError(
                    f"Wheel contains a corrupt ZIP member: {corrupt_member}"
                )
            metadata = _metadata(archive, names)
            entry_points = _entry_points(archive, names)
    except zipfile.BadZipFile as error:
        raise PackageValidationError("Wheel is not a readable ZIP archive.") from error

    if canonicalize_name(metadata["Name"] or "") != canonicalize_name(
        EXPECTED_DISTRIBUTION
    ):
        raise PackageValidationError("Distribution name must be pds-meridian.")
    if metadata["Version"] != EXPECTED_VERSION:
        raise PackageValidationError(
            f"Distribution version must be {EXPECTED_VERSION}."
        )
    if metadata["Summary"] != EXPECTED_SUMMARY:
        raise PackageValidationError(
            "Distribution summary must describe only the implemented release surface."
        )
    if metadata["Requires-Python"] != ">=3.11":
        raise PackageValidationError("Requires-Python must be >=3.11.")
    if metadata["Description-Content-Type"] != "text/markdown":
        raise PackageValidationError(
            "README description content type must be Markdown."
        )

    if _runtime_requirements(metadata) != [EXPECTED_CORE_REQUIREMENT]:
        raise PackageValidationError(
            "The only runtime requirement must be pds-core>=0.6.5,<0.7."
        )
    if _scoreform_requirements(metadata) != [EXPECTED_SCOREFORM_EXTRA]:
        raise PackageValidationError(
            "The scoreform extra must require scoreform>=0.13.0."
        )
    if _quillan_requirements(metadata) != [EXPECTED_QUILLAN_EXTRA]:
        raise PackageValidationError("The quillan extra must require quillan>=0.10.6.")
    if _concord_requirements(metadata) != [EXPECTED_CONCORD_EXTRA]:
        raise PackageValidationError(
            "The concord extra must require pds-concord>=0.3.2."
        )

    groups = frozenset(entry_points.sections())
    if groups != ALLOWED_ENTRY_POINT_GROUPS:
        raise PackageValidationError(
            "Only the expected entry-point groups are permitted; "
            f"found {sorted(groups)!r}."
        )
    if entry_points.get("console_scripts", "meridian", fallback=None) != (
        "meridian.cli:main"
    ):
        raise PackageValidationError("The meridian console script is missing.")

    operations_entry_point = entry_points.get(
        EXPECTED_OPERATIONS_ENTRY_POINT_GROUP,
        "meridian",
        fallback=None,
    )
    if operations_entry_point != EXPECTED_OPERATIONS_ENTRY_POINT:
        raise PackageValidationError(
            "The Meridian Core module-operations entry point is missing or incorrect."
        )

    required = {
        "meridian/assessment_attempt_inventory.py",
        "meridian/attempt_correction_interpretation.py",
        "meridian/attempt_pair_new_continuation.py",
        "meridian/attempt_pair_recovery.py",
        "meridian/attempt_pair_restart.py",
        "meridian/attempt_reassessment_review.py",
        "meridian/attempt_resolution_coordinator.py",
        "meridian/attempt_resolution_execution.py",
        "meridian/menu_teacher_correction_decision.py",
        "meridian/menu_teacher_correction_history.py",
        "meridian/menu_teacher_corrections.py",
        "meridian/menu_teacher_pair_restart.py",
        "meridian/menu_teacher_reassessment_decision.py",
        "meridian/menu_teacher_verified_continuation.py",
        "meridian/teacher_action_reassessment.py",
        "meridian/__init__.py",
        "meridian/__main__.py",
        "meridian/_version.py",
        "meridian/publication_authorization_setup.py",
        "meridian/menu_teacher_authorization.py",
        "meridian/menu_teacher_settings.py",
        "meridian/benchmark_plan_authoring.py",
        "meridian/menu_benchmark_planner.py",
        "meridian/benchmark_plan_notes.py",
        "meridian/benchmark_current_analysis.py",
        "meridian/benchmark_attempt_resolution.py",
        "meridian/benchmark_native_observations.py",
        "meridian/academic_period_proficiency.py",
        "meridian/academic_period_calculation_preview_workflow.py",
        "meridian/academic_period_result_persistence_workflow.py",
        "meridian/academic_period_result_selection_workflow.py",
        "meridian/planning_signal_workflow.py",
        "meridian/planning_signal_derivation_persistence_workflow.py",
        "meridian/planning_signal_preview_generation_workflow.py",
        "meridian/planning_signal_preview_write_workflow.py",
        "meridian/planning_signal_core_export_preview_workflow.py",
        "meridian/planning_signal_core_export_commit_workflow.py",
        "meridian/planning_signal_export_commit_workflow.py",
        "meridian/planning_signal_preview_diagnostics_workflow.py",
        "meridian/planning_signal_review_authoring_workflow.py",
        "meridian/planning_signal_review_selection_workflow.py",
        "meridian/academic_period_calculation_assembly_workflow.py",
        "meridian/academic_period_proficiency_storage.py",
        "meridian/academic_period_attention.py",
        "meridian/attention_provider.py",
        "meridian/attention_service.py",
        "meridian/pds_operations.py",
        "meridian/owner_actions.py",
        "meridian/readiness_provider.py",
        "meridian/planning_attention.py",
        "meridian/proficiency_attention.py",
        "meridian/grade_report_attention.py",
        "meridian/grade_item_proficiency_explanation.py",
        "meridian/academic_period_proficiency_explanation.py",
        "meridian/planning_signal_derivation_explanation.py",
        "meridian/planning_signal_preview_review_explanation.py",
        "meridian/planning_signal_export_explanation.py",
        "meridian/grouping_signal_policy.py",
        "meridian/grouping_signal_policy_storage.py",
        "meridian/grouping_signal_derivation.py",
        "meridian/grouping_signal_derivation_storage.py",
        "meridian/grouping_signal_generation.py",
        "meridian/grouping_signal_generation_basis.py",
        "meridian/grouping_signal_currentness.py",
        "meridian/grouping_signal_preview.py",
        "meridian/grouping_signal_preview_storage.py",
        "meridian/grouping_signal_preview_generation.py",
        "meridian/grouping_signal_preview_projection.py",
        "meridian/grouping_signal_review.py",
        "meridian/grouping_signal_review_storage.py",
        "meridian/grouping_signal_review_workflow.py",
        "meridian/grouping_signal_export.py",
        "meridian/grouping_signal_export_eligibility.py",
        "meridian/grouping_signal_export_workflow.py",
        "meridian/grouping_signal_export_receipt.py",
        "meridian/grouping_signal_export_storage.py",
        "meridian/grouping_signal_export_receipt_workflow.py",
        "meridian/grouping_signal_csv_export.py",
        "meridian/menu.py",
        "meridian/menu_ui.py",
        "meridian/menu_evidence.py",
        "meridian/menu_grade_items.py",
        "meridian/menu_proficiency.py",
        "meridian/menu_planning_signal.py",
        "meridian/menu_grades.py",
        "meridian/menu_overrides.py",
        "meridian/menu_snapshots.py",
        "meridian/menu_export.py",
        "meridian/menu_explain.py",
        "meridian/guided_attempts.py",
        "meridian/guided_eligibility.py",
        "meridian/guided_grade_items.py",
        "meridian/guided_proficiency.py",
        "meridian/guided_projection.py",
        "meridian/guided_standards.py",
        "meridian/menu_teacher_attempts.py",
        "meridian/menu_teacher_eligibility.py",
        "meridian/menu_teacher_evidence.py",
        "meridian/menu_teacher_grade_items.py",
        "meridian/menu_teacher_proficiency.py",
        "meridian/menu_teacher_standards.py",
        "meridian/teacher_evidence_continuation.py",
        "meridian/teacher_evidence_inbox.py",
        "meridian/teacher_evidence_review.py",
        "meridian/teacher_attribution_input.py",
        "meridian/teacher_preferences.py",
        "meridian/teacher_profile.py",
        "meridian/teacher_session.py",
        "meridian/teacher_workflows.py",
        "meridian/teacher_action_contract.py",
        "meridian/teacher_action_receipts.py",
        "meridian/teacher_action_orchestration.py",
        "meridian/teacher_action_guided.py",
        "meridian/teacher_action_attempt_policy.py",
        "meridian/teacher_action_attempt_standards.py",
        "meridian/teacher_action_proficiency.py",
        "meridian/teacher_action_recovery_inventory.py",
        "meridian/teacher_action_restart_grade_item.py",
        "meridian/teacher_action_restart_membership.py",
        "meridian/teacher_action_restart_eligibility.py",
        "meridian/teacher_action_restart_attempt.py",
        "meridian/teacher_action_restart_policy.py",
        "meridian/teacher_action_restart_standard.py",
        "meridian/teacher_action_restart_proficiency.py",
        "meridian/menu_teacher_action_recovery.py",
        "meridian/standards_review_workflow.py",
        "meridian/standards_association_authoring_workflow.py",
        "meridian/standards_association_selection_workflow.py",
        "meridian/new_evidence_workflow.py",
        "meridian/new_evidence_eligibility_workflow.py",
        "meridian/new_evidence_eligibility_selection_workflow.py",
        "meridian/grade_items_workflow.py",
        "meridian/grade_item_authoring_workflow.py",
        "meridian/grade_item_selection_workflow.py",
        "meridian/grade_item_membership_authoring_workflow.py",
        "meridian/grade_item_membership_selection_workflow.py",
        "meridian/adapters.py",
        "meridian/attempt_selection.py",
        "meridian/attempt_selection_storage.py",
        "meridian/attempt_decisions_workflow.py",
        "meridian/exclusions_workflow.py",
        "meridian/exclusions_eligibility_authoring_workflow.py",
        "meridian/exclusions_eligibility_selection_workflow.py",
        "meridian/attempt_decision_authoring_workflow.py",
        "meridian/calculation_preview_workflow.py",
        "meridian/calculation_result_persistence_workflow.py",
        "meridian/calculation_result_selection_workflow.py",
        "meridian/calculation_preview_assembly_workflow.py",
        "meridian/attempt_decision_selection_workflow.py",
        "meridian/attempt_policy_authoring_workflow.py",
        "meridian/attempt_policy_selection_workflow.py",
        "meridian/cli.py",
        "meridian/concord_adapter.py",
        "meridian/diagnostics.py",
        "meridian/evidence.py",
        "meridian/effective_academic_use.py",
        "meridian/effective_use_authority.py",
        "meridian/native_grade_use.py",
        "meridian/assessment_use_review.py",
        "meridian/use_decision_transition.py",
        "meridian/use_decision_authoring.py",
        "meridian/use_decision_batch.py",
        "meridian/use_decision_execution.py",
        "meridian/menu_teacher_assessment_use.py",
        "meridian/evidence_eligibility.py",
        "meridian/evidence_eligibility_storage.py",
        "meridian/evidence_serialization.py",
        "meridian/grade_item_membership_storage.py",
        "meridian/grade_item_memberships.py",
        "meridian/grade_item_storage.py",
        "meridian/storage_path_keys.py",
        "meridian/grade_items.py",
        "meridian/grade_policy.py",
        "meridian/grade_policy_storage.py",
        "meridian/grade_policy_activation.py",
        "meridian/grade_policy_activation_storage.py",
        "meridian/conventional_grade.py",
        "meridian/conventional_grade_assembly.py",
        "meridian/conventional_use_freshness.py",
        "meridian/conventional_grade_storage.py",
        "meridian/standards_grade.py",
        "meridian/standards_grade_profile.py",
        "meridian/standards_grade_assembly.py",
        "meridian/standards_grade_result.py",
        "meridian/standards_grade_storage.py",
        "meridian/hybrid_grade.py",
        "meridian/hybrid_grade_assembly.py",
        "meridian/hybrid_grade_result.py",
        "meridian/hybrid_grade_storage.py",
        "meridian/teacher_grade_override.py",
        "meridian/teacher_grade_override_storage.py",
        "meridian/teacher_grade_override_workflow.py",
        "meridian/teacher_grade_override_lifecycle.py",
        "meridian/effective_grade.py",
        "meridian/grade_preview_explanation.py",
        "meridian/conventional_grade_explanation.py",
        "meridian/standards_grade_explanation.py",
        "meridian/hybrid_grade_explanation.py",
        "meridian/current_grade_preview.py",
        "meridian/grade_preview_comparison.py",
        "meridian/grade_report_preview.py",
        "meridian/reporting_snapshot.py",
        "meridian/reporting_snapshot_preview.py",
        "meridian/reporting_snapshot_record.py",
        "meridian/reporting_snapshot_storage.py",
        "meridian/reporting_snapshot_workflow.py",
        "meridian/reporting_snapshot_selection.py",
        "meridian/reporting_snapshot_freeze.py",
        "meridian/reporting_snapshot_comparison.py",
        "meridian/reporting_snapshot_cli.py",
        "meridian/export_profile.py",
        "meridian/export_profile_storage.py",
        "meridian/report_export_roster.py",
        "meridian/report_export_preview.py",
        "meridian/report_export_receipt.py",
        "meridian/report_export_commit.py",
        "meridian/report_export_cli.py",
        "meridian/teacher_report.py",
        "meridian/teacher_report_render.py",
        "meridian/teacher_report_output.py",
        "meridian/teacher_report_cli.py",
        "meridian/external_gradebook_mapping.py",
        "meridian/sis_gradebook_reconciliation.py",
        "meridian/sis_reconciliation_cli.py",
        "meridian/student_grade_justification.py",
        "meridian/student_grade_justification_cli.py",
        "meridian/class_standards_profile.py",
        "meridian/student_proficiency_growth.py",
        "meridian/standards_reporting_cli.py",
        "meridian/evidence_coverage.py",
        "meridian/grade_checkpoint_comparison.py",
        "meridian/evidence_checkpoint_reporting_cli.py",
        "meridian/marking_period_readiness.py",
        "meridian/assessment_impact.py",
        "meridian/benchmark_analysis.py",
        "meridian/benchmark_plan_storage.py",
        "meridian/readiness_impact_reporting_cli.py",
        "meridian/report_live_catalog.py",
        "meridian/report_menu_execution.py",
        "meridian/report_guided_selection.py",
        "meridian/menu_reports.py",
        "meridian/ingestion.py",
        "meridian/projection_cache.py",
        "meridian/publication_authorization.py",
        "meridian/proficiency_mapping.py",
        "meridian/proficiency_mapping_storage.py",
        "meridian/reassessment.py",
        "meridian/reassessment_storage.py",
        "meridian/standards_evidence.py",
        "meridian/standard_use_freshness.py",
        "meridian/standard_use_inventory.py",
        "meridian/period_use_reconstruction.py",
        "meridian/standard_use_reconstruction.py",
        "meridian/standards_evidence_storage.py",
        "meridian/standards_proficiency.py",
        "meridian/standards_proficiency_storage.py",
        "meridian/quillan_adapter.py",
        "meridian/scoreform_adapter.py",
        "meridian/menu_teacher_named_definition_create.py",
        "meridian/menu_teacher_named_definition_revision.py",
        "meridian/menu_teacher_named_definitions.py",
        "meridian/menu_teacher_named_explain_comparison.py",
        "meridian/menu_teacher_named_explain_derivation.py",
        "meridian/menu_teacher_named_explain_export.py",
        "meridian/menu_teacher_named_explain_grade.py",
        "meridian/menu_teacher_named_explain_item_proficiency.py",
        "meridian/menu_teacher_named_explain_period_proficiency.py",
        "meridian/menu_teacher_named_explain_preview_review.py",
        "meridian/menu_teacher_named_explain_report_receipt.py",
        "meridian/menu_teacher_named_export_delivery.py",
        "meridian/menu_teacher_named_export_preview.py",
        "meridian/menu_teacher_named_export_profile_selection.py",
        "meridian/menu_teacher_named_export_profiles.py",
        "meridian/menu_teacher_named_export_receipts.py",
        "meridian/menu_teacher_named_grade_report.py",
        "meridian/menu_teacher_named_grades.py",
        "meridian/menu_teacher_named_membership_selection.py",
        "meridian/menu_teacher_named_override_authoring.py",
        "meridian/menu_teacher_named_override_review.py",
        "meridian/menu_teacher_named_override_selection.py",
        "meridian/menu_teacher_named_override_withdrawal.py",
        "meridian/menu_teacher_named_period.py",
        "meridian/menu_teacher_named_planning_derivation_write.py",
        "meridian/menu_teacher_named_planning_diagnostics.py",
        "meridian/menu_teacher_named_planning_export.py",
        "meridian/menu_teacher_named_planning_preview_write.py",
        "meridian/menu_teacher_named_planning_readiness.py",
        "meridian/menu_teacher_named_planning_review_authoring.py",
        "meridian/menu_teacher_named_planning_review_selection.py",
        "meridian/menu_teacher_named_review.py",
        "meridian/menu_teacher_named_revision.py",
        "meridian/menu_teacher_named_snapshot_selection.py",
        "meridian/menu_teacher_named_snapshots.py",
        "meridian/menu_teacher_named_work.py",
        "meridian/teacher_navigation_choices.py",
        "meridian/teacher_navigation_context.py",
        "meridian/teacher_navigation_domain.py",
        "meridian/teacher_navigation_membership_revisions.py",
        "meridian/teacher_navigation_period.py",
        "meridian/teacher_navigation_revisions.py",
        "meridian/teacher_navigation_terminal.py",
        "meridian/teacher_navigation_work.py",
        "meridian/assessment_setup_inventory.py",
        "meridian/assessment_setup_choices.py",
        "meridian/assessment_setup_preview.py",
        "meridian/assessment_setup_composite.py",
        "meridian/assessment_setup_live.py",
        "meridian/assessment_setup_recovery.py",
        "meridian/assessment_setup_correlation.py",
        "meridian/assessment_setup_correlation_storage.py",
        "meridian/assessment_setup_correlated_live.py",
        "meridian/assessment_setup_restart.py",
        "meridian/assessment_setup_exact_resume.py",
        "meridian/assessment_setup_original_receipt.py",
        "meridian/assessment_setup_restored_port.py",
        "meridian/assessment_setup_recovery_prompt.py",
        "meridian/assessment_setup_reconstructed_context.py",
        "meridian/assessment_setup_fresh_review_caller.py",
        "meridian/assessment_setup_teacher_choices.py",
        "meridian/menu_teacher_assessment_setup_review.py",
        "meridian/menu_teacher_assessment_discovery.py",
        "meridian/assessment_eligibility_execution.py",
        "meridian/assessment_eligibility_plan.py",
        "meridian/assessment_eligibility_progress.py",
        "meridian/assessment_eligibility_recovery.py",
        "meridian/assessment_eligibility_review.py",
        "meridian/menu_teacher_assessment_eligibility.py",
        "meridian/py.typed",
    }
    name_set = set(names)
    if not required.issubset(name_set):
        missing = sorted(required - name_set)
        raise PackageValidationError(
            f"Wheel is missing intended Meridian package files: {missing!r}."
        )
    if not any(name.endswith(".dist-info/licenses/LICENSE") for name in names):
        raise PackageValidationError("Wheel does not include the MIT license file.")

    allowed_meridian = {item.lower() for item in required}
    for name in names:
        normalized = PurePosixPath(name).as_posix().lower()
        if normalized.startswith(FORBIDDEN_PREFIXES) or any(
            part in normalized for part in FORBIDDEN_PARTS
        ):
            raise PackageValidationError(f"Wheel contains forbidden content: {name}")
        if normalized.startswith("meridian/") and normalized not in allowed_meridian:
            raise PackageValidationError(
                f"Wheel contains an unexpected Meridian module: {name}"
            )


def main(argv: list[str] | None = None) -> int:
    """Validate one built Meridian wheel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args(argv)
    validate_wheel(args.wheel)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
