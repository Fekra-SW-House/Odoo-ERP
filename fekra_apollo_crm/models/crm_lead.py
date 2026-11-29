from odoo import api, fields, models

COMPANY_SIZES = [
    ("1-10", "1-10"), ("11-50", "11-50"), ("51-200", "51-200"),
    ("201-500", "201-500"), ("501-1000", "501-1000"), ("1000+", "1000+"),
]


def _size_bucket(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        return False
    for upper, key in ((10, "1-10"), (50, "11-50"), (200, "51-200"), (500, "201-500"), (1000, "501-1000")):
        if n <= upper:
            return key
    return "1000+"


class CrmLead(models.Model):
    _inherit = "crm.lead"

    apollo_person_id = fields.Char("Apollo Person ID", index=True, copy=False)
    apollo_org_id = fields.Char("Apollo Organization ID", index=True)
    linkedin_url = fields.Char("LinkedIn URL")
    company_size = fields.Selection(COMPANY_SIZES, "Company Size")
    industry = fields.Char()
    apollo_country = fields.Char("Country (Apollo)")
    email_verdict = fields.Selection(
        [("verified", "Verified"), ("warn", "Warn"), ("invalid", "Invalid"), ("unknown", "Unknown")],
        default="unknown", tracking=True)
    email_catch_all = fields.Boolean("Catch-all Email", tracking=True)
    blacklisted = fields.Boolean(compute="_compute_outreach_blacklisted", store=True)
    bounce = fields.Boolean("Bounced", tracking=True)
    bounce_date = fields.Date()
    offer = fields.Selection([("odoo", "Odoo"), ("custom_software", "Custom Software")], tracking=True)
    apollo_sequence_id = fields.Char("Apollo Sequence ID")
    sequence_state = fields.Selection(
        [("not_enrolled", "Not Enrolled"), ("paused", "Paused"), ("active", "Active"),
         ("replied", "Replied"), ("bounced", "Bounced"), ("finished", "Finished")],
        default="not_enrolled", tracking=True)
    first_email_date = fields.Date("First Email Date")
    last_sync_date = fields.Datetime("Last Apollo Sync")
    outreach_blocked = fields.Boolean(compute="_compute_outreach_blocked", store=True)
    outreach_block_reason = fields.Char(compute="_compute_outreach_blocked", store=True)

    @api.depends("email_from")
    def _compute_outreach_blacklisted(self):
        entries = set(self.env["fekra.outreach.blacklist"].sudo().search([]).mapped("name"))
        for lead in self:
            email = (lead.email_from or "").strip().lower()
            domain = email.rsplit("@", 1)[-1] if "@" in email else ""
            lead.blacklisted = bool(email) and (email in entries or (domain and domain in entries))

    @api.depends("email_catch_all", "email_verdict", "blacklisted", "bounce")
    def _compute_outreach_blocked(self):
        for lead in self:
            reasons = []
            if lead.email_catch_all:
                reasons.append("catch-all email")
            if lead.email_verdict in ("warn", "invalid"):
                reasons.append("email verdict %s" % lead.email_verdict)
            if lead.blacklisted:
                reasons.append("blacklisted")
            if lead.bounce:
                reasons.append("bounced")
            lead.outreach_blocked = bool(reasons)
            lead.outreach_block_reason = ", ".join(reasons) or False

    @api.model
    def apollo_upsert(self, vals_list):
        """Create or update leads from Apollo data.

        Matches on apollo_person_id first, then email_from (case-insensitive).
        Accepts `employees` (int) as a shortcut for company_size.
        Returns the list of lead ids, in input order.
        """
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        ids = []
        now = fields.Datetime.now()
        for vals in vals_list:
            vals = dict(vals)
            if "employees" in vals:
                vals["company_size"] = _size_bucket(vals.pop("employees"))
            vals.setdefault("last_sync_date", now)
            lead = self.browse()
            if vals.get("apollo_person_id"):
                lead = self.with_context(active_test=False).search(
                    [("apollo_person_id", "=", vals["apollo_person_id"])], limit=1)
            if not lead and vals.get("email_from"):
                lead = self.with_context(active_test=False).search(
                    [("email_from", "=ilike", vals["email_from"].strip())], limit=1)
            if lead:
                lead.write(vals)
            else:
                vals.setdefault("name", vals.get("partner_name") or vals.get("contact_name") or vals.get("email_from") or "Apollo lead")
                vals.setdefault("type", "lead")
                lead = self.create(vals)
            ids.append(lead.id)
        return ids
