# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CreditLimitWarning(models.TransientModel):
    _name = 'credit.limit.warning'
    _description = 'Credit Limit Warning Wizard'

    sale_order_id = fields.Many2one(
        'sale.order',
        string='Sale Order',
        required=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        readonly=True,
    )
    warning_message = fields.Text(
        string='Warning',
        readonly=True,
    )
    credit_limit = fields.Monetary(
        string='Credit Limit',
        related='partner_id.credit_limit_amount',
        currency_field='currency_id',
        readonly=True,
    )
    total_credit_used = fields.Monetary(
        string='Total Credit Used',
        related='partner_id.total_credit_used',
        currency_field='currency_id',
        readonly=True,
    )
    order_amount = fields.Monetary(
        string='Order Amount',
        related='sale_order_id.amount_total',
        currency_field='currency_id',
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='sale_order_id.currency_id',
        readonly=True,
    )

    def action_override_and_confirm(self):
        """Override credit limit and confirm the sale order."""
        self.ensure_one()
        if not self.env.user.has_group('credit_management.group_override_credit_limit'):
            raise UserError(_(
                "You do not have the permission to override credit limits. "
                "Please contact your administrator."
            ))
        return self.sale_order_id.action_confirm_with_override()

    def action_cancel(self):
        """Cancel and return to the sale order."""
        return {'type': 'ir.actions.act_window_close'}
