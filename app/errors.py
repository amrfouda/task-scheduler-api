"""Domain errors. Each carries the HTTP status and message the API returns."""


class AppError(Exception):
    """Base class for errors that map to an HTTP response body {"detail": ...}."""

    status_code = 400
    default_detail = "Bad request"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail if detail is not None else self.default_detail
        super().__init__(self.detail)


class TaskNotFoundError(AppError):
    status_code = 404
    default_detail = "Task not found"


class UnknownDependencyError(AppError):
    status_code = 422
    default_detail = "Unknown dependency"


class SelfDependencyError(AppError):
    status_code = 409
    default_detail = "A task cannot depend on itself"


class DeleteConflictError(AppError):
    status_code = 409
    default_detail = "Task is still required by another task"


class CyclicDependencyError(AppError):
    status_code = 409
    default_detail = "Cyclic dependency detected"
