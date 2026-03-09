# -*- coding: utf-8 -*-
from odoo import models, fields, api, _

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    shift_day_ids = fields.One2many(
        'hr.employee.shift.day',
        'employee_id',
        string='Weekly Shift Schedule',
        help="Weekly shift assignments per day (auto-created on employee creation)"
    )

    @api.model_create_multi
    def create(self, vals_list):
        employees = super().create(vals_list)
        for employee in employees:
            if not employee.shift_day_ids:
                default_calendar = employee.company_id.resource_calendar_id
                employee.shift_day_ids = [
                    (0, 0, {
                        'dayofweek': str(i),
                        'shift_id': default_calendar.id if default_calendar else False
                    }) for i in range(7)
                ]
        return employees

    def action_initialize_shifts(self):
        self.ensure_one()
        if not self.shift_day_ids:
            default_calendar = self.company_id.resource_calendar_id
            self.shift_day_ids = [
                (0, 0, {
                    'dayofweek': str(i),
                    'shift_id': default_calendar.id if i < 5 else False  # Monday-Friday: shift, Sat-Sun: Off (blank)
                }) for i in range(7)
            ]
            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def get_shift_on_date(self, date):
        if not date:
            return False
        weekday = str(date.weekday())
        shift_day = self.shift_day_ids.filtered(lambda r: r.dayofweek == weekday)
        return shift_day[:1].shift_id or False