# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


AGREEMENT_TYPES = [
    ('corporate', 'Corporate'),
    ('individual', 'Individual'),
    ('internal', 'Internal'),
]

PRICING_TYPES = [
    ('standard', 'Standard Rate'),
    ('fixed', 'Fixed Rate per KM'),
    ('discounted', 'Discounted Rate'),
]

AGREEMENT_STATES = [
    ('draft', 'Draft'),
    ('active', 'Active'),
    ('expired', 'Expired'),
    ('terminated', 'Terminated'),
]

PRIORITY_LEVELS = [
    ('normal', 'Normal'),
    ('high', 'High'),
    ('vip', 'VIP'),
]

INVOICE_FREQUENCIES = [
    ('per_trip', 'Per Trip'),
    ('weekly', 'Weekly Batch'),
    ('monthly', 'Monthly Batch'),
]

SERVICE_TYPES = [
    ('passenger', 'Passenger Only'),
    ('passenger_luggage', 'Passenger + Luggage'),
    ('cargo', 'Cargo'),
    ('mixed', 'Mixed'),
]


class FleetTransportAgreement(models.Model):
    _name = 'fleet.transport.agreement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Client Agreement'
    _order = 'name desc'

    # ── Identity ─────────────────────────────────────────────────
    name = fields.Char(
        string='Agreement Reference',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
        help='Auto generated e.g. AGR/2026/001',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Client',
        required=True,
        tracking=True,
        help='Client this agreement belongs to. Can be individual or company.',
    )
    agreement_type = fields.Selection(
        selection=AGREEMENT_TYPES,
        string='Agreement Type',
        required=True,
        default='corporate',
        tracking=True,
    )
    department_id = fields.Many2one(
        comodel_name='hr.department',
        string='Department',
        tracking=True,
        help='Applicable for Internal agreement type only',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='company_id.currency_id',
        store=True,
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
    state = fields.Selection(
        selection=AGREEMENT_STATES,
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )
    notes = fields.Html(
        string='Terms & Conditions',
        copy=False,
    )

    # ── Pricing Terms ─────────────────────────────────────────────
    pricing_type = fields.Selection(
        selection=PRICING_TYPES,
        string='Pricing Type',
        required=True,
        default='standard',
        tracking=True,
        help='Standard: uses system fare per km. '
             'Fixed: uses agreement fixed rate. '
             'Discounted: applies discount on system fare.',
    )
    fixed_rate_per_km = fields.Float(
        string='Fixed Rate per KM',
        digits=(10, 2),
        tracking=True,
        help='Applicable when pricing type is Fixed Rate',
    )
    discount_percentage = fields.Float(
        string='Discount (%)',
        digits=(5, 2),
        tracking=True,
        help='Applicable when pricing type is Discounted',
    )
    vehicle_category_id = fields.Many2one(
        comodel_name='fleet.vehicle.model.category',
        string='Vehicle Category',
        tracking=True,
        help='Agreed vehicle category for this client',
    )

    # ── Billing Terms ─────────────────────────────────────────────
    billing_cycle = fields.Selection(
        selection=[
            ('weekly', 'Weekly'),
            ('monthly', 'Monthly'),
        ],
        string='Billing Cycle',
        required=True,
        default='monthly',
        tracking=True,
        help='How often the client is billed',
    )
    invoice_frequency = fields.Selection(
        selection=INVOICE_FREQUENCIES,
        string='Invoice Frequency',
        required=True,
        default='monthly',
        tracking=True,
        help='Per Trip: invoice generated on each trip completion. '
             'Weekly/Monthly Batch: all trips invoiced together at cycle end.',
    )
    credit_days = fields.Integer(
        string='Credit Days',
        default=30,
        tracking=True,
        help='Number of days after invoice date for payment to be due',
    )
    credit_limit = fields.Monetary(
        string='Credit Limit',
        currency_field='currency_id',
        tracking=True,
        help='Maximum outstanding balance allowed. '
             'New requests blocked when current balance exceeds this.',
    )

    # ── Balance (computed from account.move) ──────────────────────
    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='fleet_agreement_id',
        string='Invoices',
        domain=[('move_type', '=', 'out_invoice')],
        readonly=True,
    )
    invoice_count = fields.Integer(
        string='Invoice Count',
        compute='_compute_invoice_count',
    )
    total_invoiced = fields.Monetary(
        string='Total Invoiced',
        compute='_compute_balance',
        store=True,
        currency_field='currency_id',
        help='Sum of all confirmed invoices under this agreement',
    )
    total_paid = fields.Monetary(
        string='Total Paid',
        compute='_compute_balance',
        store=True,
        currency_field='currency_id',
        help='Sum of all payments received against this agreement',
    )
    current_balance = fields.Monetary(
        string='Current Balance',
        compute='_compute_balance',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Outstanding balance = total invoiced - total paid',
    )
    is_credit_exceeded = fields.Boolean(
        string='Credit Limit Exceeded',
        compute='_compute_is_credit_exceeded',
        store=True,
        help='True when current balance exceeds credit limit',
    )

    # ── Service Terms ─────────────────────────────────────────────
    service_type = fields.Selection(
        selection=SERVICE_TYPES,
        string='Service Type',
        required=True,
        default='passenger',
        tracking=True,
        help='Type of transport service covered under this agreement',
    )
    max_trips_per_cycle = fields.Integer(
        string='Max Trips per Cycle',
        default=0,
        tracking=True,
        help='Maximum trips allowed per billing cycle. 0 = unlimited.',
    )
    priority = fields.Selection(
        selection=PRIORITY_LEVELS,
        string='Priority',
        default='normal',
        required=True,
        tracking=True,
        help='Service priority level for requests under this agreement',
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date:
                if record.end_date <= record.start_date:
                    raise ValidationError(_(
                        'End date must be after start date on agreement %s.',
                        record.name,
                    ))

    @api.constrains('pricing_type', 'fixed_rate_per_km')
    def _check_fixed_rate(self):
        for record in self:
            if record.pricing_type == 'fixed' and record.fixed_rate_per_km <= 0:
                raise ValidationError(_(
                    'Fixed rate per KM must be greater than 0 '
                    'when pricing type is Fixed Rate. Agreement: %s',
                    record.name,
                ))

    @api.constrains('pricing_type', 'discount_percentage')
    def _check_discount(self):
        for record in self:
            if record.pricing_type == 'discounted':
                if not (0 < record.discount_percentage <= 100):
                    raise ValidationError(_(
                        'Discount percentage must be between 0 and 100. '
                        'Agreement: %s',
                        record.name,
                    ))

    @api.constrains('agreement_type', 'department_id')
    def _check_internal_department(self):
        for record in self:
            if record.agreement_type == 'internal' and not record.department_id:
                raise ValidationError(_(
                    'Department is required for Internal agreement type. '
                    'Agreement: %s',
                    record.name,
                ))

    @api.constrains('credit_limit')
    def _check_credit_limit(self):
        for record in self:
            if record.credit_limit < 0:
                raise ValidationError(_(
                    'Credit limit cannot be negative. Agreement: %s',
                    record.name,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('invoice_ids', 'invoice_ids.state', 'invoice_ids.amount_total',
                 'invoice_ids.payment_state', 'invoice_ids.amount_residual')
    def _compute_balance(self):
        for record in self:
            confirmed_invoices = record.invoice_ids.filtered(
                lambda inv: inv.state == 'posted'
            )
            record.total_invoiced = sum(confirmed_invoices.mapped('amount_total'))
            record.total_paid = sum(
                confirmed_invoices.mapped(
                    lambda inv: inv.amount_total - inv.amount_residual
                )
            )
            record.current_balance = record.total_invoiced - record.total_paid

    @api.depends('current_balance', 'credit_limit')
    def _compute_is_credit_exceeded(self):
        for record in self:
            if record.credit_limit > 0:
                record.is_credit_exceeded = record.current_balance >= record.credit_limit
            else:
                # No credit limit set → never exceeded
                record.is_credit_exceeded = False

    def _compute_invoice_count(self):
        for record in self:
            record.invoice_count = len(record.invoice_ids)

    # ── ORM Overrides ────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'fleet.transport.agreement'
                ) or _('New')
        return super().create(vals_list)

    # ── State Actions ────────────────────────────────────────────
    def action_activate(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft agreements can be activated.'))
            if not record.credit_limit:
                raise UserError(_(
                    'Please set a credit limit before activating agreement %s.',
                    record.name,
                ))
        self.write({'state': 'active'})

    def action_terminate(self):
        for record in self:
            if record.state not in ('active', 'expired'):
                raise UserError(_(
                    'Only active or expired agreements can be terminated.'
                ))
            if record.current_balance > 0:
                raise UserError(_(
                    'Cannot terminate agreement %s. '
                    'Outstanding balance of %s %s must be cleared first.',
                    record.name,
                    record.current_balance,
                    record.currency_id.name,
                ))
        self.write({'state': 'terminated'})

    def action_reset_to_draft(self):
        for record in self:
            if record.state != 'terminated':
                raise UserError(_('Only terminated agreements can be reset to draft.'))
        self.write({'state': 'draft'})

    @api.model
    def scheduler_check_expiry(self):
        """
        Cron job — checks and expires agreements past their end date.
        Recommended to run daily.
        """
        today = fields.Date.today()
        expired = self.search([
            ('state', '=', 'active'),
            ('end_date', '<', today),
        ])
        expired.write({'state': 'expired'})

    # ── Helper Methods ───────────────────────────────────────────
    def check_credit_for_request(self, estimated_fare):
        """
        Called at transport request submission to validate credit availability.
        Raises UserError if credit limit would be exceeded by this request.

        Usage:
            agreement.check_credit_for_request(estimated_fare=8500.0)
        """
        self.ensure_one()

        if not self.is_credit_exceeded and self.credit_limit > 0:
            projected_balance = self.current_balance + estimated_fare
            if projected_balance > self.credit_limit:
                raise UserError(_(
                    'Cannot submit request. Credit limit would be exceeded.\n\n'
                    'Current Balance:    %s %s\n'
                    'This Trip Estimate: %s %s\n'
                    'Projected Balance:  %s %s\n'
                    'Credit Limit:       %s %s\n\n'
                    'Please clear outstanding dues before submitting.',
                    self.current_balance, self.currency_id.name,
                    estimated_fare, self.currency_id.name,
                    projected_balance, self.currency_id.name,
                    self.credit_limit, self.currency_id.name,
                ))
        elif self.is_credit_exceeded:
            raise UserError(_(
                'Cannot submit request. Credit limit already exceeded.\n\n'
                'Current Balance: %s %s\n'
                'Credit Limit:    %s %s\n\n'
                'Please clear outstanding dues before submitting.',
                self.current_balance, self.currency_id.name,
                self.credit_limit, self.currency_id.name,
            ))

    def get_fare_for_request(self, base_fare_per_km):
        """
        Returns the effective fare per km for this agreement.
        Called from fleet.transport.request to compute estimated fare.

        Usage:
            effective_rate = agreement.get_fare_for_request(base_fare_per_km=30.0)
        """
        self.ensure_one()
        if self.pricing_type == 'fixed':
            return self.fixed_rate_per_km
        elif self.pricing_type == 'discounted':
            discount = self.discount_percentage / 100.0
            return base_fare_per_km * (1 - discount)
        else:
            # Standard → use system fare as is
            return base_fare_per_km

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Invoices - %s', self.name),
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [
                ('fleet_agreement_id', '=', self.id),
                ('move_type', '=', 'out_invoice'),
            ],
            'context': {
                'default_fleet_agreement_id': self.id,
                'default_move_type': 'out_invoice',
                'default_partner_id': self.partner_id.id,
            },
        }