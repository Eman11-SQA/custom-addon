{
    'name': "Fsz Employee Shift",
    'version': '19.0.1.0.0',
    'summary': "Easily create, manage, and track employee shift schedules.",
    'description': "Easily create, manage, and track employee shift schedules.",
    'category': 'Human Resource',
    'author': 'Fullstack Zone Pvt Ltd',
    'company': 'Fullstack Zone Pvt Ltd',
    'maintainer': 'Fullstack Zone Pvt Ltd',
    'website': "https://www.fullstackzone.com",
    'depends': ['hr', 'resource', 'hr_employee_media', 'web'],  
    'data': [
        'security/hr_employee_shift_security.xml',
        'security/ir.model.access.csv',
        'views/hr_employee_shift_view.xml',
        
    ],
    'assets': {
        'web.assets_backend': [
            'hr_employee_shift/static/src/css/shift_dashboard.css',
        ],
    },
    'images': ["static/description/banner.png"],
    'license': "AGPL-3",
    'installable': True,
    'application': True,
}
