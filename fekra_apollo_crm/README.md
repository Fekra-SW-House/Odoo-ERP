# fekra_apollo_crm

Apollo enrichment fields and outreach gating flags on `crm.lead` (Odoo 19).

## Features
- Apollo fields on leads: person/org IDs, LinkedIn, job title (`function`), company size, industry, country.
- Email quality: `email_verdict`, `email_catch_all`, `bounce`/`bounce_date`, `blacklisted` (computed from the blacklist).
- **Enrollment gate**: `outreach_blocked` (+ `outreach_block_reason`) is true when catch-all, verdict warn/invalid, blacklisted or bounced.
- Outreach tracking: `offer` (odoo / custom_software), `apollo_sequence_id`, `sequence_state`, `first_email_date`, `last_sync_date`.
- `fekra.outreach.blacklist` (email or domain) — CRM > Configuration > Outreach Blacklist.
- Stages (noupdate): Sourced, Enrolled, Opened, Replied, Meeting, Proposal.
- Lead form tab "Apollo & Outreach" with red "Outreach Blocked" ribbon; filters Blocked / Odoo Offer / Custom Offer / Replied; group by Offer / Sequence State / Country.

## API: `crm.lead.apollo_upsert(vals_list)`
Matches by `apollo_person_id`, then `email_from` (case-insensitive); updates or creates. Returns ids in input order. `employees` (int) is mapped to a `company_size` bucket.

```python
import xmlrpc.client
url, db, user, key = "https://<db>.odoo.com", "<db>", "<login>", "<api key>"
uid = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/common").authenticate(db, user, key, {})
m = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/object")
ids = m.execute_kw(db, uid, key, "crm.lead", "apollo_upsert", [[{
    "apollo_person_id": "64ab...", "email_from": "ceo@acme.com",
    "contact_name": "Jane Doe", "partner_name": "Acme", "function": "CEO",
    "employees": 120, "industry": "Retail", "apollo_country": "Egypt",
    "email_verdict": "verified", "email_catch_all": False,
    "offer": "odoo", "apollo_sequence_id": "6b0781b712d5ce00185d07f7", "sequence_state": "paused",
}]])
```
Blacklist: `m.execute_kw(db, uid, key, "fekra.outreach.blacklist", "create", [[{"name": "bad.com", "reason": "catch_all"}]])`.


## Lead source & outreach email log (v19.0.1.1.0)

- **Lead Source** (`lead_source`): apollo, apify_google_maps, apify_linkedin, apify_other,
  linkedin_inbound, website, manual (default), other — plus free-text `source_detail`
  (Apify actor name / Apollo search name). Shown as a badge on kanban cards and in the list.
- **Outreach Email Log** (`fekra.outreach.email`): one row per sequence step with status
  scheduled / sent / opened / replied / bounced / skipped, `scheduled_date`, `sent_date`,
  `apollo_message_id`, `sequence`. On the lead: **Emails** smart button + "Outreach Emails" tab.
- Computed (stored) on the lead: `emails_sent_count` (sent/opened/replied/bounced),
  `next_email_date` (earliest scheduled), `last_email_date`, `outreach_status_label`
  (e.g. `Sent 2 · next 01/12`).
- Filters: *Emails scheduled*, *Emails sent*, *Source: Apollo*, *Source: Apify*; group by *Source*.
- Menu: **CRM > Outreach > Email Log** (list + calendar on scheduled date) and
  **Sent Emails (Calendar)** (calendar on sent date).

### apollo_upsert with source + emails

```python
env["crm.lead"].apollo_upsert([{
    "apollo_person_id": "abc", "email_from": "ceo@acme.com",
    "lead_source": "apollo",            # new leads default to "apollo"
    "source_detail": "Egypt CTOs search",
    "emails": [
        {"step": 1, "subject": "Hi", "status": "sent", "sent_date": "2026-11-25 08:00:00",
         "sequence": "Odoo offer", "apollo_message_id": "m1"},
        {"step": 2, "subject": "Follow up", "status": "scheduled",
         "scheduled_date": "2026-12-01 08:00:00", "sequence": "Odoo offer"},
    ],
}])
```
Emails are upserted by (lead, step, sequence), so re-syncing updates statuses without duplicates.
