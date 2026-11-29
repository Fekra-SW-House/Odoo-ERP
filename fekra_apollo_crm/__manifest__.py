{
    "name": "Fekra Apollo CRM",
    "summary": "Apollo enrichment & outreach gating flags on CRM leads",
    "version": "19.0.1.0.0",
    "description": "See README.md",
    "category": "Sales/CRM",
    "author": "Fekra House",
    "website": "https://fekrahouse.org",
    "license": "LGPL-3",
    "depends": ["crm", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "data/crm_stage_data.xml",
        "views/fekra_outreach_blacklist_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": False,
}
