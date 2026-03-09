from odoo import api, fields, models, _

class HrEmployeePrivate(models.Model):
    _inherit = "hr.employee"


    additional_image_ids = fields.One2many(
        'hr.employee.image', 'employee_id',
        string="Additional Images",
        groups="hr.group_hr_user"
    )
    additional_image_count = fields.Integer(
        compute='_compute_additional_image_count',
        string='Image Count',
        groups="hr.group_hr_user"
    )

    shift_id = fields.Many2one('resource.calendar', string='Shift',
                               help="Employee's working shift")

    # Make sure the resource_calendar_id field is properly set when shift_id changes
    @api.onchange('shift_id')
    def _onchange_shift_id(self):
        if self.shift_id:
            self.resource_calendar_id = self.shift_id

    @api.depends('additional_image_ids')
    def _compute_additional_image_count(self):
        for employee in self:
            employee.additional_image_count = len(employee.additional_image_ids)

    def action_view_additional_images(self):
        self.ensure_one()
        return {
            'name': _('Additional Images'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.employee.image',
            'view_mode': 'kanban,tree,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {
                'default_employee_id': self.id,
            },
        }