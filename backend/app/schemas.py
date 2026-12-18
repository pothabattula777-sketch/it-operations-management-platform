"""Pydantic request models. extra='forbid' means clients can never set is_demo / is_archived / ids directly."""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProjectStatus = Literal["Planning", "Active", "On Hold", "Completed"]
Priority = Literal["Low", "Medium", "High", "Critical"]
TaskStatus = Literal["Not Started", "In Progress", "Blocked", "Completed"]


class Strict(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ProjectCreate(Strict):
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = None
    objectives: Optional[str] = None
    status: ProjectStatus = "Planning"
    priority: Priority = "Medium"
    start_date: date
    expected_end_date: date
    manager_id: Optional[int] = None

    @model_validator(mode="after")
    def _dates(self):
        if self.expected_end_date < self.start_date:
            raise ValueError("expected_end_date must be on or after start_date")
        return self


class ProjectUpdate(Strict):
    code: Optional[str] = Field(default=None, min_length=1, max_length=20)
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    objectives: Optional[str] = None
    status: Optional[ProjectStatus] = None
    priority: Optional[Priority] = None
    start_date: Optional[date] = None
    expected_end_date: Optional[date] = None
    manager_id: Optional[int] = None


class TaskCreate(Strict):
    project_id: int
    title: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    priority: Priority = "Medium"
    assignee_id: Optional[int] = None
    estimated_hours: float = Field(default=0, ge=0, le=10000)
    planned_start_date: Optional[date] = None
    due_date: Optional[date] = None

    @model_validator(mode="after")
    def _dates(self):
        if self.due_date and self.planned_start_date and self.due_date < self.planned_start_date:
            raise ValueError("due_date must be on or after planned_start_date")
        return self


class TaskUpdate(Strict):
    project_id: Optional[int] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    priority: Optional[Priority] = None
    estimated_hours: Optional[float] = Field(default=None, ge=0, le=10000)
    planned_start_date: Optional[date] = None
    due_date: Optional[date] = None


class StatusChange(Strict):
    status: TaskStatus


class AssigneeChange(Strict):
    assignee_id: Optional[int] = None


class WorkLogCreate(Strict):
    hours: float = Field(gt=0, le=24)
    log_date: date
    employee_id: Optional[int] = None


class EmployeeCreate(Strict):
    employee_code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    designation: str = Field(min_length=1, max_length=120)
    team_id: int
    skills: Optional[str] = None
    weekly_capacity_hours: float = Field(default=40, gt=0, le=80)
    is_active: bool = True


class EmployeeUpdate(Strict):
    employee_code: Optional[str] = Field(default=None, min_length=1, max_length=20)
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    designation: Optional[str] = Field(default=None, min_length=1, max_length=120)
    team_id: Optional[int] = None
    skills: Optional[str] = None
    weekly_capacity_hours: Optional[float] = Field(default=None, gt=0, le=80)
    is_active: Optional[bool] = None


class TeamBody(Strict):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None


class MemberAdd(Strict):
    employee_id: int
