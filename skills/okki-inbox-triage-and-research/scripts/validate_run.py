"""Fail-closed validator for a portable OKKI run directory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from run_contract import validate_counts


def _read_json(path: Path):
    if not path.is_file():
        raise ValueError(f"missing artifact: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_run(run_dir: Path) -> dict[str, object]:
    manifest = _read_json(run_dir / "run_manifest.json")
    ledger = _read_json(run_dir / "mail_ledger.json")
    if not isinstance(ledger, list):
        raise ValueError("mail_ledger.json must be a list")

    frozen_ids = tuple(str(value) for value in manifest.get("frozen_mail_ids", []))
    ledger_ids = tuple(str(row.get("mail_id") or "") for row in ledger)
    if not frozen_ids or len(frozen_ids) != len(set(frozen_ids)):
        raise ValueError("frozen_mail_ids must be non-empty and unique")
    if set(frozen_ids) != set(ledger_ids) or len(ledger_ids) != len(set(ledger_ids)):
        raise ValueError("frozen IDs and unique ledger IDs must match")

    primary_rows = [row for row in ledger if row.get("final_class") == "valid_primary"]
    duplicate_rows = [row for row in ledger if row.get("final_class") == "duplicate"]
    grades = {key: sum(row.get("grade") == key for row in primary_rows) for key in ("AA", "A", "B", "C")}
    deleted = {key: sum(row.get("final_class") == key for row in ledger) for key in ("D", "E", "N")}
    counts = validate_counts(
        processed=len(ledger),
        valid_primary=len(primary_rows),
        duplicate=len(duplicate_rows),
        grades=grades,
        deleted=deleted,
    )

    incomplete = [row["mail_id"] for row in ledger if row.get("status") != "completed"]
    unverified = [row["mail_id"] for row in ledger if not row.get("browser_verified")]
    bad_duplicates = [
        row["mail_id"]
        for row in duplicate_rows
        if row.get("final_labels") != ["重复邮件"] or row.get("deleted")
    ]
    bad_trash = [
        row["mail_id"]
        for row in ledger
        if row.get("final_class") in {"D", "E", "N"}
        and not (row.get("deleted") and row.get("trash_label_verified"))
    ]
    missing_reports = [
        row["mail_id"]
        for row in primary_rows
        if not row.get("report_path") or not (run_dir / str(row["report_path"])).is_file()
    ]
    failures = {
        "incomplete": incomplete,
        "browser_unverified": unverified,
        "invalid_duplicate_state": bad_duplicates,
        "invalid_deleted_state": bad_trash,
        "missing_reports": missing_reports,
    }
    failed = {key: value for key, value in failures.items() if value}
    if failed:
        raise ValueError(json.dumps(failed, ensure_ascii=False))

    return {
        "status": "pass",
        "run_id": manifest.get("run_id"),
        "counts": counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, type=Path)
    args = parser.parse_args()
    result = validate_run(args.run_dir.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
