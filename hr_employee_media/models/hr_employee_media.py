# -*- coding: utf-8 -*-
from odoo import models, fields

class HrEmployeeMedia(models.Model):
    _name = "hr_employee_media.hr_employee_media"
    _description = "HR Employee Media"

    name = fields.Char(string="Name", required=True)
    value = fields.Integer(string="Value")
    value2 = fields.Integer(string="Value 2")
