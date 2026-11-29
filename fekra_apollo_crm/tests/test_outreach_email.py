from datetime import datetime

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOutreachEmail(TransactionCase):

    def test_counts_and_next_date(self):
        lead = self.env["crm.lead"].create({"name": "L", "email_from": "x@y.com"})
        self.assertEqual(lead.lead_source, "manual")
        self.assertEqual(lead.emails_sent_count, 0)
        self.assertFalse(lead.next_email_date)
        Email = self.env["fekra.outreach.email"]
        Email.create([
            {"lead_id": lead.id, "step": 1, "status": "sent", "sent_date": datetime(2026, 11, 20, 9)},
            {"lead_id": lead.id, "step": 2, "status": "opened", "sent_date": datetime(2026, 11, 24, 9)},
            {"lead_id": lead.id, "step": 3, "status": "scheduled", "scheduled_date": datetime(2026, 12, 5, 9)},
            {"lead_id": lead.id, "step": 4, "status": "scheduled", "scheduled_date": datetime(2026, 12, 1, 9)},
            {"lead_id": lead.id, "step": 5, "status": "skipped"},
        ])
        self.assertEqual(lead.emails_sent_count, 2)
        self.assertEqual(lead.outreach_email_count, 5)
        self.assertEqual(lead.next_email_date, datetime(2026, 12, 1, 9))
        self.assertEqual(lead.last_email_date, datetime(2026, 11, 24, 9))
        self.assertEqual(lead.outreach_status_label, "Sent 2 · next 01/12")
        # step 4 goes out -> next date moves
        lead.outreach_email_ids.filtered(lambda m: m.step == 4).write(
            {"status": "sent", "sent_date": datetime(2026, 12, 1, 9)})
        self.assertEqual(lead.emails_sent_count, 3)
        self.assertEqual(lead.next_email_date, datetime(2026, 12, 5, 9))
        self.assertEqual(self.env["crm.lead"].search_count(
            [("id", "=", lead.id), ("next_email_date", "!=", False)]), 1)

    def test_upsert_emails_and_source(self):
        Lead = self.env["crm.lead"]
        [lid] = Lead.apollo_upsert([{
            "apollo_person_id": "pe1", "email_from": "e@acme.com", "source_detail": "Egypt CTOs",
            "emails": [
                {"step": 1, "subject": "Hi", "status": "sent", "sent_date": "2026-11-25 08:00:00", "sequence": "S1"},
                {"step": 2, "subject": "Follow up", "status": "scheduled", "scheduled_date": "2026-12-01 08:00:00", "sequence": "S1"},
            ],
        }])
        lead = Lead.browse(lid)
        self.assertEqual(lead.lead_source, "apollo")
        self.assertEqual(lead.source_detail, "Egypt CTOs")
        self.assertEqual(len(lead.outreach_email_ids), 2)
        self.assertEqual(lead.emails_sent_count, 1)
        # re-sync: step 2 now sent, same (lead, step, sequence) -> updated, not duplicated
        Lead.apollo_upsert([{
            "apollo_person_id": "pe1",
            "emails": [{"step": 2, "status": "sent", "sent_date": "2026-12-01 08:05:00",
                        "apollo_message_id": "m2", "sequence": "S1"},
                       {"step": 1, "status": "scheduled", "scheduled_date": "2026-12-03 08:00:00", "sequence": "S2"}],
        }])
        self.assertEqual(len(lead.outreach_email_ids), 3)
        self.assertEqual(lead.emails_sent_count, 2)
        step2 = lead.outreach_email_ids.filtered(lambda m: m.step == 2)
        self.assertEqual(step2.apollo_message_id, "m2")
        self.assertEqual(step2.subject, "Follow up")
        self.assertEqual(lead.next_email_date, datetime(2026, 12, 3, 8))
        # explicit Apify source
        [lid2] = Lead.apollo_upsert([{"email_from": "g@maps.com", "lead_source": "apify_google_maps",
                                      "source_detail": "compass/crawler-google-places"}])
        self.assertEqual(Lead.browse(lid2).lead_source, "apify_google_maps")
