{
    'name': 'Pharmacy Management System',
    'version': '19.0.1.0.0',
    'category': 'Inventory',
    'summary': 'Complete Pharmacy System with Multi-Branch, Medicine Management & Professional Invoicing',
    'description': """
        Pharmacy Management System for Odoo 19 Community.
        Features:
        - Professional Dashboard with Live Stats
        - Multiple Pharmacy Branches
        - Medicine & Vaccination Management
        - Branch wise control on Sales, Invoices & Stock
        - Professional Pharmacy Invoice Template
    """,
    'author': 'Eman',
    'depends': ['stock', 'sale', 'sale_stock', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'data/pharmacy_data.xml',
        'views/pharmacy_dashboard_action.xml',
        'views/pharmacy_product_list_action.xml',
        'views/pharmacy_home_views.xml',
        'views/pharmacy_bill_wizard_views.xml',
        'views/pharmacy_location_views.xml',
        'views/product_views.xml',
        'views/sale_views.xml',
        'views/invoice_views.xml',
        'views/pharmacy_menu.xml',
        'report/pharmacy_invoice_template.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'pharmacy_management/static/src/css/pharmacy_dashboard.css',
            'pharmacy_management/static/src/css/pharmacy_product_list.css',
            'pharmacy_management/static/src/xml/pharmacy_dashboard.xml',
            'pharmacy_management/static/src/xml/pharmacy_product_list.xml',
            'pharmacy_management/static/src/js/pharmacy_dashboard.js',
            'pharmacy_management/static/src/js/pharmacy_product_list.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
