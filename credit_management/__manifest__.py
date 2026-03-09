# -*- coding: utf-8 -*-
{
    'name': 'Credit Management',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': 'Manage customer credit limits, credit holds, and delivery holds',
    'description': """
Credit Management Module for Odoo 18
=====================================

This module enables credit limitations for customers and allows you to put them
on credit hold to prevent them from placing or receiving orders when necessary.

Features:
---------
* Credit Limit enforcement on Sales Orders
* Credit Hold to block all orders for a customer
* Total Credit Used computation (confirmed SO, partial deliveries, draft/unpaid invoices)
* Override Credit Limit for authorized users
* Override Credit Threshold for flexible enforcement
* Hold Delivery Till Payment on contacts and sales orders
* Overdue Invoice tracking with configurable days
* Allow DO Check Availability setting
* Multi-Company support with Partner Credit Limits
* Scheduled actions for overdue invoice checks

Developed by: aisoftnex.com
Developer: Engr. Raja Atif Rasheed
    """,
    'author': 'AiSoftNex',
    'website': 'https://aisoftnex.com',
    'developer': 'Engr. Raja Atif Rasheed',
    'license': 'OPL-1',
    'depends': [
        'base',
        'sale_management',
        'stock',
        'account',
        'mail',
    ],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/cron_jobs.xml',
        'wizard/credit_limit_warning_views.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'images': ['static/description/banner.png'],
}
