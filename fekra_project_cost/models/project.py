from datetime import date
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from .fekra_project_assignment import fekra_prorate


class ProjectProject(models.Model):
    _inherit = "project.project"

    fekra_assignment_ids = fields.One2many("fekra.project.assignment", "project_id", string="Team cost")
    fekra_clickup_list_ids = fields.Char("ClickUp list ids", help="Comma separated")
    fekra_salary_cost = fields.Monetary(compute="_compute_fekra_salary_cost", string="Salary cost",
                                        currency_field="currency_id")

    fekra_contract_value = fields.Monetary("Contract value (EGP)", currency_field="currency_id")
    fekra_other_cost_ids = fields.One2many("fekra.project.other.cost", "project_id", string="Other direct costs")
    fekra_other_cost = fields.Monetary(compute="_compute_fekra_profit", string="Other costs", currency_field="currency_id")
    fekra_direct_cost = fields.Monetary(compute="_compute_fekra_profit", string="Total direct cost", currency_field="currency_id")
    fekra_profit = fields.Monetary(compute="_compute_fekra_profit", string="Profit to date", currency_field="currency_id")
    fekra_margin = fields.Float(compute="_compute_fekra_profit", string="Margin %", digits=(16, 1))
    fekra_projection_date = fields.Date(compute="_compute_fekra_profit", string="Projected to")
    fekra_projected_salary = fields.Monetary(compute="_compute_fekra_profit", string="Projected salaries", currency_field="currency_id")
    fekra_projected_cost = fields.Monetary(compute="_compute_fekra_profit", string="Projected direct cost", currency_field="currency_id")
    fekra_projected_profit = fields.Monetary(compute="_compute_fekra_profit", string="Projected profit", currency_field="currency_id")
    fekra_projected_margin = fields.Float(compute="_compute_fekra_profit", string="Projected margin %", digits=(16, 1))
    fekra_overhead_share = fields.Monetary(compute="_compute_fekra_profit", string="Overhead share (to date)", currency_field="currency_id")
    fekra_profit_after_overhead = fields.Monetary(compute="_compute_fekra_profit", string="Profit after overhead", currency_field="currency_id")

    def _fekra_overhead_ratio(self):
        ICP = self.env["ir.config_parameter"].sudo()
        if ICP.get_param("fekra_project_cost.allocate_overhead", "1") in ("0", "False", "false"):
            return 0.0
        Line = self.env["account.analytic.line"]
        overhead = -sum(Line.search([("fekra_overhead_id", "!=", False)]).mapped("amount"))
        all_direct = -sum(Line.search([("fekra_assignment_id", "!=", False)]).mapped("amount"))
        return overhead / all_direct if all_direct else 0.0

    def _fekra_projection_end(self):
        today = fields.Date.context_today(self)
        return self.date or date(today.year, 12, 31)

    def _fekra_projected_salary(self, end):
        total = 0.0
        for a in self.with_context(active_test=False).fekra_assignment_ids.filtered("active"):
            last = min(a.date_end, end) if a.date_end else end
            m = a.date_start.replace(day=1)
            while m <= last:
                total += fekra_prorate(a.monthly_salary, m, a.date_start, last)
                m += relativedelta(months=1)
        return round(total, 2)

    @api.depends("fekra_contract_value", "fekra_other_cost_ids.amount", "fekra_assignment_ids.monthly_salary",
                 "fekra_assignment_ids.date_start", "fekra_assignment_ids.date_end", "date")
    def _compute_fekra_profit(self):
        ratio = self._fekra_overhead_ratio() if self else 0.0
        for p in self:
            contract = p.fekra_contract_value
            other = sum(p.fekra_other_cost_ids.mapped("amount"))
            direct = p.fekra_salary_cost + other
            end = p._fekra_projection_end()
            proj_sal = p._fekra_projected_salary(end)
            # projected never below what is already booked
            proj_cost = max(proj_sal, p.fekra_salary_cost) + other
            share = round(p.fekra_salary_cost * ratio, 2)
            p.fekra_other_cost = other
            p.fekra_direct_cost = direct
            p.fekra_profit = contract - direct
            p.fekra_margin = (contract - direct) / contract * 100 if contract else 0.0
            p.fekra_projection_date = end
            p.fekra_projected_salary = proj_sal
            p.fekra_projected_cost = proj_cost
            p.fekra_projected_profit = contract - proj_cost
            p.fekra_projected_margin = (contract - proj_cost) / contract * 100 if contract else 0.0
            p.fekra_overhead_share = share
            p.fekra_profit_after_overhead = contract - direct - share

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
                "contract_value": p.fekra_contract_value,
                "other_costs": p.fekra_other_cost,
                "other_cost_lines": [{"name": c.name, "partner": c.partner_id.name or "", "amount": c.amount,
                                      "date": str(c.date), "notes": c.notes or ""} for c in p.fekra_other_cost_ids],
                "direct_cost": p.fekra_direct_cost,
                "profit": p.fekra_profit,
                "margin_pct": round(p.fekra_margin, 2),
                "projected_to": str(p.fekra_projection_date),
                "projected_salary": p.fekra_projected_salary,
                "projected_cost": p.fekra_projected_cost,
                "projected_profit": p.fekra_projected_profit,
                "projected_margin_pct": round(p.fekra_projected_margin, 2),
                "profit_after_overhead": p.fekra_profit_after_overhead,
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
