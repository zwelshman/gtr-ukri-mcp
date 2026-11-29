"""Gateway to Research (GtR) MCP server.

Exposes the UKRI Gateway to Research API v3 (https://gtr.ukri.org/api/v3)
as MCP tools: search and fetch persons, organisations, awards (projects),
and outcomes (publications, impacts, spinouts, ...), plus dataset metadata.

The upstream API is open — no authentication. Rate limit: 10 req/s.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from gtr_ukri_mcp.client import GtrApiError, GtrClient
from gtr_ukri_mcp.helpers import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, unwrap_list, validate_page

INSTRUCTIONS = """\
Tools for the UKRI Gateway to Research (GtR) — data on all UKRI-funded
research and innovation: awards (projects), people, organisations, and
outcomes (publications, policy influence, spinouts, software, ...).

Guidance:
- Start with search_* tools; they return IDs plus paging/facet info.
- Use get_* tools with an ID from search results for full detail
  (abstracts, participants, classifications, links).
- search_awards supports facet filters (funder, region, category, status,
  amount, year) that combine with AND; repeated values within one facet OR.
- The API caps pagination at 10,000 records (page_number * page_size).
  For large result sets, narrow with query text or facets.
- IDs are UUIDs; awards can also be fetched by grantRef (e.g. "NE/G00224X/1")
  and organisations by ukprn/chRegNumber/charityNumber via id_type.
- get_metadata reports dataset freshness and record counts.
"""

_REGIONS = [
    "North East", "North West", "Yorkshire and the Humber", "East Midlands",
    "West Midlands", "East of England", "London", "South East", "South West",
    "Wales", "Scotland", "Northern Ireland", "Unknown", "Channel Islands",
    "Non-UK",
]
_OUTCOME_TYPES = [
    "artisticAndCreativeProduct", "collaboration", "dissemination",
    "furtherFunding", "impactSummary", "intellectualProperty", "keyFinding",
    "policyInfluence", "product", "publication", "researchDatabaseAndModel",
    "researchMaterial", "softwareAndTechnicalProduct", "spinout",
]
_ID_TYPES = ["id", "chRegNumber", "ukprn", "charityNumber", "grantRef"]


@asynccontextmanager
async def _lifespan(server: FastMCP) -> AsyncIterator[dict[str, Any]]:
    client = GtrClient()
    try:
        yield {"gtr_client": client}
    finally:
        await client.aclose()


# Explicit transport security for HTTP deployment (e.g., Render)
mcp = FastMCP(
    name="gtr-ukri",
    instructions=INSTRUCTIONS,
    lifespan=_lifespan,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=(
            os.environ.get("MCP_ENABLE_DNS_REBINDING_PROTECTION", "true").lower()
            not in ("false", "0", "no", "off")
        ),
        allowed_hosts=[
            h.strip()
            for h in os.environ.get(
                "MCP_ALLOWED_HOSTS",
                "localhost:*,127.0.0.1:*,localhost:8000,127.0.0.1:8000,gtr-ukri-mcp.onrender.com"
            ).split(",")
            if h.strip()
        ],
        allowed_origins=[
            o.strip()
            for o in os.environ.get("MCP_ALLOWED_ORIGINS", "").split(",")
            if o.strip()
        ],
    ),
)


def _client(ctx: Context) -> GtrClient:
    return ctx.request_context.lifespan_context["gtr_client"]


def _json(data: Any) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Awards (projects)
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def search_awards(
    query: str | None = None,
    funder: list[str] | None = None,
    region: list[str] | None = None,
    category: list[str] | None = None,
    status: list[str] | None = None,
    amount: list[str] | None = None,
    year: list[int] | None = None,
    person_id: str | None = None,
    organisation_id: str | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page_number: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    ctx: Context = None,
) -> str:
    """Search UKRI-funded awards (projects) by keyword and facet filters.

    Returns award summaries (title, grant ref, funder, dates, value, lead
    organisation and person) with paging, cross-entity totals, and facets.
    Use get_award for abstracts, participants, and classifications.

    Args:
        query: Free-text keywords, e.g. "machine learning water".
        funder: Funding organisation names, OR within facet. Common values:
            AHRC, BBSRC, EPSRC, ESRC, Innovate UK, MRC, NERC, STFC,
            Research England. Current set is in the response facets.
        region: Lead organisation UK region (ITL1), OR within facet.
        category: Grant category, OR within facet (e.g. "Research Grant",
            "Fellowship", "Training Grant", "Studentship"). Open set —
            see response facets for current values.
        status: Project status: "Active" or "Closed".
        amount: Grant value ranges: "lt100k", "100k-1m", "1m-10m", "gte10m".
        year: Project start years (2006-2036); repeat for non-contiguous sets.
        person_id: GtR person ID to list awards led by that person.
        organisation_id: GtR organisation ID to list awards for that org.
        sort_field: One of score, startDate, endDate, totalGrantValue.
        sort_order: "A" (ascending) or "D" (descending).
        page_number: 1-based page. page_number * page_size must be <= 10000.
        page_size: Results per page (1-100).
    """
    validate_page(page_number, page_size)
    data = await _client(ctx).get(
        "/awards",
        params={
            "query": query,
            "funder": funder,
            "region": region,
            "category": category,
            "status": status,
            "amount": amount,
            "year": year,
            "person": person_id,
            "organisation": organisation_id,
            "sortField": sort_field,
            "sortOrder": sort_order,
            "pageNumber": page_number,
            "pageSize": page_size,
        },
    )
    return _json(unwrap_list(data, "awardList"))


@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_award(award_id: str, id_type: str = "id", ctx: Context = None) -> str:
    """Fetch full detail for one award: abstract, participants, classifications, links.

    Args:
        award_id: Award identifier. A GtR UUID (default) or, with
            id_type="grantRef", a grant reference like "NE/G00224X/1".
            Note: grantRef lookup is defined by the API but currently
            unreliable upstream — if it fails, find the UUID via
            search_awards instead.
        id_type: "id" (GtR UUID, default) or "grantRef".
    """
    if id_type not in ("id", "grantRef"):
        raise ValueError("id_type must be 'id' or 'grantRef' for awards")
    data = await _client(ctx).get(f"/awards/{award_id}", params={"idType": id_type})
    return _json(data)


@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_award_outcomes(
    award_id: str,
    outcome_type: list[str] | None = None,
    id_type: str = "id",
    ctx: Context = None,
) -> str:
    """Fetch outcomes (publications, impacts, spinouts, ...) for one award.

    Args:
        award_id: Award identifier (GtR UUID or grant reference per id_type).
        outcome_type: Filter by outcome type, OR within facet. Values:
            artisticAndCreativeProduct, collaboration, dissemination,
            furtherFunding, impactSummary, intellectualProperty, keyFinding,
            policyInfluence, product, publication, researchDatabaseAndModel,
            researchMaterial, softwareAndTechnicalProduct, spinout.
        id_type: "id" (GtR UUID, default) or "grantRef".
    """
    if id_type not in ("id", "grantRef"):
        raise ValueError("id_type must be 'id' or 'grantRef' for awards")
    data = await _client(ctx).get(
        f"/awards/{award_id}/outcomes",
        params={"idType": id_type, "outcomeType": outcome_type},
    )
    return _json(data)


# ---------------------------------------------------------------------------
# Persons
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def search_persons(
    query: str | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page_number: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    ctx: Context = None,
) -> str:
    """Search people involved in UKRI-funded research by name keyword.

    Returns person summaries (name, GtR ID) with paging and totals.
    Use get_person for detail, then search_awards(person_id=...) for
    their awards.

    Args:
        query: Name keywords, e.g. "smith" or "john smith".
        sort_field: One of score, firstName, surname.
        sort_order: "A" (ascending) or "D" (descending).
        page_number: 1-based page. page_number * page_size must be <= 10000.
        page_size: Results per page (1-100).
    """
    validate_page(page_number, page_size)
    data = await _client(ctx).get(
        "/persons",
        params={
            "query": query,
            "sortField": sort_field,
            "sortOrder": sort_order,
            "pageNumber": page_number,
            "pageSize": page_size,
        },
    )
    return _json(unwrap_list(data, "personList"))


@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_person(person_id: str, ctx: Context = None) -> str:
    """Fetch full detail for one person by GtR person ID (UUID).

    Args:
        person_id: GtR person UUID from search_persons.
    """
    data = await _client(ctx).get(f"/persons/{person_id}")
    return _json(data)


# ---------------------------------------------------------------------------
# Organisations
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def search_organisations(
    query: str | None = None,
    region: list[str] | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page_number: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    ctx: Context = None,
) -> str:
    """Search organisations receiving UKRI funding by name keyword.

    Returns organisation summaries (name, region, GtR ID) with paging,
    totals, and facets. Use get_organisation for detail, then
    search_awards(organisation_id=...) for their awards.

    Args:
        query: Name keywords, e.g. "cambridge".
        region: Lead organisation UK region (ITL1), OR within facet. Values:
            North East, North West, Yorkshire and the Humber, East Midlands,
            West Midlands, East of England, London, South East, South West,
            Wales, Scotland, Northern Ireland, Unknown, Channel Islands, Non-UK.
        sort_field: One of score, name.
        sort_order: "A" (ascending) or "D" (descending).
        page_number: 1-based page. page_number * page_size must be <= 10000.
        page_size: Results per page (1-100). Note: the upstream API currently
            ignores this for organisations and always returns 20 per page.
    """
    validate_page(page_number, page_size)
    data = await _client(ctx).get(
        "/organisations",
        params={
            "query": query,
            "region": region,
            "sortField": sort_field,
            "sortOrder": sort_order,
            "pageNumber": page_number,
            "pageSize": page_size,
        },
    )
    return _json(unwrap_list(data, "organisationList"))


@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_organisation(organisation_id: str, id_type: str = "id", ctx: Context = None) -> str:
    """Fetch full detail for one organisation by identifier.

    Args:
        organisation_id: GtR UUID, or an external identifier per id_type
            (e.g. Companies House registration number with id_type="chRegNumber").
        id_type: One of id (GtR UUID, default), chRegNumber, ukprn,
            charityNumber.
    """
    if id_type not in ("id", "chRegNumber", "ukprn", "charityNumber"):
        raise ValueError("id_type must be one of id, chRegNumber, ukprn, charityNumber")
    data = await _client(ctx).get(
        f"/organisations/{organisation_id}", params={"idType": id_type}
    )
    return _json(data)


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def search_outcomes(
    query: str | None = None,
    outcome_type: list[str] | None = None,
    funder: list[str] | None = None,
    pub_type: list[str] | None = None,
    year: list[int] | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page_number: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    ctx: Context = None,
) -> str:
    """Search outcomes of UKRI funding: publications, impacts, spinouts, software, etc.

    Returns outcome summaries (title, type, description, funder, external ID)
    with paging, totals, and facets. Use get_outcome for full detail.

    Args:
        query: Free-text keywords.
        outcome_type: Filter by type, OR within facet. Values:
            artisticAndCreativeProduct, collaboration, dissemination,
            furtherFunding, impactSummary, intellectualProperty, keyFinding,
            policyInfluence, product, publication, researchDatabaseAndModel,
            researchMaterial, softwareAndTechnicalProduct, spinout.
        funder: Funding organisation names, OR within facet.
        pub_type: Publication type filter (applies when outcome_type is
            "publication"); e.g. "Journal Article", "Preprint". Current
            values are in the response facets.
        year: Year filter; repeat for non-contiguous sets.
        sort_field: For publications: pubDate, authorName, score. For other
            outcome types: title, outcomeType.
        sort_order: "A" (ascending) or "D" (descending).
        page_number: 1-based page. page_number * page_size must be <= 10000.
        page_size: Results per page (1-100).
    """
    validate_page(page_number, page_size)
    data = await _client(ctx).get(
        "/outcomes",
        params={
            "query": query,
            "outcometype": outcome_type,
            "funder": funder,
            "pubtype": pub_type,
            "year": year,
            "sortField": sort_field,
            "sortOrder": sort_order,
            "pageNumber": page_number,
            "pageSize": page_size,
        },
    )
    return _json(unwrap_list(data, "outcomeList"))


@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_outcome(outcome_id: str, ctx: Context = None) -> str:
    """Fetch full detail for one outcome by GtR outcome ID (UUID).

    Returns the outcome detail plus its parent award and abstract.

    Args:
        outcome_id: GtR outcome UUID from search_outcomes.
    """
    data = await _client(ctx).get(f"/outcomes/{outcome_id}")
    return _json(data)


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------

@mcp.tool(
    annotations={"readOnlyHint": True, "idempotentHint": True, "openWorldHint": True},
)
async def get_metadata(ctx: Context = None) -> str:
    """Get GtR dataset metadata: record counts and data freshness.

    Returns counts (awards, people, organisations, outcomes, publications)
    and the date ranges covered. Use to gauge dataset scope before searching.
    """
    data = await _client(ctx).get("/gtrmetadata")
    return _json(data)


# Health check endpoint for hosting platforms (Render)
@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> Response:
    """Health check endpoint for hosting platforms (Render)."""
    return JSONResponse({"status": "healthy", "mcp_endpoint": "/mcp"})


def main() -> None:
    """Serve the streamable-HTTP MCP transport at /mcp, binding env HOST/PORT."""
    mcp.settings.host = os.environ.get("HOST", "0.0.0.0")
    mcp.settings.port = int(os.environ.get("PORT", "8000"))
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
