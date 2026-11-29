{
    "name": "Fekra FX Pricing (EGP)",
    "version": "19.0.1.0.0",
    "summary": "EGP pricing from foreign-currency vendor costs with an editable USD/EUR rate",
    "author": "Fekra House",
    "license": "LGPL-3",
    "category": "Sales",
    "depends": ["account", "sale_management"],
    "data": [
        "security/ir.model.access.csv",
        "views/views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
