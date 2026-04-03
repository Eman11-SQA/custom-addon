# -*- coding: utf-8 -*-
{
    'name': 'Fleet Transport',
    'version': '1.0',
    'category': 'Fleet',
    'summary': 'Transport request management for fleet operations',
    'depends': [
        'fleet',        # core dependency — vehicles, models, categories
        'mail',         # chatter, activities, notifications
        'account',      # invoicing for corporate clients
        'hr',           # internal staff requests
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/fleet_transport_recurrence_day_data.xml',
        'views/fleet_transport_request_views.xml',
        'views/fleet_transport_trip_views.xml',
        'views/fleet_transport_allocation_views.xml',
        'views/fleet_transport_vehicle_views.xml',
        'views/fleet_transport_agreement_views.xml',
        'views/fleet_transport_driver_views.xml',
        'views/fleet_vehicle_ownership_views.xml',
        'views/fleet_transport_config_views.xml',
        'views/fleet_transport_menus.xml',
    ],
    'installable': True,
    'application': False,  # it's an extension, not a standalone app
    'auto_install': False,
}
