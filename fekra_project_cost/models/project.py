from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    fekra_assignment_ids = fields.One2many("fekra.project.assignment", "project_id", string="Team cost")
    fekra_clickup_list_ids = fields.Char("ClickUp list ids", help="Comma separated")
    fekra_salary_cost = fields.Monetary(compute="_compute_fekra_salary_cost", string="Salary cost",
                                        currency_field="currency_id")

    def _compute_fekra_salary_cost(self):
        Line = self.env["account.analytic.line"]
        for p in self:
            lines = Line.search([("fekra_assignment_id.project_id", "=", p.id)]) if p.id else Line
            p.fekra_salary_cost = -sum(lines.mapped("amount"))

    def action_fekra_view_cost(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Salary cost",
            "res_model": "fekra.project.assignment",
            "view_mode": "list,form",
            "domain": [("project_id", "=", self.id)],
            "context": {"default_project_id": self.id, "active_test": False},
        }

    @api.model
    def fekra_cost_report(self, project_ids=None):
        """RPC helper: per project tasks + salary cost + per employee."""
        projects = self.browse(project_ids) if project_ids else self.search([("fekra_assignment_ids", "!=", False)])
        Task = self.env["project.task"].with_context(active_test=False)
        ICP = self.env["ir.config_parameter"].sudo()
        allocate = ICP.get_param("fekra_project_cost.allocate_overhead", "1") not in ("0", "False", "false")
        overhead = -sum(self.env["account.analytic.line"].search([("fekra_overhead_id", "!=", False)]).mapped("amount"))
        all_direct = -sum(self.env["account.analytic.line"].search([("fekra_assignment_id", "!=", False)]).mapped("amount"))
        out = []
        for p in projects:
            tdom = [("project_id", "=", p.id)]
            out.append({
                "project": p.name, "id": p.id,
                "tasks_total": Task.search_count(tdom),
                "tasks_done": Task.search_count(tdom + [("state", "=", "1_done")]),
                "tasks_open": Task.search_count(tdom + [("state", "not in", ["1_done", "1_canceled"])]),
                "salary_cost": p.fekra_salary_cost,
                "overhead_share": (overhead * p.fekra_salary_cost / all_direct) if (allocate and all_direct) else 0.0,
                "cost_incl_overhead": p.fekra_salary_cost + ((overhead * p.fekra_salary_cost / all_direct) if (allocate and all_direct) else 0.0),
                "employees": [{
                    "employee": a.employee_id.name, "monthly": a.monthly_salary,
                    "start": str(a.date_start), "end": str(a.date_end or ""),
                    "months": a.months_charged, "cost": a.cost_to_date,
                    "tasks_done": a.tasks_done, "tasks_open": a.tasks_open,
                } for a in p.with_context(active_test=False).fekra_assignment_ids],
            })
        return out


class ProjectTask(models.Model):
    _inherit = "project.task"

    fekra_clickup_id = fields.Char("ClickUp id", index=True, copy=False)
    fekra_clickup_url = fields.Char("ClickUp url", copy=False)
    fekra_clickup_status = fields.Char("ClickUp status", copy=False)
    fekra_employee_ids = fields.Many2many("hr.employee", string="Assignees (employees)")
    fekra_date_closed = fields.Datetime("Closed on (ClickUp)")
