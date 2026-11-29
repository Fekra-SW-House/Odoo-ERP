from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    fx_service_fee_pct = fields.Float("Fekra service fee %", default=30.0)
