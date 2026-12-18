"""Relational schema. Statuses are stored as constrained strings (portable across PostgreSQL/SQLite)."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String,
                        Text, UniqueConstraint, false, func)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

ROLES = ("Administrator", "Project Manager", "Team Lead", "Operations Manager")
PROJECT_STATUSES = ("Planning", "Active", "On Hold", "Completed")
PRIORITIES = ("Low", "Medium", "High", "Critical")
TASK_STATUSES = ("Not Started", "In Progress", "Blocked", "Completed")


def _in(col: str, values) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Stamp:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Demo:
    # True = synthetic demonstration record. Real/anonymised data later is loaded with is_demo = False.
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Archivable:
    # Soft delete: archived rows are hidden from lists and excluded from KPIs but never destroyed.
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Team(Base, Stamp, Demo):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text)
    employees: Mapped[list["Employee"]] = relationship(back_populates="team")


class Employee(Base, Stamp, Demo):
    __tablename__ = "employees"
    __table_args__ = (CheckConstraint("weekly_capacity_hours > 0", name="ck_emp_capacity"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    designation: Mapped[str] = mapped_column(String(120))
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    skills: Mapped[Optional[str]] = mapped_column(Text)  # comma-separated
    weekly_capacity_hours: Mapped[float] = mapped_column(Float, default=40)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    team: Mapped[Team] = relationship(back_populates="employees")


class User(Base, Stamp, Demo):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="ck_user_role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    hashed_password: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(30))
    employee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Project(Base, Stamp, Demo, Archivable):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(_in("status", PROJECT_STATUSES), name="ck_project_status"),
        CheckConstraint(_in("priority", PRIORITIES), name="ck_project_priority"),
        CheckConstraint("expected_end_date >= start_date", name="ck_project_dates"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text)
    objectives: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="Planning")
    priority: Mapped[str] = mapped_column(String(10), default="Medium")
    start_date: Mapped[date] = mapped_column(Date)
    expected_end_date: Mapped[date] = mapped_column(Date)
    manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))
    manager: Mapped[Optional[Employee]] = relationship()
    tasks: Mapped[list["Task"]] = relationship(back_populates="project")
    milestones: Mapped[list["Milestone"]] = relationship(back_populates="project")


class ProjectMember(Base, Stamp):
    """Employees assigned to a project (planning-level assignment, separate from task assignment)."""
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "employee_id", name="uq_project_member"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Milestone(Base, Stamp, Demo):
    __tablename__ = "milestones"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(160))
    due_date: Mapped[date] = mapped_column(Date)
    completed_date: Mapped[Optional[date]] = mapped_column(Date)
    project: Mapped[Project] = relationship(back_populates="milestones")


class WorkflowStage(Base):
    __tablename__ = "workflow_stages"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    sequence: Mapped[int] = mapped_column(Integer, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Task(Base, Stamp, Demo, Archivable):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(_in("status", TASK_STATUSES), name="ck_task_status"),
        CheckConstraint(_in("priority", PRIORITIES), name="ck_task_priority"),
        CheckConstraint("estimated_hours >= 0", name="ck_task_est"),
        CheckConstraint("actual_hours >= 0", name="ck_task_act"),
        CheckConstraint("due_date IS NULL OR planned_start_date IS NULL OR due_date >= planned_start_date",
                        name="ck_task_planned_dates"),
        CheckConstraint("completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
                        name="ck_task_actual_dates"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[Optional[str]] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default="Medium")
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"), index=True)  # NULL = unassigned
    estimated_hours: Mapped[float] = mapped_column(Float, default=0)
    actual_hours: Mapped[float] = mapped_column(Float, default=0)  # = sum(work_logs.hours)
    status: Mapped[str] = mapped_column(String(20), default="Not Started", index=True)
    current_stage_id: Mapped[Optional[int]] = mapped_column(ForeignKey("workflow_stages.id"))
    planned_start_date: Mapped[Optional[date]] = mapped_column(Date)
    due_date: Mapped[Optional[date]] = mapped_column(Date)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    project: Mapped[Project] = relationship(back_populates="tasks")
    assignee: Mapped[Optional[Employee]] = relationship()
    current_stage: Mapped[Optional[WorkflowStage]] = relationship()


class TaskStatusHistory(Base, Demo):
    __tablename__ = "task_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    changed_at: Mapped[datetime] = mapped_column(DateTime)
    changed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))


class TaskStageHistory(Base, Demo):
    """One row per visit to a stage.
    entered_at      = task joined the stage queue
    work_started_at = first active work (NULL = still waiting, never invented)
    exited_at       = task left the stage (NULL = still in stage)
    waiting = work_started_at - entered_at | elapsed = exited_at - entered_at | active = work_logs hours."""
    __tablename__ = "task_stage_history"
    __table_args__ = (
        CheckConstraint("work_started_at IS NULL OR work_started_at >= entered_at", name="ck_tsh_work"),
        CheckConstraint("exited_at IS NULL OR exited_at >= entered_at", name="ck_tsh_exit"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("workflow_stages.id"))
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))
    entered_at: Mapped[datetime] = mapped_column(DateTime)
    work_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    exited_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    is_rework: Mapped[bool] = mapped_column(Boolean, default=False)


class WorkLog(Base, Demo):
    __tablename__ = "work_logs"
    __table_args__ = (CheckConstraint("hours > 0", name="ck_log_hours"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    stage_id: Mapped[Optional[int]] = mapped_column(ForeignKey("workflow_stages.id"))
    log_date: Mapped[date] = mapped_column(Date)
    hours: Mapped[float] = mapped_column(Float)


class CapacityRecord(Base, Demo):
    __tablename__ = "capacity_records"
    __table_args__ = (UniqueConstraint("employee_id", "week_start", name="uq_capacity_emp_week"),
                      CheckConstraint("available_hours >= 0", name="ck_cap_hours"))
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    week_start: Mapped[date] = mapped_column(Date)  # Monday
    available_hours: Mapped[float] = mapped_column(Float)


class ReworkRecord(Base, Demo):
    __tablename__ = "rework_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    from_stage_id: Mapped[int] = mapped_column(ForeignKey("workflow_stages.id"))
    to_stage_id: Mapped[int] = mapped_column(ForeignKey("workflow_stages.id"))
    reported_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    reason_category: Mapped[str] = mapped_column(String(60))
    rework_hours: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text)


class Alert(Base, Stamp, Demo):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    rule_code: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[Optional[int]] = mapped_column(Integer)
    message: Mapped[str] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)


RECOMMENDATION_STATUSES = ("Open", "Acknowledged", "Actioned", "Dismissed", "Resolved")


class Recommendation(Base, Stamp, Demo):
    """Rule-based, human-reviewed recommendation (Milestone 4). `detected_at` is when the current episode was first
    detected; `fingerprint` (rule:entity) keeps one row per issue across analysis runs. Nothing here changes
    operational data: reviewing only records a person's decision."""
    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alerts.id"))
    issue: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    implication: Mapped[str] = mapped_column(Text)
    suggested_action: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(10))
    detected_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="Open")
    fingerprint: Mapped[Optional[str]] = mapped_column(String(160), unique=True)
    rule_code: Mapped[Optional[str]] = mapped_column(String(40), index=True)
    category: Mapped[Optional[str]] = mapped_column(String(40))
    entity_type: Mapped[Optional[str]] = mapped_column(String(30))
    entity_id: Mapped[Optional[int]] = mapped_column(Integer)      # polymorphic reference, deliberately not a foreign key
    entity_label: Mapped[Optional[str]] = mapped_column(String(200))
    project_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    team_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    review_note: Mapped[Optional[str]] = mapped_column(Text)


class DecisionScan(Base):
    """Audit trail of each Decision Support analysis run: who ran it, when, with which thresholds."""
    __tablename__ = "decision_scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_at: Mapped[datetime] = mapped_column(DateTime)
    run_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    params_json: Mapped[str] = mapped_column(Text)
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    resolved: Mapped[int] = mapped_column(Integer, default=0)
    total_open: Mapped[int] = mapped_column(Integer, default=0)
    skipped_json: Mapped[Optional[str]] = mapped_column(Text)
