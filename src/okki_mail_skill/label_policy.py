"""Plan country and product labels before mutating OKKI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


COUNTRY_ALIASES = {
    "philippines": "菲律宾",
    "菲律宾": "菲律宾",
    "new zealand": "新西兰",
    "新西兰": "新西兰",
}


@dataclass(frozen=True)
class LabelPlan:
    country_label: str | None
    country_source: str | None
    existing_labels: tuple[str, ...]
    labels_to_create: tuple[dict[str, str], ...]


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _canonical_country(value: str | None) -> str | None:
    cleaned = _clean(value)
    if cleaned is None:
        return None
    return COUNTRY_ALIASES.get(cleaned.casefold(), cleaned)


def plan_customer_labels(
    *,
    customer_provided_country: str | None,
    company_country: str | None,
    products: Sequence[str],
    catalog: Mapping[str, Mapping[str, str | None]],
) -> LabelPlan:
    """Return exact existing labels and missing labels that OKKI must create.

    Customer-provided country evidence has priority over researched company
    location. New labels are created by name only; color is never selected.
    """

    provided = _clean(customer_provided_country)
    researched = _clean(company_country)
    if provided is not None:
        country_label = _canonical_country(provided)
        country_source = "customer_provided"
    elif researched is not None:
        country_label = _canonical_country(researched)
        country_source = "company_research"
    else:
        country_label = None
        country_source = None

    targets: list[tuple[str, str]] = []
    if country_label is not None:
        targets.append((country_label, "country"))

    seen_products: set[str] = set()
    for product in products:
        cleaned_product = _clean(product)
        if cleaned_product is None or cleaned_product in seen_products:
            continue
        seen_products.add(cleaned_product)
        targets.append((cleaned_product, "product"))

    existing: list[str] = []
    to_create: list[dict[str, str]] = []
    for name, category in targets:
        catalog_entry = catalog.get(name)
        if catalog_entry is None:
            to_create.append({"name": name, "category": category})
            continue

        recorded_category = catalog_entry.get("category")
        if recorded_category not in (None, "", category):
            raise ValueError(
                f"Label {name!r} has category {recorded_category!r}, expected {category!r}"
            )
        existing.append(name)

    return LabelPlan(
        country_label=country_label,
        country_source=country_source,
        existing_labels=tuple(existing),
        labels_to_create=tuple(to_create),
    )
