from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_task

VALID: dict[str, Any] = {"name": "n", "description": "", "duration_minutes": 5}


# --- POST /tasks ----------------------------------------------------------


def test_create_returns_201_and_full_task(client: TestClient) -> None:
    response = client.post("/tasks", json={**VALID, "description": "d"})
    assert response.status_code == 201
    assert response.json() == {
        "task_id": 1,
        "name": "n",
        "description": "d",
        "duration_minutes": 5,
        "dependencies": [],
    }


@pytest.mark.parametrize("duration", [1, 10000])
def test_create_duration_boundaries_ok(client: TestClient, duration: int) -> None:
    assert client.post("/tasks", json={**VALID, "duration_minutes": duration}).status_code == 201


@pytest.mark.parametrize("duration", [0, 10001, "5", 5.5, True, None])
def test_create_duration_boundaries_rejected(client: TestClient, duration: object) -> None:
    response = client.post("/tasks", json={**VALID, "duration_minutes": duration})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


@pytest.mark.parametrize("length", [1, 100])
def test_create_name_length_ok(client: TestClient, length: int) -> None:
    assert client.post("/tasks", json={**VALID, "name": "x" * length}).status_code == 201


@pytest.mark.parametrize("length", [0, 101])
def test_create_name_length_rejected(client: TestClient, length: int) -> None:
    assert client.post("/tasks", json={**VALID, "name": "x" * length}).status_code == 422


@pytest.mark.parametrize("length", [0, 500])
def test_create_description_length_ok(client: TestClient, length: int) -> None:
    assert client.post("/tasks", json={**VALID, "description": "x" * length}).status_code == 201


def test_create_description_501_rejected(client: TestClient) -> None:
    assert client.post("/tasks", json={**VALID, "description": "x" * 501}).status_code == 422


@pytest.mark.parametrize("field", ["name", "description", "duration_minutes"])
def test_create_required_fields(client: TestClient, field: str) -> None:
    body = {k: v for k, v in VALID.items() if k != field}
    assert client.post("/tasks", json=body).status_code == 422


def test_create_unknown_dependency_is_422_and_uses_no_id(client: TestClient) -> None:
    response = client.post("/tasks", json={**VALID, "dependencies": [99]})
    assert response.status_code == 422
    assert make_task(client)["task_id"] == 1


def test_create_duplicate_dependencies_stored_once_in_order(client: TestClient) -> None:
    a = make_task(client)["task_id"]
    b = make_task(client)["task_id"]
    task = make_task(client, deps=[b, a, b, a])
    assert task["dependencies"] == [b, a]


# --- PATCH /tasks/{id} ----------------------------------------------------


def test_patch_updates_given_fields_only(client: TestClient) -> None:
    task = make_task(client, name="old", duration=10, description="keep")
    response = client.patch(f"/tasks/{task['task_id']}", json={"name": "new"})
    assert response.status_code == 200
    assert response.json() == {**task, "name": "new"}


def test_patch_null_means_omitted(client: TestClient) -> None:
    a = make_task(client)
    b = make_task(client, deps=[a["task_id"]])
    response = client.patch(
        f"/tasks/{b['task_id']}",
        json={"name": None, "description": None, "duration_minutes": None, "dependencies": None},
    )
    assert response.status_code == 200
    assert response.json() == b


def test_patch_ignores_extra_fields_including_task_id(client: TestClient) -> None:
    task = make_task(client)
    response = client.patch(
        f"/tasks/{task['task_id']}", json={"task_id": 99, "whatever": 1, "name": "x"}
    )
    assert response.status_code == 200
    assert response.json()["task_id"] == task["task_id"]
    assert response.json()["name"] == "x"


def test_patch_dependencies_replace_whole_list(client: TestClient) -> None:
    a = make_task(client)["task_id"]
    b = make_task(client)["task_id"]
    c = make_task(client, deps=[a])["task_id"]
    response = client.patch(f"/tasks/{c}", json={"dependencies": [b]})
    assert response.json()["dependencies"] == [b]
    assert client.patch(f"/tasks/{c}", json={"dependencies": []}).json()["dependencies"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"duration_minutes": 0},
        {"duration_minutes": 10001},
        {"name": ""},
        {"name": "x" * 101},
        {"description": "x" * 501},
        {"dependencies": ["a"]},
    ],
)
def test_patch_validation_errors(client: TestClient, body: dict[str, Any]) -> None:
    task = make_task(client)
    response = client.patch(f"/tasks/{task['task_id']}", json=body)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_patch_boundaries_accepted(client: TestClient) -> None:
    task_id = make_task(client)["task_id"]
    ok = {"name": "x" * 100, "description": "x" * 500, "duration_minutes": 10000}
    assert client.patch(f"/tasks/{task_id}", json=ok).status_code == 200


def test_patch_unknown_task_is_404(client: TestClient) -> None:
    response = client.patch("/tasks/42", json={"name": "x"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}


def test_patch_404_happens_before_body_validation(client: TestClient) -> None:
    response = client.patch("/tasks/42", json={"duration_minutes": 0})
    assert response.status_code == 404


def test_patch_self_dependency_is_409(client: TestClient) -> None:
    task_id = make_task(client)["task_id"]
    response = client.patch(f"/tasks/{task_id}", json={"dependencies": [task_id]})
    assert response.status_code == 409
    assert isinstance(response.json()["detail"], str)


def test_patch_unknown_dependency_is_422(client: TestClient) -> None:
    task_id = make_task(client)["task_id"]
    assert client.patch(f"/tasks/{task_id}", json={"dependencies": [77]}).status_code == 422


def test_patch_cycle_is_409_and_rolls_back(client: TestClient) -> None:
    a = make_task(client, name="a")
    b = make_task(client, name="b", deps=[a["task_id"]])
    c = make_task(client, name="c", deps=[b["task_id"]])
    response = client.patch(
        f"/tasks/{a['task_id']}",
        json={"name": "changed", "duration_minutes": 99, "dependencies": [c["task_id"]]},
    )
    assert response.status_code == 409
    assert response.json() == {"detail": "Cyclic dependency detected"}
    # Nothing from the rejected request was saved, not even the name.
    schedule = client.get("/schedule").json()["schedule"]
    assert [e["name"] for e in schedule] == ["a", "b", "c"]
    assert client.patch(f"/tasks/{a['task_id']}", json={}).json() == a


# --- DELETE /tasks/{id} ---------------------------------------------------


def test_delete_returns_204_with_empty_body(client: TestClient) -> None:
    task_id = make_task(client)["task_id"]
    response = client.delete(f"/tasks/{task_id}")
    assert response.status_code == 204
    assert response.content == b""


def test_delete_unknown_is_404(client: TestClient) -> None:
    response = client.delete("/tasks/5")
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}


def test_delete_conflict_then_success(client: TestClient) -> None:
    a = make_task(client)["task_id"]
    b = make_task(client, deps=[a])["task_id"]
    conflict = client.delete(f"/tasks/{a}")
    assert conflict.status_code == 409
    assert conflict.json() == {"detail": f"Cannot delete task {a}: task {b} depends on it"}
    assert client.delete(f"/tasks/{b}").status_code == 204
    assert client.delete(f"/tasks/{a}").status_code == 204


def test_ids_never_reused_after_delete(client: TestClient) -> None:
    make_task(client)
    last = make_task(client)["task_id"]
    client.delete(f"/tasks/{last}")
    assert make_task(client)["task_id"] == 3


def test_non_integer_task_id_is_422(client: TestClient) -> None:
    assert client.delete("/tasks/abc").status_code == 422
