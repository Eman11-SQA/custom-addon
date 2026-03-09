{
    'name': "Custom Attendance Request",
    'summary': "Employee attendance correction/request with approval workflow",
    'description': """
        Allows employees to request attendance corrections or additions
        with check-in/out, breaks, and HR approval workflow.
    """,
    'author': "Eman ",
    'website': "https://fullstackzone.com",
    'category': 'Human Resources/Attendance',
    'version': '19.0.1.2.0',
    'depends': ['hr_attendance', 'hr', 'mail'],
    'data': [
        'data/ir_sequence_data.xml',
        'security/ir.model.access.csv',
        'views/attendance_request_views.xml',
        'views/attendance_request_line_views.xml',
        'views/menu.xml',
    ],
    'assets': {
    'web.assets_backend': [
        # 'custom_attendance_request/static/src/js/time_only_picker.js',
        'custom_attendance_request/static/src/js/attendance_lines_renderer.js',  # ← must match exact file name
        'custom_attendance_request/static/src/css/attendance_request.css',
    ],
},
    'installable': True,
    'application': True,  
    'auto_install': False,
    'license': 'OPL-1',
    'post_init_hook': 'migrate_datetime_to_float',
}
