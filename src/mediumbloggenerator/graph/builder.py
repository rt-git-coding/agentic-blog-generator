"""Main graph, compiled with the checkpointer."""

from langgraph.graph import StateGraph, START, END

# from mediumbloggenerator.graph.reducer import reducer_subgraph
from mediumbloggenerator.nodes.orchestrator import orchestrator_node
from mediumbloggenerator.nodes.researcher import research_node
from mediumbloggenerator.nodes.worker import fanout, worker_node
from mediumbloggenerator.nodes.reducer import merge_content
from mediumbloggenerator.checkpointer.checkpointer import checkpointer
from mediumbloggenerator.nodes.router import router_node, route_next
# from agentwriter.nodes.worker import fanout, worker_node
from mediumbloggenerator.state import State
import os
from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env file

# Keep this import last: it connects to PostgreSQL, after the LLM is created.
# from agentwriter.graph.checkpointer import checkpointer
# build reducer subgraph
reducer_graph = StateGraph(State)
reducer_graph.add_node("merge_content", merge_content)
# reducer_graph.add_node("decide_images", decide_images)
# reducer_graph.add_node("generate_and_place_images", generate_and_place_images)
reducer_graph.add_edge(START, "merge_content")
# reducer_graph.add_edge("merge_content", "decide_images")
# reducer_graph.add_edge("decide_images", "generate_and_place_images")
# reducer_graph.add_edge("generate_and_place_images", END)
reducer_graph.add_edge("merge_content", END)
reducer_subgraph = reducer_graph.compile()

# reducer_subgraph

g = StateGraph(State)
g.add_node("router", router_node)
g.add_node("research", research_node)
g.add_node("orchestrator", orchestrator_node)
g.add_node("worker", worker_node)
g.add_node("reducer", reducer_subgraph)

g.add_edge(START, "router")
g.add_conditional_edges("router", route_next, {"research": "research", "orchestrator": "orchestrator"})
g.add_edge("research", "orchestrator")

g.add_conditional_edges("orchestrator", fanout, ["worker"])
g.add_edge("worker", "reducer")
g.add_edge("reducer", END)
g.add_edge("router", END)

# db_checkpointer = PostgresDBCheckpointer(os.getenv("DATABASE_URL")).get_database_details()  # Implement this function to check your database

app = g.compile(checkpointer=checkpointer)  # Pass the checkpointer to the graph compilation











# import os
# import operator
# from typing import Annotated, List, Literal, Optional, TypedDict
# from dotenv import load_dotenv
# from pydantic import BaseModel, Field 
# from langgraph.graph import StateGraph, START, END

# from app import llm
# from mediumbloggenerator.router.router import RouterDecision, Router



# # -----------------------------
# # 1) Schemas
# # -----------------------------
# class Task(BaseModel):
#     id: int
#     title: str

#     goal: str = Field(
#         ...,
#         description="One sentence describing what the reader should be able to do/understand after this section.",
#     )
#     bullets: List[str] = Field(
#         ...,
#         min_length=3,
#         max_length=6,
#         description="3–6 concrete, non-overlapping subpoints to cover in this section.",
#     )
#     target_words: int = Field(..., description="Target word count for this section (120–550).")

#     tags: List[str] = Field(default_factory=list)
#     requires_research: bool = False
#     requires_citations: bool = False
#     requires_code: bool = False

# class Plan(BaseModel):
#     blog_title: str
#     audience: str
#     tone: str
#     blog_kind: Literal["explainer", "tutorial", "news_roundup", "comparison", "system_design"] = "explainer"
#     constraints: List[str] = Field(default_factory=list)
#     tasks: List[Task]


# class EvidenceItem(BaseModel):
#     title: str
#     url: str
#     published_at: Optional[str] = None  # keep if Tavily provides; DO NOT rely on it
#     snippet: Optional[str] = None
#     source: Optional[str] = None




# class EvidencePack(BaseModel):
#     evidence: List[EvidenceItem] = Field(default_factory=list)

# class State(TypedDict):
#     topic: str

#     # routing / research
#     mode: str
#     needs_research: bool
#     queries: List[str]
#     evidence: List[EvidenceItem]
#     plan: Optional[Plan]

#     # workers
#     sections: Annotated[List[tuple[int, str]], operator.add]  # (task_id, section_md)

#     # reducer/image
#     merged_md: str
#     md_with_placeholders: str
#     # image_specs: List[dict]

#     final: str



# # result = llm.invoke("Hello, world!")  # sanity check
# # print(result)  # should print a response from the model

# # -----------------------------
# # 9) Build main graph
# # -----------------------------
# g = StateGraph(State)
# g.add_node("router", Router.router_node)


# g.add_edge(START, "router")
# # g.add_conditional_edges("router", route_next, {"research": "research", "orchestrator": "orchestrator"})

# g.add_edge("router", END)

# graph = g.compile()
# graph



# # Display in a notebook
# print(graph.get_graph().draw_mermaid())