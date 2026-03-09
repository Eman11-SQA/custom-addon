{
    'name': "Task Subtask Validation",
    'summary': "Prevent closing parent task if sub-tasks are pending",
    'description': """
        - Parent task ko Done nahi hone deta agar koi sub-task open/pending ho.
    """,
    'author': "Eman",
    'category': 'Project',
    'version': '1.0',
    'depends': ['project'],
    'data': [
        # 'views/project_task_views.xml' ko hata diya — is se ParseError nahi aayega
    ],
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
}