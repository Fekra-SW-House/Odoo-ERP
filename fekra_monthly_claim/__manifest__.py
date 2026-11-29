{
    "name": "Fekra Monthly Claim (المطالبة الشهرية)",
    "version": "19.0.1.0.1",
    "summary": "Monthly subscription statement quotation per customer with department sections, credit and Arabic RTL PDF",
    "author": "Fekra House",
    "license": "LGPL-3",
    "category": "Sales",
    "depends": ["account", "sale_management"],
    "data": [
        "security/ir.model.access.csv",
        "report/claim_report.xml",
        "wizard/claim_wizard_views.xml",
        "views/sale_order_views.xml",
    ],
    "installable": True,
}
