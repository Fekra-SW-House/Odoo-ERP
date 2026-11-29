from datetime import date
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError


def fekra_prorate(amount, month, start, end):
    """Monthly amount prorated by calendar days covered in `month` (1st of month)."""
    nxt = month + relativedelta(months=1)
    days = (nxt - month).days
    s = max(month, start)
    e = min(nxt - relativedelta(days=1), end) if end else nxt - relativedelta(days=1)
    covered = (e - s).days + 1
    if covered <= 0:
        return 0.0
    return round(amount * covered / days, 2)


class FekraProjectAssignment(models.Model):
    _name = "fekra.project.assignment"
    _description = "Employee assignment to a project (monthly salary cost)"
    _order = "project_id, date_start"

    employee_id = fields.Many2one("hr.employee", required=True, index=True)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    monthly_salary = fields.Monetary(required=True)
    currency_id = fields.Many2one("res.currency", required=True,
                                  default=lambda s: s.env.ref("base.EGP", raise_if_not_found=False) or s.env.company.currency_id)
    date_start = fields.Date(required=True)
    date_end = fields.Date(help="Empty = ongoing")
    notes = fields.Text()
    active = fields.Boolean(default=True)
    line_ids = fields.One2many("account.analytic.line", "fekra_assignment_id", string="Cost lines")
    cost_to_date = fields.Monetary(compute="_compute_fekra_cost")
    months_charged = fields.Integer(compute="_compute_fekra_cost")
    tasks_done = fields.Integer(compute="_compute_fekra_tasks")
    tasks_open = fields.Integer(compute="_compute_fekra_tasks")

    def write(self, vals):
        res = super().write(vals)
        if {"monthly_salary", "date_start", "date_end"} & set(vals):
            for r in self:
                for line in r.line_ids:
                    m = fields.Date.to_date(line.fekra_month + "-01")
                    if m < r.date_start.replace(day=1) or (r.date_end and m > r.date_end):
                        line.unlink()
                    else:
                        line.amount = -fekra_prorate(r.monthly_salary, m, r.date_start, r.date_end)
        return res

    @api.constrains("date_start", "date_end")
    def _check_fekra_dates(self):
        for r in self:
            if r.date_end and r.date_end < r.date_start:
                raise ValidationError("End date is before start date.")

    @api.depends("line_ids.amount")
    def _compute_fekra_cost(self):
        for r in self:
            r.cost_to_date = -sum(r.line_ids.mapped("amount"))
            r.months_charged = len(r.line_ids)

    def _compute_fekra_tasks(self):
        Task = self.env["project.task"].with_context(active_test=False)
        for r in self:
            dom = [("project_id", "=", r.project_id.id), ("fekra_employee_ids", "in", r.employee_id.ids)]
            r.tasks_done = Task.search_count(dom + [("state", "=", "1_done")])
            r.tasks_open = Task.search_count(dom + [("state", "not in", ["1_done", "1_canceled"])])

    def _fekra_months(self, upto):
        """First day of each month from start month to min(end, upto)."""
        self.ensure_one()
        last = min(self.date_end, upto) if self.date_end else upto
        m = self.date_start.replace(day=1)
        res = []
        while m <= last:
            res.append(m)
            m += relativedelta(months=1)
        return res

    def action_generate_cost_lines(self, upto=None):
        upto = upto or fields.Date.context_today(self)
        Line = self.env["account.analytic.line"]
        created = Line
        for r in self.filtered("active"):
            account = r.project_id.account_id
            if not account:
                raise ValidationError(f"Project {r.project_id.name} has no analytic account.")
            done = set(r.line_ids.mapped("fekra_month"))
            for m in r._fekra_months(upto):
                key = m.strftime("%Y-%m")
                if key in done:
                    continue
                created |= Line.create({
                    "name": f"Salary {r.employee_id.name} {key}",
                    "date": m,
                    "amount": -fekra_prorate(r.monthly_salary, m, r.date_start, r.date_end),
                    "currency_id": r.currency_id.id,
                    "account_id": account.id,
                    "fekra_assignment_id": r.id,
                    "fekra_employee_id": r.employee_id.id,
                    "fekra_month": key,
                })
        return created

    @api.model
    def _cron_generate_cost_lines(self):
        self.search([]).action_generate_cost_lines()
        self.env["fekra.overhead.item"]._cron_generate_cost_lines()


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    fekra_assignment_id = fields.Many2one("fekra.project.assignment", index=True, ondelete="set null")
    fekra_employee_id = fields.Many2one("hr.employee", string="Cost employee", index=True)
    fekra_month = fields.Char("Cost month", help="YYYY-MM")

    _fekra_assignment_month_uniq = models.Constraint(
        "unique(fekra_assignment_id, fekra_month)", "One salary line per assignment per month.")
