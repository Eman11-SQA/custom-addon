from odoo import models, fields

class StockPicking(models.Model):
    _inherit = 'stock.picking'

    branch_id = fields.Many2one(
        'stock.warehouse',
        string='Pharmacy Branch',
        related='picking_type_id.warehouse_id',
        store=True,
    )
