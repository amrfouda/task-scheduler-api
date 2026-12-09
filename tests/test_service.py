"""Service-layer tests: all business rules, no HTTP involved."""

import pytest
from pydantic import ValidationError

from app.errors import (
    CyclicDependencyError,
    DeleteConflictError,
    SelfDependencyError,
    TaskNotFoundError,
    UnknownDependencyError,
)
from app.schemas import TaskCreate, TaskUpdate
from app.service import TaskService
from app.store import InMemoryTaskRepository


@pytest.fixture
def service() -> TaskService:
    return TaskService(InMemoryTaskRepository())


def add(service: TaskService, deps: list[int] | None = None, duration: int = 10) -> int:
    return service.create_task("t", "", duration, deps or []).task_id


def test_ids_are_sequential_from_one(service: TaskService) -> None:
    assert [add(service), add(service), add(service)] == [1, 2, 3]


def test_ids_are_never_reused_after_delete(service: TaskService) -> None:
    add(service)
    last = add(service)
    service.delete_task(last)
    assert add(service) == 3


def test_failed_create_does_not_use_an_id(service: TaskService) -> None:
    with pytest.raises(UnknownDependencyError):
        service.create_task("t", "", 5, [42])
    assert add(service) == 1


def test_duplicate_dependencies_stored_once_in_order(service: TaskService) -> None:
    a, b = add(service), add(service)
    task = service.create_task("t", "", 5, [b, a, b, a])
    assert task.dependencies == (b, a)


def test_unknown_dependency_on_create(service: TaskService) -> None:
    with pytest.raises(UnknownDependencyError):
        service.create_task("t", "", 5, [7])


def test_update_changes_only_given_fields(service: TaskService) -> None:
    task_id = add(service)
    updated = service.update_task(task_id, name="renamed")
    assert (updated.name, updated.duration_minutes) == ("renamed", 10)


def test_update_unknown_task(service: TaskService) -> None:
    with pytest.raises(TaskNotFoundError):
        service.update_task(99, name="x")


def test_update_dependencies_replace_whole_list(service: TaskService) -> None:
    a, b = add(service), add(service)
    c = add(service, [a])
    assert service.update_task(c, dependencies=[b]).dependencies == (b,)
    assert service.update_task(c, dependencies=[]).dependencies == ()


def test_self_dependency_rejected(service: TaskService) -> None:
    a = add(service)
    with pytest.raises(SelfDependencyError):
        service.update_task(a, dependencies=[a])


def test_unknown_dependency_on_update(service: TaskService) -> None:
    a = add(service)
    with pytest.raises(UnknownDependencyError):
        service.update_task(a, dependencies=[50])


def test_cycle_rejected_and_task_left_unchanged(service: TaskService) -> None:
    a = add(service)
    b = add(service, [a])
    c = add(service, [b])
    before = service.get_task(a)
    with pytest.raises(CyclicDependencyError) as exc:
        service.update_task(a, name="changed", duration_minutes=99, dependencies=[c])
    assert exc.value.detail == "Cyclic dependency detected"
    assert service.get_task(a) == before


def test_rejected_update_leaves_other_fields_untouched(service: TaskService) -> None:
    a = add(service)
    before = service.get_task(a)
    with pytest.raises(UnknownDependencyError):
        service.update_task(a, name="new", dependencies=[123])
    assert service.get_task(a) == before


def test_delete_conflict_then_success(service: TaskService) -> None:
    a = add(service)
    b = add(service, [a])
    with pytest.raises(DeleteConflictError) as exc:
        service.delete_task(a)
    assert exc.value.detail == "Cannot delete task 1: task 2 depends on it"
    service.delete_task(b)
    service.delete_task(a)
    with pytest.raises(TaskNotFoundError):
        service.get_task(a)


def test_delete_unknown_task(service: TaskService) -> None:
    with pytest.raises(TaskNotFoundError):
        service.delete_task(1)


def test_schedule_modes(service: TaskService) -> None:
    build = service.create_task("build", "", 30, []).task_id
    service.create_task("test", "", 20, [build])
    service.create_task("lint", "", 10, [build])
    _, sequential_total = service.build_schedule("sequential")
    _, parallel_total = service.build_schedule("parallel")
    assert (sequential_total, parallel_total) == (60, 50)


def test_empty_schedule(service: TaskService) -> None:
    assert service.build_schedule("sequential") == ([], 0)
    assert service.build_schedule("parallel") == ([], 0)


def test_repository_reset_restarts_ids(service: TaskService) -> None:
    repo = InMemoryTaskRepository()
    repo.add("a", "", 1, ())
    repo.reset()
    assert repo.add("b", "", 1, ()).task_id == 1
    assert repo.list_all()[0].name == "b"


# --- request models -------------------------------------------------------

VALID = {"name": "n", "description": "", "duration_minutes": 1}


@pytest.mark.parametrize("duration", [1, 10000])
def test_duration_accepts_boundaries(duration: int) -> None:
    TaskCreate(**{**VALID, "duration_minutes": duration})


@pytest.mark.parametrize("duration", [0, 10001, -1, 1.5, "5", True])
def test_duration_rejects_outside_or_non_integers(duration: object) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({**VALID, "duration_minutes": duration})


@pytest.mark.parametrize("length", [1, 100])
def test_name_length_accepts_boundaries(length: int) -> None:
    TaskCreate.model_validate({**VALID, "name": "x" * length})


@pytest.mark.parametrize("length", [0, 101])
def test_name_length_rejects_outside(length: int) -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({**VALID, "name": "x" * length})


@pytest.mark.parametrize("length", [0, 500])
def test_description_accepts_boundaries(length: int) -> None:
    TaskCreate.model_validate({**VALID, "description": "x" * length})


def test_description_rejects_501() -> None:
    with pytest.raises(ValidationError):
        TaskCreate.model_validate({**VALID, "description": "x" * 501})


@pytest.mark.parametrize("missing", ["name", "description", "duration_minutes"])
def test_required_fields(missing: str) -> None:
    data = {k: v for k, v in VALID.items() if k != missing}
    with pytest.raises(ValidationError):
        TaskCreate.model_validate(data)


def test_dependencies_default_to_empty_list() -> None:
    assert TaskCreate.model_validate(VALID).dependencies == []


def test_update_model_ignores_extra_fields_and_accepts_nulls() -> None:
    body = TaskUpdate.model_validate({"task_id": 9, "junk": 1, "name": None})
    assert body.model_dump(exclude_none=True) == {}
