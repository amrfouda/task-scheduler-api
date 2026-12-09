"""Business rules. Validates first, then writes, so a rejected call changes nothing."""

import threading
from collections.abc import Iterable

from app.errors import (
    CyclicDependencyError,
    DeleteConflictError,
    SelfDependencyError,
    TaskNotFoundError,
    UnknownDependencyError,
)
from app.models import Task
from app.scheduler import ScheduleEntry, parallel_schedule, sequential_schedule, would_create_cycle
from app.store import TaskRepository


def _dedupe(ids: Iterable[int]) -> tuple[int, ...]:
    """Drop repeated IDs, keeping first-seen order."""
    return tuple(dict.fromkeys(ids))


class TaskService:
    def __init__(self, repo: TaskRepository) -> None:
        self._repo = repo
        # Check-then-write must not interleave across request threads.
        self._lock = threading.RLock()

    def get_task(self, task_id: int) -> Task:
        task = self._repo.get(task_id)
        if task is None:
            raise TaskNotFoundError()
        return task

    def create_task(
        self,
        name: str,
        description: str,
        duration_minutes: int,
        dependencies: Iterable[int] = (),
    ) -> Task:
        deps = _dedupe(dependencies)
        with self._lock:
            self._require_existing(deps)
            # The ID is assigned by the repository only after validation passed.
            # A brand-new task has no dependents, so it cannot close a cycle.
            return self._repo.add(name, description, duration_minutes, deps)

    def update_task(
        self,
        task_id: int,
        name: str | None = None,
        description: str | None = None,
        duration_minutes: int | None = None,
        dependencies: Iterable[int] | None = None,
    ) -> Task:
        with self._lock:
            current = self.get_task(task_id)
            deps = current.dependencies
            if dependencies is not None:
                deps = _dedupe(dependencies)
                if task_id in deps:
                    raise SelfDependencyError()
                self._require_existing(deps)
                graph = {t.task_id: t.dependencies for t in self._repo.list_all()}
                if would_create_cycle(graph, task_id, deps):
                    raise CyclicDependencyError()
            updated = Task(
                task_id=task_id,
                name=current.name if name is None else name,
                description=current.description if description is None else description,
                duration_minutes=(
                    current.duration_minutes if duration_minutes is None else duration_minutes
                ),
                dependencies=deps,
            )
            self._repo.save(updated)  # the only write, after every check passed
            return updated

    def delete_task(self, task_id: int) -> None:
        with self._lock:
            self.get_task(task_id)
            dependents = self._repo.dependents_of(task_id)
            if dependents:
                raise DeleteConflictError(
                    f"Cannot delete task {task_id}: task {dependents[0]} depends on it"
                )
            self._repo.delete(task_id)

    def build_schedule(self, mode: str) -> tuple[list[ScheduleEntry], int]:
        tasks = self._repo.list_all()
        if mode == "parallel":
            return parallel_schedule(tasks)
        return sequential_schedule(tasks)

    def _require_existing(self, ids: Iterable[int]) -> None:
        missing = [i for i in ids if self._repo.get(i) is None]
        if missing:
            raise UnknownDependencyError(f"Unknown dependency ID(s): {missing}")
