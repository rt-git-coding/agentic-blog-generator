"""FastAPI entry point: `uvicorn app:app`."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn

from mediumbloggenerator.api.auth import BasicAuthMiddleware, get_credentials
from mediumbloggenerator.api.routes import router
from mediumbloggenerator.api.settings import IMAGES_DIR, STATIC_DIR


# ---------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------
app = FastAPI(
    title="LangGraph Blog Agent",
    description="FastAPI frontend for the existing LangGraph workflow.",
    version="1.0.0",
)


# ---------------------------------------------------------
# Authentication
# ---------------------------------------------------------
# Importing the routes above has already loaded .env.
username, password = get_credentials()

app.add_middleware(
    BasicAuthMiddleware,
    username=username,
    password=password,
)


# ---------------------------------------------------------
# Static files
# ---------------------------------------------------------
app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)

# The reducer node saves generated images inside images/
app.mount(
    "/images",
    StaticFiles(directory=IMAGES_DIR),
    name="images",
)


# ---------------------------------------------------------
# Routes
# ---------------------------------------------------------
app.include_router(router)


if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )
