# Fekra Monthly Claim (المطالبة الشهرية)

Sales › Monthly Claim › Generate Monthly Claim: pick customer + month → ONE quotation (`sale.order`, not a subscription)
with a section per department (subscription `client_order_ref`, e.g. "Media Team") and member × tool lines, VAT from the
subscription lines (10% for Elmahmoudya). PDF: Print › "المطالبة الشهرية / Monthly Claim" (Arabic RTL, Fekra House header,
department subtotals, pre-VAT, VAT, total, customer credit, amount due after credit).

## Proration
Monthly subscription lines are billed for the part of the month not already invoiced:
from max(1st, subscription next invoice date) to min(month end, end date — inclusive), factor = days / days in month.
Next invoice date after month end → already covered, skipped. Yearly plans appear only in the month of their next invoice date.

## Invoicing flow (single source of truth — no double billing)
1. All monthly subscriptions renew on the **1st** (next invoice date = 1st of month).
2. Before the 1st, generate the month's claim → send PDF to the customer → **Mark approved**. A normal claim is
   informational: **Confirm is blocked** on it.
3. On the 1st, invoices come ONLY from subscriptions: Sales › Subscriptions, filter the customer's subscriptions to invoice,
   select all → Action › Create invoices → consolidated (one invoice per customer). Disable per-subscription automatic
   invoicing if you want strictly one invoice (or let the cron run and use consolidation manually).
4. Exception: a one-off **alignment claim** (prorated stub periods that no subscription will invoice, e.g. December 2026
   when the renewal day moved to the 1st) has "Invoice from this claim" ticked; confirm it and create its invoice from the claim.

Credit shown = −(unreconciled posted receivable residual) of the customer at generation; editable on the claim tab.

RPC: `sale.order.fekra_create_claim(partner_id, 'YYYY-MM-01')` → order id; `sale.order.fekra_claim_pdf([id])` → base64 PDF. Report: `fekra_monthly_claim.report_claim`.
