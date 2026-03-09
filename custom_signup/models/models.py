from odoo import models, fields

class CustomSignup(models.Model):
    _name = "custom.signup"
    _description = "Custom Signup"

    # ------------------------
    # Basic Signup Fields
    # ------------------------
    name = fields.Char(string="Name", required=True)
    email = fields.Char(string="Email", required=True)
    phone = fields.Char(string="Phone")
    user_type = fields.Selection([
        ('vendor', 'Vendor'),
        ('retailer', 'Retailer')
    ], string="User Type", required=True)
    company_name = fields.Char(string="Company Name")
    employee_id = fields.Many2one('hr.employee', string="Employee")



    cnic_front = fields.Binary(string="CNIC Front")
    cnic_front_name = fields.Char(string="CNIC Front Name")

    cnic_back = fields.Binary(string="CNIC Back")
    cnic_back_name = fields.Char(string="CNIC Back Name")

    def action_save(self):
        return True
