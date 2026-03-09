{
    'name': 'Student Management',
    'version': '1.0',
    'summary': 'Manage students in Odoo',
    'description': 'A simple student management module',
    'category': 'Education',
    'author': 'Eman',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/student_views.xml',
    ],
    # 'demo': [
    #     'data/student_demo.xml',   # <-- demo section
    # ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}

