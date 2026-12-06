"""Issue #133 A1: audited Report 9 reasons reach teachers without leaking exceptions."""

from __future__ import annotations

from datetime import UTC, datetime
from io import StringIO
from types import SimpleNamespace
from typing import Any

import pytest

from meridian.benchmark_current_analysis import (
    BenchmarkPopulationReview,
    CurrentBenchmarkUnavailableError,
)
from meridian.menu_reports import run_reports_menu
from meridian.report_guided_selection import ReportOption, ReportPreparedSelection
from meridian.report_menu_execution import (
    LiveReportMenuExecutor,
    ReportMenuBenchmarkPrerequisiteError,
    ReportMenuExecutionError,
)

NOW = datetime(2026, 10, 14, 15, tzinfo=UTC)
BENCHMARK = ReportPreparedSelection("benchmark_analysis_instructional_response", ())
OTHER_REPORT = ReportPreparedSelection("class_standards_profile", ())

KNOWN_REASONS = (
    "Set up evidence access before generating this benchmark report.",
    "This assessment is no longer an active Grade Item.",
    "Include a published assessment in this Grade Item and marking "
    "period before generating Report 9. A ReportingSnapshot is not needed.",
    "Too many current publications; narrow the assessment first.",
    "The current publication no longer matches the selected work.",
    "The assessment membership references an older work revision. "
    "Review its membership before running Report 9.",
    "Published evidence names a student absent from the Core roster.",
    "The reviewed assessment population changed. Review it again.",
    "Conflicting published evidence identities were observed.",
    "The selected Grade Item uses different proficiency scales. "
    "Reconcile the scales before generating this report.",
    "The configured proficiency-scale revision changed.",
    "Choose one current proficiency scale for the class first.",
)


def _stub_live_execution(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    """Exercise the real controller exception boundary without workspace reads."""
    monkeypatch.setattr(LiveReportMenuExecutor, "_context", lambda *_: object())
    monkeypatch.setattr(LiveReportMenuExecutor, "_selection_witness", lambda *_: "same")

    def fail(*_args: object) -> Any:
        raise failure

    monkeypatch.setattr(LiveReportMenuExecutor, "_build", fail)


@pytest.mark.parametrize("message", KNOWN_REASONS)
def test_benchmark_build_preserves_static_prerequisite_and_original_cause(
    monkeypatch: pytest.MonkeyPatch, message: str
) -> None:
    failure = CurrentBenchmarkUnavailableError(message)
    _stub_live_execution(monkeypatch, failure)
    with pytest.raises(ReportMenuBenchmarkPrerequisiteError) as caught:
        LiveReportMenuExecutor().build(BENCHMARK)
    assert str(caught.value) == message
    assert caught.value.__cause__ is failure
    assert caught.value.code == "teacher_reports.benchmark_prerequisite"


def test_benchmark_save_revalidation_preserves_audited_prerequisite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = KNOWN_REASONS[2]
    failure = CurrentBenchmarkUnavailableError(message)
    _stub_live_execution(monkeypatch, failure)
    preview = SimpleNamespace(generated_at=NOW, preview_sha256="a" * 64)
    with pytest.raises(ReportMenuBenchmarkPrerequisiteError) as caught:
        LiveReportMenuExecutor().revalidate(
            BENCHMARK,
            preview,  # type: ignore[arg-type]
        )
    assert str(caught.value) == message
    assert caught.value.__cause__ is failure


@pytest.mark.parametrize(
    "failure",
    (
        CurrentBenchmarkUnavailableError("Private path C:/teacher/secret.json"),
        RuntimeError("Private path C:/teacher/secret.json"),
        OSError("Private path C:/teacher/secret.json"),
    ),
)
def test_unreviewed_or_arbitrary_failures_remain_generic(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    _stub_live_execution(monkeypatch, failure)
    with pytest.raises(ReportMenuExecutionError) as caught:
        LiveReportMenuExecutor().build(BENCHMARK)
    assert type(caught.value) is ReportMenuExecutionError
    assert "Private path" not in str(caught.value)
    assert "verified current records" in str(caught.value)
    assert caught.value.__cause__ is failure


def test_known_report9_reason_cannot_leak_through_unrelated_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failure = CurrentBenchmarkUnavailableError(KNOWN_REASONS[0])
    _stub_live_execution(monkeypatch, failure)
    with pytest.raises(ReportMenuExecutionError) as caught:
        LiveReportMenuExecutor().build(OTHER_REPORT)
    assert type(caught.value) is ReportMenuExecutionError
    assert "Set up evidence access" not in str(caught.value)


def test_unaudited_message_cannot_be_wrapped_as_public_prerequisite() -> None:
    with pytest.raises(ValueError, match="Unrecognized benchmark prerequisite"):
        ReportMenuBenchmarkPrerequisiteError(
            "Private student record /teacher/student.csv"
        )


class _Catalog:
    def options(
        self,
        *,
        report_kind: str,
        scope: str,
        selected: object,
    ) -> tuple[ReportOption, ...]:
        del report_kind, selected
        options = {
            "class": ReportOption("class_1", "English 11"),
            "period": ReportOption("mp1", "Marking Period 1"),
            "grade_item": ReportOption("grade_1", "Scene, Summary, and Pacing Check"),
        }
        return (options[scope],)


class _ScriptedInput:
    def __init__(self, *responses: str) -> None:
        self.responses = iter(responses)

    def __call__(self, prompt: str) -> str:
        del prompt
        return next(self.responses)


def test_real_reports_menu_displays_actionable_prerequisite_not_generic_error() -> None:
    output = StringIO()

    def report(_prepared: ReportPreparedSelection) -> None:
        raise ReportMenuBenchmarkPrerequisiteError(KNOWN_REASONS[2])

    run_reports_menu(
        input_fn=_ScriptedInput("9", "1", "1", "1", "1", "1", "", "b", "b"),
        output=output,
        clear_fn=lambda: None,
        catalog=_Catalog(),  # type: ignore[arg-type]
        on_prepared=report,
    )
    shown = output.getvalue()
    assert "Include a published assessment in this Grade Item" in shown
    assert "A ReportingSnapshot is not needed" in shown
    assert "No report was generated or saved." in shown
    assert "choose another exact checkpoint" not in shown.lower()


def test_reports_menu_still_redacts_arbitrary_callback_failure() -> None:
    output = StringIO()

    def report(_prepared: ReportPreparedSelection) -> None:
        raise RuntimeError("Private path C:/teacher/secret.json")

    run_reports_menu(
        input_fn=_ScriptedInput("9", "1", "1", "1", "1", "1", "", "b", "b"),
        output=output,
        clear_fn=lambda: None,
        catalog=_Catalog(),  # type: ignore[arg-type]
        on_prepared=report,
    )
    shown = output.getvalue()
    assert "The report could not be generated" in shown
    assert "Private path" not in shown


@pytest.mark.parametrize("choice", ("b", "1"))
def test_reports_menu_reviews_population_once_before_retry(choice: str) -> None:
    from meridian.report_menu_execution import ReportMenuPopulationReviewRequired

    output = StringIO()
    reviewed: list[str | None] = []
    review = BenchmarkPopulationReview("a" * 64, 28, 28, ("synthetic_departed",))

    def report(prepared: ReportPreparedSelection) -> None:
        reviewed.append(prepared.population_review_sha256)
        if prepared.population_review_sha256 is None:
            raise ReportMenuPopulationReviewRequired(review)

    run_reports_menu(
        input_fn=_ScriptedInput("9", "1", "1", "1", "1", "1", choice, "b", "b"),
        output=output,
        clear_fn=lambda: None,
        catalog=_Catalog(),  # type: ignore[arg-type]
        on_prepared=report,
    )
    shown = output.getvalue()
    assert "Review assessment population" in shown
    assert "synthetic_departed" in shown
    assert "Their enrollment history is not verified by Core." in shown
    assert reviewed == ([None, "a" * 64] if choice == "1" else [None])
