# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


PAYOUT_TYPES = [
    ('per_km', 'Per KM'),
    ('monthly_fixed', 'Monthly Fixed'),
]

SETTLEMENT_CYCLES = [
    ('weekly', 'Weekly'),
    ('monthly', 'Monthly'),
]

AGREEMENT_STATES = [
    ('draft', 'Draft'),
    ('active', 'Active'),
    ('expired', 'Expired'),
    ('terminated', 'Terminated'),
]


class FleetTransportDriverAgreement(models.Model):
    _name = 'fleet.transport.driver.agreement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Driver Agreement'
    _order = 'start_date desc'

    name = fields.Char(
        string='Agreement Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
    )
    driver_id = fields.Many2one(
        comodel_name='res.partner',
        string='Driver',
        required=True,
        tracking=True,
    )
    vehicle_id = fields.Many2one(
        comodel_name='fleet.vehicle',
        string='Vehicle',
        required=True,
        tracking=True,
    )
    start_date = fields.Date(
        string='Start Date',
        required=True,
        tracking=True,
    )
    end_date = fields.Date(
        string='End Date',
        required=True,
        tracking=True,
    )
    payout_type = fields.Selection(
        selection=PAYOUT_TYPES,
        string='Payout Type',
        required=True,
        default='per_km',
        tracking=True,
    )
    rate_per_km = fields.Monetary(
        string='Rate per KM',
        currency_field='currency_id',
        help='Driver payout per kilometer. Used when Payout Type is Per KM.',
    )
    monthly_fixed = fields.Monetary(
        string='Monthly Fixed Rate',
        currency_field='currency_id',
        help='Fixed monthly payout. Used when Payout Type is Monthly Fixed.',
    )
    settlement_cycle = fields.Selection(
        selection=SETTLEMENT_CYCLES,
        string='Settlement Cycle',
        required=True,
        default='monthly',
        tracking=True,
    )
    state = fields.Selection(
        selection=AGREEMENT_STATES,
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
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
    notes = fields.Text(
        string='Notes',
        help='Agreement terms and special conditions',
    )
    settlement_ids = fields.One2many(
        comodel_name='fleet.transport.driver.settlement',
        inverse_name='agreement_id',
        string='Settlements',
    )
    settlement_count = fields.Integer(
        string='Settlement Count',
        compute='_compute_settlement_count',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'fleet.transport.driver.agreement'
                ) or _('New')
        return super().create(vals_list)

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date:
                if record.end_date < record.start_date:
                    raise ValidationError(_(
                        'End date cannot be before start date for agreement %s.',
                        record.name
                    ))

    @api.constrains('payout_type', 'rate_per_km', 'monthly_fixed')
    def _check_payout_rate(self):
        for record in self:
            if record.payout_type == 'per_km' and record.rate_per_km <= 0:
                raise ValidationError(_(
                    'Agreement %s must have a Rate per KM greater than 0.',
                    record.name
                ))
            if record.payout_type == 'monthly_fixed' and record.monthly_fixed <= 0:
                raise ValidationError(_(
                    'Agreement %s must have a Monthly Fixed Rate greater than 0.',
                    record.name
                ))

    @api.constrains('driver_id', 'vehicle_id', 'state', 'start_date', 'end_date')
    def _check_unique_active_agreement(self):
        for record in self:
            if record.state == 'active':
                duplicate = self.search([
                    ('driver_id', '=', record.driver_id.id),
                    ('vehicle_id', '=', record.vehicle_id.id),
                    ('state', '=', 'active'),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        'An active agreement already exists for driver %s with vehicle %s.',
                        record.driver_id.name,
                        record.vehicle_id.name,
                    ))

    def _compute_settlement_count(self):
        for record in self:
            record.settlement_count = len(record.settlement_ids)

    def action_activate(self):
        self.write({'state': 'active'})

    def action_terminate(self):
        self.write({'state': 'terminated'})

    def action_expire(self):
        self.write({'state': 'expired'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def get_payout_for_km(self, km):
        """
        Calculate driver payout for a given distance.
        Usage: agreement.get_payout_for_km(25)
        """
        self.ensure_one()
        if self.payout_type == 'per_km':
            return km * self.rate_per_km
        return 0.0