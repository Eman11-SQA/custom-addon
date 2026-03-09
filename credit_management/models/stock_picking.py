# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    hold_delivery_till_payment = fields.Boolean(
        string='Hold Delivery Till Payment',
        default=False,
        tracking=True,
        help="If enabled, this delivery order is held until payment is processed.",
    )

    def button_validate(self):
        """Override to check credit hold and delivery hold before validation."""
        for picking in self:
            if picking.picking_type_code == 'outgoing':
                partner = picking.partner_id
                if partner:
                    partner = partner.commercial_partner_id or partner

                    # Check credit hold
                    if partner.credit_hold:
                        raise UserError(_(
                            "The customer '%s' is on Credit Hold. "
                            "Delivery orders cannot be processed."
                        ) % partner.name)

                    # Check hold delivery till payment
                    if picking.hold_delivery_till_payment:
                        raise UserError(_(
                            "Delivery is held until payment is received for customer '%s'. "
                            "Please process the payment first or remove the hold."
                        ) % partner.name)

        return super().button_validate()

    def action_assign(self):
        """Override to check if DO check availability is allowed."""
        allow_do_check = self.env['ir.config_parameter'].sudo().get_param(
            'credit_management.allow_do_check_availability', default='False'
        )

        if allow_do_check != 'True':
            for picking in self:
                if picking.picking_type_code == 'outgoing':
                    partner = picking.partner_id
                    if partner:
                        partner = partner.commercial_partner_id or partner

                        if partner.credit_hold:
                            raise UserError(_(
                                "Cannot check availability. Customer '%s' is on Credit Hold."
                            ) % partner.name)

                        if picking.hold_delivery_till_payment:
                            raise UserError(_(
                                "Cannot check availability. Delivery is held until payment "
                                "for customer '%s'."
                            ) % partner.name)

        return super().action_assign()
