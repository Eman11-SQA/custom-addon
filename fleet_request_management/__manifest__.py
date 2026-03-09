{
    'name': 'Fleet Request Management',
    'version': '1.0',
    'summary': 'Fleet Request and Driver Assignment System',
    'category': 'Fleet',
    'author': 'Custom',
    'depends': ['fleet','hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/fleet_request_views.xml',
    ],
    'installable': True,
    'application': True,
}