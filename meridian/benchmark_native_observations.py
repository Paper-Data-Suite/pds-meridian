"""Producer-native non-point observation summaries for Report 9.

No grade reduction, inferred student attribution or interpretation of an
ordinal scale. The input is current authorized projection plus admitted rows.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass, field

from meridian.benchmark_analysis import BenchmarkNativeObservationFamily
from meridian.evidence import (
    EvidenceItem,
    NativeScalarValue,
    NativeScaledValue,
    NativeStateValue,
)


def is_current_native_evidence(item: EvidenceItem) -> bool:
    """Concord emits historical Score records too; require its native current flag."""
    if item.provenance.work.module_id != "concord":
        return True
    if item.result_kind not in {"standard_backed_score", "local_score"}:
        return False
    states = tuple(
        ref.identifier
        for ref in item.provenance.native.references
        if ref.kind == "score_current_state"
    )
    return states == ("current",)


@dataclass(slots=True)
class _ObservationCounts:
    observed: int = 0
    subjects: set[str] = field(default_factory=set)
    admitted_subjects: set[str] = field(default_factory=set)
    values: Counter[str] = field(default_factory=Counter)


def _identity_digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _value_family(item: EvidenceItem) -> tuple[str, str] | None:
    value = item.value
    if isinstance(value, NativeScaledValue):
        scale = value.scale
        # Full immutable scale identity includes ordered levels, revision,
        # lineage, labels and native scalar types.
        identity = _identity_digest(asdict(scale))
        return (
            f"scale {scale.scale_id} [{identity}]",
            json.dumps(value.value, ensure_ascii=False),
        )
    if isinstance(value, NativeStateValue):
        return "native state (not scored)", value.code
    if (
        isinstance(value, NativeScalarValue)
        and type(value.value) is bool
        and item.result_kind in {"standard_applicability", "standard_evidence_presence"}
    ):
        return "native observation flag", json.dumps(value.value)
    return None


def _observation_identity(
    source_label: str, item: EvidenceItem, family: str
) -> tuple[str, str]:
    """Return an exact internal grouping key and a readable display label."""
    target = item.target
    references = tuple(
        (ref.kind, ref.identifier, ref.sequence)
        for ref in item.provenance.native.references
        if ref.kind in {"activity", "criterion", "session", "scoring_scale"}
    )
    # Individual student IDs and per-submission review-unit IDs never enter
    # aggregate row labels. Review units remain records, not student grades.
    parts = (
        item.result_kind,
        target.target_kind,
        target.owning_system,
        target.contract_version,
        target.standard_ids,
        target.sequence,
        references,
        family,
    )
    scope = [item.result_kind.replace("_", " "), target.target_kind]
    if target.standard_ids:
        scope.append("standards " + ", ".join(target.standard_ids))
    if target.sequence is not None:
        scope.append(f"unit sequence {target.sequence}")
    scope.extend(kind.replace("_", " ") for kind, _, _ in references)
    if isinstance(item.value, NativeScaledValue):
        scale = item.value.scale
        scale_label = scale.name or "native rating scale"
        if scale.revision is not None:
            scale_label += f" (revision {scale.revision})"
        scope.append(scale_label)
    else:
        scope.append(family)
    # Keep the complete identity private; ordinal labels distinguish otherwise
    # identical display groups without requiring a teacher to read a hash.
    display = f"{source_label} / " + " / ".join(scope)
    return _identity_digest((source_label, parts)), display


def build_native_observation_families(
    source_label: str,
    observed: tuple[EvidenceItem, ...],
    admitted: dict[str, tuple[EvidenceItem, ...]],
    roster_ids: set[str],
) -> tuple[BenchmarkNativeObservationFamily, ...]:
    """Count only exact admitted current native records; report other coverage.

    Shared or historical observations are counted as records observed, with
    no value or individual attribution. A review unit is not a ScoreForm
    question or attempt, and a Concord Score's native state is not a zero.
    """
    admitted_ids = {item.item_id for evidence in admitted.values() for item in evidence}
    families: dict[str, _ObservationCounts] = {}
    display_labels: dict[str, str] = {}
    for item in observed:
        if item.provenance.work.module_id not in {"quillan", "concord"}:
            continue
        subject = item.subject
        if subject is not None and subject.student_id not in roster_ids:
            continue
        current = is_current_native_evidence(item)
        if subject is None:
            state = "current" if current else "historical or unverified"
            label = f"{source_label} / Shared or unassigned records ({state})"
            row = families.setdefault(label, _ObservationCounts())
            row.observed += 1
            continue
        if not current:
            label = f"{source_label} / Historical or unverified individual records"
            row = families.setdefault(label, _ObservationCounts())
            row.observed += 1
            row.subjects.add(subject.student_id)
            continue
        descriptor = _value_family(item)
        if descriptor is None:
            label = f"{source_label} / Other native individual observations"
            row = families.setdefault(label, _ObservationCounts())
            row.observed += 1
            row.subjects.add(subject.student_id)
            continue
        family, value = descriptor
        label, display = _observation_identity(source_label, item, family)
        display_labels[label] = display
        row = families.setdefault(label, _ObservationCounts())
        row.observed += 1
        row.subjects.add(subject.student_id)
        if item.item_id in admitted_ids:
            row.values[value] += 1
            row.admitted_subjects.add(subject.student_id)
    return tuple(
        BenchmarkNativeObservationFamily(
            (
                f"{display_labels[label]} / group {index}"
                if label in display_labels
                else label
            ),
            counts.observed,
            len(counts.subjects),
            len(counts.admitted_subjects),
            tuple(sorted(counts.values.items())),
        )
        for index, (label, counts) in enumerate(sorted(families.items()), start=1)
    )
