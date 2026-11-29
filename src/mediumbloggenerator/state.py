"""Shared LangGraph state."""

from __future__ import annotations

import operator
from typing import TypedDict, List, Optional, Annotated

from mediumbloggenerator.schemas import EvidenceItem, Plan


class State(TypedDict):
    topic: str

    # routing / research
    mode: str
    needs_research: bool
    queries: List[str]
    evidence: List[EvidenceItem]
    plan: Optional[Plan]

    # workers
    sections: Annotated[List[tuple[int, str]], operator.add]  # (task_id, section_md)

    # reducer/image
    merged_md: str
    md_with_placeholders: str
    # image_specs: List[dict]

    final: str
