from odoo import models, fields, api


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    branch_id = fields.Many2one(
        'stock.warehouse',
        string='Pharmacy Branch',
        default=lambda self: self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1
        ),
    )

    @api.onchange('branch_id')
    def _onchange_branch_id(self):
        if self.branch_id:
            self.warehouse_id = self.branch_id
