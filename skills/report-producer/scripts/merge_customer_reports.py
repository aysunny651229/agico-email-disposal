"""Concatenate customer PDF reports in the supplied order and emit an audit manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader, PdfWriter


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _mail_id(reader: PdfReader, path: Path) -> str:
    keywords = str((reader.metadata or {}).get("/Keywords") or "")
    match = re.search(r"(?:^|[,;\s])mail_id=([^,;\s]+)", keywords)
    if match:
        return match.group(1)
    stem_match = re.fullmatch(r"customer_(.+)", path.stem)
    if stem_match:
        return stem_match.group(1)
    raise ValueError(f"source PDF has no auditable mail_id metadata: {path}")


def merge_reports(
    inputs: list[Path], output: Path, manifest: Path, *, audience: str = "sales"
) -> dict[str, object]:
    if audience not in {"sales", "supply_chain"}:
        raise ValueError("audience must be sales or supply_chain")
    if not inputs:
        raise ValueError("at least one customer PDF is required")
    resolved = [path.resolve() for path in inputs]
    if len(resolved) != len(set(resolved)):
        raise ValueError("input PDF paths must be unique")
    if output.resolve() in resolved:
        raise ValueError("output PDF must differ from every source PDF")
    writer = PdfWriter()
    sources: list[dict[str, object]] = []
    next_page = 1
    for path in resolved:
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise ValueError(f"missing PDF source: {path}")
        reader = PdfReader(path)
        if not reader.pages:
            raise ValueError(f"source PDF has no pages: {path}")
        start_page = next_page
        for page in reader.pages:
            writer.add_page(page)
            next_page += 1
        sources.append(
            {
                "path": path.name,
                "mail_id": _mail_id(reader, path),
                "sha256": _sha256(path),
                "title": str(reader.metadata.title or path.stem),
                "start_page": start_page,
                "end_page": next_page - 1,
                "page_count": len(reader.pages),
            }
        )
    purpose = "供应链版" if audience == "supply_chain" else "外销员版"
    writer.add_metadata(
        {
            "/Title": f"本次任务有效客户背调合并报告-{purpose}",
            "/Author": "AGICO GROUP",
            "/Subject": f"按任务跟进顺序拼接的客户背调报告-{purpose}",
        }
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as stream:
        writer.write(stream)
    merged = PdfReader(output)
    page_count = len(merged.pages)
    expected_pages = sum(int(item["page_count"]) for item in sources)
    if page_count != expected_pages:
        raise ValueError(f"merged page count mismatch: {page_count} != {expected_pages}")
    result = {
        "schema_version": 1,
        "audience": audience,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "output": output.name,
        "output_sha256": _sha256(output),
        "source_count": len(sources),
        "page_count": page_count,
        "sources": sources,
    }
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audience", choices=("sales", "supply_chain"), default="sales")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    result = merge_reports(
        args.inputs, args.output.resolve(), args.manifest.resolve(), audience=args.audience
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
