# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class EmployeeShiftDay(models.Model):
    _name = 'hr.employee.shift.day'
    _description = 'Employee Weekly Shift Assignment'
    _order = 'employee_id, dayofweek'
    _rec_name = 'dayofweek'

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, ondelete='cascade', index=True)
    dayofweek = fields.Selection([
        ('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'), ('3', 'Thursday'),
        ('4', 'Friday'), ('5', 'Saturday'), ('6', 'Sunday'),
    ], string='Day of Week', required=True, index=True)

    shift_id = fields.Many2one('resource.calendar', string='Shift', help="Select the working shift for this day. Leave empty for Off Day.")

    shift_display = fields.Char(
        string='Shift',
        compute='_compute_shift_display',
        store=False,
    )

    company_id = fields.Many2one(related='employee_id.company_id', string='Company', store=True, readonly=True, index=True)

    _sql_constraints = [
        ('unique_employee_day', 'UNIQUE(employee_id, dayofweek)', 'Each day of the week can only be assigned once per employee!')
    ]

    @api.constrains('shift_id')
    def _check_shift_company(self):
        for record in self:
            if record.shift_id and record.shift_id.company_id and record.employee_id.company_id:
                if record.shift_id.company_id != record.employee_id.company_id:
                    raise ValidationError(
                        _("The selected shift belongs to a different company (%s) than the employee (%s).") % (
                            record.shift_id.company_id.name, record.employee_id.company_id.name
                        )
                    )

    @api.onchange('shift_id')
    def _onchange_shift_id(self):
        if self.shift_id and self.employee_id.company_id:
            if self.shift_id.company_id and self.shift_id.company_id != self.employee_id.company_id:
                return {
                    'warning': {
                        'title': _("Company Mismatch"),
                        'message': _("The shift you selected belongs to a different company."),
                    }
                }

    @api.depends('shift_id', 'shift_id.attendance_ids', 'dayofweek')
    def _compute_shift_display(self):
        for record in self:
            # DEBUG: Yeh line uncomment kar ke test karo
            # record.shift_display = "TEST TIME - FUNCTION LOADED"
            # return

            if record.dayofweek == '6':  # Sirf Sunday ko Off
                record.shift_display = "Off"
                continue

            if not record.shift_id or not record.shift_id.attendance_ids:
                record.shift_display = "Off"
                continue

            sorted_att = record.shift_id.attendance_ids.sorted('hour_from')
            first = sorted_att[0]
            last = sorted_att[-1]

            def to_am_pm(hour):
                h = int(hour)
                m = int((hour - h) * 60)
                period = "AM" if h < 12 else "PM"
                h = h % 12 or 12
                return f"{h}:{m:02d} {period}"

            start = to_am_pm(first.hour_from)
            end = to_am_pm(last.hour_to)

            record.shift_display = f"{start} - {end}"