"""#134 D2b: producer-native Report 9 through real Core and public readers."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pds_core.academic_catalog import rebuild_academic_catalog
from pds_core.classes import ensure_class_folder, write_class_roster
from pds_core.registry_services import (
    AcademicWorkRegistrationRequest,
    PublicationManifestRequest,
    publish_manifest_revision,
    register_academic_work,
)
from pds_core.rosters import create_roster
from pds_core.routes import module_work_dir
from test_issue133_a3_native_scoreform_report9 import _files, _metric

from meridian.adapters import AdapterRegistry
from meridian.benchmark_native_observations import build_native_observation_families
from meridian.diagnostics import default_diagnostics_dependencies
from meridian.evidence import NativeScaledValue
from meridian.publication_authorization import (
    PublicationAuthorizationGrant,
    TeacherLocalPublicationAuthorizer,
)
from meridian.quillan_adapter import QuillanAcademicResultAdapter
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuExecutionDependencies,
)
from meridian.teacher_report_render import render_teacher_report
from scripts.installed_benchmark_helpers import _ITEM, setup_installed_benchmark_records
from tests.concord_test_support import (
    concord_manifest_bytes,
    concord_publication,
    concord_registration,
)
from tests.quillan_test_support import (
    quillan_manifest_bytes,
    quillan_publication,
    quillan_registration,
)
from tests.test_quillan_adapter import projection_request


@pytest.mark.parametrize("producer", ("quillan", "concord"))
def test_native_report_preserves_producer_boundaries(
    tmp_path: Path, producer: str
) -> None:
    root = tmp_path / "synthetic_d2b"
    root.mkdir()
    if producer == "quillan":
        registration = quillan_registration()
        data = quillan_manifest_bytes()
        record = quillan_publication(data)
        student_ids = ("student_synthetic_001", "student_synthetic_002")
    else:
        registration = concord_registration()
        data = concord_manifest_bytes()
        record = concord_publication(data)
        student_ids = ("student_1", "student_2")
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
    authorizer = TeacherLocalPublicationAuthorizer(
        root,
        "synthetic_d2b_policy",
        "1",
        (
            PublicationAuthorizationGrant(
                class_id=work.class_id,
                operations=("project_evidence", "read_projection_cache"),
                purpose_ids=("teacher_reporting",),
                producer_module_ids=(producer,),
                publication_ids=(published.publication_id,),
                student_ids=(),
            ),
        ),
    )
    diagnostics = default_diagnostics_dependencies(
        workspace_root=root, authorizer=authorizer
    )
    executor = LiveReportMenuExecutor(
        ReportMenuExecutionDependencies(
            workspace_resolver=lambda: root,
            diagnostics=diagnostics,
        )
    )
    selection = ReportPreparedSelection(
        "benchmark_analysis_instructional_response",
        (
            ("class", ReportOption(work.class_id, "Synthetic class")),
            ("period", ReportOption("mp1", "Marking Period 1")),
            ("grade_item", ReportOption(_ITEM, "Native evidence")),
        ),
    )
    before = _files(root)
    preview = executor.build(selection)
    assert _metric(preview, "Students tested") == "2"
    assert _metric(preview, "Students with a valid result") == "1"
    assert _metric(preview, "Students represented in native scores") == "0"
    assert _metric(preview, "Proficiency analysis") == "Not available"
    assert not any(
        row.values[2] in {"Difficult item", "Complete question coverage"}
        for row in preview.rows
    )
    values = [
        row for row in preview.rows if row.values[2] == "Native observation value"
    ]
    assert values
    if producer == "quillan":
        assert any(
            "overall standard rating" in (row.values[1] or "") and row.values[3] == "0"
            for row in values
        )
        assert any(
            "standard observation rating" in (row.values[1] or "")
            and row.values[3] == "unrated"
            for row in values
        )
        assert any(row.values[3] == "returned_without_full_review" for row in values)
    else:
        assert {row.values[3] for row in values} == {"2", "absent"}
        shared = [
            row
            for row in preview.rows
            if "Shared or unassigned records" in (row.values[1] or "")
            and row.values[2] == "Native observation coverage"
        ]
        assert len(shared) == 2
        assert all(row.values[3] == "0" for row in shared)
        assert all("observed_records=1;" in (row.values[4] or "") for row in shared)
        assert all("observed_students=0;" in (row.values[4] or "") for row in shared)
    for format_name in ("markdown", "csv", "tsv", "json"):
        rendered = render_teacher_report(preview, format_name)
        assert b"Native observation coverage" in rendered
        assert b"admitted_records=" in rendered
    executor.revalidate(selection, preview)
    assert _files(root) == before


def test_exact_scale_variants_are_not_collapsed() -> None:
    registry = AdapterRegistry((QuillanAcademicResultAdapter(),))
    inventory = registry.invoke(projection_request(), lambda _: "0.10.5")
    original = next(
        item for item in inventory.items if isinstance(item.value, NativeScaledValue)
    )
    assert isinstance(original.value, NativeScaledValue)
    assert original.subject is not None
    changed = replace(
        original,
        item_id="synthetic_distinct_rating",
        value=NativeScaledValue(
            original.value.value,
            replace(original.value.scale, name="Different native scale metadata"),
        ),
    )
    student_id = original.subject.student_id
    families = build_native_observation_families(
        "Synthetic", (original, changed), {student_id: (original,)}, {student_id}
    )
    assert len(families) == 2
    assert len({family.label for family in families}) == 2
    assert all("basis " not in family.label for family in families)
    assert all(" / group " in family.label for family in families)
    assert any("Different native scale metadata" in family.label for family in families)
    reverse = build_native_observation_families(
        "Synthetic", (changed, original), {student_id: (original,)}, {student_id}
    )
    assert reverse == families
    assert sum(family.admitted_records for family in families) == 1
    assert all(family.observed_students == 1 for family in families)
    assert all(family.observed_records == 1 for family in families)
