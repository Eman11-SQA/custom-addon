{
    'name': 'Guarantee Deposit Management',
    'version': '19.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Credit Limit + Guarantee Deposit System with Installment Tracking',
    'description': """
        Comprehensive guarantee deposit management for wholesale/retail credit operations.
        - Guarantee deposit collection via installment plans
        - Credit limit activation gate (first installment)
        - Consecutive miss auto-lock with grace period
        - Apply guarantee to receivables (FIFO/Largest/Manual)
        - Release/refund with bank confirmation
        - Post-release lock threshold
        - Limit increase approval workflow
        - Credit risk scoring (0-100)
        - Aging analysis integration
        - SMS notifications
        - Customer portal access
        - Daily dashboard with quick filters
        - Kanban view for guarantee requests
        - PDF receipts and completion certificates
        - Bulk payment import (CSV)
        - Guarantee forecasting report
    """,
    'author': 'Custom',
    'website': '',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'account',
        'sale',
        'mail',
        'portal',
        'sms',
        'credit_management',
    ],
    'data': [
        # ── Security (must load first) ─────────────────────────────────
        'security/guarantee_security.xml',
        'security/ir.model.access.csv',
        # ── Data ──────────────────────────────────────────────────────
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        # ── Settings ──────────────────────────────────────────────────
        'views/res_config_settings_views.xml',
        # ── Partner Views ─────────────────────────────────────────────
        'views/res_partner_views.xml',
        # ── Core Model Views ──────────────────────────────────────────
        'views/guarantee_request_views.xml',
        'views/guarantee_installment_views.xml',
        'views/guarantee_history_views.xml',
        'views/limit_increase_views.xml',
        # ── Dashboard ─────────────────────────────────────────────────
        'views/guarantee_dashboard_views.xml',
        # ── Sale Order ────────────────────────────────────────────────
        'views/sale_order_views.xml',
        # ── Wizards ───────────────────────────────────────────────────
        'views/wizard_views.xml',
        # ── Reports ───────────────────────────────────────────────────
        'report/guarantee_receipt_template.xml',
        'report/guarantee_certificate_template.xml',
        # ── Portal Templates ──────────────────────────────────────────
        'views/portal_templates.xml',
        # ── Menus (must load after all actions) ───────────────────────
        'views/menu_views.xml',
    ],
    'assets': {},
    'installable': True,
    'application': True,
    'auto_install': False,
}
