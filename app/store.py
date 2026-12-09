"""Storage: a repository interface plus the in-memory implementation.

The repository only stores and fetches. Business rules (dependency checks,
cycle detection) live in app/service.py so every backend gets them for free.
"""

from dataclasses import replace
from typing import Protocol

from app.models import Task


class TaskRepository(Protocol):
    def add(
        self,
        name: str,
        description: str,
        duration_minutes: int,
        dependencies: tuple[int, ...],
    ) -> Task:
        """Store a new task and assign its ID."""
        ...

    def get(self, task_id: int) -> Task | None: ...

    def list_all(self) -> list[Task]:
        """All tasks, ordered by task_id."""
        ...

    def save(self, task: Task) -> None:
        """Replace an existing task."""
        ...

    def delete(self, task_id: int) -> None: ...

    def dependents_of(self, task_id: int) -> list[int]:
        """IDs of tasks that list `task_id` as a dependency, ascending."""
        ...

    def reset(self) -> None:
        """Remove everything and restart IDs at 1 (used by tests)."""
        ...


class InMemoryTaskRepository:
    """Dict-backed store. IDs are sequential from 1 and never reused."""

    def __init__(self) -> None:
        self._tasks: dict[int, Task] = {}
        self._next_id = 1

    def add(
        self,
        name: str,
        description: str,
        duration_minutes: int,
        dependencies: tuple[int, ...],
    ) -> Task:
        task = Task(self._next_id, name, description, duration_minutes, dependencies)
        self._next_id += 1
        self._tasks[task.task_id] = task
        return task

    def get(self, task_id: int) -> Task | None:
        return self._tasks.get(task_id)

    def list_all(self) -> list[Task]:
        return [self._tasks[i] for i in sorted(self._tasks)]

    def save(self, task: Task) -> None:
        # Tasks are immutable, so storing the new object is a single assignment.
        self._tasks[task.task_id] = replace(task)

    def delete(self, task_id: int) -> None:
        self._tasks.pop(task_id, None)

    def dependents_of(self, task_id: int) -> list[int]:
        return sorted(t.task_id for t in self._tasks.values() if task_id in t.dependencies)

    def reset(self) -> None:
        self._tasks.clear()
        self._next_id = 1
