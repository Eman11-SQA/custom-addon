from odoo import models, fields

class CrmLeadExtend(models.Model):
    _inherit = 'crm.lead'

    # Ye aapka custom field jo Kanban me dikhana hai
    x_custom_field = fields.Char(string="Custom Field")
