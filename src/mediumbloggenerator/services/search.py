"""Tavily web search through Tavily's remote MCP server."""

from __future__ import annotations

import json
import os
from typing import Any, List

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client


TAVILY_MCP_URL = "https://mcp.tavily.com/mcp/"
TAVILY_SEARCH_TOOL = "tavily_search"
TIMEOUT_SECONDS = 60


async def _tavily_search(query: str, max_results: int = 5) -> List[dict]:
    """Search with Tavily and return normalized results."""

    response = await _call_tavily_mcp(query, max_results)

    normalized: List[dict] = []
    for r in response.get("results") or []:
        normalized.append(
            {
                "title": r.get("title") or "",
                "url": r.get("url") or "",
                "snippet": r.get("content") or r.get("snippet") or "",
                "published_at": r.get("published_date") or r.get("published_at"),
                "source": r.get("source"),
            }
        )
    return normalized


async def _call_tavily_mcp(query: str, max_results: int) -> dict[str, Any]:
    """Call the Tavily search tool and return its response."""

    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is not set.")

    # The key goes in a header so that it never appears in a logged URL.
    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=TIMEOUT_SECONDS,
    ) as http_client:
        transport = streamable_http_client(
            TAVILY_MCP_URL,
            http_client=http_client,
        )

        async with Client(
            transport,
            read_timeout_seconds=TIMEOUT_SECONDS,
        ) as client:
            result = await client.call_tool(
                TAVILY_SEARCH_TOOL,
                {
                    "query": query,
                    "max_results": max_results,
                    "search_depth": "advanced",
                },
            )

    text = "\n".join(
        block.text for block in result.content if block.type == "text"
    )

    if result.is_error:
        raise RuntimeError(f"Tavily MCP search failed: {text}")

    if result.structured_content:
        return result.structured_content

    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"Unexpected Tavily MCP response: {text[:200]}"
        ) from error
