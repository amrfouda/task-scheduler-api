import pytest

from app.errors import CyclicDependencyError
from app.models import Task
from app.scheduler import (
    ScheduleEntry,
    parallel_schedule,
    sequential_schedule,
    topological_order,
    would_create_cycle,
)


def task(task_id: int, duration: int = 10, deps: tuple[int, ...] = ()) -> Task:
    return Task(task_id, f"t{task_id}", "", duration, deps)


def chain() -> list[Task]:
    # build(30) -> test(20) -> deploy(10)
    return [task(1, 30), task(2, 20, (1,)), task(3, 10, (2,))]


def fork() -> list[Task]:
    # build(30) -> test(20), build -> lint(10)
    return [task(1, 30), task(2, 20, (1,)), task(3, 10, (1,))]


def spans(entries: list[ScheduleEntry]) -> list[tuple[int, int, int]]:
    return [(e["task_id"], e["start_minute"], e["end_minute"]) for e in entries]


def test_sequential_chain_example() -> None:
    entries, total = sequential_schedule(chain())
    assert spans(entries) == [(1, 0, 30), (2, 30, 50), (3, 50, 60)]
    assert total == 60


def test_parallel_fork_example() -> None:
    entries, total = parallel_schedule(fork())
    assert sorted(spans(entries)) == [(1, 0, 30), (2, 30, 50), (3, 30, 40)]
    assert total == 50


def test_empty_graph() -> None:
    assert sequential_schedule([]) == ([], 0)
    assert parallel_schedule([]) == ([], 0)


def test_entries_have_exactly_four_keys() -> None:
    entries, _ = sequential_schedule(chain())
    assert set(entries[0]) == {"task_id", "name", "start_minute", "end_minute"}


def test_tie_break_is_smallest_id_first() -> None:
    tasks = [task(3), task(1), task(2)]
    assert [t.task_id for t in topological_order(tasks)] == [1, 2, 3]


def test_tie_break_with_dependencies() -> None:
    # 1 depends on 3; 2 is free. Ready set starts as {2, 3} -> 2, 3, then 1.
    tasks = [task(1, deps=(3,)), task(2), task(3)]
    assert [t.task_id for t in topological_order(tasks)] == [2, 3, 1]


def test_parallel_takes_max_of_dependency_ends() -> None:
    tasks = [task(1, 10), task(2, 40), task(3, 5, (1, 2))]
    entries, total = parallel_schedule(tasks)
    by_id = {e["task_id"]: e for e in entries}
    assert by_id[3]["start_minute"] == 40
    assert total == 45


def test_parallel_total_is_not_always_the_last_scheduled_task() -> None:
    tasks = [task(1, 100), task(2, 5)]
    _, total = parallel_schedule(tasks)
    assert total == 100


def test_topological_order_detects_cycle() -> None:
    tasks = [task(1, deps=(2,)), task(2, deps=(1,))]
    with pytest.raises(CyclicDependencyError) as exc:
        topological_order(tasks)
    assert exc.value.detail == "Cyclic dependency detected"


def test_cyclic_error_default_and_custom_detail() -> None:
    assert CyclicDependencyError().detail == "Cyclic dependency detected"
    assert CyclicDependencyError("custom").detail == "custom"


@pytest.mark.parametrize(
    ("new_deps", "expected"),
    [
        ([3], True),  # 3 -> 2 -> 1, so 1 depending on 3 closes a loop
        ([2], True),
        ([1], True),  # self
        ([], False),
        ([4], False),
    ],
)
def test_would_create_cycle(new_deps: list[int], expected: bool) -> None:
    graph = {1: [], 2: [1], 3: [2], 4: []}
    assert would_create_cycle(graph, 1, new_deps) is expected


def test_would_create_cycle_handles_shared_ancestors() -> None:
    # Diamond: visiting 1 twice must not loop or misreport.
    graph = {1: [], 2: [1], 3: [1], 4: [2, 3]}
    assert would_create_cycle(graph, 5, [4]) is False
    assert would_create_cycle(graph, 1, [4]) is True
