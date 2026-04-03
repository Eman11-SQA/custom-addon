from odoo import models, fields, api


class PharmacyConfig(models.Model):
    _name = 'pharmacy.config'
    _description = 'Pharmacy Information'
    _rec_name = 'pharmacy_name'

    pharmacy_name = fields.Char(string='Pharmacy Name', required=True)
    logo = fields.Binary(string='Pharmacy Logo', attachment=True)
    license_number = fields.Char(string='License Number')
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    website = fields.Char(string='Website')
    address = fields.Text(string='Address')
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company,
    )

    medicine_count = fields.Integer(compute='_compute_counts')
    vaccine_count = fields.Integer(compute='_compute_counts')
    sale_count = fields.Integer(compute='_compute_counts')
    invoice_count = fields.Integer(compute='_compute_counts')

    @api.depends_context('company')
    def _compute_counts(self):
        for rec in self:
            rec.medicine_count = self.env['product.template'].search_count(
                [('is_medicine', '=', True)])
            rec.vaccine_count = self.env['product.template'].search_count(
                [('is_vaccination', '=', True)])
            rec.sale_count = self.env['sale.order'].search_count([])
            rec.invoice_count = self.env['account.move'].search_count(
                [('move_type', '=', 'out_invoice')])

    @api.model
    def action_open_pharmacy_info(self):
        config = self.search([], limit=1)
        if not config:
            config = self.create({
                'pharmacy_name': self.env.company.name,
                'company_id': self.env.company.id,
            })
        return {
            'type': 'ir.actions.act_window',
            'name': 'Pharmacy Information',
            'res_model': 'pharmacy.config',
            'view_mode': 'form',
            'res_id': config.id,
            'target': 'current',
        }

    def action_view_medicines(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Medicines',
            'res_model': 'product.template',
            'view_mode': 'list,form',
            'domain': [('is_medicine', '=', True)],
            'context': {'default_is_medicine': True},
        }

    def action_view_vaccines(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Vaccinations',
            'res_model': 'product.template',
            'view_mode': 'list,form',
            'domain': [('is_vaccination', '=', True)],
            'context': {'default_is_vaccination': True},
        }
