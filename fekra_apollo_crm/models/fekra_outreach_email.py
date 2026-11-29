from odoo import api, fields, models

EMAIL_STATUS = [
    ("scheduled", "Scheduled"), ("sent", "Sent"), ("opened", "Opened"),
    ("replied", "Replied"), ("bounced", "Bounced"), ("skipped", "Skipped"),
]
SENT_STATUSES = ("sent", "opened", "replied", "bounced")


class FekraOutreachEmail(models.Model):
    _name = "fekra.outreach.email"
    _description = "Outreach Email (sent / scheduled)"
    _order = "lead_id, sequence, step, id"

    lead_id = fields.Many2one("crm.lead", required=True, ondelete="cascade", index=True)
    partner_name = fields.Char(related="lead_id.partner_name", string="Company")
    email_from = fields.Char(related="lead_id.email_from", string="Email")
    step = fields.Integer(default=1, required=True)
    subject = fields.Char()
    status = fields.Selection(EMAIL_STATUS, default="scheduled", required=True, index=True)
    scheduled_date = fields.Datetime()
    sent_date = fields.Datetime()
    apollo_message_id = fields.Char("Apollo Message ID", index=True)
    sequence = fields.Char("Sequence", help="Apollo sequence name/id")
    is_sent = fields.Boolean(compute="_compute_is_sent", store=True)

    @api.depends("status")
    def _compute_is_sent(self):
        for rec in self:
            rec.is_sent = rec.status in SENT_STATUSES
