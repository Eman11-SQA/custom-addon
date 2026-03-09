from odoo import models, fields

class Student(models.Model):
    _name = 'student.management'
    _description = 'Student'

    roll_no = fields.Char(string="Roll No")
    name = fields.Char(string="Name")
    age = fields.Integer(string="Age")
    gender = fields.Selection([
        ('male', 'Male'),
        ('female', 'Female')
    ])
    active = fields.Boolean(default=True)
