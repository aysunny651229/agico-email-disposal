"""Validate a report-producer package against its original private input."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from pypdf import PdfReader

from produce_reports import _load_customers
from redact_customer_report import derive_supply_chain_payload, validate_redacted_pdf


EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _text(path: Path) -> str:
    reader = PdfReader(path)
    metadata = "\n".join(str(value or "") for value in (reader.metadata or {}).values())
    return "\n".join(page.extract_text() or "" for page in reader.pages) + "\n" + metadata


def validate_package(input_path: Path, manifest_path: Path) -> list[str]:
    customers = _load_customers(input_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = manifest_path.parent
    errors: list[str] = []
    expected_ids = [str(item["mail_id"]).strip() for item in customers]
    if manifest.get("source_order") != expected_ids:
        errors.append("source order differs from input")
    if manifest.get("customer_count") != len(customers):
        errors.append("customer count differs from input")
    rows = manifest.get("customers")
    if not isinstance(rows, list) or len(rows) != len(customers):
        return errors + ["customer artifact rows differ from input"]

    for payload, row in zip(customers, rows):
        mail_id = str(payload["mail_id"]).strip()
        if row.get("mail_id") != mail_id:
            errors.append(f"artifact order mismatch: {mail_id}")
            continue
        sales = root / str(row.get("sales_pdf") or "")
        supply = root / str(row.get("supply_chain_pdf") or "")
        for audience, path, hash_key in (
            ("sales", sales, "sales_sha256"),
            ("supply_chain", supply, "supply_chain_sha256"),
        ):
            if not path.is_file():
                errors.append(f"missing {audience} PDF: {mail_id}")
            elif _sha256(path) != row.get(hash_key):
                errors.append(f"hash mismatch for {audience} PDF: {mail_id}")
        if sales.is_file() and EMAIL_RE.search(_text(sales)):
            errors.append(f"sales email privacy failure: {mail_id}")
        if supply.is_file():
            _, forbidden = derive_supply_chain_payload(payload)
            failures = validate_redacted_pdf(supply, forbidden)
            if failures:
                errors.append(f"supply-chain privacy failure: {mail_id}")

    merged = manifest.get("merged") or {}
    if customers:
        for audience, pdf_key, manifest_key in (
            ("sales", "sales_pdf", "sales_manifest"),
            ("supply_chain", "supply_chain_pdf", "supply_chain_manifest"),
        ):
            merged_pdf = root / str(merged.get(pdf_key) or "")
            merge_manifest_path = root / str(merged.get(manifest_key) or "")
            if not merged_pdf.is_file() or not merge_manifest_path.is_file():
                errors.append(f"missing merged {audience} artifacts")
                continue
            merge_manifest = json.loads(merge_manifest_path.read_text(encoding="utf-8"))
            source_ids = [str(item.get("mail_id")) for item in merge_manifest.get("sources", [])]
            if source_ids != expected_ids:
                errors.append(f"merged {audience} source order mismatch")
            expected_pages = sum(int(item.get("page_count") or 0) for item in merge_manifest["sources"])
            if len(PdfReader(merged_pdf).pages) != expected_pages:
                errors.append(f"merged {audience} page count mismatch")
    elif any(merged.get(key) is not None for key in ("sales_pdf", "supply_chain_pdf")):
        errors.append("empty input must not create merged PDFs")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    try:
        errors = validate_package(args.input.resolve(), args.manifest.resolve())
    except Exception as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    if errors:
        raise SystemExit("REPORT_PACKAGE_VALID=FAIL\n" + "\n".join(f"- {item}" for item in errors))
    print("REPORT_PACKAGE_VALID=PASS")


if __name__ == "__main__":
    main()
