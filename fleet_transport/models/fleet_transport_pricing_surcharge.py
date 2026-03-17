# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


SURCHARGE_TYPES = [
    ('refrigeration', 'Refrigeration'),
    ('hazardous', 'Hazardous'),
    ('toll', 'Toll'),
    ('airport', 'Airport'),
    ('other', 'Other'),
]

APPLICATION_TIME = [
    ('pre_trip', 'Pre-Trip'),
    ('post_trip', 'Post-Trip'),
]

CHARGE_TYPES = [
    ('fixed', 'Fixed'),
    ('percentage', 'Percentage'),
]


class FleetTransportPricingSurcharge(models.Model):
    _name = 'fleet.transport.pricing.surcharge'
    _description = 'Fleet Transport Pricing Surcharge'
    _order = 'surcharge_type asc, name asc'

    name = fields.Char(
        string='Name',
        required=True,
        help='e.g. Airport Entry Fee, Toll Charges',
    )
    surcharge_type = fields.Selection(
        selection=SURCHARGE_TYPES,
        string='Surcharge Type',
        required=True,
    )
    application_time = fields.Selection(
        selection=APPLICATION_TIME,
        string='Application Time',
        required=True,
        default='pre_trip',
        help='Pre-Trip: known and applied before trip starts. '
             'Post-Trip: added by driver after trip completion.',
    )
    charge_type = fields.Selection(
        selection=CHARGE_TYPES,
        string='Charge Type',
        required=True,
        default='fixed',
    )
    amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
        help='Fixed amount charged. Used when Charge Type is Fixed.',
    )
    percentage = fields.Float(
        string='Percentage (%)',
        digits=(5, 2),
        help='Percentage of total fare. Used when Charge Type is Percentage.',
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
    )

    @api.constrains('charge_type', 'amount', 'percentage')
    def _check_charge_value(self):
        for record in self:
            if record.charge_type == 'fixed' and record.amount <= 0:
                raise ValidationError(_(
                    'Fixed surcharge "%s" must have an amount greater than 0.',
                    record.name
                ))
            if record.charge_type == 'percentage' and not (0 < record.percentage <= 100):
                raise ValidationError(_(
                    'Percentage surcharge "%s" must have a percentage between 0 and 100.',
                    record.name
                ))

    @api.constrains('surcharge_type', 'application_time')
    def _check_application_time(self):
        """
        Refrigeration and Hazardous are always pre-trip (known at request creation).
        Toll and Airport are always post-trip (driver adds after trip).
        """
        for record in self:
            if record.surcharge_type in ('refrigeration', 'hazardous') \
                    and record.application_time != 'pre_trip':
                raise ValidationError(_(
                    '"%s" surcharge must be Pre-Trip as it is known at request creation.',
                    record.name
                ))
            if record.surcharge_type in ('toll', 'airport') \
                    and record.application_time != 'post_trip':
                raise ValidationError(_(
                    '"%s" surcharge must be Post-Trip as it is added by driver after trip.',
                    record.name
                ))

    def compute_surcharge_amount(self, base_fare):
        """
        Compute the surcharge amount based on charge type.
        Usage: surcharge.compute_surcharge_amount(base_fare=1500)
        """
        self.ensure_one()
        if self.charge_type == 'fixed':
            return self.amount
        elif self.charge_type == 'percentage':
            return base_fare * (self.percentage / 100)
        return 0.0