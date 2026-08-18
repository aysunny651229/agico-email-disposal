"""Derive and quickly validate a fully redacted supply-chain report payload."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from urllib.parse import urlparse

from pypdf import PdfReader


EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
PHONE_RE = re.compile(r"(?<!\w)(?:\+\d[\d ()-]{7,}\d|\(\d{2,4}\)[\d ()-]{5,}\d)(?!\w)")
WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)


def company_alias(name: object, mail_id: object = "") -> str:
    words = WORD_RE.findall(str(name or ""))
    if words:
        return "".join(word[0].upper() for word in words[:3])
    suffix = re.sub(r"\D", "", str(mail_id or ""))[-6:] or "000000"
    return f"CUS-{suffix}"


def _sensitive_tokens(payload: dict[str, object]) -> list[str]:
    profile = payload.get("company_profile")
    profile = profile if isinstance(profile, dict) else {}
    values = [
        payload.get("customer_name"),
        payload.get("contact_name"),
        payload.get("company_name"),
        profile.get("full_name"),
        profile.get("short_name"),
        profile.get("email"),
        profile.get("website_url"),
        profile.get("location"),
        profile.get("registration_no"),
        profile.get("registration_extra_no"),
        profile.get("tax_no"),
    ]
    text = "\n".join(str(value or "") for value in payload.values())
    values.extend(EMAIL_RE.findall(text))
    values.extend(URL_RE.findall(text))
    values.extend(PHONE_RE.findall(text))
    domains = []
    for value in values:
        raw = str(value or "").strip()
        if "@" in raw:
            domains.append(raw.rsplit("@", 1)[-1])
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        if parsed.netloc:
            domains.append(parsed.netloc)
    values.extend(domains)
    ignored = {"", "待确认", "--", "none", "null"}
    unique = {str(value).strip() for value in values if str(value or "").strip().casefold() not in ignored}
    return sorted(unique, key=len, reverse=True)


def _replace_text(value: str, replacements: list[tuple[str, str]]) -> str:
    text = value
    for source, target in replacements:
        text = re.sub(re.escape(source), target, text, flags=re.IGNORECASE)
    text = EMAIL_RE.sub("", text)
    text = URL_RE.sub("", text)
    text = PHONE_RE.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"[ \t]+([,.;:])", r"\1", text)
    return text.strip()


def _redact_value(value: object, replacements: list[tuple[str, str]]) -> object:
    if isinstance(value, dict):
        return {key: _redact_value(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item, replacements) for item in value]
    if isinstance(value, str):
        return _replace_text(value, replacements)
    return value


def _source_type(item: dict[str, object]) -> str:
    joined = " ".join(str(item.get(key) or "") for key in ("title", "url", "claim")).casefold()
    if any(token in joined for token in ("register", "registry", "company house", "工商")):
        return "工商登记"
    if any(token in joined for token in ("government", "gov.", ".gov", "regulator", "监管")):
        return "政府/监管资料"
    if any(token in joined for token in ("news", "media", "新闻", "媒体")):
        return "媒体资料"
    if any(token in joined for token in ("official", "官网", "website", "site")):
        return "官方网站"
    return "行业资料"


def derive_supply_chain_payload(
    payload: dict[str, object],
) -> tuple[dict[str, object], list[str]]:
    forbidden = _sensitive_tokens(payload)
    alias = company_alias(payload.get("company_name"), payload.get("mail_id"))
    company_tokens = {
        str(payload.get("company_name") or "").strip(),
        str((payload.get("company_profile") or {}).get("full_name") or "").strip(),
        str((payload.get("company_profile") or {}).get("short_name") or "").strip(),
    }
    personal_tokens = {
        str(payload.get("customer_name") or "").strip(),
        str(payload.get("contact_name") or "").strip(),
    }
    replacements: list[tuple[str, str]] = []
    for token in forbidden:
        replacement = alias if token in company_tokens else ""
        if token in personal_tokens:
            replacement = ""
        replacements.append((token, replacement))
    redacted = _redact_value(copy.deepcopy(payload), replacements)
    assert isinstance(redacted, dict)
    redacted.update(
        {
            "report_audience": "supply_chain",
            "report_purpose": "供应链版",
            "company_alias": alias,
            "company_name": alias,
            "customer_name": alias,
            "contact_name": None,
            "redaction_profile": "supply_chain_v1",
        }
    )
    profile = redacted.get("company_profile")
    if isinstance(profile, dict):
        for field in (
            "full_name",
            "location",
            "registration_label",
            "registration_no",
            "registration_extra_label",
            "registration_extra_no",
            "tax_no",
            "email",
            "website_url",
            "website_label",
        ):
            profile.pop(field, None)
        profile["short_name"] = alias
    evidence = []
    for original, item in zip(payload.get("evidence", []), redacted.get("evidence", [])):
        if not isinstance(original, dict) or not isinstance(item, dict):
            continue
        evidence.append(
            {
                "source_type": _source_type(original),
                "claim": item.get("claim"),
                "accessed_at": item.get("accessed_at"),
                "reliability": item.get("reliability"),
            }
        )
    redacted["evidence"] = evidence
    return redacted, forbidden


def validate_redacted_pdf(path: Path, forbidden_tokens: list[str]) -> list[str]:
    reader = PdfReader(path)
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    metadata = "\n".join(str(value or "") for value in (reader.metadata or {}).values())
    searchable = f"{text}\n{metadata}"
    failures = [token for token in forbidden_tokens if token and token.casefold() in searchable.casefold()]
    if EMAIL_RE.search(searchable):
        failures.append("email-pattern")
    if URL_RE.search(searchable):
        failures.append("url-pattern")
    if PHONE_RE.search(searchable):
        failures.append("phone-pattern")
    return sorted(set(failures))
