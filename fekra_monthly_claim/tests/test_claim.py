from datetime import date

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..models.sale_order import prorate_period


@tagged("post_install", "-at_install")
class TestClaim(TransactionCase):
    def test_prorate(self):
        ms, me = date(2026, 12, 1), date(2026, 12, 31)
        self.assertEqual(prorate_period(ms, me, date(2026, 12, 1))[2], 1.0)
        s, e, f = prorate_period(ms, me, date(2026, 12, 23))
        self.assertEqual((s, e), (date(2026, 12, 23), me))
        self.assertAlmostEqual(f, 9 / 31)
        self.assertAlmostEqual(prorate_period(ms, me, date(2026, 12, 18), date(2026, 12, 18))[2], 1 / 31)
        self.assertIsNone(prorate_period(ms, me, date(2027, 1, 1)))
        self.assertIsNone(prorate_period(ms, me, date(2026, 12, 20), date(2026, 12, 19)))

    def test_build_and_report(self):
        partner = self.env["res.partner"].create({"name": "Claim Customer"})
        prod = self.env["product.product"].create({"name": "Tool", "list_price": 100})
        groups = [("Media Team", [{"product_id": prod.id, "name": "m1 x Tool", "product_uom_qty": 1,
                                   "price_unit": 100.0, "tax_ids": [(6, 0, [])], "_factor": 0.9},
                                  {"product_id": prod.id, "name": "m2 x Tool", "product_uom_qty": 2,
                                   "price_unit": 50.0, "tax_ids": [(6, 0, [])], "_factor": 1.0}]),
                  ("Ministry", [{"product_id": prod.id, "name": "m3 x Tool", "product_uom_qty": 1,
                                 "price_unit": 30.0, "tax_ids": [(6, 0, [])], "_factor": 0.5}])]
        so = self.env["sale.order"]._fekra_build_claim(partner, date(2026, 12, 1), groups)
        self.assertTrue(so.fekra_is_claim)
        self.assertTrue(so.fekra_claim_invoiceable)  # contains a prorated stub
        secs = so.fekra_claim_sections()
        self.assertEqual([s["name"] for s in secs], ["Media Team", "Ministry"])
        self.assertAlmostEqual(secs[0]["subtotal"], 200.0)
        self.assertAlmostEqual(so.amount_untaxed, 230.0)
        self.assertAlmostEqual(so.fekra_amount_due, so.amount_total)
        pdf, _t = self.env["ir.actions.report"]._render_qweb_html("fekra_monthly_claim.report_claim", so.ids)
        self.assertIn("Media Team", pdf.decode())
        # informational claim cannot be confirmed
        groups[1][1][0]["_factor"] = 1.0
        groups[0][1][0]["_factor"] = 1.0
        so2 = self.env["sale.order"]._fekra_build_claim(partner, date(2027, 1, 1), groups)
        self.assertFalse(so2.fekra_claim_invoiceable)
        with self.assertRaises(UserError):
            so2.action_confirm()
        so2.action_fekra_claim_approve()
        self.assertTrue(so2.fekra_claim_approved)
        so.fekra_credit_balance = 1000
        self.assertEqual(so.fekra_amount_due, 0.0)

    def test_service_fee_split(self):
        partner = self.env["res.partner"].create({"name": "Fee Customer"})
        prod = self.env["product.product"].create({"name": "Tool2", "list_price": 135})
        groups = [("Team", [{"product_id": prod.id, "name": "a", "product_uom_qty": 2, "price_unit": 135.0,
                             "tax_ids": [(6, 0, [])], "_factor": 1.0},
                            {"product_id": prod.id, "name": "b", "product_uom_qty": 1, "price_unit": 270.0,
                             "tax_ids": [(6, 0, [])], "_factor": 1.0}])]
        so = self.env["sale.order"]._fekra_build_claim(partner, date(2027, 2, 1), groups)
        if not hasattr(so.company_id, "fx_service_fee_pct"):
            self.skipTest("fekra_fx_pricing not installed")
        so.company_id.fx_service_fee_pct = 35.0
        bd = so.fekra_claim_breakdown()
        self.assertAlmostEqual(bd["cost_total"], 400.0)
        self.assertAlmostEqual(bd["fee"], 140.0)
        self.assertAlmostEqual(bd["cost_total"] + bd["fee"], so.amount_untaxed)
        html, _t = self.env["ir.actions.report"]._render_qweb_html("fekra_monthly_claim.report_claim", so.ids)
        self.assertIn("35%", html.decode())
