"""Build a complete, audited dual-audience customer report package."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

from build_customer_report_pdf import build_report
from merge_customer_reports import merge_reports
from redact_customer_report import derive_supply_chain_payload, validate_redacted_pdf


EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pdf_text(path: Path) -> str:
    reader = PdfReader(path)
    metadata = "\n".join(str(value or "") for value in (reader.metadata or {}).values())
    pages = "\n".join(page.extract_text() or "" for page in reader.pages)
    return f"{pages}\n{metadata}"


def _load_customers(path: Path) -> list[dict[str, object]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        customers = raw
    elif isinstance(raw, dict) and isinstance(raw.get("customers"), list):
        customers = raw["customers"]
    elif isinstance(raw, dict):
        customers = [raw]
    else:
        raise ValueError("input must be a customer object, a list, or {'customers': [...]}")
    if not all(isinstance(item, dict) for item in customers):
        raise ValueError("every customer payload must be an object")
    mail_ids = [str(item.get("mail_id") or "").strip() for item in customers]
    if any(not mail_id for mail_id in mail_ids):
        raise ValueError("every customer payload requires mail_id")
    duplicates = sorted({mail_id for mail_id in mail_ids if mail_ids.count(mail_id) > 1})
    if duplicates:
        raise ValueError(f"duplicate mail_id: {', '.join(duplicates)}")
    return customers


def _safe_component(value: object) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value).strip()).strip("._")
    if not cleaned:
        raise ValueError("mail_id/run_id has no safe filename characters")
    return cleaned[:120]


def _artifact(path: Path, root: Path) -> dict[str, object]:
    return {
        "path": path.relative_to(root).as_posix(),
        "sha256": _sha256(path),
        "page_count": len(PdfReader(path).pages),
    }


def produce_package(
    input_path: Path,
    output_dir: Path,
    run_id: str,
    *,
    font_path: Path | None = None,
    overwrite: bool = False,
) -> dict[str, object]:
    customers = _load_customers(input_path)
    output_dir = output_dir.resolve()
    manifest_path = output_dir / "report_package_manifest.json"
    if manifest_path.exists() and not overwrite:
        raise ValueError(f"report package already exists: {manifest_path}; use --overwrite")

    sales_dir = output_dir / "sales"
    supply_dir = output_dir / "supply_chain"
    sales_dir.mkdir(parents=True, exist_ok=True)
    supply_dir.mkdir(parents=True, exist_ok=True)

    customer_rows: list[dict[str, object]] = []
    sales_pdfs: list[Path] = []
    supply_pdfs: list[Path] = []

    for payload in customers:
        mail_id = str(payload["mail_id"]).strip()
        stem = _safe_component(mail_id)

        sales_payload = dict(payload)
        sales_payload["report_audience"] = "sales"
        sales_payload["report_purpose"] = "外销员用"
        sales_pdf = sales_dir / f"customer_{stem}.pdf"
        build_report(sales_payload, sales_pdf, font_path)
        sales_text = _pdf_text(sales_pdf)
        if EMAIL_RE.search(sales_text):
            raise ValueError(f"external-sales PDF contains an email address: {mail_id}")

        supply_payload, forbidden = derive_supply_chain_payload(payload)
        supply_pdf = supply_dir / f"customer_{stem}_supply-chain.pdf"
        build_report(supply_payload, supply_pdf, font_path)
        privacy_failures = validate_redacted_pdf(supply_pdf, forbidden)
        if privacy_failures:
            raise ValueError(
                f"supply-chain privacy validation failed for {mail_id}: "
                + ", ".join(privacy_failures)
            )

        sales_pdfs.append(sales_pdf)
        supply_pdfs.append(supply_pdf)
        customer_rows.append(
            {
                "mail_id": mail_id,
                "sales_pdf": sales_pdf.relative_to(output_dir).as_posix(),
                "sales_sha256": _sha256(sales_pdf),
                "sales_page_count": len(PdfReader(sales_pdf).pages),
                "supply_chain_pdf": supply_pdf.relative_to(output_dir).as_posix(),
                "supply_chain_sha256": _sha256(supply_pdf),
                "supply_chain_page_count": len(PdfReader(supply_pdf).pages),
                "sales_email_check": "pass",
                "supply_chain_privacy_check": "pass",
            }
        )

    merged: dict[str, object]
    safe_run_id = _safe_component(run_id)
    if customers:
        sales_merged = sales_dir / f"有效客户背调合并报告_{safe_run_id}.pdf"
        sales_merge_manifest = sales_dir / "merged_report_manifest.json"
        merge_reports(
            sales_pdfs,
            sales_merged,
            sales_merge_manifest,
            audience="sales",
        )
        supply_merged = supply_dir / f"有效客户背调合并报告_供应链版_{safe_run_id}.pdf"
        supply_merge_manifest = supply_dir / "merged_report_manifest.json"
        merge_reports(
            supply_pdfs,
            supply_merged,
            supply_merge_manifest,
            audience="supply_chain",
        )
        merged = {
            "sales_pdf": sales_merged.relative_to(output_dir).as_posix(),
            "sales_manifest": sales_merge_manifest.relative_to(output_dir).as_posix(),
            "sales_artifact": _artifact(sales_merged, output_dir),
            "supply_chain_pdf": supply_merged.relative_to(output_dir).as_posix(),
            "supply_chain_manifest": supply_merge_manifest.relative_to(output_dir).as_posix(),
            "supply_chain_artifact": _artifact(supply_merged, output_dir),
        }
    else:
        merged = {
            "sales_pdf": None,
            "sales_manifest": None,
            "sales_artifact": None,
            "supply_chain_pdf": None,
            "supply_chain_manifest": None,
            "supply_chain_artifact": None,
        }

    result = {
        "schema_version": 1,
        "status": "validated",
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "input": input_path.resolve().as_posix(),
        "customer_count": len(customers),
        "source_order": [str(item["mail_id"]).strip() for item in customers],
        "customers": customer_rows,
        "merged": merged,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--font", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        result = produce_package(
            args.input.resolve(),
            args.output_dir,
            args.run_id,
            font_path=args.font.resolve() if args.font else None,
            overwrite=args.overwrite,
        )
    except Exception as exc:
        raise SystemExit(f"ERROR: {exc}") from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
