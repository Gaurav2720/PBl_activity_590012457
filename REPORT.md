# Lab Report — FastAPI CI/CD with Docker, Docker Hub and GitHub Actions

**Repository:** `https://github.com/Gaurav2720/FASTapi_handsON`
**Branch:** `main` · **Commits:** 8 · **Head:** `eeedeac`
**Report date:** 17 November 2026
**Companion document:** `README.md` (full technical documentation, 1,839 lines)

---

## 1. Objective

Build a containerised FastAPI application, publish its image to Docker Hub, and automate that
publication with a GitHub Actions workflow, so that a `git push` to `main` produces a new image
in the registry without any manual build step.

Stated as a pipeline:

```
code change  ->  git push  ->  GitHub Actions  ->  docker build  ->  docker push  ->  Docker Hub
```

---

## 2. Environment and tooling

| Item | Value |
|---|---|
| Host OS | Windows (PowerShell) |
| Python (local venv) | 3.14.6 |
| Python (container) | 3.12.16 |
| Base image | `python:3.12-slim` |
| Web framework | FastAPI + Uvicorn |
| Container runtime | Docker Desktop |
| Registry | Docker Hub (`gerrordev`) |
| CI platform | GitHub Actions (`ubuntu-latest` runners) |

---

## 3. What was built

### 3.1 Application

`FASTapi_handsON/main.py` — one `FastAPI()` instance and three routes:

| Route | Response |
|---|---|
| `GET /` | `{"message": "FastAPI is running"}` |
| `GET /health` | `{"status": "ok"}` |
| `GET /new` | `{"message": "Updated automatically using GitHub Actions!"}` |

Dependencies: `fastapi`, `uvicorn` (`requirements.txt`).

### 3.2 Image definition

`FASTapi_handsON/Dockerfile` — `python:3.12-slim` base, `WORKDIR /app`, dependency install before
source copy (so the dependency layer caches), `EXPOSE 8000`, and
`CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]`.

### 3.3 Pipeline

`.github/workflows/docker-publish.yml` at the **repository root** — the only workflow GitHub reads.

| Element | Value |
|---|---|
| Triggers | `push` to `main`, `workflow_dispatch` |
| Permissions | `contents: read` |
| Runner | `ubuntu-latest` |
| Steps | checkout → Docker Hub login → Buildx setup → build & push |
| Actions | `actions/checkout@v6`, `docker/login-action@v4`, `docker/setup-buildx-action@v4`, `docker/build-push-action@v7` |
| Build context | `./FASTapi_handsON` |
| Dockerfile | `./FASTapi_handsON/Dockerfile` |
| Published tag | `gerrordev/fastapi-health:latest` |

Credentials are supplied through repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`
(a Docker Hub personal access token). Neither value appears in any repository file.

### 3.4 Repository layout

The app lives in a **subdirectory** of the repository, so the workflow must pass explicit
`context` and `file` paths. Getting this wrong was the source of two of the errors in §6.

```
Githubactions/                     <- git repository root
├── .github/workflows/docker-publish.yml   <- the active pipeline
├── .gitignore
├── README.md
├── REPORT.md
└── FASTapi_handsON/               <- Docker build context
    ├── Dockerfile
    ├── main.py
    ├── requirements.txt
    └── .dockerignore
```

---

## 4. Verification evidence

Each item below was checked directly against the running system, not inferred.

| Check | Evidence |
|---|---|
| Local Python app runs | venv launch on port 8000 |
| Image built locally | `gerrordev/fastapi-health:latest`, id `aaea6c1c2f8b`, 215 MB |
| Image published | Docker Hub digest `sha256:aaea6c1c2f8b6c12f8852ebac4fe8e3ac3c6f8a8d37ab92ba0cb02f696314b23` — the **same** digest as the local image, proving the pushed artifact is the one tested |
| Container healthy | `fastapi-container`, status `Up`, `0.0.0.0:8001->8000/tcp` |
| Pipeline executes | workflow runs completed with success status on push to `main` |
| Pipeline updates the registry | after a code change, the pulled `:latest` contained the new `/new` route |
| Endpoints reachable | live responses confirmed (below) |

Live endpoint responses from the running container on port 8001:

```
GET /        -> {"message": "FastAPI is running"}
GET /health  -> {"status": "ok"}
GET /new     -> {"message": "Updated automatically using GitHub Actions!"}
```

### Port mapping note

Two mappings were used during the lab:

| Mapping | Result |
|---|---|
| `-p 8000:8000` | worked initially; later conflicted with another process already bound to host port 8000 |
| `-p 8001:8000` | adopted to avoid the conflict; container port stays 8000 |

The left side of `-p host:container` is a **host** choice and can be changed freely; the right side
must match the port the process listens on inside the container (`EXPOSE 8000` / `--port 8000`).

---

## 5. Work completed

1. **Application** — wrote the FastAPI app and pinned its two dependencies.
2. **Containerisation** — wrote the Dockerfile and `.dockerignore` (excluding `venv/`,
   `__pycache__/`, `.git/`), built the image, ran and tested the container.
3. **Registry** — created the Docker Hub repository, generated a personal access token, and pushed
   the image with `docker login` + `docker push`.
4. **Version control** — initialised Git, consolidated the project into a **single** repository
   (removing a stray nested `.git`), and pushed to GitHub on `main`.
5. **CI/CD** — wrote the workflow, configured repository secrets, and triggered it by pushing.
6. **Closed the loop** — changed the code, pushed, waited for the workflow, pulled the new
   `:latest`, recreated the container, and confirmed the new route responded.
7. **Documentation** — verified every claim against the actual repository and produced
   `README.md` (21 sections, architecture diagram, sequence diagram, troubleshooting, 32 viva
   questions) plus this report.
8. **Consistency pass** — the app directory is named `FASTapi_handsON`; all 34 references in the
   documentation were corrected to the real name after a rename, and the workflow's
   `context`/`file` paths were confirmed to match the on-disk layout.

---

## 6. Errors encountered and resolutions

Nine real failures occurred during the lab. Each is documented in full (symptom, cause,
diagnostic, fix) in README §16; summarised here:

| # | Error | Root cause | Fix |
|---|---|---|---|
| 1 | `repository name must be lowercase` | Upper-case letters in the Docker Hub repository path | used `gerrordev/fastapi-health` |
| 2 | `requirements.txt not found` | build context was the repo root, not the app directory | set context to `./FASTapi_handsON` |
| 3 | Dockerfile not found | Dockerfile lives one level below the repo root | added explicit `file:` path |
| 4 | Docker Hub push timeout | slow/blocked registry connection during push | retried; confirmed with a pull |
| 5 | Git `[rejected] main -> main (fetch first)` | remote had commits the local branch lacked (web edits) | `git pull --rebase` then push — no force push |
| 6 | Invalid Windows path | malformed path characters in a shell command | corrected path syntax |
| 7 | Browser `ERR_CONNECTION_REFUSED` | nothing listening on the requested host port | verified container state and the correct mapped port |
| 8 | Container exits immediately | process crashed at start-up | read `docker logs`, fixed the code, rebuilt |
| 9 | `NameError: name 'app' is not defined` | route decorator used before the `FastAPI()` instance was created | defined `app` before the first `@app.get` |

Two structural issues were also found and documented rather than silently fixed:

- a duplicate workflow file still tracked at `FASTapi_handsON/.github/workflows/docker-publish.yml`.
  GitHub only reads `.github/workflows/` at the repository root, so this copy is inert — but it is
  misleading and should be deleted.
- the workflow publishes only `:latest`, so an existing container never updates itself and rollback
  relies on the registry's layer history rather than a readable version tag.

---

## 7. Results

| Requirement | Status |
|---|---|
| FastAPI app serving three endpoints | Met |
| Docker image built from a Dockerfile | Met |
| Image published to Docker Hub | Met (digest matches local build) |
| Pipeline runs automatically on push | Met |
| Pipeline publishes the rebuilt image | Met (new code confirmed in registry) |
| Credentials never stored in the repository | Met (repository secrets only) |
| Deployment to a running host | **Out of scope** — the pipeline ends at `docker push` |

---

## 8. Known limitations

1. Only the mutable `:latest` tag is published — no commit-SHA or semantic version tag, so rollbacks
   and audit trails are weak.
2. No build cache (`cache-from` / `cache-to`) is configured, so every run reinstalls dependencies.
3. No test or lint stage — the pipeline will publish an image even if the app is broken at runtime.
4. `requirements.txt` is unpinned, so builds are not reproducible.
5. The container runs as `root`, and there is no `HEALTHCHECK` instruction.
6. No `concurrency:` group, so rapid successive pushes can run overlapping jobs.
7. Continuous *deployment* is manual: after the image is pushed, someone must pull and recreate the
   container.

These are the concrete next improvements, in the order they would add the most value.

---

## 9. Conclusion

The lab met its objective. A push to `main` now produces a fresh, correctly tagged image in Docker
Hub with no manual Docker commands, and that image was verified to contain exactly the code that was
committed — the registry digest matches the local build, and the container built from it serves all
three endpoints.

The exercise also exposed the two things a CI pipeline does *not* do by itself: it does not deploy,
and it does not verify behaviour. Both remain human steps here, which is precisely why the
limitations in §8 matter more than the green checkmark.
