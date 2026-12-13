import calendar
from datetime import date, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


def month_bounds(d):
    start = date(d.year, d.month, 1)
    end = date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
    return start, end


def prorate_period(month_start, month_end, covered_until_next=None, end_date=None):
    """Billable (from, to, factor) of a monthly line inside [month_start, month_end].

    covered_until_next: subscription next invoice date; days before it are already invoiced.
    end_date: last day of service (inclusive). Returns None when nothing is billable.
    """
    start = month_start
    if covered_until_next:
        if covered_until_next > month_end:
            return None
        start = max(month_start, covered_until_next)
    stop = month_end
    if end_date:
        stop = min(month_end, end_date)
    if stop < start:
        return None
    days = (stop - start).days + 1
    total = (month_end - month_start).days + 1
    return start, stop, days / total


class SaleOrder(models.Model):
    _inherit = "sale.order"

    fekra_is_claim = fields.Boolean("Monthly claim", copy=False, index=True)
    fekra_claim_month = fields.Date("Claim month", copy=False)
    fekra_claim_invoiceable = fields.Boolean(
        "Invoice from this claim", copy=False,
        help="Only for one-off alignment claims (prorated stub periods not covered by subscriptions). "
             "Normal claims are informational: invoices come from subscription invoicing on the 1st.")
    fekra_claim_approved = fields.Boolean("Approved by customer", copy=False)
    fekra_credit_balance = fields.Monetary("Customer credit", copy=False,
                                           help="Customer credit available (positive) at claim generation.")
    fekra_amount_due = fields.Monetary("Amount due after credit", compute="_compute_fekra_amount_due")

    @api.depends("amount_total", "fekra_credit_balance")
    def _compute_fekra_amount_due(self):
        for o in self:
            o.fekra_amount_due = max(o.amount_total - max(o.fekra_credit_balance, 0.0), 0.0)

    @api.model
    def fekra_partner_credit(self, partner):
        """Credit (positive) from unreconciled receivable lines; negative means the customer owes."""
        partner = partner.commercial_partner_id
        lines = self.env["account.move.line"].search([
            ("partner_id", "child_of", partner.id),
            ("account_id.account_type", "=", "asset_receivable"),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("company_id", "=", self.env.company.id),
        ])
        return -sum(lines.mapped("amount_residual"))

    def fekra_claim_sections(self):
        """[{name, lines: [sale.order.line], subtotal}] grouped by section lines."""
        self.ensure_one()
        sections, current = [], None
        for line in self.order_line.sorted("sequence"):
            if line.display_type == "line_section":
                current = {"name": line.name, "lines": [], "subtotal": 0.0}
                sections.append(current)
            elif not line.display_type:
                if current is None:
                    current = {"name": _("Other"), "lines": [], "subtotal": 0.0}
                    sections.append(current)
                current["lines"].append(line)
                current["subtotal"] += line.price_subtotal
        return sections

    def fekra_service_fee_pct(self):
        """Fekra service fee % (company setting of fekra_fx_pricing, 35 in production); 0 if not installed."""
        self.ensure_one()
        return getattr(self.company_id, "fx_service_fee_pct", 0.0) or 0.0

    def fekra_claim_breakdown(self):
        """Claim split into cost lines (service fee stripped) and ONE service-fee row.

        Unit prices already contain the service fee: price = cost * (1 + pct/100). Each line is shown at
        its cost; the fee is shown once on the total cost. Untaxed total is unchanged (fee = total - costs).
        """
        self.ensure_one()
        pct = self.fekra_service_fee_pct()
        k = 1.0 + pct / 100.0
        cur = self.currency_id
        sections, cost_total = [], 0.0
        for sec in self.fekra_claim_sections():
            lines = []
            for l in sec["lines"]:
                unit = cur.round(l.price_unit / k)
                sub = cur.round(l.price_subtotal / k)
                lines.append({"line": l, "unit": unit, "subtotal": sub})
            sub_total = sum(x["subtotal"] for x in lines)
            cost_total += sub_total
            sections.append({"name": sec["name"], "lines": lines, "subtotal": sub_total})
        fee = cur.round(self.amount_untaxed - cost_total)
        return {"pct": pct, "sections": sections, "cost_total": cost_total, "fee": fee}

    def action_confirm(self):
        for o in self:
            if o.fekra_is_claim and not o.fekra_claim_invoiceable:
                raise UserError(_(
                    "%s is an informational monthly claim. Use 'Mark approved'; the invoice is created by "
                    "consolidated subscription invoicing on the 1st (avoids double billing).", o.name))
        return super().action_confirm()

    def fekra_claim_pdf(self):
        """RPC: base64 PDF of the claim report for these orders."""
        import base64
        pdf, _t = self.env["ir.actions.report"]._render_qweb_pdf("fekra_monthly_claim.report_claim", self.ids)
        return base64.b64encode(pdf).decode()

    def action_fekra_claim_approve(self):
        self.write({"fekra_claim_approved": True})

    @api.model
    def fekra_create_claim(self, partner_id, month, invoiceable=None):
        """RPC entry point: build the monthly claim quotation from the partner's running subscriptions.

        month: 'YYYY-MM-DD' (any day of the month). Returns the new sale.order id.
        """
        partner = self.env["res.partner"].browse(partner_id)
        ms, me = month_bounds(fields.Date.to_date(month))
        groups = self._fekra_subscription_groups(partner, ms, me)
        return self._fekra_build_claim(partner, ms, groups, invoiceable=invoiceable).id

    def _fekra_subscription_groups(self, partner, ms, me):
        """[(section_name, [line_vals])] from running subscriptions (enterprise sale_subscription)."""
        if "is_subscription" not in self._fields:
            return []
        subs = self.search([
            ("partner_id", "child_of", partner.commercial_partner_id.id),
            ("is_subscription", "=", True),
            ("subscription_state", "in", ["3_progress", "4_paused"]),
        ], order="name")
        groups = {}
        for sub in subs:
            plan = sub.plan_id
            monthly = plan.billing_period_unit == "month" and plan.billing_period_value == 1
            nxt = sub.next_invoice_date
            if monthly:
                per = prorate_period(ms, me, nxt, sub.end_date)
            else:
                per = (nxt, nxt, 1.0) if nxt and ms <= nxt <= me else None
            if not per:
                continue
            start, stop, factor = per
            section = (sub.client_order_ref or sub.name).split(" — ")[0].strip()
            vals = groups.setdefault(section, [])
            for l in sub.order_line.filtered(lambda l: not l.display_type and l.product_uom_qty):
                name = l.name
                if monthly and factor < 1.0:
                    name += " [%s → %s, %s/%s days]" % (start, stop, (stop - start).days + 1,
                                                        (me - ms).days + 1)
                elif not monthly:
                    name += " [%s]" % plan.name
                vals.append({
                    "product_id": l.product_id.id,
                    "name": "%s (%s)" % (name, sub.name),
                    "product_uom_qty": l.product_uom_qty,
                    "price_unit": sub.currency_id.round(l.price_unit * factor),
                    "discount": l.discount,
                    "tax_ids": [(6, 0, l.tax_ids.ids)],
                    "_factor": factor,
                })
        return list(groups.items())

    @api.model
    def _fekra_build_claim(self, partner, month_start, groups, invoiceable=None):
        lines, partial = [], False
        seq = 10
        for section, vals_list in groups:
            if not vals_list:
                continue
            lines.append((0, 0, {"display_type": "line_section", "name": section, "sequence": seq}))
            seq += 1
            for v in vals_list:
                v = dict(v)
                factor = v.pop("_factor", 1.0)
                partial = partial or factor < 1.0
                v["sequence"] = seq
                seq += 1
                lines.append((0, 0, v))
        if not lines:
            raise UserError(_("Nothing to claim for %s in %s.", partner.display_name, month_start.strftime("%m/%Y")))
        vals = {
            "partner_id": partner.id,
            "fekra_is_claim": True,
            "fekra_claim_month": month_start,
            "fekra_claim_invoiceable": partial if invoiceable is None else invoiceable,
            "client_order_ref": "المطالبة الشهرية %s" % month_start.strftime("%m/%Y"),
            "fekra_credit_balance": self.fekra_partner_credit(partner),
            "order_line": lines,
        }
        if "validity_date" in self._fields:
            vals["validity_date"] = month_start + timedelta(days=27)
        return self.create(vals)
