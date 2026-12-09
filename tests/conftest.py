from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A client on a brand-new app, so every test starts with an empty store."""
    with TestClient(create_app()) as test_client:
        yield test_client


def make_task(
    client: TestClient,
    name: str = "task",
    duration: int = 10,
    deps: list[int] | None = None,
    description: str = "",
) -> dict[str, Any]:
    response = client.post(
        "/tasks",
        json={
            "name": name,
            "description": description,
            "duration_minutes": duration,
            "dependencies": deps or [],
        },
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body
