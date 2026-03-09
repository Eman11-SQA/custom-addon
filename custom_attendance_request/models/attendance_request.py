from datetime import timedelta
from datetime import datetime
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

# ye mera kam krnay wala code  hai
class AttendanceRequest(models.Model):
    _name = "attendance.request"
    _description = "Attendance Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc"
    _rec_name = "name"
    has_date = fields.Boolean(
        string="Has Attendance Date",
        compute='_compute_has_date',
        store=False,  # No need to store, it's just for view
    )

    @api.depends('date')
    def _compute_has_date(self):
        for record in self:
            record.has_date = bool(record.date)

    attendance_type = fields.Selection(
        [
            ("correction", "Correction Attendance"),
            # ("addition", "Addition"),
            ("missing", "Missing Attendance"),
            # ("late", "Late Arrival"),
            # ("early_leave", "Early Leave"),
            # ("other", "Other"),
        ],
        string="Attendance Type",
        required=True,
        default="correction",
        tracking=True,
        index=True,
        help="Select the type of attendance adjustment being requested",
    )

    name = fields.Char(
        string="Request No", default="New", copy=False, readonly=True
    )

    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        required=True,
        tracking=True,
        index=True,
        default=lambda self: self.env.user.employee_ids[:1].id
        if self.env.user.employee_ids
        else False,
    )
    reason = fields.Html(
        string="Reason",
        required=True,
        sanitize=True,
        help="Provide the reason for the attendance request"
    )
    date = fields.Date(
        string="Attendance Date", required=True, tracking=True, index=True
    )


    is_valid_date = fields.Boolean(
    compute="_compute_is_valid_date",
    store=False
   )
                                                 

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("hr_review", "HR Reviewing"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )

    line_ids = fields.One2many(
        "attendance.request.line", "request_id", string="Attendance Lines"
    )

    total_worked_hours = fields.Float(
        string="Total Worked Hours",
        compute="_compute_total_hours",
        store=True,
        readonly=True,
    )
      

    @api.depends("line_ids.worked_hours")
    def _compute_total_hours(self):
        for record in self:
            record.total_worked_hours = sum(
                line.worked_hours for line in record.line_ids
            )

        
    @api.constrains("date")
    def _check_date_last_14_days(self):
        today = fields.Date.context_today(self)
        yesterday = today - timedelta(days=1)
        last_allowed_date = today - timedelta(days=14)
       
        for record in self:
            if not record.date:
                continue
            if record.date.weekday() == 6:
                raise ValidationError(_("Cannot create attendance request on Sunday."))
            if record.date > yesterday:
                raise ValidationError(
                    _("You cannot request attendance for today or future dates.")
                )

            if record.date < last_allowed_date:
                raise ValidationError(
                    _("You can only request attendance for the last 14 days (excluding today).")
                )
         
    # @api.constrains("date")
    # def _check_date_last_14_days(self):
    #     today = fields.Date.context_today(self)
    #     yesterday = today - timedelta(days=1)
    #     last_allowed_date = today - timedelta(days=14)

    #     for record in self:
    #         if not record.date:
    #             continue
    #         if record.date.weekday() == 6:
    #             raise ValidationError(_("Cannot create attendance request on Sunday."))

    #         if record.date > yesterday:
    #             raise ValidationError(
    #                 _("You cannot request attendance for today or future dates.")
    #             )

    #         if record.date < last_allowed_date:
    #             raise ValidationError(
    #                 _("You can only request attendance for the last 14 days (excluding today).")
                # )
      

    # -------------------- Onchange Warning (popup) --------------------
    
         
    @api.onchange("date")
    def _onchange_date_warning(self):
        if not self.date:
            return

        today = fields.Date.context_today(self)
        yesterday = today - timedelta(days=1)
        last_allowed_date = today - timedelta(days=14)

        if self.date > yesterday:
            return {
                "warning": {
                    "title": _("Invalid Date"),
                    "message": _("You cannot select today or future dates."),
                }
            }

        if self.date < last_allowed_date:
            return {
                "warning": {
                    "title": _("Invalid Date"),
                    "message": _("You cannot select date older than  last 14 days."),
                }
            }
    @api.onchange('date')
    def _onchange_date_employee_check(self):
        if self.date and not self.employee_id:
            return {
                'warning': {
                    'title': _("Employee Required"),
                    'message': _("Please select an Employee first before choosing the Attendance Date."),
                }
            }
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("attendance.request")
                    or "New"
                )
        return super().create(vals_list)

    # -------------------- BUSINESS ACTIONS --------------------

 

    def action_next_state(self):
        self.ensure_one()
        if self.state == 'draft':
            self.state = 'submitted'
            self.message_post(body=_("Request submitted by employee."))
        elif self.state == 'submitted' and self.env.user.has_group('hr.group_hr_user'):
            self.state = 'hr_review'
            self.message_post(body=_("Request sent to HR."))
        elif self.state == 'hr_review' and self.env.user.has_group('hr.group_hr_user'):
            self.state = 'approved'
            self.message_post(body=_("Request approved by HR."))

    def action_approve(self):
        self.ensure_one()
        if self.env.user.has_group('hr.group_hr_user') and self.state in ['submitted', 'hr_review']:
            self.state = 'approved'
            self.message_post(body=_("Request approved by HR."))
        else:
            raise ValidationError(_("Only HR can approve this request."))

    def action_reject(self):
        self.ensure_one()
        if self.env.user.has_group('hr.group_hr_user') and self.state in ['submitted', 'hr_review']:
            self.state = 'rejected'
            self.message_post(body=_("Request rejected by HR."))
        else:
            raise ValidationError(_("Only HR can reject this request."))
 


class AttendanceRequestLine(models.Model):
    _name = "attendance.request.line"
    _description = "Attendance Request Line"
    _order = "date, check_in"

    request_id = fields.Many2one(
        "attendance.request",
        string="Request",
        required=True,
        ondelete="cascade",
        index=True,
    )

    date = fields.Date(
        string="Date",
        related="request_id.date",
        store=True,
        readonly=True,
    )

    # -------------------- CHANGED TO DATETIME --------------------
    check_in = fields.Datetime(string="Check-in")
    check_out = fields.Datetime(string="Check-out")
    break_in = fields.Datetime(string="Break Start")
    break_out = fields.Datetime(string="Break End")
   


    worked_hours = fields.Float(
        string="Worked Hours", compute="_compute_hours", store=True, readonly=True
    )

    total_work = fields.Float(string="Total Work", related="worked_hours", readonly=True)

    @api.depends("check_in", "check_out", "break_in", "break_out")
    def _compute_hours(self):
        for line in self:
            line.worked_hours = 0.0
            if not line.check_in or not line.check_out:
                continue

            delta = line.check_out - line.check_in
            hours = delta.total_seconds() / 3600.0

            if line.break_in and line.break_out and line.break_out > line.break_in:
                break_delta = line.break_out - line.break_in
                hours -= break_delta.total_seconds() / 3600.0

            line.worked_hours = round(max(0.0, hours), 2)

    @api.constrains("check_in", "check_out", "break_in", "break_out")
    def _check_timestamps_order(self):
        for line in self:
            if line.check_in and line.check_out and line.check_out <= line.check_in:
                raise ValidationError(_("Check-out must be after check-in."))

            if line.break_in and line.break_out and line.break_out <= line.break_in:
                raise ValidationError(_("Break end must be after break start."))

            if (
                line.break_in
                and line.break_out
                and line.check_in
                and line.check_out
                and not (line.check_in <= line.break_in <= line.break_out <= line.check_out)
            ):
                raise ValidationError(_("Break period must be within working hours."))
    @api.constrains('request_id')
    def _check_parent_has_date(self):
        for line in self:
            if not line.request_id or not line.request_id.date:
                raise ValidationError(
                    _("Attendance Date must be selected in the main request before you can add or edit any attendance lines.")
                )
                