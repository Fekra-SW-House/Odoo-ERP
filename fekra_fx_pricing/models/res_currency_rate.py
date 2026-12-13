from odoo import api, models


class ResCurrencyRate(models.Model):
    _inherit = "res.currency.rate"

    def _fx_reprice(self, currencies):
        if self.env.context.get("fx_no_reprice") or not currencies:
            return
        Tmpl = self.env["product.template"].sudo()
        tmpls = Tmpl.search([("fx_currency_id", "in", currencies.ids), ("fx_foreign_cost", "!=", 0)])
        for company in self.env.companies | self.mapped("company_id"):
            tmpls.with_company(company).action_fx_recompute()

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        self._fx_reprice(recs.currency_id)
        return recs

    def write(self, vals):
        res = super().write(vals)
        self._fx_reprice(self.currency_id)
        return res

    def unlink(self):
        cur = self.currency_id
        res = super().unlink()
        self._fx_reprice(cur)
        return res
