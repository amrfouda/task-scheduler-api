# Task Scheduler API

[![CI](https://github.com/YOUR_GITHUB_USER/task-scheduler-api/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_GITHUB_USER/task-scheduler-api/actions/workflows/ci.yml)
![coverage](https://img.shields.io/endpoint?url=https://gist.githubusercontent.com/YOUR_GITHUB_USER/YOUR_GIST_ID/raw/task-scheduler-api-coverage.json)

A small REST API for tasks that depend on each other. You create tasks, say which ones must finish first, and ask for a schedule. The API keeps the dependency graph acyclic, and it can lay the tasks out one after another or in parallel along the critical path.

I built it to practise the parts of backend work I care about: clear layering, rules that live in one place, updates that either fully happen or don't happen at all, and tests that pin down the edge cases.

Python 3.12, FastAPI, Pydantic v2, pytest, ruff, mypy.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
make install        # pip install -e ".[dev]" and pre-commit hooks
make run            # http://127.0.0.1:8000, docs at /docs
```

With Docker:

```bash
docker compose up --build
```

Checks:

```bash
make check          # ruff, mypy, pytest with a 90% coverage gate
```

## Try it with curl

```bash
# create three tasks: build -> test -> deploy
curl -s -X POST localhost:8000/tasks -H 'content-type: application/json' \
  -d '{"name":"build","description":"compile","duration_minutes":30}'
curl -s -X POST localhost:8000/tasks -H 'content-type: application/json' \
  -d '{"name":"test","description":"run suite","duration_minutes":20,"dependencies":[1]}'
curl -s -X POST localhost:8000/tasks -H 'content-type: application/json' \
  -d '{"name":"deploy","description":"ship","duration_minutes":10,"dependencies":[2]}'

# schedules
curl -s 'localhost:8000/schedule?mode=sequential'
curl -s 'localhost:8000/schedule?mode=parallel'

# change a task (only the fields you send)
curl -s -X PATCH localhost:8000/tasks/3 -H 'content-type: application/json' \
  -d '{"duration_minutes":15}'

# this one is rejected with 409, because task 1 would depend on task 3 which depends on 1
curl -s -X PATCH localhost:8000/tasks/1 -H 'content-type: application/json' \
  -d '{"dependencies":[3]}'

# delete
curl -s -i -X DELETE localhost:8000/tasks/3
```

## Endpoints

| Method | Path | Success | Errors |
| --- | --- | --- | --- |
| POST | `/tasks` | 201, the full task | 422 bad body or unknown dependency |
| PATCH | `/tasks/{id}` | 200, the full task | 404 unknown task, 409 self-dependency or cycle, 422 bad body or unknown dependency |
| DELETE | `/tasks/{id}` | 204, empty | 404 unknown task, 409 another task depends on it |
| GET | `/schedule?mode=sequential\|parallel` | 200, `{"schedule": [...], "total_minutes": n}` | 422 invalid mode |

Every error body is `{"detail": ...}`. Validation errors use FastAPI's standard list. 404 and 409 use a plain string.

## Architecture

```mermaid
flowchart LR
    client([HTTP client]) --> main[app/main.py<br/>routes + error handlers]
    main --> schemas[app/schemas.py<br/>request/response models]
    main --> service[app/service.py<br/>business rules]
    service --> scheduler[app/scheduler.py<br/>pure graph functions]
    service --> repo[(TaskRepository)]
    repo --> mem[InMemoryTaskRepository<br/>app/store.py]
    service --> errors[app/errors.py]
    scheduler --> errors
```

- `main.py` only translates HTTP to service calls and domain errors to JSON.
- `service.py` holds the rules: dependency checks, cycle checks, delete conflicts. It validates first and writes once at the end.
- `scheduler.py` is plain functions over tasks. No FastAPI, no storage, easy to test.
- `store.py` defines the repository interface and the in-memory version. It stores and fetches, nothing more.

## Algorithms and complexity

V is the number of tasks and E the number of dependency edges.

| What | How | Time |
| --- | --- | --- |
| Cycle check on PATCH | Walk the dependencies from each new dependency. If the walk reaches the task being edited, the change would close a loop. | O(V + E) |
| Schedule order | Kahn's algorithm. Among tasks that are ready, the smallest ID goes first, using a heap, so the order is the same every run. | O((V + E) log V) |
| Sequential schedule | Topological order, then add durations up. | O((V + E) log V) |
| Parallel schedule | Topological order, then start = max(end of dependencies, default 0). | O((V + E) log V) |
| Create | Dedupe and look up each dependency. A new task can't be part of a cycle. | O(D), D = dependencies given |
| Delete | Scan for tasks that depend on it. | O(V + E) |

PATCH also reads all tasks to build the graph, so it is O(V + E) overall (the in-memory list is sorted by ID, which adds a log V factor).

## Design decisions

- **Service layer between routes and storage.** The rules are written once. A different repository (say, a database) gets the same behaviour without copying checks.
- **Validate first, then write once.** `update_task` runs every check before it saves anything. Tasks are immutable, so the save is one assignment and a rejected PATCH can't leave a half-changed task.
- **IDs are handed out only after validation.** A failed POST doesn't use up an ID, and deleted IDs are never reused.
- **PATCH 404 comes before body validation.** The route uses a dependency that looks the task up. FastAPI resolves dependencies before it validates the body, so an unknown task wins over a bad body.
- **`null` means "not provided" on PATCH.** There is no way to clear a field with null. To empty the dependency list, send `[]`.
- **Strict integers.** `"5"`, `5.5` and `true` are rejected for `duration_minutes` and for dependency IDs, instead of being coerced.
- **Unknown dependency is a 422 with a string detail**, not Pydantic's list. It is a rule about the data in the store, not about the shape of the request.
- **A lock around writes.** Handlers run in a thread pool, and "check, then write" must not interleave. The lock is per process; it is not a substitute for database transactions.
- **App factory.** `create_app()` builds a fresh app and store, so every test starts empty without any global reset.

## Tests

`pytest` covers the examples from the spec, every validation boundary, unknown and duplicate dependencies, PATCH cycles with a rollback check, self-dependency, null and extra fields, 404s, delete conflict then success, empty schedule, invalid mode, and ID reuse. The scheduler and service have their own tests that don't touch HTTP.

The coverage gate is 90%, enforced by `make check` and in CI.

## Project layout

```
app/
  main.py        routes, exception handlers, app factory
  schemas.py     request and response models
  models.py      Task
  service.py     business rules
  scheduler.py   cycle check, topological order, schedules
  store.py       repository interface + in-memory implementation
  errors.py      domain errors
tests/
```
