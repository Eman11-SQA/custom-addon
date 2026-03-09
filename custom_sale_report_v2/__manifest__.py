{
    'name': 'Custom PDF Report',
    'version': '1.1',
    'category': 'Sales',
    'summary': 'Generate a custom styled PDF report for Sale Orders',
    'description': 'This module adds a custom PDF report for Sale Orders with extra buttons.',
    'author': 'eman',
    'depends': ['base','sale'],
    'data': [
        'report/sale_order_report_action.xml', 
         'report/custom_sale_report.xml',     
        'views/sale_order_views.xml',                
                 
    ],
    'installable': True,
    'application': False,
}

