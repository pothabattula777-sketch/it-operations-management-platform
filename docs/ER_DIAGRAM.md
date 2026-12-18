# ER diagram (schema through Milestone 4: adds project_members, is_archived, recommendation review fields and decision_scans)
Paste into https://mermaid.live or view in VS Code with a Mermaid extension.

```mermaid
erDiagram
  TEAMS ||--o{ EMPLOYEES : has
  EMPLOYEES ||--o| USERS : "may log in as"
  EMPLOYEES ||--o{ PROJECTS : manages
  PROJECTS ||--o{ TASKS : contains
  PROJECTS ||--o{ MILESTONES : has
  PROJECTS ||--o{ PROJECT_MEMBERS : "team"
  EMPLOYEES ||--o{ PROJECT_MEMBERS : "assigned as"
  EMPLOYEES ||--o{ TASKS : "assigned to"
  WORKFLOW_STAGES ||--o{ TASKS : "current stage"
  TASKS ||--o{ TASK_STATUS_HISTORY : logs
  TASKS ||--o{ TASK_STAGE_HISTORY : "visits stages"
  WORKFLOW_STAGES ||--o{ TASK_STAGE_HISTORY : in
  TASKS ||--o{ WORK_LOGS : "effort recorded"
  EMPLOYEES ||--o{ WORK_LOGS : logs
  EMPLOYEES ||--o{ CAPACITY_RECORDS : "weekly capacity"
  TASKS ||--o{ REWORK_RECORDS : "needs rework"
  ALERTS ||--o{ RECOMMENDATIONS : triggers
  USERS ||--o{ RECOMMENDATIONS : reviews
  USERS ||--o{ DECISION_SCANS : runs
```
