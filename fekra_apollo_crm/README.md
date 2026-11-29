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
