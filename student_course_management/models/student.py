from odoo import models, fields, api

class Student(models.Model):
    _name = 'edu.student'
    _description = 'Student'

    name = fields.Char(string="Name", required=True)
    age = fields.Integer(string="Age")
    email = fields.Char(string="Email")
    course_ids = fields.Many2many('edu.course', string="Courses")
    total_credits = fields.Integer(
        string="Total Credits",
        compute="_compute_total_credits",
        store=True
    )

    @api.depends('course_ids.credits')
    def _compute_total_credits(self):
        for rec in self:
            rec.total_credits = sum(rec.course_ids.mapped('credits'))
