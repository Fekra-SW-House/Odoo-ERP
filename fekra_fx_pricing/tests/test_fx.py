from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFx(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.egp = cls.env.ref("base.EGP")
        cls.usd = cls.env.ref("base.USD")
        (cls.egp | cls.usd).active = True
        cls.company = cls.env["res.company"].create({"name": "FX Test EG", "currency_id": cls.egp.id,
                                                     "fx_service_fee_pct": 30.0})
        cls.env.user.company_ids |= cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        cls.cur = cls.company.currency_id
        cls.p = cls.env["product.template"].create({
            "name": "Cursor", "type": "service", "company_id": cls.company.id, "fx_foreign_cost": 20.0, "fx_currency_id": cls.usd.id,
            "standard_price": 1030, "list_price": 1404})
        cls.partner = cls.env["res.partner"].create({"name": "Client"})

    def _set_rate(self, egp_per_usd):
        today = fields.Date.today()
        r = self.env["res.currency.rate"].search([("currency_id", "=", self.usd.id), ("name", "=", today),
                                                  ("company_id", "=", self.company.id)])
        vals = {"rate": 1.0 / egp_per_usd}
        if r:
            r.write(vals)
        else:
            self.env["res.currency.rate"].create(dict(vals, currency_id=self.usd.id, name=today, company_id=self.company.id))

    def test_rate_change_reprices_product_not_order(self):
        if self.cur == self.usd:
            self.skipTest("company currency is USD in this DB")
        self._set_rate(54)
        self.usd.invalidate_recordset()
        self.assertAlmostEqual(self.usd.with_company(self.company).inverse_rate, 54, 2)
        self.assertAlmostEqual(self.p.standard_price, 1080, 2)
        self.assertAlmostEqual(self.p.list_price, (1080 + 50) * 1.3, 2)
        pl = self.env["product.pricelist"].create({"name": "EGP", "currency_id": self.egp.id, "company_id": self.company.id})
        so = self.env["sale.order"].create({"partner_id": self.partner.id, "pricelist_id": pl.id, "order_line": [
            (0, 0, {"product_id": self.p.product_variant_id.id, "product_uom_qty": 1})]})
        so.action_confirm()
        line = so.order_line
        before = line.price_unit
        self.assertEqual(so.fx_lines_to_update, 0)
        self._set_rate(60)
        self.assertAlmostEqual(self.p.standard_price, 1200, 2)
        self.assertAlmostEqual(self.p.list_price, (1200 + 50) * 1.3, 2)
        self.assertEqual(line.price_unit, before, "running line must not change silently")
        so.invalidate_recordset()
        self.assertEqual(so.fx_lines_to_update, 1)
        so.action_fx_update_prices()
        self.assertAlmostEqual(line.price_unit, (1200 + 50) * 1.3, 2)
        self.assertEqual(so.fx_lines_to_update, 0)

    def test_fee_percentage_branch(self):
        if self.cur == self.usd:
            self.skipTest("company currency is USD in this DB")
        self._set_rate(54)
        self.p.fx_foreign_cost = 250  # 13500 EGP -> 3.5% = 472.5 > 50
        self.p.action_fx_recompute()
        self.assertAlmostEqual(self.p.list_price, (13500 + 472.5) * 1.3, 2)
