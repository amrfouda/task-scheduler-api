from typing import Annotated, cast

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.errors import AppError, CyclicDependencyError
from app.models import Task
from app.schemas import ScheduleMode, ScheduleOut, TaskCreate, TaskOut, TaskUpdate
from app.service import TaskService
from app.store import InMemoryTaskRepository


def get_service(request: Request) -> TaskService:
    return cast(TaskService, request.app.state.service)


ServiceDep = Annotated[TaskService, Depends(get_service)]


def get_existing_task(task_id: int, service: ServiceDep) -> Task:
    """Dependency that 404s for unknown IDs.

    FastAPI resolves dependencies before it validates the request body, so using
    this on PATCH makes "unknown task" win over "invalid body".
    """
    return service.get_task(task_id)


ExistingTask = Annotated[Task, Depends(get_existing_task)]


async def app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    error = cast(AppError, exc)
    return JSONResponse(status_code=error.status_code, content={"detail": error.detail})


async def cyclic_dependency_handler(_: Request, exc: Exception) -> JSONResponse:
    error = cast(CyclicDependencyError, exc)
    return JSONResponse(status_code=409, content={"detail": error.detail})


def create_app(service: TaskService | None = None) -> FastAPI:
    """App factory. Each call gets its own store unless a service is passed in."""
    app = FastAPI(title="Task Scheduler API", version="0.1.0")
    app.state.service = service or TaskService(InMemoryTaskRepository())

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(CyclicDependencyError, cyclic_dependency_handler)

    @app.post("/tasks", status_code=201, response_model=TaskOut)
    def create_task(body: TaskCreate, service: ServiceDep) -> Task:
        return service.create_task(
            body.name, body.description, body.duration_minutes, body.dependencies
        )

    @app.patch("/tasks/{task_id}", response_model=TaskOut)
    def update_task(
        task_id: int, body: TaskUpdate, _existing: ExistingTask, service: ServiceDep
    ) -> Task:
        return service.update_task(
            task_id,
            name=body.name,
            description=body.description,
            duration_minutes=body.duration_minutes,
            dependencies=body.dependencies,
        )

    @app.delete("/tasks/{task_id}", status_code=204)
    def delete_task(task_id: int, service: ServiceDep) -> Response:
        service.delete_task(task_id)
        return Response(status_code=204)

    @app.get("/schedule", response_model=ScheduleOut)
    def get_schedule(service: ServiceDep, mode: ScheduleMode = "sequential") -> ScheduleOut:
        entries, total = service.build_schedule(mode)
        return ScheduleOut.model_validate({"schedule": entries, "total_minutes": total})

    return app


app = create_app()
