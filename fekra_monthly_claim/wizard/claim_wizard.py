from datetime import date

from odoo import fields, models


class FekraClaimWizard(models.TransientModel):
    _name = "fekra.claim.wizard"
    _description = "Monthly claim generator"

    partner_id = fields.Many2one("res.partner", "Customer", required=True)
    month = fields.Date("Month", required=True, default=lambda s: date.today().replace(day=1),
                        help="Any day of the claim month.")

    def action_generate(self):
        order_id = self.env["sale.order"].fekra_create_claim(self.partner_id.id, self.month)
        return {"type": "ir.actions.act_window", "res_model": "sale.order", "res_id": order_id,
                "view_mode": "form", "target": "current"}
