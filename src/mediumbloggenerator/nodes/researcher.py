"""Research: search the web and collect evidence."""

from __future__ import annotations

import asyncio
from typing import List

from langchain_core.messages import SystemMessage, HumanMessage

from mediumbloggenerator.llm import llm
from mediumbloggenerator.schemas import EvidencePack
from mediumbloggenerator.services.search import _tavily_search
from mediumbloggenerator.state import State

RESEARCH_SYSTEM = """You are a research synthesizer for technical writing.

Given raw web search results, produce a deduplicated list of EvidenceItem objects.

Rules:
- Only include items with a non-empty url.
- Prefer relevant + authoritative sources (company blogs, docs, reputable outlets).
- If a published date is explicitly present in the result payload, keep it as YYYY-MM-DD.
  If missing or unclear, set published_at=null. Do NOT guess.
- Keep snippets short.
- Deduplicate by URL.
"""


async def _search_all(queries: List[str], max_results: int) -> List[dict]:
    """Run all searches concurrently and combine the results in query order."""

    results = await asyncio.gather(
        *(_tavily_search(q, max_results=max_results) for q in queries)
    )

    return [item for query_results in results for item in query_results]


def research_node(state: State) -> dict:

    # take the first 10 queries from state
    queries = (state.get("queries", []) or [])
    max_results = 6

    # The graph runs synchronously, so start an event loop for the searches.
    raw_results = asyncio.run(_search_all(queries, max_results))

    if not raw_results:
        return {"evidence": []}

    extractor = llm.with_structured_output(EvidencePack)
    pack = extractor.invoke(
        [
            SystemMessage(content=RESEARCH_SYSTEM),
            HumanMessage(content=f"Raw results:\n{raw_results}"),
        ]
    )

    # Deduplicate by URL
    dedup = {}
    for e in pack.evidence:
        if e.url:
            dedup[e.url] = e

    return {"evidence": list(dedup.values())}
