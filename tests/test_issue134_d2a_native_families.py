"""#134 D2a: publication and possible-point families never pool students."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace as NS
from typing import cast

import pytest
from pds_core.routing_models import ModuleWorkRef
from test_issue133_a2_synthetic_report9_generation import (
    PERIOD,
    WORK,
    _build,
    _install_authorized_source_seams,
    _metric,
    _synthetic_attempt,
)

import meridian.benchmark_current_analysis as current
from meridian.evidence import EvidenceItem, NativePointValue


def _attempt(
    student: str, work: ModuleWorkRef, possible: int, *, correct: bool
) -> tuple[EvidenceItem, ...]:
    rows = _synthetic_attempt(student, "attempt_1", correct=correct)
    return tuple(
        cast(
            EvidenceItem,
            NS(
                **(
                    vars(item)
                    | {
                        "item_id": f"{work.work_id}_{item.item_id}",
                        "provenance": NS(work=work),
                        "value": (
                            NativePointValue(possible if correct else 0, possible)
                            if item.result_kind == "attempt_points"
                            else item.value
                        ),
                    }
                )
            ),
        )
        for item in rows
    )


def test_possible_point_families_and_distinct_representation() -> None:
    observed = {
        "synthetic_01": _attempt("synthetic_01", WORK, 6, correct=True),
        "synthetic_02": _attempt("synthetic_02", WORK, 10, correct=False),
        "synthetic_03": _attempt("synthetic_03", WORK, 6, correct=False),
    }
    admitted = {key: observed[key] for key in ("synthetic_01", "synthetic_02")}
    families, represented = current._native_point_families(
        "ScoreForm / work", observed, admitted
    )
    assert represented == {"synthetic_01", "synthetic_02"}
    assert len(families) == 2
    by_label = {family.label: family for family in families}
    six = by_label["ScoreForm / work / 6 possible points"]
    ten = by_label["ScoreForm / work / 10 possible points"]
    assert six.observed_students == 2
    assert six.represented_students == 1
    assert six.score_counts == (("6/6", 1),)
    assert ten.observed_students == ten.represented_students == 1
    assert ten.score_counts == (("0/10", 1),)


def test_builder_separates_two_publications_without_double_counting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    diagnostics, _ = _install_authorized_source_seams(monkeypatch)
    other = ModuleWorkRef("scoreform", WORK.class_id, "assessment_2")
    works = (WORK, other)
    memberships = tuple(
        NS(
            decision=NS(
                academic_period=NS(period=PERIOD, calendar_revision=1),
                work_reference=NS(work=work, registration_revision=1),
                membership_revision=1,
            ),
            decision_sha256=character * 64,
        )
        for work, character in zip(works, ("a", "b"), strict=True)
    )
    publications = {
        work: NS(
            catalog_publication=NS(work=work),
            publication_id=f"pub_{character * 32}",
        )
        for work, character in zip(works, ("1", "2"), strict=True)
    }
    evidence = {
        publications[WORK].publication_id: _attempt(
            "synthetic_01", WORK, 6, correct=True
        ),
        publications[other].publication_id: (
            *_attempt("synthetic_01", other, 10, correct=False),
            *_attempt("synthetic_02", other, 10, correct=True),
        ),
    }

    def discover(_root, request):
        work = next(
            value for value in works if value.work_id == request.query.work_id
        )
        return NS(candidates=(publications[work],))

    def prepare(_root, candidate, **kwargs):
        assert kwargs["authorization_purpose_id"] == "teacher_reporting"
        return NS(
            canonical_context=NS(
                referenced_registration=NS(registration_revision=1),
                publication=NS(
                    publication_id=candidate.publication_id,
                    manifest_digest="d" * 64,
                ),
            ),
            projection_request=candidate.publication_id,
            producer_profile=object(),
        )

    monkeypatch.setattr(
        current, "list_selected_included_grade_item_memberships", lambda *_: memberships
    )
    monkeypatch.setattr(current, "discover_publication_candidates", discover)
    monkeypatch.setattr(current, "prepare_publication_invocation", prepare)
    monkeypatch.setattr(
        diagnostics.adapter_registry,
        "invoke",
        lambda request, *_args, **_kwargs: NS(items=evidence[request]),
    )
    preview = _build(tmp_path, diagnostics)
    assert _metric(preview, "Students with a valid result") == "2"
    assert _metric(preview, "Students represented in native scores") == "2"
    assert _metric(preview, "Valid results without native score representation") == "0"
    assert _metric(preview, "6/6") == "1"
    assert _metric(preview, "0/10") == "1"
    assert _metric(preview, "10/10") == "1"
    assert _metric(preview, "Question coverage scope") == "12"
    rows = [
        row for row in preview.rows if row.values[2] == "Complete question coverage"
    ]
    assert len({row.values[1] for row in rows}) == 12
    for row in rows:
        subject = row.values[1] or ""
        if "assessment_2" in subject:
            assert row.values[3] == "1/2 incorrect (50.0%)"
        else:
            assert row.values[3] == "0/1 incorrect (0.0%)"
    family_rows = [
        row for row in preview.rows if row.values[2] == "Native family coverage"
    ]
    assert len(family_rows) == 2
