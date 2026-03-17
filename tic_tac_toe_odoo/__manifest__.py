{
    'name': 'Tic Tac Toe Odoo 19',
    'version': '19.0.1.0.0',
    'category': 'Games',
    'summary': 'Simple Tic Tac Toe Game in Odoo',
    'description': 'Play Tic Tac Toe in Odoo backend',
    'author': 'Eman',
    'license': 'LGPL-3',
    'depends': ['web'],
    'data': [
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            '/tic_tac_toe_odoo/static/src/game.js',
            '/tic_tac_toe_odoo/static/src/game.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'application': False,
}