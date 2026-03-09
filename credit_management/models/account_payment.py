# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def action_post(self):
        """Override to release delivery holds when payment is processed."""
        res = super().action_post()

        for payment in self:
            if payment.partner_id and payment.payment_type == 'inbound':
                partner = payment.partner_id.commercial_partner_id or payment.partner_id

                # Find related sale orders with hold delivery
                sale_orders = self.env['sale.order'].search([
                    ('partner_id', 'child_of', partner.id),
                    ('hold_delivery_till_payment', '=', True),
                    ('state', 'in', ['sale', 'done']),
                    ('company_id', '=', payment.company_id.id),
                ])

                for order in sale_orders:
                    # Check if all invoices for this order are paid
                    invoices = order.invoice_ids.filtered(
                        lambda inv: inv.state == 'posted' and
                        inv.payment_state in ['not_paid', 'partial']
                    )
                    if not invoices:
                        # All invoices paid - release the hold
                        order.hold_delivery_till_payment = False
                        # Release delivery orders
                        pickings = order.picking_ids.filtered(
                            lambda p: p.state not in ('done', 'cancel') and
                            p.hold_delivery_till_payment
                        )
                        pickings.write({'hold_delivery_till_payment': False})

        return res
