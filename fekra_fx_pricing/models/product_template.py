from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    fx_foreign_cost = fields.Float("Foreign cost", digits=(16, 4),
                                   help="Vendor price in the foreign currency (e.g. 20 USD).")
    fx_currency_id = fields.Many2one("res.currency", "Foreign currency")
    fx_card_fee_pct = fields.Float("Card fee %", default=3.5)
    fx_min_card_fee = fields.Float("Min card fee (EGP)", default=50.0)
    fx_yearly_only = fields.Boolean("Yearly-only item",
                                    help="Price is per year: the Yearly plan price equals the computed price.")
    fx_rate = fields.Float("Current rate (EGP)", compute="_compute_fx_preview", digits=(16, 4))
    fx_egp_cost = fields.Float("Client cost basis (EGP)", compute="_compute_fx_preview", digits=(16, 2),
                               help="Cost shown to the client before fees (stored in the product Cost field). "
                                    "NOT Fekra's internal cost.")
    fekra_internal_cost = fields.Float("Internal cost (EGP)", digits=(16, 2),
                                       help="Real internal cost to Fekra (to be provided). Margin uses this field only.")
    fekra_margin = fields.Float("Margin (EGP)", compute="_compute_fekra_margin", digits=(16, 2))
    fekra_margin_pct = fields.Float("Margin %", compute="_compute_fekra_margin", digits=(16, 2))
    fx_egp_price = fields.Float("EGP price (preview)", compute="_compute_fx_preview", digits=(16, 2))

    def _fx_rate_for(self, currency, company=None):
        company = company or self.env.company
        if not currency or currency == company.currency_id:
            return 1.0
        return currency._get_conversion_rate(currency, company.currency_id, company, fields.Date.context_today(self))

    def _fx_values(self):
        self.ensure_one()
        company = self.env.company
        if self.fx_currency_id and self.fx_foreign_cost:
            rate = self._fx_rate_for(self.fx_currency_id, company)
            cost = self.fx_foreign_cost * rate
        else:
            rate, cost = 1.0, self.standard_price
        fee = max(cost * self.fx_card_fee_pct / 100.0, self.fx_min_card_fee)
        price = (cost + fee) * (1 + company.fx_service_fee_pct / 100.0)
        cur = company.currency_id
        return rate, cur.round(cost), cur.round(price)

    @api.depends("fx_foreign_cost", "fx_currency_id", "fx_card_fee_pct", "fx_min_card_fee", "standard_price")
    @api.depends_context("company")
    def _compute_fx_preview(self):
        for t in self:
            t.fx_rate, t.fx_egp_cost, t.fx_egp_price = t._fx_values()

    @api.depends("list_price", "fekra_internal_cost")
    def _compute_fekra_margin(self):
        for t in self:
            if t.fekra_internal_cost:
                t.fekra_margin = t.list_price - t.fekra_internal_cost
                t.fekra_margin_pct = t.list_price and t.fekra_margin / t.list_price * 100.0 or 0.0
            else:
                t.fekra_margin = t.fekra_margin_pct = 0.0

    def _fx_plan_items(self):
        Item = self.env["product.pricelist.item"]
        if "plan_id" not in Item._fields:
            return Item
        return Item.search([("product_tmpl_id", "in", self.ids), ("plan_id", "!=", False)])

    def action_fx_recompute(self):
        """Recompute EGP cost / sale price / plan prices of FX products (or all FX products if empty)."""
        products = self or self.search([("fx_currency_id", "!=", False), ("fx_foreign_cost", "!=", 0)])
        products = products.filtered(lambda t: t.fx_currency_id and t.fx_foreign_cost)
        changes = []
        for t in products:
            rate, cost, price = t._fx_values()
            old_cost = t.standard_price
            t.write({"standard_price": cost, "list_price": price})
            for item in t._fx_plan_items():
                plan = item.plan_id
                months = {"month": 1, "year": 12, "week": 12 / 52.0}.get(
                    getattr(plan, "billing_period_unit", "month"), 1) * (getattr(plan, "billing_period_value", 1) or 1)
                if t.fx_yearly_only:
                    new = price * months / 12.0
                else:
                    new = price * months
                item.write({"compute_price": "fixed", "fixed_price": t.currency_id.round(new)})
            changes.append({"id": t.id, "name": t.name, "currency": t.fx_currency_id.name, "rate": rate,
                            "old_cost": old_cost, "new_cost": cost, "price": price})
        return changes

    def action_fx_recompute_ui(self):
        res = self.action_fx_recompute()
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"title": "FX prices recomputed", "type": "success",
                           "message": "%s product(s) repriced in EGP." % len(res), "sticky": False,
                           "next": {"type": "ir.actions.act_window_close"}}}

    @api.model
    def fx_recompute_all(self):
        return self.search([]).action_fx_recompute()
