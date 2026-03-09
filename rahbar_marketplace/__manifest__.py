# -*- coding: utf-8 -*-
{
    'name': 'Rahbar Marketplace',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': 'Source address, delivery address and customer/vendor types (wholesaler, manufacturer, etc.)',
    'description': """
Rahbar Marketplace
==================
* Adds **Source Address** on partners and sale orders (like Delivery Address).
* Manages **Customer Type** and **Vendor Type** on partners: Wholesaler, Manufacturer, Retailer, Distributor, etc.
    """,
    'author': 'Rahbar',
    'website': '',
    'license': 'LGPL-3',
    'depends': ['base', 'sale', 'contacts', 'stock', 'purchase_stock'],
    'data': [
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/purchase_order_views.xml',
        'views/rahbar_contact_menus.xml',
        'data/contacts_kanban_default.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
