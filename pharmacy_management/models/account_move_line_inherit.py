from odoo import models, fields

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    lot_id = fields.Many2one('stock.lot', string='Batch/Lot', copy=False)
