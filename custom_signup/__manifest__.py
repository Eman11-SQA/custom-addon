{
    'name': 'Custom Signup',
    'version': '1.1',  # Version update to indicate changes
    'category': 'Website',
    'summary': 'Custom Signup with OTP Verification',
    'description': """
        Custom Signup module for Vendors and Retailers with Mobile OTP Verification.
    """,
    'author': 'Eman',
    'depends': ['base', 'auth_signup', 'website', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'views/signup.xml',
        'views/templates.xml',     # updated frontend templates
    ],
    'assets': {
        'web.assets_frontend': [
            'custom_signup/static/src/css/signup.css',  # CSS included here
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
