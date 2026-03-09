# -*- coding: utf-8 -*-
# Part of Rahbar Marketplace. See LICENSE file for details.

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    partner_source_id = fields.Many2one(
        comodel_name='res.partner',
        string='Source Address',
        compute='_compute_partner_source_id',
        store=True,
        readonly=False,
        required=False,
        precompute=True,
        check_company=True,
        help='Address where the goods are sourced from (e.g. warehouse or supplier location).',
    )
    # Location type of the selected addresses (e.g. Delivery = Retail shop, Source = Manufacturing unit)
    delivery_address_business_type = fields.Selection(
        related='partner_shipping_id.address_business_type',
        string='Delivery Location Type',
        readonly=True,
    )
    source_address_business_type = fields.Selection(
        related='partner_source_id.address_business_type',
        string='Source Location Type',
        readonly=True,
    )

    @api.depends('partner_id')
    def _compute_partner_source_id(self):
        for order in self:
            if order.partner_id:
                address = order.partner_id.address_get(['source'])
                order.partner_source_id = address.get('source') or order.partner_id
            else:
                order.partner_source_id = False
