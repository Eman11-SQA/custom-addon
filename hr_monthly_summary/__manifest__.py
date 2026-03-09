{
    'name': 'HR Monthly Summary',
    'version': '1.0',
    'summary': 'Employee Monthly Attendance & Leave Summary',
    'category': 'Human Resources',
    'author': 'Eman',
    'depends': ['hr', 'hr_attendance', 'hr_holidays'],
    'data': [
        # 'security/ir.model.access.csv',
        'views/hr_employee_view.xml',
        
    ],
    'installable': True,
    'application': False,
}