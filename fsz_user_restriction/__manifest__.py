{
    'name': 'FSZ User Restriction',
    'version': '18.0.1.0.0',
    'category': 'Administration',
    'summary': 'Multi-level user access restriction on top of Odoo native access',
    'description': """
        FSZ User Restriction
        ====================
        A multi-level access control module that sits on top of Odoo's native
        multi-company access system. Provides a secondary restriction layer that
        allows super admins to narrow down user access at the company, module,
        and menu level.

        Features:
        ---------
        * Level 1 - Company Restriction: Define allowed companies pool
        * Level 2 - Module Restriction: Apply company pool to specific modules
        * Level 4 - Menu Restriction: Hide or block specific menu items
        * Restriction Profiles: Reusable templates for bulk assignment
        * Per-User Overrides: Individual overrides on top of profiles
        * Full Audit Logging: Track all restriction changes with JSON snapshots
    """,
    'author': 'Faisalabad Software Zone',
    'website': 'https://www.faisalabadsoftwarezone.com',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'mail',
    ],
    'data': [
        'security/security_groups.xml',
        'security/ir.model.access.csv',
        'security/ir_rules.xml',
        'data/default_data.xml',
        'data/assign_restriction_admin_to_system.xml',
        'views/audit_log_views.xml',
        'views/restriction_profile_views.xml',
        'views/user_override_views.xml',
        'views/res_users_views.xml',
        'views/menu.xml',
        'wizards/assign_profile_wizard_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
