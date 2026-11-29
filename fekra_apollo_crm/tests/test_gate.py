from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOutreachGate(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Lead = self.env["crm.lead"]

    def _lead(self, **vals):
        vals.setdefault("name", "Test")
        vals.setdefault("email_from", "ok@good.com")
        return self.Lead.create(vals)

    def test_clean_lead_not_blocked(self):
        lead = self._lead(email_verdict="verified")
        self.assertFalse(lead.outreach_blocked)
        self.assertFalse(lead.outreach_block_reason)

    def test_catch_all_blocks(self):
        lead = self._lead(email_verdict="verified", email_catch_all=True)
        self.assertTrue(lead.outreach_blocked)
        self.assertIn("catch-all", lead.outreach_block_reason)

    def test_verdict_blocks(self):
        for verdict in ("warn", "invalid"):
            self.assertTrue(self._lead(email_verdict=verdict).outreach_blocked, verdict)
        self.assertFalse(self._lead(email_verdict="unknown").outreach_blocked)

    def test_bounce_blocks(self):
        lead = self._lead(email_verdict="verified")
        lead.bounce = True
        self.assertTrue(lead.outreach_blocked)

    def test_blacklist_email_and_domain(self):
        a = self._lead(email_from="john@bad.com", email_verdict="verified")
        b = self._lead(email_from="Jane@Spam.io", email_verdict="verified")
        self.assertFalse(a.blacklisted)
        self.env["fekra.outreach.blacklist"].create([
            {"name": "John@Bad.com", "reason": "bounced"},
            {"name": "spam.io", "reason": "catch_all"},
        ])
        self.assertTrue(a.blacklisted)
        self.assertTrue(b.blacklisted)
        self.assertTrue(b.outreach_blocked)
        c = self._lead(email_from="x@spam.io")
        self.assertTrue(c.blacklisted)

    def test_upsert(self):
        ids = self.Lead.apollo_upsert([
            {"apollo_person_id": "p1", "email_from": "a@acme.com", "partner_name": "Acme", "employees": 42},
            {"email_from": "b@acme.com", "contact_name": "B"},
        ])
        self.assertEqual(len(ids), 2)
        first = self.Lead.browse(ids[0])
        self.assertEqual(first.company_size, "11-50")
        self.assertTrue(first.last_sync_date)
        # update by apollo id
        again = self.Lead.apollo_upsert([{"apollo_person_id": "p1", "email_verdict": "warn"}])
        self.assertEqual(again, [ids[0]])
        self.assertTrue(first.outreach_blocked)
        # update by email (case-insensitive)
        again = self.Lead.apollo_upsert([{"email_from": "B@ACME.com", "offer": "custom_software"}])
        self.assertEqual(again, [ids[1]])
        self.assertEqual(self.Lead.browse(ids[1]).offer, "custom_software")
