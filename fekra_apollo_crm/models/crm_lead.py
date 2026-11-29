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


LEAD_SOURCES = [
    ("apollo", "Apollo"), ("apify_google_maps", "Apify: Google Maps"),
    ("apify_linkedin", "Apify: LinkedIn"), ("apify_other", "Apify: Other"),
    ("linkedin_inbound", "LinkedIn Inbound"), ("website", "Website"),
    ("manual", "Manual"), ("other", "Other"),
]
SENT_STATUSES = ("sent", "opened", "replied", "bounced")
EMAIL_KEYS = ("step", "subject", "status", "scheduled_date", "sent_date", "apollo_message_id", "sequence")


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
    lead_source = fields.Selection(LEAD_SOURCES, "Lead Source", default="manual", tracking=True, index=True)
    source_detail = fields.Char("Source Detail", help="e.g. Apify actor name / Apollo search name")
    outreach_email_ids = fields.One2many("fekra.outreach.email", "lead_id", "Outreach Emails")
    outreach_email_count = fields.Integer(compute="_compute_outreach_email_count", string="Emails")
    emails_sent_count = fields.Integer("Emails Sent", compute="_compute_outreach_emails", store=True)
    next_email_date = fields.Datetime("Next Email", compute="_compute_outreach_emails", store=True)
    last_email_date = fields.Datetime("Last Email Sent", compute="_compute_outreach_emails", store=True)
    outreach_status_label = fields.Char("Outreach", compute="_compute_outreach_emails", store=True)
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

    @api.depends("outreach_email_ids.status", "outreach_email_ids.scheduled_date", "outreach_email_ids.sent_date")
    def _compute_outreach_emails(self):
        for lead in self:
            mails = lead.outreach_email_ids
            sent = mails.filtered(lambda m: m.status in SENT_STATUSES)
            sched = [d for d in mails.filtered(lambda m: m.status == "scheduled").mapped("scheduled_date") if d]
            sent_dates = [d for d in sent.mapped("sent_date") if d]
            lead.emails_sent_count = len(sent)
            lead.next_email_date = min(sched) if sched else False
            lead.last_email_date = max(sent_dates) if sent_dates else False
            parts = []
            if sent:
                parts.append("Sent %d" % len(sent))
            if sched:
                parts.append("next %s" % min(sched).strftime("%d/%m"))
            lead.outreach_status_label = " · ".join(parts) or False

    def _compute_outreach_email_count(self):
        for lead in self:
            lead.outreach_email_count = len(lead.outreach_email_ids)

    def action_view_outreach_emails(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": "Outreach Emails",
            "res_model": "fekra.outreach.email",
            "view_mode": "list,calendar,form",
            "domain": [("lead_id", "=", self.id)],
            "context": {"default_lead_id": self.id},
        }

    def _upsert_outreach_emails(self, emails):
        self.ensure_one()
        Email = self.env["fekra.outreach.email"]
        for em in emails or []:
            ev = {k: em[k] for k in EMAIL_KEYS if k in em}
            ev.setdefault("step", 1)
            rec = Email.search([("lead_id", "=", self.id), ("step", "=", ev["step"]),
                                ("sequence", "=", ev.get("sequence") or False)], limit=1)
            if rec:
                rec.write(ev)
            else:
                Email.create(dict(ev, lead_id=self.id))

    @api.model
    def apollo_upsert(self, vals_list):
        """Create or update leads from Apollo data.

        Matches on apollo_person_id first, then email_from (case-insensitive).
        Accepts `employees` (int) as a shortcut for company_size, `lead_source`/
        `source_detail` (new leads default to source 'apollo'), and `emails`: a list
        of {step, subject, status, scheduled_date, sent_date, apollo_message_id,
        sequence} upserted by (lead, step, sequence).
        Returns the list of lead ids, in input order.
        """
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        ids = []
        now = fields.Datetime.now()
        for vals in vals_list:
            vals = dict(vals)
            emails = vals.pop("emails", None)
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
                vals.setdefault("lead_source", "apollo")
                lead = self.create(vals)
            if emails:
                lead._upsert_outreach_emails(emails)
            ids.append(lead.id)
        return ids
