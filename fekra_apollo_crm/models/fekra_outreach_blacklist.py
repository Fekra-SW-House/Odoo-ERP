from odoo import api, fields, models


class FekraOutreachBlacklist(models.Model):
    _name = "fekra.outreach.blacklist"
    _description = "Outreach Blacklist (email or domain)"
    _order = "date desc, id desc"

    name = fields.Char(
        "Email or Domain", required=True, index=True,
        help="Full email (a@b.com) or a bare domain (b.com).")
    entry_type = fields.Selection(
        [("email", "Email"), ("domain", "Domain")],
        compute="_compute_entry_type", store=True)
    reason = fields.Selection(
        [("bounced", "Bounced"), ("catch_all", "Catch-all domain"),
         ("unsubscribed", "Unsubscribed"), ("manual", "Manual")],
        default="manual", required=True)
    note = fields.Char()
    date = fields.Date(default=fields.Date.context_today, required=True)

    _name_uniq = models.Constraint("UNIQUE(name)", "This email/domain is already blacklisted.")

    @api.depends("name")
    def _compute_entry_type(self):
        for rec in self:
            rec.entry_type = "email" if rec.name and "@" in rec.name else "domain"

    @api.model
    def _normalize(self, value):
        return (value or "").strip().lower()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name"):
                vals["name"] = self._normalize(vals["name"])
        records = super().create(vals_list)
        self._refresh_leads()
        return records

    def write(self, vals):
        if vals.get("name"):
            vals["name"] = self._normalize(vals["name"])
        res = super().write(vals)
        self._refresh_leads()
        return res

    def unlink(self):
        res = super().unlink()
        self._refresh_leads()
        return res

    @api.model
    def _refresh_leads(self):
        leads = self.env["crm.lead"].with_context(active_test=False).search([("email_from", "!=", False)])
        leads._compute_outreach_blacklisted()
