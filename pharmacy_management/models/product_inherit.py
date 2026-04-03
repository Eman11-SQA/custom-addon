from odoo import models, fields, _

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    generic_name = fields.Char(string='Generic Name / Salt')
    manufacturer_id = fields.Many2one(
        'res.partner', string='Manufacturer / Company',
        domain=[('supplier_rank', '>', 0)],
    )
    drug_category = fields.Selection([
        ('tablet', 'Tablet'),
        ('syrup', 'Syrup'),
        ('injection', 'Injection'),
        ('capsule', 'Capsule'),
        ('ointment', 'Ointment'),
        ('drops', 'Drops'),
        ('other', 'Other'),
    ], string='Drug Category', default='tablet')
    prescription_required = fields.Boolean(string='Prescription Required')

    is_medicine = fields.Boolean(string='Is Medicine')
    is_vaccination = fields.Boolean(string='Is Vaccination')
    vaccine_type = fields.Selection([
        ('live_attenuated', 'Live Attenuated'),
        ('inactivated', 'Inactivated'),
        ('subunit', 'Subunit / Recombinant'),
        ('toxoid', 'Toxoid'),
        ('mrna', 'mRNA'),
        ('viral_vector', 'Viral Vector'),
        ('other', 'Other'),
    ], string='Vaccine Type')

    def action_add_to_pharmacy_cart(self):
        self.ensure_one()
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1
        )
        product_variant = self.product_variant_ids[:1]
        return {
            'type': 'ir.actions.act_window',
            'name': 'New Pharmacy Order',
            'res_model': 'sale.order',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_warehouse_id': warehouse.id if warehouse else False,
                'default_order_line': [(0, 0, {
                    'product_id': product_variant.id,
                    'product_uom_qty': 1,
                    'price_unit': self.list_price,
                    'name': self.name,
                })] if product_variant else [],
            },
        }

    def action_view_pharmacy_stock(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Stock — %s') % self.name,
            'res_model': 'stock.quant',
            'view_mode': 'list',
            'domain': [
                ('product_id.product_tmpl_id', '=', self.id),
                ('location_id.usage', '=', 'internal'),
            ],
        }

    def action_view_stock_history(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Stock History — %s') % self.name,
            'res_model': 'stock.move.line',
            'view_mode': 'list',
            'domain': [
                ('product_id.product_tmpl_id', '=', self.id),
                ('state', '=', 'done'),
            ],
        }
