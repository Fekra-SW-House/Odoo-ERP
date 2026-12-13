from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    fx_lines_to_update = fields.Integer("Lines with outdated price", compute="_compute_fx_lines_to_update")

    def _fx_catalog_price(self, line):
        """Catalog price for the line, plan-aware (subscriptions) without touching the line."""
        tmpl = line.product_id.product_tmpl_id
        plan = getattr(self, "plan_id", False)
        Item = self.env["product.pricelist.item"]
        if plan and "plan_id" in Item._fields:
            item = Item.search([("product_tmpl_id", "=", tmpl.id), ("plan_id", "=", plan.id),
                                ("compute_price", "=", "fixed")], limit=1)
            if item:
                return item.fixed_price
            if tmpl.fx_yearly_only and getattr(plan, "billing_period_unit", "") == "month":
                return tmpl.list_price / 12.0
        price = line.product_id.lst_price
        # FX prices are computed in the company currency (EGP)
        ccur = self.company_id.currency_id
        if self.currency_id and ccur != self.currency_id:
            price = ccur._convert(price, self.currency_id, self.company_id,
                                              self.date_order or fields.Date.context_today(self))
        return price

    def _fx_outdated_lines(self):
        self.ensure_one()
        cur = self.currency_id
        out = []
        for line in self.order_line.filtered(lambda l: l.product_id and not l.display_type):
            new = cur.round(self._fx_catalog_price(line))
            if cur.compare_amounts(new, line.price_unit):
                out.append((line, new))
        return out

    @api.depends("order_line.price_unit", "order_line.product_id")
    def _compute_fx_lines_to_update(self):
        for so in self:
            so.fx_lines_to_update = len(so._fx_outdated_lines()) if so.id else 0

    def fx_price_report(self):
        return [{"order": so.name, "ref": so.client_order_ref,
                 "lines": [{"line": l.id, "product": l.product_id.display_name, "current": l.price_unit, "catalog": n}
                           for l, n in so._fx_outdated_lines()]} for so in self]

    def action_fx_update_prices(self):
        """Explicit, user-triggered: copy catalog prices onto lines (never automatic)."""
        n = 0
        for so in self:
            for line, new in so._fx_outdated_lines():
                old = line.price_unit
                line.price_unit = new
                n += 1
                so.message_post(body="Price of %s updated from catalog: %s → %s" % (
                    line.product_id.display_name, old, new))
        return {"type": "ir.actions.client", "tag": "display_notification",
                "params": {"title": "Prices updated", "type": "success",
                           "message": "%s line(s) updated from catalog." % n,
                           "next": {"type": "ir.actions.client", "tag": "soft_reload"}}}
