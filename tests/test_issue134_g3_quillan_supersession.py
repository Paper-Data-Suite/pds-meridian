"""#134 G3: Quillan corrected publication through the live native report."""

from __future__ import annotations

from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from pds_core.classes import ensure_class_folder, write_class_roster
from pds_core.registry_services import (
    AcademicWorkRegistrationRequest,
    PublicationManifestRequest,
    publish_manifest_revision,
    register_academic_work,
    supersede_manifest_revision,
)
from pds_core.rosters import create_roster
from pds_core.routes import module_work_dir
from test_issue133_a3_native_scoreform_report9 import _files, _metric

from meridian.diagnostics import default_diagnostics_dependencies
from meridian.publication_authorization import (
    PublicationAuthorizationGrant,
    TeacherLocalPublicationAuthorizer,
)
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuExecutionDependencies,
    ReportMenuExecutionError,
    ReportMenuSelectionChangedError,
)
from meridian.teacher_report import TeacherReportPreview
from meridian.teacher_report_render import render_teacher_report
from scripts.installed_benchmark_helpers import _ITEM, setup_installed_benchmark_records
from tests.quillan_test_support import (
    quillan_manifest_bytes,
    quillan_publication,
    quillan_registration,
)


def _executor(root: Path, publication_id: str) -> LiveReportMenuExecutor:
    authorizer = TeacherLocalPublicationAuthorizer(
        root,
        "synthetic_g3_policy",
        "1",
        (
            PublicationAuthorizationGrant(
                class_id=quillan_registration().work.class_id,
                operations=("project_evidence", "read_projection_cache"),
                purpose_ids=("teacher_reporting",),
                producer_module_ids=("quillan",),
                publication_ids=(publication_id,),
                student_ids=(),
            ),
        ),
    )
    return LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: root,
            diagnostics=default_diagnostics_dependencies(
                workspace_root=root, authorizer=authorizer
            ),
        )
    )


def _assert_native(
    preview: TeacherReportPreview, publication_id: str, rating: str
) -> None:
    assert _metric(preview, "Students on roster") == "2"
    assert _metric(preview, "Students tested") == "2"
    assert _metric(preview, "Students with a valid result") == "1"
    assert _metric(preview, "Students represented in native scores") == "0"
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert not any(
        row.values[2] in {"Difficult item", "Complete question coverage"}
        or row.values[1] == "Native score distribution"
        for row in preview.rows
    )
    assert {
        ref.source_id
        for ref in preview.source_references
        if ref.source_kind == "publication"
    } == {publication_id}
    values = [
        row for row in preview.rows if row.values[2] == "Native observation value"
    ]
    for label in ("overall standard rating", "standard observation rating"):
        rated = [
            row
            for row in values
            if label in (row.values[1] or "")
            and row.values[3] in {"0", "2", "4"}
        ]
        assert rated
        assert all(row.values[3] == rating for row in rated)
    assert any(row.values[3] == "unrated" for row in values)
    assert any(row.values[3] == "returned_without_full_review" for row in values)


def test_quillan_supersession_is_current_native_evidence(tmp_path: Path) -> None:
    root = tmp_path / "synthetic_g3"
    root.mkdir()
    registration = quillan_registration()
    data = quillan_manifest_bytes()
    record = quillan_publication(data)
    student_ids = ("student_synthetic_001", "student_synthetic_002")
    work = registration.work
    ensure_class_folder(root, work.class_id)
    write_class_roster(
        root,
        create_roster(
            work.class_id,
            tuple(
                {
                    "student_id": student,
                    "first_name": "Synthetic",
                    "last_name": f"Learner{index}",
                    "period": "1",
                }
                for index, student in enumerate(student_ids, start=1)
            ),
        ),
    )
    module_work_dir(root, work).mkdir(parents=True, exist_ok=True)
    register_academic_work(
        root,
        AcademicWorkRegistrationRequest(
            work=work,
            producer_contract_version=registration.producer_contract_version,
            title=registration.title,
            work_kind=registration.work_kind,
            academic_intent=registration.academic_intent,
            lifecycle=registration.lifecycle,
            source_records=registration.source_records,
        ),
    )
    path = root / record.manifest_path
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    published = publish_manifest_revision(
        root,
        PublicationManifestRequest(
            work=work,
            source_record=record.source_record,
            publication_kind=record.publication_kind,
            capabilities=record.capabilities,
            record_set_id=record.record_set_id,
            record_set_revision=1,
            manifest_contract_version=record.manifest_contract_version,
            manifest_path=record.manifest_path,
            academic_work_registration_revision=1,
        ),
    ).publication
    setup_installed_benchmark_records(root, work, "Native", configure_scale=False)
    rebuild_academic_catalog(root)
    selection = ReportPreparedSelection(
        "benchmark_analysis_instructional_response",
        (
            ("class", ReportOption(work.class_id, "Synthetic class")),
            ("period", ReportOption("mp1", "Marking Period 1")),
            ("grade_item", ReportOption(_ITEM, "Native evidence")),
        ),
    )
    original_executor = _executor(root, published.publication_id)
    before = _files(root)
    original = original_executor.build(selection)
    _assert_native(original, published.publication_id, "0")
    original_executor.revalidate(selection, original)
    assert _files(root) == before

    corrected_data = quillan_manifest_bytes(revision=2, rating_value=4)
    corrected = quillan_publication(corrected_data, revision=2)
    (root / corrected.manifest_path).write_bytes(corrected_data)
    current = supersede_manifest_revision(
        root,
        PublicationManifestRequest(
            work=work,
            source_record=corrected.source_record,
            publication_kind=corrected.publication_kind,
            capabilities=corrected.capabilities,
            record_set_id=corrected.record_set_id,
            record_set_revision=2,
            manifest_contract_version=corrected.manifest_contract_version,
            manifest_path=corrected.manifest_path,
            academic_work_registration_revision=1,
        ),
        expected_current_publication_id=published.publication_id,
    ).publication
    rebuild_academic_catalog(root)
    assert current.publication_id != published.publication_id
    assert path.read_bytes() == data
    assert (root / corrected.manifest_path).read_bytes() == corrected_data
    before = _files(root)

    # Authorization for the prior publication cannot disclose its replacement.
    with pytest.raises(ReportMenuExecutionError):
        original_executor.build(selection)
    executor = _executor(root, current.publication_id)
    revised = executor.build(selection)
    _assert_native(revised, current.publication_id, "4")
    assert revised.source_references != original.source_references
    with pytest.raises(ReportMenuSelectionChangedError):
        executor.revalidate(selection, original)
    executor.revalidate(selection, revised)
    for format_name in ("markdown", "csv", "tsv", "json"):
        rendered = render_teacher_report(revised, format_name)
        assert b"Native observation coverage" in rendered
        assert b"returned_without_full_review" in rendered
    assert _files(root) == before
