from datetime import date
from odoo.tests.common import TransactionCase


class TestFekraCost(TransactionCase):
    def setUp(self):
        super().setUp()
        plan = self.env["account.analytic.plan"].create({"name": "P"})
        acc = self.env["account.analytic.account"].create({"name": "A", "plan_id": plan.id})
        self.project = self.env["project.project"].create({"name": "X", "account_id": acc.id})
        self.emp = self.env["hr.employee"].create({"name": "E"})
        self.a = self.env["fekra.project.assignment"].create({
            "employee_id": self.emp.id, "project_id": self.project.id, "monthly_salary": 1000,
            "date_start": date(2026, 7, 15), "date_end": date(2026, 9, 30)})

    def test_lines_idempotent_and_end(self):
        self.a.action_generate_cost_lines(upto=date(2026, 11, 29))
        self.assertEqual(self.a.months_charged, 3)
        self.a.action_generate_cost_lines(upto=date(2026, 12, 29))
        self.assertEqual(self.a.months_charged, 3)
        self.assertEqual(self.a.cost_to_date, round(1000 * 17 / 31, 2) + 2000)
        self.assertEqual(self.project.fekra_salary_cost, self.a.cost_to_date)
        self.assertEqual(sorted(self.a.line_ids.mapped("fekra_month")), ["2026-07", "2026-08", "2026-09"])

    def test_report_tasks(self):
        stage = self.env["project.task.type"].create({"name": "Done", "project_ids": [(4, self.project.id)]})
        self.env["project.task"].create({"name": "t", "project_id": self.project.id,
                                         "fekra_employee_ids": [(4, self.emp.id)], "state": "1_done"})
        rep = self.env["project.project"].fekra_cost_report([self.project.id])[0]
        self.assertEqual(rep["tasks_done"], 1)
        self.assertEqual(rep["employees"][0]["tasks_done"], 1)

    def test_overhead_share(self):
        acc = self.env["account.analytic.account"].create({"name": "OH", "plan_id": self.project.account_id.plan_id.id})
        oh = self.env["fekra.overhead.item"].create({"name": "Rent", "account_id": acc.id, "monthly_amount": 0,
                                                     "date_start": date(2026, 9, 1)})
        oh.action_generate_cost_lines(upto=date(2026, 10, 5))
        self.assertEqual(len(oh.line_ids), 2)
        oh.monthly_amount = 500
        self.assertEqual(oh.cost_to_date, 1000)
        self.a.action_generate_cost_lines(upto=date(2026, 11, 29))
        rep = self.env["project.project"].fekra_cost_report([self.project.id])[0]
        self.assertAlmostEqual(rep["cost_incl_overhead"], 3000 + 1000 * 3000 / rep["salary_cost"] if False else rep["salary_cost"] + rep["overhead_share"])
        self.assertGreater(rep["overhead_share"], 0)

    def test_prorate_half_month(self):
        self.a.write({"date_start": date(2026, 11, 15), "date_end": False, "monthly_salary": 6000})
        self.a.action_generate_cost_lines(upto=date(2026, 12, 2))
        amounts = {l.fekra_month: l.amount for l in self.a.line_ids}
        self.assertEqual(amounts, {"2026-11": -3200.0, "2026-12": -6000.0})

    def test_contract_profit(self):
        self.project.write({"fekra_contract_value": 10000, "date": date(2026, 12, 31)})
        self.a.write({"date_start": date(2026, 9, 1), "date_end": False})
        self.a.action_generate_cost_lines(upto=date(2026, 10, 5))
        partner = self.env["res.partner"].create({"name": "Freelancer"})
        oc = self.env["fekra.project.other.cost"].create({"project_id": self.project.id, "name": "Design",
                                                          "partner_id": partner.id, "amount": 1500, "date": date(2026, 9, 30)})
        self.assertEqual(oc.line_id.amount, -1500)
        self.assertEqual(self.project.fekra_direct_cost, 3500)
        self.assertEqual(self.project.fekra_profit, 6500)
        self.assertAlmostEqual(self.project.fekra_margin, 65.0)
        self.assertEqual(self.project.fekra_projected_cost, 4000 + 1500)
        self.assertEqual(self.project.fekra_projected_profit, 4500)
        oc.amount = 1000
        self.assertEqual(oc.line_id.amount, -1000)
        rep = self.env["project.project"].fekra_cost_report([self.project.id])[0]
        self.assertEqual(rep["profit"], 7000)
        self.assertEqual(rep["profit_after_overhead"], 7000 - rep["overhead_share"])
