from odoo import api, fields, models
from odoo.exceptions import ValidationError


class FekraProjectOtherCost(models.Model):
    _name = "fekra.project.other.cost"
    _description = "Other direct project cost (freelancers, purchases)"
    _order = "project_id, date"

    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="cascade")
    name = fields.Char(required=True)
    partner_id = fields.Many2one("res.partner", string="Paid to")
    amount = fields.Monetary(required=True)
    currency_id = fields.Many2one("res.currency", required=True,
                                  default=lambda s: s.env.ref("base.EGP", raise_if_not_found=False) or s.env.company.currency_id)
    date = fields.Date(required=True, default=fields.Date.context_today)
    notes = fields.Char()
    line_id = fields.Many2one("account.analytic.line", string="Analytic line", readonly=True, copy=False, ondelete="set null")

    def _fekra_line_vals(self):
        account = self.project_id.account_id
        if not account:
            raise ValidationError(f"Project {self.project_id.name} has no analytic account.")
        return {"name": self.name, "date": self.date, "amount": -self.amount, "currency_id": self.currency_id.id,
                "account_id": account.id, "partner_id": self.partner_id.id or False, "fekra_other_cost_id": self.id}

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        for r in recs:
            r.line_id = self.env["account.analytic.line"].create(r._fekra_line_vals())
        return recs

    def write(self, vals):
        res = super().write(vals)
        if {"name", "amount", "date", "partner_id", "project_id", "currency_id"} & set(vals):
            for r in self:
                if r.line_id:
                    r.line_id.write(r._fekra_line_vals())
                else:
                    r.line_id = self.env["account.analytic.line"].create(r._fekra_line_vals())
        return res

    def unlink(self):
        self.mapped("line_id").unlink()
        return super().unlink()


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    fekra_other_cost_id = fields.Many2one("fekra.project.other.cost", index=True, ondelete="set null")
