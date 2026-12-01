# Project-Based Learning (PBL) Report
## Containerized FastAPI TODO Service with MongoDB and Automated CI/CD Pipeline

**Repository:** `https://github.com/Gaurav2720/FASTapi_handsON`  
**Branch:** `pbl-todo-mongodb`  
**Report Date:** 1 December 2026  

---

## 1. Aim

To design, develop, containerize, and automate the testing and delivery of a production-ready RESTful TODO API using **FastAPI** and **MongoDB**, orchestrated via **Docker Compose** and integrated with a two-stage **CI/CD pipeline** using **GitHub Actions** and **Docker Hub**.

---

## 2. Objectives

1. **RESTful API Development:** Build a clean, modular CRUD service for task management using FastAPI with automatic OpenAPI documentation and structured HTTP request logging.
2. **Data Validation & Persistence:** Enforce strict request/response schemas using Pydantic v2 and persist task records in a MongoDB document database using PyMongo with lazy client initialization.
3. **Health Monitoring:** Implement separate liveness (`/health`) and readiness (`/ready`) endpoints to distinguish application process availability from database connectivity.
4. **Containerization & Orchestration:** Package the application in a security-hardened Docker image (non-root user, cached dependency layers, built-in `HEALTHCHECK`) and orchestrate the API alongside MongoDB using Docker Compose.
5. **Automated Testing:** Develop a comprehensive `pytest` integration test suite (`automationTesting.py`) covering CRUD operations, validation rules, pagination, filtering, and error handling.
6. **CI/CD Automation:** Configure a GitHub Actions workflow that automatically runs the test suite against a live MongoDB service container and publishes versioned Docker images (`:latest` and commit-SHA tags) to Docker Hub only when all tests pass.

---

## 3. Major Concepts Explained

### 3.1 FastAPI & ASGI (Asynchronous Server Gateway Interface)
**FastAPI** is a modern Python web framework built on Starlette (for web routing) and Pydantic (for data validation). Unlike older WSGI frameworks, FastAPI runs on **Uvicorn**, an ASGI server capable of handling high-concurrency workloads. It uses Python type hints to automatically validate incoming JSON payloads, serialize responses, and generate interactive OpenAPI (`/docs`) specifications.

### 3.2 Schema Validation with Pydantic
**Pydantic** enforces data contracts at runtime. In this project, separate models are used for input creation (`TodoCreate`), partial updates (`TodoUpdate`), and output serialization (`TodoOut`). Field-level constraints (such as `min_length`, `max_length`, and custom `@field_validator` methods) ensure that blank or malformed titles are rejected with `422 Unprocessable Entity` before reaching the database layer.

### 3.3 NoSQL Persistence with MongoDB & PyMongo
**MongoDB** is a document-oriented NoSQL database that stores records as flexible BSON/JSON documents rather than rigid relational tables. Using **PyMongo**, the application maps each task to a document in the `todos` collection with a unique `ObjectId`, `created_at`, and `updated_at` UTC timestamps.  
A key architectural concept applied here is **lazy client initialization**: the `MongoClient` is instantiated on the first database call rather than at module import time, allowing the application to start and respond to liveness checks even if the database is temporarily unreachable.

### 3.4 Containerization (Docker) & Multi-Service Orchestration (Docker Compose)
**Docker** packages the application code, runtime (`python:3.12-slim`), and dependencies into an immutable, portable container image so the service behaves identically across development and CI environments. Key containerization concepts implemented in the `Dockerfile` include:
- **Layer Caching:** Copying and installing `requirements.txt` before copying application source code so dependency layers are reused across builds.
- **Least Privilege:** Creating and switching to a non-root user (`appuser`) inside the container to minimize security exposure.
- **Docker Compose:** Defines and links multiple dependent services (`api` and `mongo:7`) on an isolated bridge network, using persistent named volumes (`mongo_data`) for database storage and `depends_on` with `condition: service_healthy` so the API starts only after MongoDB is ready.

### 3.5 Liveness vs. Readiness Probes
In containerized and cloud-native architectures, health checks are separated into two distinct concepts:
- **Liveness (`GET /health`):** Confirms the application process is running and responsive without touching external dependencies. Used by the Docker `HEALTHCHECK` instruction.
- **Readiness (`GET /ready`):** Verifies that downstream dependencies (MongoDB) are reachable via an `admin.command("ping")` check, returning `503 Service Unavailable` if the database is down.

### 3.6 Automated Integration Testing (Pytest & TestClient)
**Pytest** combined with FastAPI's `TestClient` enables fast, deterministic HTTP testing of endpoints without needing to manually start a separate Uvicorn server. Fixtures manage test isolation by clearing the `todos` collection in a dedicated `todo_test_db` before and after each test case, ensuring repeatable results.

### 3.7 Continuous Integration & Continuous Delivery (CI/CD)
**CI/CD** automates code verification and artifact delivery on every repository change:
- **Continuous Integration (CI):** Triggered on pushes to `main` (scoped to `FASTapi_handsON/**` and the workflow file), GitHub Actions spins up an ephemeral `mongo:7` service container and executes `pytest automationTesting.py -v`.
- **Continuous Delivery (CD):** Dependent on the test job passing (`needs: test`), the pipeline uses Docker Buildx with GitHub Actions layer caching (`type=gha`) to build and push the image to Docker Hub tagged with both `:latest` and the exact `${{ github.sha }}` for traceability and rollback support.

---

## 4. System Architecture & Implementation Summary

The project is structured into a unified repository containing the application source, container definitions, automated tests, and CI/CD workflow:

- **Application (`FASTapi_handsON/main.py`):** Exposes 8 endpoints:
  - `GET /` — API metadata and route index
  - `GET /health` — Liveness probe
  - `GET /ready` — Database readiness probe
  - `GET /todos` — List todos with `completed` filtering and `limit`/`skip` pagination
  - `POST /todos` — Create a new todo (`201 Created`)
  - `GET /todos/{todo_id}` — Retrieve a single todo by `ObjectId`
  - `PUT /todos/{todo_id}` — Partial update with timestamp refresh
  - `DELETE /todos/{todo_id}` — Delete a todo by `ObjectId`
- **Containerization (`FASTapi_handsON/Dockerfile` & `docker-compose.yml`):** Packages the FastAPI service on port `8000` and connects it to `mongo:7` on port `27017` via environment variables (`MONGO_URI`, `MONGO_DB`, `LOG_LEVEL`).
- **CI/CD Pipeline (`.github/workflows/docker-publish.yml`):** A two-stage pipeline (`test` $\rightarrow$ `build-and-push`) using repository secrets (`DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`) so no credentials are stored in source control.

---

## 5. Testing & Verification

The automated test suite (`FASTapi_handsON/automationTesting.py`) contains **23 test cases** validating:
- **Service & Documentation Probes:** `/`, `/health`, `/ready`, and `/openapi.json` schema availability.
- **CRUD Lifecycle:** Creating, reading, partially updating (`PUT`), and deleting todo items.
- **Input Validation & Edge Cases:** Whitespace trimming, rejection of blank/oversized/empty payloads (`422` / `400`), and handling of invalid or non-existent `ObjectId` values (`400` / `404`).
- **Querying:** Filtering by `completed` status and pagination (`limit`, `skip`, and invalid bounds).

In the CI pipeline, the `build-and-push` job is strictly gated behind the `test` job (`needs: test`), guaranteeing that broken or failing code cannot produce a published Docker image.

---

## 6. Conclusion

This PBL project demonstrates an end-to-end backend engineering workflow—from designing a validated REST API with FastAPI and MongoDB to containerizing multi-service infrastructure with Docker Compose and enforcing automated quality gates through GitHub Actions. By combining schema validation, liveness/readiness separation, non-root container execution, and test-gated image publishing, the system achieves reliable, reproducible, and automated software delivery.
