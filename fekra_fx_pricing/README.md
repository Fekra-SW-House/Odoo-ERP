# fekra_fx_pricing

EGP pricing for products bought in USD/EUR.

- Rate: Accounting › Configuration › Currencies › USD/EUR › Rates (edit "Unit per EGP" / inverse = EGP per USD). Online auto-update is disabled on install.
- Product › "FX Pricing (EGP)" tab: foreign cost, foreign currency, card fee % (3.5), min card fee EGP (50), yearly-only.
- Company form: Fekra service fee % (30).
- EGP cost = foreign cost × rate → standard_price; price = (cost + max(fee% × cost, min)) × (1 + service%) → list_price and subscription plan prices (Monthly = price, Yearly = 12×; yearly-only: Yearly = price).
- Recompute: Sales › Products › Recompute prices from FX, Action menu on products, or automatically when a rate is created/edited/deleted.
- Sale orders/subscriptions are never repriced automatically; "Update prices from catalog" button appears when lines differ.

RPC: `product.template.fx_recompute_all()`, `sale.order.fx_price_report(ids)`, `sale.order.action_fx_update_prices(ids)`.

## Client cost basis vs internal cost
- The product **Cost** (`standard_price`, shown as "Client cost basis (EGP)") is the cost basis shown to the client before fees — NOT Fekra's real cost.
- `fekra_internal_cost` ("Internal cost (EGP)") is a placeholder for the real internal cost (empty for now).
- `fekra_margin` / `fekra_margin_pct` = sale price − internal cost; computed only when the internal cost is set (else 0).
