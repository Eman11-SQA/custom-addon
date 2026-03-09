{
    'name': 'Student & Course Management',
    'version': '1.0',
    'category': 'Education',
    'summary': 'Manage Students and Courses',
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/course_views.xml',
        'views/student_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
}
