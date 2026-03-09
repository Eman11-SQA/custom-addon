# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    override_credit_limit = fields.Boolean(
        string='Override Credit Limit',
        default=False,
        tracking=True,
        help="Check this to override the credit limit for this order. "
             "Only users with 'Override Credit Limit' access can use this.",
    )
    over_credit = fields.Boolean(
        string='Over Credit',
        default=False,
        copy=False,
        help="Marked true if the credit limit was overridden for this order.",
    )
    hold_delivery_till_payment = fields.Boolean(
        string='Hold Delivery Till Payment',
        default=False,
        tracking=True,
        help="If enabled, delivery orders will be held until payment is processed.",
    )
    credit_limit_warning = fields.Text(
        string='Credit Warning',
        compute='_compute_credit_limit_warning',
        store=False,
    )

    @api.onchange('partner_id')
    def _onchange_partner_credit_hold(self):
        """Show warning when selecting a customer on credit hold."""
        if self.partner_id:
            partner = self.partner_id.commercial_partner_id or self.partner_id
            if partner.credit_hold:
                return {
                    'warning': {
                        'title': _('Credit Limit Warning'),
                        'message': _(
                            "Customer '%s' is on Credit Hold. "
                            "No sales orders can be confirmed for this customer."
                        ) % partner.name,
                    }
                }
            # Propagate hold delivery from partner
            if partner.hold_delivery_till_payment:
                self.hold_delivery_till_payment = True

    @api.depends('partner_id', 'amount_total')
    def _compute_credit_limit_warning(self):
        """Compute credit limit warning message."""
        for order in self:
            if order.partner_id:
                partner = order.partner_id.commercial_partner_id or order.partner_id
                is_allowed, message = partner._check_credit_available(order.amount_total)
                order.credit_limit_warning = message if not is_allowed else ''
            else:
                order.credit_limit_warning = ''

    def action_confirm(self):
        """Override to check credit limit before confirming."""
        for order in self:
            partner = order.partner_id.commercial_partner_id or order.partner_id

            # Check credit hold - cannot be overridden
            if partner.credit_hold:
                raise UserError(_(
                    "Customer '%s' is on Credit Hold. "
                    "No sales orders can be confirmed."
                ) % partner.name)

            # Check if prepayment test is enabled (test even if credit limit = 0)
            add_prepayment_test = self.env['ir.config_parameter'].sudo().get_param(
                'credit_management.add_prepayment_test', default='False'
            )

            credit_limit = partner._get_credit_limit_for_company()

            # Skip credit check if limit is 0 and prepayment test is disabled
            if credit_limit == 0.0 and add_prepayment_test != 'True':
                continue

            # If override credit limit is checked, allow but mark as over credit
            if order.override_credit_limit:
                is_allowed, message = partner._check_credit_available(order.amount_total)
                if not is_allowed:
                    order.over_credit = True
                continue

            # Check credit availability
            is_allowed, message = partner._check_credit_available(order.amount_total)
            if not is_allowed:
                # Return wizard to warn user
                return {
                    'name': _('Credit Limit Warning'),
                    'type': 'ir.actions.act_window',
                    'res_model': 'credit.limit.warning',
                    'view_mode': 'form',
                    'target': 'new',
                    'context': {
                        'default_sale_order_id': order.id,
                        'default_warning_message': message,
                        'default_partner_id': partner.id,
                    },
                }

        return super().action_confirm()

    def action_confirm_with_override(self):
        """Confirm the order with credit limit override."""
        for order in self:
            order.override_credit_limit = True
            order.over_credit = True
        return super().action_confirm()

    def _create_delivery(self):
        """Propagate hold delivery till payment to delivery orders."""
        res = super()._create_delivery() if hasattr(super(), '_create_delivery') else None
        for order in self:
            if order.hold_delivery_till_payment or (
                order.partner_id.commercial_partner_id or order.partner_id
            ).hold_delivery_till_payment:
                pickings = order.picking_ids.filtered(
                    lambda p: p.state not in ('done', 'cancel')
                )
                pickings.write({'hold_delivery_till_payment': True})
        return res

    def _action_confirm(self):
        """Propagate hold delivery till payment when confirming."""
        res = super()._action_confirm()
        for order in self:
            partner = order.partner_id.commercial_partner_id or order.partner_id
            if order.hold_delivery_till_payment or partner.hold_delivery_till_payment:
                pickings = order.picking_ids.filtered(
                    lambda p: p.state not in ('done', 'cancel')
                )
                pickings.write({'hold_delivery_till_payment': True})
        return res
