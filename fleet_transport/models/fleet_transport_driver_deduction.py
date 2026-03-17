# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


DEDUCTION_TYPES = [
    ('traffic_fine', 'Traffic Fine'),
    ('fuel_advance', 'Fuel Advance'),
    ('damage', 'Damage'),
    ('other', 'Other'),
]


class FleetTransportDriverDeduction(models.Model):
    _name = 'fleet.transport.driver.deduction'
    _description = 'Fleet Transport Driver Deduction'
    _order = 'deduction_type asc'

    settlement_id = fields.Many2one(
        comodel_name='fleet.transport.driver.settlement',
        string='Settlement',
        required=True,
        ondelete='cascade',
    )
    name = fields.Char(
        string='Description',
        required=True,
        help='e.g. Traffic Fine F-10, Fuel Advance Jan 15',
    )
    deduction_type = fields.Selection(
        selection=DEDUCTION_TYPES,
        string='Deduction Type',
        required=True,
    )
    amount = fields.Monetary(
        string='Amount',
        required=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        related='settlement_id.currency_id',
        store=True,
    )
    notes = fields.Text(string='Notes')

    @api.constrains('amount')
    def _check_amount(self):
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_(
                    'Deduction amount must be greater than 0 for "%s".',
                    record.name
                ))