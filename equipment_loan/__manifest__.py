{
    "name": "Equipment Loans",
    "summary": "Know who has which company equipment and when it is due back",
    "description": """
Track the loan of company equipment (laptops, phones, tools...) to employees:
who has what, since when, when it is due back, and which loans are overdue.
Equipment can be put in maintenance or retired, and each employee only sees
the equipment lent to them.
""",
    "version": "18.0.1.1.0",
    "category": "Human Resources",
    "author": "Javier Beltrán Domínguez",
    "website": "https://javierbedo.github.io",
    "license": "LGPL-3",
    "depends": ["hr", "mail"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/mail_activity_type_data.xml",
        "data/ir_cron_data.xml",
        "views/equipment_views.xml",
        "views/loan_views.xml",
        "views/menus.xml",
    ],
    "demo": ["demo/demo.xml"],
    "application": True,
    "images": ["static/description/banner.png"],
    "installable": True,
}
