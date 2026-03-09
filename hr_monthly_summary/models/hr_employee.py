from odoo import models, fields, api
from datetime import datetime
import calendar

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # Fields for user to select month/year
    selected_month = fields.Selection(  # renamed from 'month' to avoid confusion with other fields
        selection=[(str(i), calendar.month_name[i]) for i in range(1, 13)],
        string="Month",
        default=lambda self: str(datetime.now().month),
    )

    selected_year = fields.Selection(
        selection=lambda self: [(str(y), str(y)) for y in range(datetime.now().year - 5, datetime.now().year + 6)],
        string="Year",
        default=lambda self: str(datetime.now().year),
    )

    # Computed summary fields
    total_present = fields.Integer(
        string="Total Present",
        compute="_compute_monthly_summary",
        store=False,  # no need to store in DB
    )

    total_leaves = fields.Float(
        string="Total Leave Days",
        compute="_compute_monthly_summary",
        store=False,
    )

    total_absent = fields.Integer(
        string="Total Absent",
        compute="_compute_monthly_summary",
        store=False,
    )

    @api.depends('selected_month', 'selected_year')
    def _compute_monthly_summary(self):
        for employee in self:
            if not employee.selected_month or not employee.selected_year:
                employee.total_present = 0
                employee.total_leaves = 0
                employee.total_absent = 0
                continue

            year = int(employee.selected_year)
            month = int(employee.selected_month)

            # Month start and end
            start_date = datetime(year, month, 1)
            _, last_day = calendar.monthrange(year, month)
            end_date = datetime(year, month, last_day, 23, 59, 59)

            # Count Present (unique days with attendance)
            attendances = self.env['hr.attendance'].search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', start_date),
                ('check_in', '<=', end_date),
            ])
            present_days = len(set(att.check_in.date() for att in attendances))  # unique days
            employee.total_present = present_days

            # Approved Leaves
            leaves = self.env['hr.leave'].search([
                ('employee_id', '=', employee.id),
                ('state', '=', 'validate'),
                ('request_date_from', '<=', end_date.date()),
                ('request_date_to', '>=', start_date.date()),
            ])
            # Sum leave days (better than just count, handles half-day/multi-day)
            employee.total_leaves = sum(leave.number_of_days_display for leave in leaves)

            # Absent = total weekdays - present - leaves (simple approximation)
            total_days = last_day
            employee.total_absent = total_days - employee.total_present - int(employee.total_leaves)