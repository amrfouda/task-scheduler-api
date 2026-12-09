import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_task


def test_empty_store_returns_empty_schedule(client: TestClient) -> None:
    for query in ("", "?mode=sequential", "?mode=parallel"):
        response = client.get(f"/schedule{query}")
        assert response.status_code == 200
        assert response.json() == {"schedule": [], "total_minutes": 0}


def test_sequential_chain_example(client: TestClient) -> None:
    build = make_task(client, name="build", duration=30)["task_id"]
    test = make_task(client, name="test", duration=20, deps=[build])["task_id"]
    make_task(client, name="deploy", duration=10, deps=[test])
    body = client.get("/schedule?mode=sequential").json()
    assert body == {
        "schedule": [
            {"task_id": 1, "name": "build", "start_minute": 0, "end_minute": 30},
            {"task_id": 2, "name": "test", "start_minute": 30, "end_minute": 50},
            {"task_id": 3, "name": "deploy", "start_minute": 50, "end_minute": 60},
        ],
        "total_minutes": 60,
    }


def test_default_mode_is_sequential(client: TestClient) -> None:
    make_task(client, duration=10)
    make_task(client, duration=20)
    assert client.get("/schedule").json()["total_minutes"] == 30


def test_parallel_fork_example(client: TestClient) -> None:
    build = make_task(client, name="build", duration=30)["task_id"]
    make_task(client, name="test", duration=20, deps=[build])
    make_task(client, name="lint", duration=10, deps=[build])
    body = client.get("/schedule?mode=parallel").json()
    by_name = {e["name"]: e for e in body["schedule"]}
    assert (by_name["build"]["start_minute"], by_name["build"]["end_minute"]) == (0, 30)
    assert (by_name["test"]["start_minute"], by_name["test"]["end_minute"]) == (30, 50)
    assert (by_name["lint"]["start_minute"], by_name["lint"]["end_minute"]) == (30, 40)
    assert body["total_minutes"] == 50


def test_response_has_exactly_the_specified_keys(client: TestClient) -> None:
    make_task(client)
    body = client.get("/schedule").json()
    assert set(body) == {"schedule", "total_minutes"}
    assert set(body["schedule"][0]) == {"task_id", "name", "start_minute", "end_minute"}


@pytest.mark.parametrize("mode", ["bogus", "", "PARALLEL"])
def test_invalid_mode_is_422(client: TestClient, mode: str) -> None:
    response = client.get("/schedule", params={"mode": mode})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
