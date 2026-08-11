"""Detect near-identical valid inquiries without protecting D/E/N mail."""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Mapping, Sequence


DELETE_CLASSES = {"d", "e", "n"}
SOURCE_LINE_RE = re.compile(
    r"^\s*(?:from|source|website|web\s*site|网页来源|网站来源)\s*:",
    re.IGNORECASE,
)
URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
PHONE_FIELD_RE = re.compile(
    r"(?:phone|tel|telephone|mobile|whatsapp|电话|手机)\s*:\s*([+\d][\d\s().-]{6,})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DuplicateDecision:
    mail_id: str
    role: str
    duplicate_group_id: str | None
    duplicate_of_mail_id: str | None
    duplicate_rank: int | None
    similarity: float | None
    should_research: bool
    delete_allowed: bool
    planned_labels: tuple[str, ...]
    label_mode: str


def normalize_inquiry_text(value: str | None) -> str:
    """Remove website-source noise while retaining the customer's requirement."""

    normalized = unicodedata.normalize("NFKC", html.unescape(value or ""))
    kept_lines = [line for line in normalized.splitlines() if not SOURCE_LINE_RE.match(line)]
    without_urls = URL_RE.sub(" ", "\n".join(kept_lines))
    return " ".join(without_urls.casefold().split())


def inquiry_similarity(left: str | None, right: str | None) -> float:
    left_normalized = normalize_inquiry_text(left)
    right_normalized = normalize_inquiry_text(right)
    if not left_normalized or not right_normalized:
        return 0.0
    return SequenceMatcher(
        None,
        left_normalized,
        right_normalized,
        autojunk=False,
    ).ratio()


def _clean(value: object) -> str | None:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _normalize_phone(value: str | None) -> str | None:
    if value is None:
        return None
    digits = "".join(character for character in value if character.isdigit())
    return digits if len(digits) >= 7 else None


def strong_customer_identity(record: Mapping[str, object]) -> str | None:
    """Return a guarded customer key; no key means no automatic duplicate merge."""

    email = _clean(record.get("customer_email"))
    if email is not None:
        return f"email:{email.casefold()}"

    explicit_phone = _normalize_phone(_clean(record.get("customer_phone")))
    if explicit_phone is None:
        body = _clean(record.get("body_text_raw")) or ""
        phone_match = PHONE_FIELD_RE.search(body)
        explicit_phone = _normalize_phone(phone_match.group(1)) if phone_match else None
    if explicit_phone is not None:
        return f"phone:{explicit_phone}"

    name = _clean(record.get("customer_name"))
    company = _clean(record.get("company_name"))
    if name is not None and company is not None:
        return f"name_company:{name.casefold()}|{company.casefold()}"
    return None


def group_similar_inquiries(
    records: Sequence[Mapping[str, object]],
    *,
    similarity_threshold: float = 0.95,
) -> list[DuplicateDecision]:
    """Group only valid inquiries whose similarity is strictly above threshold.

    Input order is the frozen capture order. The first encountered mail in each
    group is the primary. D/E/N always keep delete precedence.
    """

    if not 0.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between 0 and 1")

    decisions: list[DuplicateDecision | None] = [None] * len(records)
    groups: list[dict[str, object]] = []

    for index, record in enumerate(records):
        mail_id = _clean(record.get("mail_id"))
        if mail_id is None:
            raise ValueError(f"record at index {index} is missing mail_id")

        preliminary_class = (_clean(record.get("preliminary_class")) or "").casefold()
        if preliminary_class in DELETE_CLASSES:
            decisions[index] = DuplicateDecision(
                mail_id=mail_id,
                role="non_valid",
                duplicate_group_id=None,
                duplicate_of_mail_id=None,
                duplicate_rank=None,
                similarity=None,
                should_research=False,
                delete_allowed=True,
                planned_labels=(),
                label_mode="delete",
            )
            continue
        if preliminary_class != "valid":
            decisions[index] = DuplicateDecision(
                mail_id=mail_id,
                role="pending",
                duplicate_group_id=None,
                duplicate_of_mail_id=None,
                duplicate_rank=None,
                similarity=None,
                should_research=False,
                delete_allowed=False,
                planned_labels=(),
                label_mode="pending",
            )
            continue

        identity = strong_customer_identity(record)
        body = _clean(record.get("body_text_raw")) or ""
        best_group: dict[str, object] | None = None
        best_similarity = 0.0
        if identity is not None:
            for group in groups:
                if group["identity"] != identity:
                    continue
                similarity = inquiry_similarity(str(group["body"]), body)
                if similarity > similarity_threshold and similarity > best_similarity:
                    best_group = group
                    best_similarity = similarity

        if best_group is None:
            groups.append(
                {
                    "identity": identity,
                    "body": body,
                    "canonical_index": index,
                    "members": [(index, 1.0)],
                }
            )
        else:
            members = best_group["members"]
            assert isinstance(members, list)
            members.append((index, best_similarity))

    for group in groups:
        members = group["members"]
        assert isinstance(members, list)
        canonical_index = int(group["canonical_index"])
        canonical_mail_id = _clean(records[canonical_index].get("mail_id"))
        assert canonical_mail_id is not None
        if len(members) == 1:
            decisions[canonical_index] = DuplicateDecision(
                mail_id=canonical_mail_id,
                role="unique",
                duplicate_group_id=None,
                duplicate_of_mail_id=None,
                duplicate_rank=None,
                similarity=None,
                should_research=True,
                delete_allowed=False,
                planned_labels=(),
                label_mode="normal",
            )
            continue

        group_id = f"duplicate:{canonical_mail_id}"
        decisions[canonical_index] = DuplicateDecision(
            mail_id=canonical_mail_id,
            role="primary",
            duplicate_group_id=group_id,
            duplicate_of_mail_id=None,
            duplicate_rank=1,
            similarity=1.0,
            should_research=True,
            delete_allowed=False,
            planned_labels=(),
            label_mode="normal",
        )
        for duplicate_rank, (member_index, similarity) in enumerate(members[1:], start=2):
            duplicate_mail_id = _clean(records[member_index].get("mail_id"))
            assert duplicate_mail_id is not None
            decisions[member_index] = DuplicateDecision(
                mail_id=duplicate_mail_id,
                role="duplicate",
                duplicate_group_id=group_id,
                duplicate_of_mail_id=canonical_mail_id,
                duplicate_rank=duplicate_rank,
                similarity=float(similarity),
                should_research=False,
                delete_allowed=False,
                planned_labels=("重复邮件",),
                label_mode="duplicate_only",
            )

    if any(decision is None for decision in decisions):
        raise RuntimeError("duplicate classification did not cover every mail")
    return [decision for decision in decisions if decision is not None]
