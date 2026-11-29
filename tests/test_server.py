"""Tests for the GtR MCP server: tool schemas, unwrapping, and mocked calls."""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from fastmcp import Client

from gtr_ukri_mcp.client import GtrApiError, GtrClient
from gtr_ukri_mcp.helpers import unwrap_list, validate_page
from gtr_ukri_mcp.server import mcp

BASE = "https://gtr.ukri.org/api/v3"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def test_validate_page_rejects_beyond_10k():
    with pytest.raises(ValueError, match="10000"):
        validate_page(page_number=101, page_size=100)


def test_validate_page_rejects_bad_size():
    with pytest.raises(ValueError):
        validate_page(1, 0)
    with pytest.raises(ValueError):
        validate_page(1, 101)


def test_validate_page_accepts_boundary():
    validate_page(100, 100)  # exactly 10,000


def test_unwrap_list_flattens_wrapped_rows():
    payload = {
        "awardList": [{"awardListItem": {"id": "a1"}}, {"awardListItem": {"id": "a2"}}],
        "paging": {"page": 1, "size": 20, "totalSize": 2, "totalPages": 1},
        "totals": [{"entity": "Award", "count": 2}],
        "facets": [],
        "common": {"lastDataRefreshDate": "2026-11-02"},
    }
    out = unwrap_list(payload, "awardList")
    assert out["results"] == [{"id": "a1"}, {"id": "a2"}]
    assert out["paging"]["totalSize"] == 2
    assert out["totals"][0]["entity"] == "Award"


# ---------------------------------------------------------------------------
# client error mapping
# ---------------------------------------------------------------------------

async def test_client_maps_error_body():
    async with GtrClient() as client:
        with respx.mock(base_url=BASE) as mock:
            mock.get("/awards/bad-id").mock(
                return_value=httpx.Response(
                    404,
                    json={
                        "correlationId": "abc",
                        "errorType": "HTTP:NOT_FOUND",
                        "errorCode": "404",
                        "errorMessage": "not found",
                    },
                )
            )
            with pytest.raises(GtrApiError) as exc_info:
                await client.get("/awards/bad-id")
    assert exc_info.value.status_code == 404
    assert exc_info.value.correlation_id == "abc"
    assert "not found" in str(exc_info.value)


# ---------------------------------------------------------------------------
# MCP tools over the FastMCP in-memory client
# ---------------------------------------------------------------------------

async def test_tools_listed():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "search_awards",
        "get_award",
        "get_award_outcomes",
        "search_persons",
        "get_person",
        "search_organisations",
        "get_organisation",
        "search_outcomes",
        "get_outcome",
        "get_metadata",
    }
    for tool in tools:
        assert tool.annotations.readOnlyHint is True


@respx.mock
async def test_search_awards_tool_roundtrip():
    respx.get(f"{BASE}/awards").mock(
        return_value=httpx.Response(
            200,
            json={
                "awardList": [{"awardListItem": {"id": "a1", "projectTitle": "WADER"}}],
                "paging": {"page": 1, "size": 20, "totalSize": 1, "totalPages": 1},
            },
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_awards",
            {"query": "water", "funder": ["NERC", "EPSRC"], "year": [2020, 2021]},
        )
    assert not result.is_error
    data = json.loads(result.content[0].text)
    assert data["results"][0]["projectTitle"] == "WADER"
    # repeated facet values must be sent as repeated query params
    req = respx.calls.last[0]
    assert req.url.params.get_list("funder") == ["NERC", "EPSRC"]
    assert req.url.params.get_list("year") == ["2020", "2021"]


@respx.mock
async def test_search_awards_rejects_page_beyond_limit():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_awards", {"page_number": 501, "page_size": 20}, raise_on_error=False
        )
    assert result.is_error
    assert "10000" in result.content[0].text


@respx.mock
async def test_get_award_by_grant_ref():
    respx.get(url=f"{BASE}/awards/NE/G00224X/1").mock(
        return_value=httpx.Response(200, json={"awardListItem": {"id": "a1"}})
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_award", {"award_id": "NE/G00224X/1", "id_type": "grantRef"}
        )
    assert not result.is_error
    req = respx.calls.last[0]
    assert req.url.params["idType"] == "grantRef"


@respx.mock
async def test_get_award_rejects_bad_id_type():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_award", {"award_id": "x", "id_type": "ukprn"}, raise_on_error=False
        )
    assert result.is_error


@respx.mock
async def test_get_award_outcomes_filters_type():
    respx.get(f"{BASE}/awards/a1/outcomes").mock(
        return_value=httpx.Response(200, json={"outcomeDetails": []})
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_award_outcomes", {"award_id": "a1", "outcome_type": ["publication", "spinout"]}
        )
    assert not result.is_error
    req = respx.calls.last[0]
    assert req.url.params.get_list("outcomeType") == ["publication", "spinout"]


@respx.mock
async def test_search_persons_roundtrip():
    respx.get(f"{BASE}/persons").mock(
        return_value=httpx.Response(
            200,
            json={
                "personList": [{"personName": {"preferredName": "Lee Brown"}, "id": "p1"}],
                "paging": {"page": 1, "size": 20, "totalSize": 1, "totalPages": 1},
            },
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool("search_persons", {"query": "smith"})
    assert not result.is_error
    data = json.loads(result.content[0].text)
    assert data["results"][0]["id"] == "p1"


@respx.mock
async def test_get_organisation_by_ukprn():
    respx.get(f"{BASE}/organisations/10007783").mock(
        return_value=httpx.Response(200, json={"id": "o1"})
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_organisation", {"organisation_id": "10007783", "id_type": "ukprn"}
        )
    assert not result.is_error
    req = respx.calls.last[0]
    assert req.url.params["idType"] == "ukprn"


@respx.mock
async def test_search_outcomes_roundtrip():
    respx.get(f"{BASE}/outcomes").mock(
        return_value=httpx.Response(
            200,
            json={
                "outcomeList": [{"id": "o1", "type": "publication"}],
                "paging": {"page": 1, "size": 20, "totalSize": 1, "totalPages": 1},
            },
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_outcomes",
            {"query": "water", "outcome_type": ["publication"], "pub_type": ["Preprint"]},
        )
    assert not result.is_error
    data = json.loads(result.content[0].text)
    assert data["results"][0]["type"] == "publication"
    # upstream expects lowercase facet names for outcomeType/pubType
    req = respx.calls.last[0]
    assert req.url.params.get_list("outcometype") == ["publication"]
    assert req.url.params.get_list("pubtype") == ["Preprint"]


@respx.mock
async def test_get_metadata_roundtrip():
    respx.get(f"{BASE}/gtrmetadata").mock(
        return_value=httpx.Response(
            200,
            json={"metadata": {"items": [{"name": "awards.count", "value": {"valueInteger": 1}}]}},
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool("get_metadata", {})
    assert not result.is_error
    assert "awards.count" in result.content[0].text


@respx.mock
async def test_upstream_error_surfaces_as_tool_error():
    respx.get(f"{BASE}/persons/missing").mock(
        return_value=httpx.Response(
            404,
            json={"errorMessage": "HTTP GET on resource failed: not found (404)."},
        )
    )
    async with Client(mcp) as client:
        result = await client.call_tool(
            "get_person", {"person_id": "missing"}, raise_on_error=False
        )
    assert result.is_error
    assert "not found" in result.content[0].text
