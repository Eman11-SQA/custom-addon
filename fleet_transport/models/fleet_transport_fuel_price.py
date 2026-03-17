# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


FUEL_TYPES = [
    ('petrol', 'Petrol'),
    ('diesel', 'Diesel'),
    ('cng', 'CNG'),
    ('electric', 'Electric'),
]


class FleetTransportFuelPrice(models.Model):
    _name = 'fleet.transport.fuel.price'
    _description = 'Fleet Transport Fuel Price'
    _order = 'effective_date desc, fuel_type asc'

    name = fields.Char(
        string='Name',
        required=True,
        help='e.g. Petrol November 2026'
    )
    fuel_type = fields.Selection(
        selection=FUEL_TYPES,
        string='Fuel Type',
        required=True,
    )
    price_per_litre = fields.Monetary(
        string='Price per Litre',
        required=True,
        currency_field='currency_id',
    )
    effective_date = fields.Date(
        string='Effective Date',
        required=True,
        default=fields.Date.context_today,
        help='Date from which this fuel price is effective',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True,
    )
    active = fields.Boolean(
        string='Active',
        default=True,
        help='Only one active record per fuel type should exist at a time',
    )

    @api.constrains('active', 'fuel_type', 'company_id')
    def _check_unique_active_per_fuel_type(self):
        for record in self:
            if record.active:
                duplicate = self.search([
                    ('fuel_type', '=', record.fuel_type),
                    ('company_id', '=', record.company_id.id),
                    ('active', '=', True),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        'An active fuel price for %(fuel_type)s already exists. '
                        'Please archive the existing one before creating a new one.',
                        fuel_type=dict(FUEL_TYPES)[record.fuel_type]
                    ))

    @api.model
    def get_current_price(self, fuel_type, company_id=None):
        """
        Returns the current active fuel price for a given fuel type.
        Usage: self.env['fleet.transport.fuel.price'].get_current_price('petrol')
        """
        domain = [
            ('fuel_type', '=', fuel_type),
            ('active', '=', True),
        ]
        if company_id:
            domain.append(('company_id', '=', company_id))
        else:
            domain.append(('company_id', '=', self.env.company.id))

        price = self.search(domain, limit=1)
        return price.price_per_litre if price else 0.0