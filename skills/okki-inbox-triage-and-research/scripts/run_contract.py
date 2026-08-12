"""Deterministic helpers for frozen OKKI mail runs."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, Mapping, Sequence


def _mail_id(row: Mapping[str, object]) -> str:
    value = str(row.get("mail_id") or "").strip()
    if not value:
        raise ValueError("every indexed row requires mail_id")
    return value


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("received_at must be a non-empty ISO-8601 string")
    parsed = datetime.fromisoformat(value.strip())
    if parsed.tzinfo is None:
        raise ValueError("received_at must include a timezone")
    return parsed


def in_frozen_window(
    row: Mapping[str, object], *, start: datetime, end: datetime
) -> bool:
    """Return half-open window membership based only on received_at."""

    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("window boundaries must include timezones")
    if end <= start:
        raise ValueError("end must be later than start")
    received_at = _parse_timestamp(row.get("received_at"))
    return start <= received_at < end


def _unique_id_set(snapshot: Sequence[Mapping[str, object]]) -> frozenset[str]:
    ids = [_mail_id(row) for row in snapshot]
    if len(ids) != len(set(ids)):
        raise ValueError("index snapshot contains duplicate mail_id values")
    return frozenset(ids)


def index_is_stable(
    first: Sequence[Mapping[str, object]], second: Sequence[Mapping[str, object]]
) -> bool:
    """Two complete snapshots are stable when their unique ID sets match."""

    return _unique_id_set(first) == _unique_id_set(second)


def freeze_index(
    snapshots: Sequence[Sequence[Mapping[str, object]]],
) -> tuple[str, ...]:
    """Freeze the final snapshot order after two identical complete snapshots."""

    if len(snapshots) < 2:
        raise ValueError("at least two complete index snapshots are required")
    previous, current = snapshots[-2], snapshots[-1]
    if not index_is_stable(previous, current):
        raise ValueError("index snapshots are not stable")
    _unique_id_set(current)
    return tuple(_mail_id(row) for row in current)


def post_freeze_disposition(
    row: Mapping[str, object], frozen_ids: Iterable[str]
) -> str:
    """Keep a frozen run immutable; later list scans handle unseen mail normally."""

    mail_id = _mail_id(row)
    return "already_frozen" if mail_id in set(frozen_ids) else "ignore_current_run"


def validate_counts(
    *,
    processed: int,
    valid_primary: int,
    duplicate: int,
    c1: int = 0,
    grades: Mapping[str, int],
    deleted: Mapping[str, int],
) -> dict[str, object]:
    """Validate the user's exact reconciliation equations or raise ValueError."""

    grade_keys = ("AA", "A", "B", "C")
    delete_keys = ("D", "E", "N")
    grade_total = sum(int(grades.get(key, 0)) for key in grade_keys)
    deleted_total = sum(int(deleted.get(key, 0)) for key in delete_keys)
    expected_processed = int(valid_primary) + int(duplicate) + int(c1) + deleted_total
    if int(processed) != expected_processed:
        raise ValueError(
            f"processed mismatch: {processed} != "
            f"{valid_primary}+{duplicate}+{c1}+{deleted_total}"
        )
    if int(valid_primary) != grade_total:
        raise ValueError(f"valid_primary mismatch: {valid_primary} != grade sum {grade_total}")
    return {
        "status": "pass",
        "processed": int(processed),
        "valid_primary": int(valid_primary),
        "duplicate": int(duplicate),
        "c1": int(c1),
        "deleted": deleted_total,
        "grades": {key: int(grades.get(key, 0)) for key in grade_keys},
        "deleted_classes": {key: int(deleted.get(key, 0)) for key in delete_keys},
    }
