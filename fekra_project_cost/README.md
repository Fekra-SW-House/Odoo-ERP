# Fekra Project Cost

Project salary cost by employee assignment (no timesheets).

- `fekra.project.assignment`: employee, project, monthly salary, start/end. Menu: Project > Configuration > Team Cost; also a "Team Cost" tab + "Salary cost" smart button on the project.
- Daily cron "Fekra: monthly project salary cost lines" adds one `account.analytic.line` per assignment per month (amount = -salary, date = 1st of month, name `Salary <Employee> <YYYY-MM>`) up to today/end date. Idempotent (unique assignment+month).
- `project.task` ClickUp fields: `fekra_clickup_id`, `fekra_clickup_url`, `fekra_clickup_status`, `fekra_employee_ids`, `fekra_date_closed` (filled by ~/.hermes/scripts/clickup_odoo_tasks.py).
- RPC: `project.project.fekra_cost_report([ids])`, `fekra.project.assignment.action_generate_cost_lines([ids])`.
