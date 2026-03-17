# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


OWNERSHIP_TYPES = [
    ('company', 'Company Owned'),
    ('driver', 'Driver Owned'),
    ('leased', 'Leased'),
]


class FleetVehicleOwnership(models.Model):
    _name = 'fleet.vehicle.ownership'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Vehicle Ownership Period'
    _order = 'vehicle_id, start_date desc'

    # ── Identity ─────────────────────────────────────────────────
    name = fields.Char(
        string='Reference',
        compute='_compute_name',
        store=True,
        help='Auto generated e.g. VH/0001 - LEA-0001 (Mr. Ahmed)',
    )
    vehicle_id = fields.Many2one(
        comodel_name='fleet.vehicle',
        string='Vehicle',
        required=True,
        ondelete='cascade',
        tracking=True,
        index=True,
    )

    # ── Plate ─────────────────────────────────────────────────────
    license_plate = fields.Char(
        string='License Plate',
        required=True,
        tracking=True,
        help='License plate number during this ownership period',
    )

    # ── Ownership ────────────────────────────────────────────────
    ownership_type = fields.Selection(
        selection=OWNERSHIP_TYPES,
        string='Ownership Type',
        required=True,
        default='company',
        tracking=True,
    )
    owner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Owner',
        tracking=True,
        help='Required if ownership type is Driver Owned or Leased. '
             'Leave empty for Company Owned.',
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

    # ── Period ───────────────────────────────────────────────────
    start_date = fields.Date(
        string='Start Date',
        required=True,
        tracking=True,
        help='Date when this ownership/registration period began',
    )
    end_date = fields.Date(
        string='End Date',
        tracking=True,
        help='Date when this ownership/registration period ended. '
             'Leave empty if this is the current active period.',
    )
    is_current = fields.Boolean(
        string='Is Current',
        compute='_compute_is_current',
        store=True,
        help='True if this is the active ownership period (no end date)',
    )
    duration_days = fields.Integer(
        string='Duration (Days)',
        compute='_compute_duration_days',
        store=True,
        help='Number of days this ownership period lasted',
    )

    # ── Lease Details (only for leased type) ─────────────────────
    lease_start_date = fields.Date(
        string='Lease Start Date',
        tracking=True,
        help='Applicable for Leased ownership type only',
    )
    lease_end_date = fields.Date(
        string='Lease End Date',
        tracking=True,
        help='Applicable for Leased ownership type only',
    )
    lease_monthly_cost = fields.Monetary(
        string='Monthly Lease Cost',
        currency_field='currency_id',
        tracking=True,
        help='Applicable for Leased ownership type only',
    )
    lease_is_expiring_soon = fields.Boolean(
        string='Lease Expiring Soon',
        compute='_compute_lease_is_expiring_soon',
        store=True,
        help='True if lease expires within 30 days',
    )

    # ── Handover ─────────────────────────────────────────────────
    handover_reason = fields.Selection(
        selection=[
            ('sold', 'Vehicle Sold'),
            ('lease_ended', 'Lease Ended'),
            ('plate_change', 'Plate Change Only'),
            ('total_loss', 'Total Loss / Written Off'),
            ('seized', 'Seized / Confiscated'),
            ('other', 'Other'),
        ],
        string='Handover Reason',
        tracking=True,
        help='Reason this ownership period ended. '
             'Set when end_date is entered.',
    )
    handover_remarks = fields.Text(
        string='Handover Remarks',
        help='Additional notes about the end of this ownership period',
    )
    closed_by = fields.Many2one(
        comodel_name='res.users',
        string='Closed By',
        readonly=True,
        help='Who closed this ownership period',
    )
    closed_date = fields.Datetime(
        string='Closed Date',
        readonly=True,
        help='When this ownership period was closed in the system',
    )

    # ── Stats (computed from child records) ───────────────────────
    odometer_count = fields.Integer(
        string='Odometer Logs',
        compute='_compute_stats',
        help='Number of odometer records during this ownership period',
    )
    trip_count = fields.Integer(
        string='Trips',
        compute='_compute_stats',
        help='Number of transport trips completed during this ownership period',
    )
    service_count = fields.Integer(
        string='Services',
        compute='_compute_stats',
        help='Number of service logs during this ownership period',
    )
    total_distance = fields.Float(
        string='Total Distance (km)',
        compute='_compute_stats',
        help='Total km covered during this ownership period',
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date:
                if record.end_date <= record.start_date:
                    raise ValidationError(_(
                        'End date must be after start date. '
                        'Vehicle: %s, Plate: %s',
                        record.vehicle_id.name,
                        record.license_plate,
                    ))

    @api.constrains('ownership_type', 'owner_id')
    def _check_owner_required(self):
        for record in self:
            if record.ownership_type in ('driver', 'leased') and not record.owner_id:
                raise ValidationError(_(
                    'Owner is required when ownership type is "%s". '
                    'Vehicle: %s',
                    dict(OWNERSHIP_TYPES)[record.ownership_type],
                    record.vehicle_id.name,
                ))

    @api.constrains('vehicle_id', 'is_current')
    def _check_single_current_ownership(self):
        """Only one ownership period can be current (no end date) per vehicle."""
        for record in self:
            if record.is_current:
                duplicate = self.search([
                    ('vehicle_id', '=', record.vehicle_id.id),
                    ('is_current', '=', True),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        'Vehicle %s already has an active ownership period '
                        '(Plate: %s). '
                        'Please close the current period before creating a new one.',
                        record.vehicle_id.name,
                        duplicate.license_plate,
                    ))

    @api.constrains('vehicle_id', 'start_date', 'end_date')
    def _check_no_overlapping_periods(self):
        """Ownership periods for the same vehicle must not overlap."""
        for record in self:
            domain = [
                ('vehicle_id', '=', record.vehicle_id.id),
                ('id', '!=', record.id),
            ]
            existing = self.search(domain)
            for existing_period in existing:
                # Determine overlap
                r_start = record.start_date
                r_end = record.end_date or fields.Date.today()
                e_start = existing_period.start_date
                e_end = existing_period.end_date or fields.Date.today()

                if r_start <= e_end and r_end >= e_start:
                    raise ValidationError(_(
                        'Ownership period for vehicle %s overlaps with '
                        'existing period (Plate: %s, %s to %s).',
                        record.vehicle_id.name,
                        existing_period.license_plate,
                        existing_period.start_date,
                        existing_period.end_date or _('present'),
                    ))

    @api.constrains('ownership_type', 'lease_start_date', 'lease_end_date')
    def _check_lease_dates(self):
        for record in self:
            if record.ownership_type == 'leased':
                if not record.lease_start_date or not record.lease_end_date:
                    raise ValidationError(_(
                        'Lease start and end dates are required '
                        'for Leased ownership type. Vehicle: %s',
                        record.vehicle_id.name,
                    ))
                if record.lease_end_date <= record.lease_start_date:
                    raise ValidationError(_(
                        'Lease end date must be after lease start date. '
                        'Vehicle: %s',
                        record.vehicle_id.name,
                    ))

    @api.constrains('end_date', 'handover_reason')
    def _check_handover_reason(self):
        for record in self:
            if record.end_date and not record.handover_reason:
                raise ValidationError(_(
                    'Handover reason is required when closing an ownership period. '
                    'Vehicle: %s, Plate: %s',
                    record.vehicle_id.name,
                    record.license_plate,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('vehicle_id', 'license_plate', 'owner_id')
    def _compute_name(self):
        for record in self:
            parts = []
            if record.vehicle_id:
                parts.append(record.vehicle_id.vin_sn or str(record.vehicle_id.id))
            if record.license_plate:
                parts.append(record.license_plate)
            if record.owner_id:
                parts.append(record.owner_id.name)
            record.name = ' - '.join(parts) if parts else _('New Ownership Period')

    @api.depends('end_date')
    def _compute_is_current(self):
        for record in self:
            record.is_current = not bool(record.end_date)

    @api.depends('start_date', 'end_date')
    def _compute_duration_days(self):
        today = fields.Date.today()
        for record in self:
            if record.start_date:
                end = record.end_date or today
                record.duration_days = (end - record.start_date).days
            else:
                record.duration_days = 0

    @api.depends('lease_end_date')
    def _compute_lease_is_expiring_soon(self):
        today = fields.Date.today()
        for record in self:
            if record.ownership_type == 'leased' and record.lease_end_date:
                days_left = (record.lease_end_date - today).days
                record.lease_is_expiring_soon = 0 <= days_left <= 30
            else:
                record.lease_is_expiring_soon = False

    def _compute_stats(self):
        """Compute odometer, trip and service counts for this ownership period."""
        for record in self:
            # Odometer logs during this period
            odometer_domain = [
                ('vehicle_id', '=', record.vehicle_id.id),
                ('ownership_id', '=', record.id),
            ]
            odometers = self.env['fleet.vehicle.odometer'].search(odometer_domain)
            record.odometer_count = len(odometers)
            record.total_distance = max(odometers.mapped('value'), default=0) - \
                                    min(odometers.mapped('value'), default=0) \
                                    if odometers else 0.0

            # Transport trips during this period
            record.trip_count = self.env['fleet.transport.request.trip'].search_count([
                ('vehicle_id', '=', record.vehicle_id.id),
                ('ownership_id', '=', record.id),
                ('state', '=', 'completed'),
            ])

            # Service logs during this period
            record.service_count = self.env['fleet.vehicle.log.services'].search_count([
                ('vehicle_id', '=', record.vehicle_id.id),
                ('ownership_id', '=', record.id),
            ])

    # ── ORM Overrides ────────────────────────────────────────────
    def write(self, vals):
        # When end_date is being set, capture who closed and when
        if 'end_date' in vals and vals['end_date']:
            for record in self.filtered(lambda r: not r.end_date):
                vals['closed_by'] = self.env.user.id
                vals['closed_date'] = fields.Datetime.now()

                # Sync license_plate back to vehicle record
                # so vehicle always shows current plate
                next_ownership = self.search([
                    ('vehicle_id', '=', record.vehicle_id.id),
                    ('start_date', '>', record.start_date),
                ], order='start_date asc', limit=1)

                if not next_ownership:
                    # No next period yet — vehicle plate stays as is
                    # Will be updated when new ownership period is created
                    pass

        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            # Sync current plate to vehicle record when new ownership created
            if record.is_current:
                record.vehicle_id.with_context(
                    skip_ownership_sync=True
                ).write({
                    'license_plate': record.license_plate,
                })
        return records

    # ── Actions ──────────────────────────────────────────────────
    def action_close_period(self, end_date, handover_reason, handover_remarks=None):
        """
        Formally closes this ownership period.

        Usage:
            ownership.action_close_period(
                end_date=date(2024, 6, 15),
                handover_reason='sold',
                handover_remarks='Sold to Mr. Kamran via dealer',
            )
        """
        self.ensure_one()
        if not self.is_current:
            raise UserError(_(
                'This ownership period is already closed. '
                'Plate: %s', self.license_plate,
            ))
        self.write({
            'end_date': end_date,
            'handover_reason': handover_reason,
            'handover_remarks': handover_remarks or '',
        })

    @api.model
    def scheduler_check_lease_expiry(self):
        """
        Cron job — notifies fleet managers of leases expiring within 30 days.
        Recommended to run daily.
        """
        expiring = self.search([
            ('ownership_type', '=', 'leased'),
            ('is_current', '=', True),
            ('lease_is_expiring_soon', '=', True),
        ])
        for record in expiring:
            responsible = record.vehicle_id.manager_id
            if responsible:
                record.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=responsible.id,
                    note=_(
                        'Lease for vehicle %s (Plate: %s) expires on %s. '
                        'Please arrange renewal or return.',
                        record.vehicle_id.name,
                        record.license_plate,
                        record.lease_end_date,
                    ),
                )

    # ── Helper Methods ───────────────────────────────────────────
    @api.model
    def get_ownership_for_date(self, vehicle_id, target_date):
        """
        Returns the ownership period active on a given date.
        Used to stamp ownership_id on child records at creation time.

        Usage:
            ownership = env['fleet.vehicle.ownership'].get_ownership_for_date(
                vehicle_id=1,
                target_date=date(2023, 6, 15),
            )
            plate = ownership.license_plate  # LEA-0001
            owner = ownership.owner_id.name  # Mr. Ahmed
        """
        return self.search([
            ('vehicle_id', '=', vehicle_id),
            ('start_date', '<=', target_date),
            '|',
            ('end_date', '>=', target_date),
            ('end_date', '=', False),
        ], order='start_date desc', limit=1)