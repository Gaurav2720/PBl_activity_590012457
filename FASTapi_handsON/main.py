"""FastAPI TODO API backed by MongoDB.

Routes
------
GET    /                 -> API information
GET    /health           -> liveness probe (never touches the database)
GET    /ready            -> readiness probe (pings MongoDB)
GET    /todos            -> list todos (optional filters: completed, limit, skip)
POST   /todos            -> create a todo
GET    /todos/{id}       -> read one todo
PUT    /todos/{id}       -> partially update a todo
DELETE /todos/{id}       -> delete a todo

The MongoDB client is created lazily on the first database call, so the module
can be imported (and `/health` can answer) even when MongoDB is unreachable.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from fastapi import FastAPI, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator
from pymongo import DESCENDING, MongoClient, ReturnDocument
from pymongo.errors import PyMongoError

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)
logger = logging.getLogger("todo-api")

app = FastAPI(
    title="FastAPI TODO API",
    description="MongoDB backed TODO list used for the Docker + GitHub Actions lab.",
    version="2.0.0",
)

# ---------------------------------------------------------------------------
# Database helpers (connection is created lazily on first use)
# ---------------------------------------------------------------------------

_client: Optional[MongoClient] = None


def mongo_uri() -> str:
    return os.getenv("MONGO_URI", "mongodb://localhost:27017")


def mongo_db_name() -> str:
    return os.getenv("MONGO_DB", "todo_db")


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(mongo_uri(), serverSelectionTimeoutMS=3000)
    return _client


def get_db():
    return get_client()[mongo_db_name()]


def todos_collection():
    return get_db()["todos"]


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class TodoCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200, examples=["Buy milk"])
    description: str = Field(default="", max_length=1000)
    completed: bool = False

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be empty or whitespace")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()


class TodoUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=1000)
    completed: Optional[bool] = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("title must not be empty or whitespace")
        return value


class TodoOut(BaseModel):
    id: str
    title: str
    description: str
    completed: bool
    created_at: str
    updated_at: str


# ---------------------------------------------------------------------------
# Serialisation / id helpers
# ---------------------------------------------------------------------------


def serialize_todo(document: Dict[str, Any]) -> Dict[str, Any]:
    created = document.get("created_at") or datetime.now(timezone.utc)
    updated = document.get("updated_at") or created
    return {
        "id": str(document["_id"]),
        "title": document.get("title", ""),
        "description": document.get("description", ""),
        "completed": bool(document.get("completed", False)),
        "created_at": created.isoformat(),
        "updated_at": updated.isoformat(),
    }


def parse_object_id(raw_id: str) -> ObjectId:
    if not ObjectId.is_valid(raw_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{raw_id}' is not a valid todo id",
        )
    return ObjectId(raw_id)


def database_unavailable(exc: Exception) -> HTTPException:
    logger.error("MongoDB error: %s", exc)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="MongoDB is unavailable, please try again later",
    )


# ---------------------------------------------------------------------------
# Request logging middleware
# ---------------------------------------------------------------------------


@app.middleware("http")
async def log_requests(request: Request, call_next):
    response = await call_next(request)
    logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
    return response


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/", tags=["info"])
def root() -> Dict[str, Any]:
    return {
        "name": "FastAPI TODO API",
        "version": app.version,
        "database": "mongodb",
        "docs": "/docs",
        "routes": [
            "GET /health",
            "GET /ready",
            "GET /todos",
            "POST /todos",
            "GET /todos/{id}",
            "PUT /todos/{id}",
            "DELETE /todos/{id}",
        ],
    }


@app.get("/health", tags=["health"])
def health() -> Dict[str, str]:
    """Liveness probe: the process is up. Does not require MongoDB."""
    return {"status": "ok"}


@app.get("/ready", tags=["health"])
def ready() -> Dict[str, str]:
    """Readiness probe: verifies that MongoDB answers a ping."""
    try:
        get_client().admin.command("ping")
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc
    return {"status": "ready", "database": mongo_db_name()}


@app.get("/todos", response_model=List[TodoOut], tags=["todos"])
def list_todos(
    completed: Optional[bool] = Query(default=None, description="Filter by completion state"),
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {} if completed is None else {"completed": completed}
    try:
        cursor = (
            todos_collection()
            .find(query)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        return [serialize_todo(doc) for doc in cursor]
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc


@app.post("/todos", response_model=TodoOut, status_code=status.HTTP_201_CREATED, tags=["todos"])
def create_todo(payload: TodoCreate) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    document = {
        "title": payload.title,
        "description": payload.description,
        "completed": payload.completed,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = todos_collection().insert_one(document)
        document["_id"] = result.inserted_id
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc
    return serialize_todo(document)


@app.get("/todos/{todo_id}", response_model=TodoOut, tags=["todos"])
def get_todo(todo_id: str) -> Dict[str, Any]:
    object_id = parse_object_id(todo_id)
    try:
        document = todos_collection().find_one({"_id": object_id})
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
    return serialize_todo(document)


@app.put("/todos/{todo_id}", response_model=TodoOut, tags=["todos"])
def update_todo(todo_id: str, payload: TodoUpdate) -> Dict[str, Any]:
    object_id = parse_object_id(todo_id)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update: title, description or completed",
        )
    changes["updated_at"] = datetime.now(timezone.utc)
    try:
        result = todos_collection().find_one_and_update(
            {"_id": object_id},
            {"$set": changes},
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
    return serialize_todo(result)


@app.delete("/todos/{todo_id}", tags=["todos"])
def delete_todo(todo_id: str) -> Dict[str, str]:
    object_id = parse_object_id(todo_id)
    try:
        result = todos_collection().delete_one({"_id": object_id})
    except PyMongoError as exc:
        raise database_unavailable(exc) from exc
    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Todo not found")
    return {"message": "Todo deleted", "id": str(object_id)}
