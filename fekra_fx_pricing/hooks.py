def post_init_hook(env):
    """Rates are maintained by hand: switch off automatic online rate updates."""
    companies = env["res.company"].search([])
    if "currency_interval_unit" in companies._fields:
        companies.write({"currency_interval_unit": "manually"})
    cron = env.ref("currency_rate_live.ir_cron_currency_update", raise_if_not_found=False)
    if cron:
        cron.active = False
