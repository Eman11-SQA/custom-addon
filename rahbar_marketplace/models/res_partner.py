# -*- coding: utf-8 -*-
# Part of Rahbar Marketplace. See LICENSE file for details.

from odoo import api, fields, models, _


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Show 'Source' in complete name like Delivery/Invoice
    _complete_name_displayed_types = ('invoice', 'delivery', 'source', 'other')

    # Extend address type to include 'source' (like delivery)
    type = fields.Selection(
        selection_add=[('source', 'Source')],
        ondelete={'source': 'set default'},
    )

    # Business/location type ON THE ADDRESS (e.g. this delivery is to a retail shop, this source is a manufacturing unit)
    # Used for delivery addresses: Retail shop, Warehouse, End customer, etc.
    # Used for source addresses: Manufacturing unit, Wholesale unit, etc. (manufacturers = better rates long term)
    address_business_type = fields.Selection(
        selection=[
            ('', 'None'),
            # Typical for SOURCE addresses (where we get stock from)
            ('manufacturing_unit', 'Manufacturing Unit'),
            ('wholesale_unit', 'Wholesale Unit'),
            ('distribution_center', 'Distribution Center'),
            # Typical for DELIVERY addresses (where we send to)
            ('retail_shop', 'Retail Shop'),
            ('warehouse', 'Warehouse'),
            ('end_customer', 'End Customer'),
        ],
        string='Location Type',
        help='Kind of location this address is: e.g. Source = Manufacturing/Wholesale unit, Delivery = Retail shop / End customer. Useful for pricing (e.g. better rates from manufacturers).',
    )

    # Computed: does this contact have delivery address only (Customer), source only (Vendor), or both?
    address_role = fields.Selection(
        selection=[
            ('', 'None'),
            ('customer', 'Customer'),
            ('vendor', 'Vendor'),
            ('both', 'Customer & Vendor'),
        ],
        string='Contact Type (by Address)',
        compute='_compute_address_role',
        store=True,
        help='Derived from addresses: Customer = has delivery address only, Vendor = has source address only, Both = has both.',
    )

    @api.depends('commercial_partner_id', 'commercial_partner_id.child_ids', 'commercial_partner_id.child_ids.type')
    def _compute_address_role(self):
        for partner in self:
            # Use commercial entity's addresses (company + all contacts show same role)
            children = partner.commercial_partner_id.child_ids
            has_delivery = any(c.type == 'delivery' for c in children)
            has_source = any(c.type == 'source' for c in children)
            if has_delivery and has_source:
                partner.address_role = 'both'
            elif has_delivery:
                partner.address_role = 'customer'
            elif has_source:
                partner.address_role = 'vendor'
            else:
                partner.address_role = ''

    @api.depends('parent_id', 'type')
    def _compute_type_address_label(self):
        super()._compute_type_address_label()
        for partner in self:
            if partner.type == 'source':
                partner.type_address_label = _('Source Address')
