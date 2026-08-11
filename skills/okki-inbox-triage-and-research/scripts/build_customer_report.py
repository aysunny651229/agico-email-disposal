"""Render one customer research JSON file with the bundled HTML template."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path


REQUIRED = ("mail_id", "grade", "email_body", "research_summary", "evidence")


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _list(values) -> str:
    items = list(values or [])
    return "<ul>" + "".join(f"<li>{_esc(value)}</li>" for value in items) + "</ul>" if items else "<p>待确认</p>"


def render(payload: dict[str, object], template: str) -> str:
    missing = [key for key in REQUIRED if key not in payload]
    if missing:
        raise ValueError(f"missing required report fields: {', '.join(missing)}")
    evidence = payload.get("evidence")
    if not isinstance(evidence, list):
        raise ValueError("evidence must be a list")
    evidence_html = "<ol>" + "".join(
        f'<li><a href="{_esc(item.get("url"))}">{_esc(item.get("title") or item.get("url"))}</a></li>'
        for item in evidence
        if isinstance(item, dict) and item.get("url")
    ) + "</ol>"
    replacements = {
        "{{MAIL_ID}}": _esc(payload.get("mail_id")),
        "{{CUSTOMER_NAME}}": _esc(payload.get("customer_name") or "待确认"),
        "{{COMPANY_NAME}}": _esc(payload.get("company_name") or "待确认"),
        "{{GRADE}}": _esc(payload.get("grade")),
        "{{COUNTRY}}": _esc(payload.get("country") or "待确认"),
        "{{PRODUCTS}}": _esc("、".join(str(v) for v in payload.get("products") or []) or "待确认"),
        "{{EMAIL_BODY}}": _esc(payload.get("email_body")),
        "{{RESEARCH_SUMMARY}}": _esc(payload.get("research_summary")),
        "{{EVIDENCE}}": evidence_html,
        "{{RISK_NOTES}}": _list(payload.get("risk_notes")),
        "{{FOLLOW_UP}}": _list(payload.get("follow_up")),
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)
    unresolved = [token for token in replacements if token in rendered]
    if unresolved:
        raise ValueError(f"unresolved template tokens: {unresolved}")
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--template", type=Path)
    args = parser.parse_args()
    template_path = args.template or Path(__file__).parents[1] / "assets" / "customer-report-template.html"
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    rendered = render(payload, template_path.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
