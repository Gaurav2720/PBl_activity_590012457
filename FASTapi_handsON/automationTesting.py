"""Automation tests for the FastAPI TODO API.

Run locally:
    pip install -r requirements-dev.txt
    pytest automationTesting.py -v

Requires a running MongoDB instance (default: mongodb://localhost:27017).
In GitHub Actions the workflow starts a `mongo:7` service container and points
MONGO_URI at it. If MongoDB cannot be reached the whole module is skipped with
a clear message instead of failing with confusing errors.
"""

from __future__ import annotations

import os

# Must be set before importing the application so the test database is used.
os.environ.setdefault("MONGO_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGO_DB", "todo_test_db")

from datetime import datetime  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pymongo.errors import PyMongoError  # noqa: E402

from main import app, get_client, mongo_db_name, todos_collection  # noqa: E402

VALID_ID = "64b7f0c2f1a2b3c4d5e6f7a8"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def mongo_available():
    """Skip the suite when no MongoDB server is listening."""
    try:
        get_client().admin.command("ping")
    except PyMongoError as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"MongoDB is not reachable at {os.environ['MONGO_URI']}: {exc}")


@pytest.fixture(autouse=True)
def clean_collection(mongo_available):
    """Every test starts and ends with an empty `todos` collection."""
    todos_collection().delete_many({})
    yield
    todos_collection().delete_many({})


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_todo(client: TestClient, title: str = "Write report", **extra) -> dict:
    payload = {"title": title, **extra}
    response = client.post("/todos", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Meta / health routes
# ---------------------------------------------------------------------------


def test_root_returns_api_information(client):
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "FastAPI TODO API"
    assert body["database"] == "mongodb"
    assert "/todos" in body["docs"] or body["docs"] == "/docs"
    assert "POST /todos" in body["routes"]


def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_reports_database(client):
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == mongo_db_name()


def test_openapi_schema_is_served(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for route in ("/todos", "/todos/{todo_id}"):
        assert route in paths


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def test_list_todos_is_empty_initially(client):
    response = client.get("/todos")
    assert response.status_code == 200
    assert response.json() == []


def test_create_todo_returns_created_document(client):
    body = create_todo(client, "Buy milk", description="Two litres", completed=False)
    assert body["title"] == "Buy milk"
    assert body["description"] == "Two litres"
    assert body["completed"] is False
    assert isinstance(body["id"], str) and len(body["id"]) == 24
    assert datetime.fromisoformat(body["created_at"]) <= datetime.fromisoformat(body["updated_at"])


def test_create_todo_trims_whitespace(client):
    body = create_todo(client, "   Study Docker   ", description="  compose  ")
    assert body["title"] == "Study Docker"
    assert body["description"] == "compose"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "ok", "description": "y" * 1001},
    ],
)
def test_create_todo_rejects_invalid_payload(client, payload):
    response = client.post("/todos", json=payload)
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------


def test_list_todos_returns_all_created_todos(client):
    first = create_todo(client, "First")
    second = create_todo(client, "Second")

    response = client.get("/todos")
    assert response.status_code == 200
    titles = {todo["title"] for todo in response.json()}
    assert titles == {"First", "Second"}
    ids = {todo["id"] for todo in response.json()}
    assert ids == {first["id"], second["id"]}


def test_list_todos_filters_by_completed(client):
    create_todo(client, "Done task", completed=True)
    create_todo(client, "Pending task", completed=False)

    done = client.get("/todos", params={"completed": "true"}).json()
    pending = client.get("/todos", params={"completed": "false"}).json()

    assert [todo["title"] for todo in done] == ["Done task"]
    assert [todo["title"] for todo in pending] == ["Pending task"]


def test_list_todos_supports_pagination(client):
    for index in range(5):
        create_todo(client, f"Task {index}")

    first_page = client.get("/todos", params={"limit": 2}).json()
    second_page = client.get("/todos", params={"limit": 2, "skip": 2}).json()

    assert len(first_page) == 2
    assert len(second_page) == 2
    assert {todo["id"] for todo in first_page}.isdisjoint({todo["id"] for todo in second_page})


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 500}, {"skip": -1}])
def test_list_todos_rejects_invalid_pagination(client, params):
    assert client.get("/todos", params=params).status_code == 422


def test_get_single_todo(client):
    created = create_todo(client, "Read book")
    response = client.get(f"/todos/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_todo_with_unknown_id_returns_404(client):
    response = client.get(f"/todos/{VALID_ID}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Todo not found"


def test_get_todo_with_invalid_id_returns_400(client):
    response = client.get("/todos/not-an-object-id")
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


def test_update_todo_changes_requested_fields(client):
    created = create_todo(client, "Old title", description="Old description")

    response = client.put(f"/todos/{created['id']}", json={"title": "New title", "completed": True})
    assert response.status_code == 200

    body = response.json()
    assert body["title"] == "New title"
    assert body["description"] == "Old description"
    assert body["completed"] is True
    assert datetime.fromisoformat(body["updated_at"]) >= datetime.fromisoformat(created["updated_at"])


def test_update_todo_with_empty_payload_returns_400(client):
    created = create_todo(client, "Anything")
    response = client.put(f"/todos/{created['id']}", json={})
    assert response.status_code == 400


def test_update_todo_with_unknown_id_returns_404(client):
    response = client.put(f"/todos/{VALID_ID}", json={"completed": True})
    assert response.status_code == 404


def test_update_todo_with_invalid_id_returns_400(client):
    response = client.put("/todos/123", json={"completed": True})
    assert response.status_code == 400


def test_update_todo_rejects_blank_title(client):
    created = create_todo(client, "Valid")
    response = client.put(f"/todos/{created['id']}", json={"title": "  "})
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


def test_delete_todo_removes_it(client):
    created = create_todo(client, "Temporary")

    deleted = client.delete(f"/todos/{created['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["id"] == created["id"]

    assert client.get(f"/todos/{created['id']}").status_code == 404
    assert client.get("/todos").json() == []


def test_delete_same_todo_twice_returns_404(client):
    created = create_todo(client, "Only once")
    assert client.delete(f"/todos/{created['id']}").status_code == 200
    assert client.delete(f"/todos/{created['id']}").status_code == 404


def test_delete_todo_with_invalid_id_returns_400(client):
    assert client.delete("/todos/abc").status_code == 400


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
