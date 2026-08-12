"""Fail-closed validator for a portable OKKI run directory."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from pypdf import PdfReader

from run_contract import validate_counts


def _read_json(path: Path):
    if not path.is_file():
        raise ValueError(f"missing artifact: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pdf_page_count(path: Path, *, required_mail_id: str | None = None) -> int:
    if path.suffix.lower() != ".pdf" or not path.is_file():
        raise ValueError(f"missing PDF report: {path}")
    reader = PdfReader(path)
    if not reader.pages:
        raise ValueError(f"PDF report has no pages: {path}")
    if required_mail_id:
        extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        if required_mail_id not in extracted:
            raise ValueError(f"PDF report mail_id mismatch: {path}")
    return len(reader.pages)


def _validate_reports(run_dir: Path, manifest: dict[str, object], primary_rows: list[dict[str, object]]) -> list[str]:
    failures: list[str] = []
    report_by_mail: dict[str, Path] = {}
    page_by_mail: dict[str, int] = {}
    for row in primary_rows:
        mail_id = str(row.get("mail_id") or "")
        report_path = row.get("report_path")
        if not report_path:
            failures.append(f"{mail_id}:missing individual PDF path")
            continue
        path = run_dir / str(report_path)
        try:
            page_by_mail[mail_id] = _pdf_page_count(path, required_mail_id=mail_id)
            report_by_mail[mail_id] = path
        except ValueError as exc:
            failures.append(str(exc))

    if not primary_rows:
        if manifest.get("merged_report_path") or manifest.get("merged_report_manifest_path"):
            failures.append("merged report must be null when valid_primary=0")
        if manifest.get("supply_chain_merged_report_path") or manifest.get(
            "supply_chain_merged_report_manifest_path"
        ):
            failures.append("supply-chain merged report must be null when valid_primary=0")
        return failures

    order = [str(value) for value in manifest.get("merged_report_order", [])]
    expected_ids = {str(row.get("mail_id") or "") for row in primary_rows}
    if len(order) != len(set(order)) or set(order) != expected_ids:
        failures.append("merged_report_order must uniquely match valid primary mail IDs")
        return failures
    merged_value = manifest.get("merged_report_path")
    merge_manifest_value = manifest.get("merged_report_manifest_path")
    if not merged_value or not merge_manifest_value:
        failures.append("merged PDF path and merged manifest path are required")
        return failures
    merged_path = run_dir / str(merged_value)
    merge_manifest_path = run_dir / str(merge_manifest_value)
    try:
        merged_pages = _pdf_page_count(merged_path)
        merge_data = _read_json(merge_manifest_path)
    except ValueError as exc:
        failures.append(str(exc))
        return failures

    sources = merge_data.get("sources")
    if not isinstance(sources, list):
        failures.append("merged report manifest sources must be a list")
        return failures
    if [str(item.get("mail_id") or "") for item in sources] != order:
        failures.append("merged report source mail-ID order mismatch")
    expected_names = [report_by_mail[mail_id].name for mail_id in order if mail_id in report_by_mail]
    if [str(item.get("path") or "") for item in sources] != expected_names:
        failures.append("merged report source path order mismatch")
    for item in sources:
        mail_id = str(item.get("mail_id") or "")
        path = report_by_mail.get(mail_id)
        if path and item.get("sha256") != _sha256(path):
            failures.append(f"merged source hash mismatch: {mail_id}")
        if mail_id in page_by_mail and int(item.get("page_count") or -1) != page_by_mail[mail_id]:
            failures.append(f"merged source page count mismatch: {mail_id}")
    expected_pages = sum(page_by_mail.values())
    if merged_pages != expected_pages or int(merge_data.get("page_count") or -1) != expected_pages:
        failures.append("merged PDF page count does not equal individual PDF page sum")
    if int(merge_data.get("source_count") or -1) != len(primary_rows):
        failures.append("merged PDF source count does not equal valid primary count")
    if merge_data.get("output_sha256") != _sha256(merged_path):
        failures.append("merged PDF hash mismatch")
    if manifest.get("report_contract_version") == 2:
        failures.extend(_validate_supply_chain_reports(run_dir, manifest, primary_rows, order))
    return failures


def _validate_supply_chain_reports(
    run_dir: Path,
    manifest: dict[str, object],
    primary_rows: list[dict[str, object]],
    order: list[str],
) -> list[str]:
    failures: list[str] = []
    report_by_mail: dict[str, Path] = {}
    page_by_mail: dict[str, int] = {}
    for row in primary_rows:
        mail_id = str(row.get("mail_id") or "")
        if row.get("supply_chain_redaction_status") != "pass":
            failures.append(f"{mail_id}:supply-chain redaction check not passed")
        value = row.get("supply_chain_report_path")
        if not value:
            failures.append(f"{mail_id}:missing supply-chain individual PDF path")
            continue
        path = run_dir / str(value)
        try:
            page_by_mail[mail_id] = _pdf_page_count(path, required_mail_id=mail_id)
            report_by_mail[mail_id] = path
        except ValueError as exc:
            failures.append(str(exc))
    merged_value = manifest.get("supply_chain_merged_report_path")
    merge_manifest_value = manifest.get("supply_chain_merged_report_manifest_path")
    if not merged_value or not merge_manifest_value:
        failures.append("supply-chain merged PDF path and manifest path are required")
        return failures
    try:
        merged_path = run_dir / str(merged_value)
        merged_pages = _pdf_page_count(merged_path)
        merge_data = _read_json(run_dir / str(merge_manifest_value))
    except ValueError as exc:
        failures.append(str(exc))
        return failures
    sources = merge_data.get("sources")
    if not isinstance(sources, list):
        failures.append("supply-chain merged report manifest sources must be a list")
        return failures
    if merge_data.get("audience") != "supply_chain":
        failures.append("supply-chain merge manifest audience mismatch")
    if [str(item.get("mail_id") or "") for item in sources] != order:
        failures.append("supply-chain merged report source mail-ID order mismatch")
    expected_names = [report_by_mail[mail_id].name for mail_id in order if mail_id in report_by_mail]
    if [str(item.get("path") or "") for item in sources] != expected_names:
        failures.append("supply-chain merged report source path order mismatch")
    for item in sources:
        mail_id = str(item.get("mail_id") or "")
        path = report_by_mail.get(mail_id)
        if path and item.get("sha256") != _sha256(path):
            failures.append(f"supply-chain merged source hash mismatch: {mail_id}")
    expected_pages = sum(page_by_mail.values())
    if merged_pages != expected_pages or int(merge_data.get("page_count") or -1) != expected_pages:
        failures.append("supply-chain merged PDF page count mismatch")
    if int(merge_data.get("source_count") or -1) != len(primary_rows):
        failures.append("supply-chain merged PDF source count mismatch")
    if merge_data.get("output_sha256") != _sha256(merged_path):
        failures.append("supply-chain merged PDF hash mismatch")
    return failures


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
    c1_rows = [row for row in ledger if row.get("final_class") == "C1"]
    grades = {key: sum(row.get("grade") == key for row in primary_rows) for key in ("AA", "A", "B", "C")}
    deleted = {key: sum(row.get("final_class") == key for row in ledger) for key in ("D", "E", "N")}
    counts = validate_counts(
        processed=len(ledger),
        valid_primary=len(primary_rows),
        duplicate=len(duplicate_rows),
        c1=len(c1_rows),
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
    bad_c1 = [
        row["mail_id"]
        for row in c1_rows
        if row.get("final_labels") != ["C1类待核验"]
        or row.get("deleted")
        or row.get("grade") not in (None, "")
        or row.get("report_path")
        or row.get("supply_chain_report_path")
    ]
    bad_trash = [
        row["mail_id"]
        for row in ledger
        if row.get("final_class") in {"D", "E", "N"}
        and not (row.get("deleted") and row.get("trash_label_verified"))
    ]
    report_failures = _validate_reports(run_dir, manifest, primary_rows)
    failures = {
        "incomplete": incomplete,
        "browser_unverified": unverified,
        "invalid_duplicate_state": bad_duplicates,
        "invalid_c1_state": bad_c1,
        "invalid_deleted_state": bad_trash,
        "report_failures": report_failures,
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
