{
    'name': 'Purchase Request',
    'version': '1.0',
    'category': 'Purchases',
    'summary': 'Module for internal purchase requests',
    'depends': ['base'],
    'author': 'eman',
    'data': [
        'views/purchase_request_views.xml',
        'security/ir.model.access.csv',
    ],
    'installable': True,
    'application': True, 
}
