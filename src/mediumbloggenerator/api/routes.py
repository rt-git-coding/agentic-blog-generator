"""HTTP endpoints."""

from __future__ import annotations

import uuid
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from mediumbloggenerator.api.schemas import AgentRunRequest
from mediumbloggenerator.api.settings import OUTPUTS_DIR, TEMPLATES_DIR
from mediumbloggenerator.api.streaming import stream_workflow
# from mediumbloggenerator.checkpointer.checkpointer import PostgresDBCheckpointer
from dotenv import load_dotenv

load_dotenv()  # Load environment variables from .env file

router = APIRouter()


# ---------------------------------------------------------
# Templates
# ---------------------------------------------------------
templates = Jinja2Templates(
    directory=TEMPLATES_DIR,
)


# ---------------------------------------------------------
# Page endpoint
# ---------------------------------------------------------
@router.get(
    "/",
    response_class=HTMLResponse,
)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "page_title": "LangGraph Agent Writer",
        },
    )

# ---------------------------------------------------------
# Agent execution endpoint
# ---------------------------------------------------------
@router.post("/api/run")
def run_agent(request_data: AgentRunRequest):
    topic = request_data.topic.strip()

    if len(topic) < 3:
        raise HTTPException(
            status_code=422,
            detail="Please provide a valid topic.",
        )

    run_id = uuid.uuid4().hex

    return StreamingResponse(
        stream_workflow(
            topic=topic,
            run_id=run_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

# ---------------------------------------------------------
# Download endpoint
# ---------------------------------------------------------
@router.get("/api/runs/{run_id}/download")
def download_blog(run_id: uuid.UUID):
    # Typing run_id as a UUID rejects any other path text.
    output_file = OUTPUTS_DIR / run_id.hex / "blog.md"

    if not output_file.is_file():
        raise HTTPException(
            status_code=404,
            detail="Article not found.",
        )

    return FileResponse(
        output_file,
        media_type="text/markdown",
        filename="blog.md",
    )

# @router.get(
#     "/api/router",
#     response_class=HTMLResponse,
# )
# def routerNode(request: Request):
#     router_n = Router.dummy_func()
#     print(router_n)
#     return "OK"

# @router.get(
#     "/api/db_health",
#     response_class=HTMLResponse,
# )
# def db_health(request: Request):
#     # Placeholder for database health check logic
#     db_status = PostgresDBCheckpointer(os.getenv("DATABASE_URL")).get_database_details()  # Implement this function to check your database
#     print(db_status)
#     return "Database is healthy"

# ---------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------
@router.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "workflow": "loaded",
    }