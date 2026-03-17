{
    'name': 'Fleet Request Minimal',
    'version': '1.0',
    'summary': 'Fleet Request with Map Select and Price',
    'depends': ['fleet', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'views/fleet_request_views.xml',
        'views/fleet_vehicle_views.xml',
        
    ],
    'installable': True,
    'application': True,
}