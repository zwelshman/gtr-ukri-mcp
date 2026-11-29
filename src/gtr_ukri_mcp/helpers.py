"""Shared helpers for list endpoints: paging, facets, and response unwrapping."""

from __future__ import annotations

from typing import Any

# OpenSearch deep-pagination cap: page * size may not exceed 10,000.
MAX_TOTAL_RECORDS = 10_000
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def unwrap_list(payload: dict[str, Any], list_key: str) -> dict[str, Any]:
    """Flatten an API list response into a compact tool result.

    Awards wrap each row as ``{"awardListItem": {...}}``; other entities
    return rows directly. Unwrap either shape to a plain array and carry
    paging/facets/totals alongside.
    """
    rows = []
    for item in payload.get(list_key, []):
        if isinstance(item, dict) and item:
            rows.append(next(iter(item.values())) if len(item) == 1 else item)
    result: dict[str, Any] = {"results": rows}
    if "paging" in payload:
        result["paging"] = payload["paging"]
    if "totals" in payload:
        result["totals"] = payload["totals"]
    if "facets" in payload:
        result["facets"] = payload["facets"]
    if "common" in payload:
        result["common"] = payload["common"]
    return result


def validate_page(page_number: int, page_size: int) -> None:
    """Reject pages beyond the API's 10,000-record window."""
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")
    if page_number < 1:
        raise ValueError("page_number must be >= 1")
    if page_number * page_size > MAX_TOTAL_RECORDS:
        raise ValueError(
            f"page_number * page_size exceeds the API's {MAX_TOTAL_RECORDS}-record "
            "pagination limit; narrow the query or use facet filters instead"
        )


def repeatable(values: list[str] | None) -> list[str] | None:
    """Pass multi-value facet filters as repeated query params (OR within facet)."""
    return values or None
