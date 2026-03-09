# -*- coding: utf-8 -*-
{
    'name': "HR Employee Media",
    'version': '19.0.1.0.0',
    'summary': "Manage media or attachments for HR employees",
    'description': """
This module allows you to manage media files, documents, or attachments related to HR employees.
You can upload, view, and manage employee-related media easily.
""",
    'author': "Full Stack Zone (PVT) LTD.",
    'maintainer': "Full Stack Zone (PVT) LTD.",
    'website': "https://www.fullstackzone.net",
    'license': 'LGPL-3',
    'category': 'Human Resources',
    'depends': ['base', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/hr_employee_view.xml',
        'views/views.xml',
        'views/templates.xml',
    ],
    # 'demo': [
    #     #  'demo/hr_employee_media_demo.xml'
    # ],
    'assets': {
        'web.assets_backend': [
            
            'hr_employee_media/static/src/css/hr_employee_media.css',
        ],
    },
    'installable': True,
    'application': False,  # True only if this is a main app
    'auto_install': False,
}
