# -*- coding: utf-8 -*-
# Part of Rahbar Marketplace. See LICENSE file for details.

from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    partner_source_id = fields.Many2one(
        comodel_name='res.partner',
        string='Source Address',
        compute='_compute_partner_source_id',
        store=True,
        readonly=False,
        required=False,
        check_company=True,
        help='Address where goods are received from (e.g. specific warehouse). Reference only; stock uses vendor location.',
    )

    @api.depends('partner_id')
    def _compute_partner_source_id(self):
        for order in self:
            if order.partner_id:
                address = order.partner_id.address_get(['source'])
                order.partner_source_id = address.get('source') or order.partner_id
            else:
                order.partner_source_id = False
