"""Pure scheduling logic. No FastAPI, no storage: just graphs in, answers out.

Notation: V = number of tasks, E = number of dependency edges.
"""

import heapq
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import TypedDict

from app.errors import CyclicDependencyError
from app.models import Task


class ScheduleEntry(TypedDict):
    task_id: int
    name: str
    start_minute: int
    end_minute: int


def would_create_cycle(
    dependencies_of: Mapping[int, Sequence[int]],
    task_id: int,
    new_dependencies: Iterable[int],
) -> bool:
    """True if any new dependency can reach `task_id` by following dependencies.

    If a new dependency already (transitively) depends on `task_id`, then making
    `task_id` depend on it closes a loop. Reaching `task_id` stops the walk, so
    the task's own old dependencies never matter (they are being replaced).

    Time O(V + E), space O(V).
    """
    stack = list(new_dependencies)
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if current == task_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(dependencies_of.get(current, ()))
    return False


def topological_order(tasks: Sequence[Task]) -> list[Task]:
    """Kahn's algorithm. Ties are broken by smallest task_id, so output is deterministic.

    Time O((V + E) log V): every edge is relaxed once and the ready set is a heap.
    Raises CyclicDependencyError if the graph is not a DAG.
    """
    by_id = {t.task_id: t for t in tasks}
    remaining = {t.task_id: len(t.dependencies) for t in tasks}
    dependents: dict[int, list[int]] = defaultdict(list)
    for t in tasks:
        for dep in t.dependencies:
            dependents[dep].append(t.task_id)

    ready = [task_id for task_id, count in remaining.items() if count == 0]
    heapq.heapify(ready)
    order: list[Task] = []
    while ready:
        current = heapq.heappop(ready)
        order.append(by_id[current])
        for nxt in dependents[current]:
            remaining[nxt] -= 1
            if remaining[nxt] == 0:
                heapq.heappush(ready, nxt)

    if len(order) != len(tasks):
        raise CyclicDependencyError()
    return order


def sequential_schedule(tasks: Sequence[Task]) -> tuple[list[ScheduleEntry], int]:
    """One task after another in topological order. total = sum of durations.

    Time O((V + E) log V), dominated by the topological sort.
    """
    entries: list[ScheduleEntry] = []
    cursor = 0
    for task in topological_order(tasks):
        end = cursor + task.duration_minutes
        entries.append(_entry(task, cursor, end))
        cursor = end
    return entries, cursor


def parallel_schedule(tasks: Sequence[Task]) -> tuple[list[ScheduleEntry], int]:
    """Critical-path schedule with unlimited workers.

    A task starts when its last dependency ends (0 if it has none).
    total = end time of the latest-finishing task.

    Time O((V + E) log V), dominated by the topological sort.
    """
    end_of: dict[int, int] = {}
    entries: list[ScheduleEntry] = []
    for task in topological_order(tasks):
        start = max((end_of[d] for d in task.dependencies), default=0)
        end = start + task.duration_minutes
        end_of[task.task_id] = end
        entries.append(_entry(task, start, end))
    return entries, max(end_of.values(), default=0)


def _entry(task: Task, start: int, end: int) -> ScheduleEntry:
    return {
        "task_id": task.task_id,
        "name": task.name,
        "start_minute": start,
        "end_minute": end,
    }
