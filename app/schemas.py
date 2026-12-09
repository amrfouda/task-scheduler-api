from typing import Annotated, Literal

from pydantic import BaseModel, Field

StrictInt = Annotated[int, Field(strict=True)]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Description = Annotated[str, Field(max_length=500)]
Duration = Annotated[int, Field(strict=True, ge=1, le=10000)]

ScheduleMode = Literal["sequential", "parallel"]


class TaskCreate(BaseModel):
    name: Name
    description: Description
    duration_minutes: Duration
    dependencies: list[StrictInt] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    """Every field is optional; an explicit null is treated like an omitted field.

    Unknown fields (including task_id) are ignored: pydantic's default is extra="ignore".
    """

    name: Name | None = None
    description: Description | None = None
    duration_minutes: Duration | None = None
    dependencies: list[StrictInt] | None = None


class TaskOut(BaseModel):
    task_id: int
    name: str
    description: str
    duration_minutes: int
    dependencies: list[int]


class ScheduleEntryOut(BaseModel):
    task_id: int
    name: str
    start_minute: int
    end_minute: int


class ScheduleOut(BaseModel):
    schedule: list[ScheduleEntryOut]
    total_minutes: int
