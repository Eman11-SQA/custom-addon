from odoo import models, fields, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    branch_id = fields.Many2one(
        'stock.warehouse',
        string='Pharmacy Branch',
        compute='_compute_branch_id',
        store=True,
        readonly=False,
    )

    @api.depends('invoice_line_ids.sale_line_ids.order_id.branch_id')
    def _compute_branch_id(self):
        for move in self:
            sale_orders = move.invoice_line_ids.mapped('sale_line_ids.order_id')
            move.branch_id = sale_orders[:1].branch_id if sale_orders else False
