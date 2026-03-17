# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


SETTLEMENT_STATES = [
    ('draft', 'Draft'),
    ('confirmed', 'Confirmed'),
    ('paid', 'Paid'),
]


class FleetTransportDriverSettlement(models.Model):
    _name = 'fleet.transport.driver.settlement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Driver Settlement'
    _order = 'period_from desc'

    name = fields.Char(
        string='Settlement Reference',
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
    agreement_id = fields.Many2one(
        comodel_name='fleet.transport.driver.agreement',
        string='Agreement',
        required=True,
        tracking=True,
        domain="[('driver_id', '=', driver_id), ('state', '=', 'active')]",
    )
    period_from = fields.Date(
        string='Period From',
        required=True,
        tracking=True,
    )
    period_to = fields.Date(
        string='Period To',
        required=True,
        tracking=True,
    )
    total_km = fields.Float(
        string='Total KM',
        compute='_compute_totals',
        store=True,
        help='Total kilometers driven in this settlement period',
    )
    total_trips = fields.Integer(
        string='Total Trips',
        compute='_compute_totals',
        store=True,
    )
    gross_amount = fields.Monetary(
        string='Gross Amount',
        compute='_compute_totals',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    deduction_ids = fields.One2many(
        comodel_name='fleet.transport.driver.deduction',
        inverse_name='settlement_id',
        string='Deductions',
    )
    total_deductions = fields.Monetary(
        string='Total Deductions',
        compute='_compute_deductions',
        store=True,
        currency_field='currency_id',
    )
    net_amount = fields.Monetary(
        string='Net Amount',
        compute='_compute_net_amount',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    state = fields.Selection(
        selection=SETTLEMENT_STATES,
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )
    payment_date = fields.Date(
        string='Payment Date',
        tracking=True,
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
    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'fleet.transport.driver.settlement'
                ) or _('New')
        return super().create(vals_list)

    @api.constrains('period_from', 'period_to')
    def _check_dates(self):
        for record in self:
            if record.period_from and record.period_to:
                if record.period_to < record.period_from:
                    raise ValidationError(_(
                        'Period To cannot be before Period From for settlement %s.',
                        record.name
                    ))

    @api.constrains('agreement_id', 'period_from', 'period_to')
    def _check_settlement_cycle(self):
        """Validate period matches agreement settlement cycle."""
        for record in self:
            if record.agreement_id and record.period_from and record.period_to:
                delta = (record.period_to - record.period_from).days + 1
                cycle = record.agreement_id.settlement_cycle
                if cycle == 'weekly' and delta > 7:
                    raise ValidationError(_(
                        'Settlement %s has a weekly cycle but period exceeds 7 days.',
                        record.name
                    ))
                if cycle == 'monthly' and delta > 31:
                    raise ValidationError(_(
                        'Settlement %s has a monthly cycle but period exceeds 31 days.',
                        record.name
                    ))

    @api.depends('agreement_id', 'driver_id', 'period_from', 'period_to')
    def _compute_totals(self):
        """
        Compute total km, trips and gross amount from completed trips
        in the settlement period.

        Logic:
        - Per KM agreement  → gross = total_km × rate_per_km
        - Monthly Fixed     → gross = monthly_fixed (regardless of km/trips)

        Only latest trip versions (is_latest=True) are counted to avoid
        double counting superseded/overridden trip records.
        Only unsettled trips are included — already settled trips
        belong to a previous settlement.
        """
        TripModel = self.env['fleet.transport.request.trip']
        for record in self:
            if not record.driver_id or not record.period_from or not record.period_to:
                record.total_km = 0.0
                record.total_trips = 0
                record.gross_amount = 0.0
                continue

            trips = TripModel.search([
                ('driver_id', '=', record.driver_id.id),
                ('actual_arrival', '>=', fields.Datetime.from_string(
                    '%s 00:00:00' % record.period_from
                )),
                ('actual_arrival', '<=', fields.Datetime.from_string(
                    '%s 23:59:59' % record.period_to
                )),
                ('state', '=', 'completed'),
                ('is_latest', '=', True),
                ('is_settled', '=', False),
            ])

            record.total_trips = len(trips)
            record.total_km = sum(trips.mapped('actual_distance'))

            agreement = record.agreement_id
            if not agreement:
                record.gross_amount = 0.0
            elif agreement.payout_type == 'per_km':
                record.gross_amount = record.total_km * agreement.rate_per_km
            elif agreement.payout_type == 'monthly_fixed':
                # Fixed monthly payout regardless of km or trips
                record.gross_amount = agreement.monthly_fixed
            else:
                record.gross_amount = 0.0

    @api.depends('deduction_ids.amount')
    def _compute_deductions(self):
        for record in self:
            record.total_deductions = sum(record.deduction_ids.mapped('amount'))

    @api.depends('gross_amount', 'total_deductions')
    def _compute_net_amount(self):
        for record in self:
            record.net_amount = record.gross_amount - record.total_deductions

    def action_confirm(self):
        TripModel = self.env['fleet.transport.request.trip']
        for record in self:
            if record.gross_amount <= 0:
                raise ValidationError(_(
                    'Cannot confirm settlement %s with zero gross amount.',
                    record.name
                ))
        self.write({'state': 'confirmed'})

        # Mark all included trips as settled and link to this settlement
        for record in self:
            trips = TripModel.search([
                ('driver_id', '=', record.driver_id.id),
                ('actual_arrival', '>=', fields.Datetime.from_string(
                    '%s 00:00:00' % record.period_from
                )),
                ('actual_arrival', '<=', fields.Datetime.from_string(
                    '%s 23:59:59' % record.period_to
                )),
                ('state', '=', 'completed'),
                ('is_latest', '=', True),
                ('is_settled', '=', False),
            ])
            trips.write({'settlement_id': record.id})

    def action_mark_paid(self):
        for record in self:
            if not record.payment_date:
                raise ValidationError(_(
                    'Please set a payment date before marking settlement %s as paid.',
                    record.name
                ))
        self.write({'state': 'paid'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})