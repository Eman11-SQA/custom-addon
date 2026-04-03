from odoo import models, fields


class PharmacyLocation(models.Model):
    _name = 'pharmacy.location'
    _description = 'Pharmacy Location'
    _rec_name = 'name'

    name = fields.Char(string='Location Name', required=True)
    stock_location_id = fields.Many2one(
        'stock.location',
        string='Stock Location',
        domain=[('usage', '=', 'internal')],
        help='Link to actual stock location to view live inventory levels',
    )
    street = fields.Char(string='Street / Address')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    country_id = fields.Many2one('res.country', string='Country')
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    manager_id = fields.Many2one('res.users', string='Location Manager')
    capacity = fields.Integer(string='Storage Capacity (units)')
    location_type = fields.Selection([
        ('dispensary', 'Dispensary'),
        ('storage', 'Storage Room'),
        ('cold_chain', 'Cold Chain / Refrigerator'),
        ('counter', 'Dispensing Counter'),
        ('other', 'Other'),
    ], string='Location Type', default='dispensary')
    notes = fields.Text(string='Notes')
    active = fields.Boolean(default=True, string='Active')

    _sql_constraints = [
        ('name_uniq', 'UNIQUE(name)',
         'A location with this name already exists.'),
    ]

    def action_view_stock(self):
        self.ensure_one()
        domain = [('location_id.usage', '=', 'internal')]
        if self.stock_location_id:
            domain = [('location_id', '=', self.stock_location_id.id)]
        return {
            'type': 'ir.actions.act_window',
            'name': 'Stock at %s' % self.name,
            'res_model': 'stock.quant',
            'view_mode': 'list',
            'domain': domain,
        }
