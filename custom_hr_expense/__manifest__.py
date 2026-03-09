{
    'name': 'HR Expense Customizations',
    'version': '1.0',
    'summary': 'Customize Expense Form: DateTime & Total Expense',
    'description': """
        - Change Expense Date to Date + Time
        - Rename Total field to Total Expense
        - Ensure fields are visible
    """,
    'author': 'Eman',
    'company': '....',
    'category': 'Human Resources',
    'depends': ['hr_expense'],  
    'data': [
        'views/hr_expense_inherit_views.xml',  
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
