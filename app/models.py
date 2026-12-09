from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Task:
    """A unit of work. Immutable: updates produce a new Task."""

    task_id: int
    name: str
    description: str
    duration_minutes: int
    dependencies: tuple[int, ...] = ()
