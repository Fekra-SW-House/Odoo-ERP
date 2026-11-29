from dateutil.relativedelta import relativedelta
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from .fekra_project_assignment import fekra_prorate


class FekraOverheadItem(models.Model):
    _name = "fekra.overhead.item"
    _description = "Company overhead item (monthly)"
    _order = "name"

    name = fields.Char(required=True)
    category = fields.Selection([("rent", "Rent"), ("utility", "Utility"), ("salary", "Salary"), ("other", "Other")],
                                default="other", required=True)
    employee_id = fields.Many2one("hr.employee")
    account_id = fields.Many2one("account.analytic.account", required=True, string="Analytic account")
    monthly_amount = fields.Monetary()
    currency_id = fields.Many2one("res.currency", required=True,
                                  default=lambda s: s.env.ref("base.EGP", raise_if_not_found=False) or s.env.company.currency_id)
    date_start = fields.Date(required=True)
    date_end = fields.Date()
    notes = fields.Text()
    active = fields.Boolean(default=True)
    line_ids = fields.One2many("account.analytic.line", "fekra_overhead_id")
    cost_to_date = fields.Monetary(compute="_compute_fekra_cost")

    @api.depends("line_ids.amount")
    def _compute_fekra_cost(self):
        for r in self:
            r.cost_to_date = -sum(r.line_ids.mapped("amount"))

    def write(self, vals):
        res = super().write(vals)
        if {"monthly_amount", "date_start", "date_end"} & set(vals):
            # amount/dates confirmed later: reprice existing monthly lines (prorated)
            for r in self:
                for line in r.line_ids:
                    m = fields.Date.to_date(line.fekra_month + "-01")
                    if m < r.date_start.replace(day=1) or (r.date_end and m > r.date_end):
                        line.unlink()
                    else:
                        line.amount = -fekra_prorate(r.monthly_amount, m, r.date_start, r.date_end)
        return res

    def action_generate_cost_lines(self, upto=None):
        upto = upto or fields.Date.context_today(self)
        Line = self.env["account.analytic.line"]
        created = Line
        for r in self.filtered("active"):
            done = set(r.line_ids.mapped("fekra_month"))
            last = min(r.date_end, upto) if r.date_end else upto
            m = r.date_start.replace(day=1)
            while m <= last:
                key = m.strftime("%Y-%m")
                if key not in done:
                    created |= Line.create({
                        "name": f"Overhead {r.name} {key}", "date": m, "amount": -fekra_prorate(r.monthly_amount, m, r.date_start, r.date_end),
                        "currency_id": r.currency_id.id, "account_id": r.account_id.id,
                        "fekra_overhead_id": r.id, "fekra_employee_id": r.employee_id.id or False,
                        "fekra_month": key,
                    })
                m += relativedelta(months=1)
        return created

    @api.model
    def _cron_generate_cost_lines(self):
        self.search([]).action_generate_cost_lines()


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    fekra_overhead_id = fields.Many2one("fekra.overhead.item", index=True, ondelete="set null")

    _fekra_overhead_month_uniq = models.Constraint(
        "unique(fekra_overhead_id, fekra_month)", "One line per overhead item per month.")
