# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


TRIP_STATES = [
    ('draft',            'Draft'),
    ('confirmed',        'Confirmed'),
    ('driver_accepted',  'Driver Accepted'),
    ('driver_rejected',  'Driver Rejected'),
    ('in_progress',      'In Progress'),
    ('completed',        'Completed'),
    ('cancelled',        'Cancelled'),
]

DRIVER_RESPONSES = [
    ('pending',  'Pending'),
    ('accepted', 'Accepted'),
    ('rejected', 'Rejected'),
]


class FleetTransportRequestTrip(models.Model):
    _name = 'fleet.transport.request.trip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Request Trip'
    _order = 'request_id, sequence asc, trip_version asc'

    # ── Identity ─────────────────────────────────────────────────
    name = fields.Char(
        string='Trip Reference',
        readonly=True,
        copy=False,
        help='Auto generated e.g. TR/2026/001/T001',
    )
    request_id = fields.Many2one(
        comodel_name='fleet.transport.request',
        string='Transport Request',
        required=True,
        ondelete='cascade',
        tracking=True,
    )
    sequence = fields.Integer(
        string='Occurrence',
        readonly=True,
        help='Trip occurrence number within the request e.g. 1, 2, 3',
    )
    scheduled_datetime = fields.Datetime(
        string='Scheduled Departure',
        required=True,
        tracking=True,
    )

    # ── Versioning (Self-Referential) ─────────────────────────────
    parent_trip_id = fields.Many2one(
        comodel_name='fleet.transport.request.trip',
        string='Previous Version',
        readonly=True,
        ondelete='set null',
        copy=False,
        context={'active_test': False},
        help='Points to the previous version of this trip. '
             'Inactive parent = superseded version.',
    )
    child_trip_ids = fields.One2many(
        comodel_name='fleet.transport.request.trip',
        inverse_name='parent_trip_id',
        string='Newer Versions',
        readonly=True,
        context={'active_test': False},
    )
    trip_version = fields.Integer(
        string='Version',
        default=1,
        readonly=True,
        copy=False,
        help='Auto incremented on each override. V1 = original, V2 = first override...',
    )
    is_latest = fields.Boolean(
        string='Is Latest Version',
        compute='_compute_is_latest',
        store=True,
        help='True if this trip has no active child (i.e. current version)',
    )
    active = fields.Boolean(
        default=True,
        help='Inactive trips are superseded versions kept for audit trail.',
    )

    # ── Override Audit ────────────────────────────────────────────
    override_reason = fields.Text(
        string='Override Reason',
        copy=False,
        help='Why this version was created e.g. Driver sick, Vehicle breakdown',
    )
    overridden_by = fields.Many2one(
        comodel_name='res.users',
        string='Overridden By',
        readonly=True,
        copy=False,
    )
    overridden_date = fields.Datetime(
        string='Overridden Date',
        readonly=True,
        copy=False,
    )

    # ── Allocation ───────────────────────────────────────────────
    allocation_id = fields.Many2one(
        comodel_name='fleet.transport.request.allocation',
        string='Allocation',
        readonly=True,
        copy=False,
        help='Allocation version used to generate this trip',
    )
    vehicle_sequence = fields.Integer(
        string='Vehicle No.',
        default=1,
        readonly=True,
        help='Vehicle number within the occurrence. '
             'e.g. T001-V1, T001-V2, T001-V3 for multi-vehicle requests.',
    )
    vehicle_id = fields.Many2one(
        comodel_name='fleet.vehicle',
        string='Vehicle',
        required=True,
        tracking=True,
    )
    driver_id = fields.Many2one(
        comodel_name='res.partner',
        string='Driver',
        required=True,
        tracking=True,
    )
    driver_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Driver User Account',
        compute='_compute_driver_user_id',
        store=True,
        help='Linked Odoo user account of the driver. '
             'Used for mobile app authentication and notifications.',
    )

    # ── Driver Response ───────────────────────────────────────────
    driver_response = fields.Selection(
        selection=DRIVER_RESPONSES,
        string='Driver Response',
        default='pending',
        tracking=True,
        copy=False,
        help='Driver acknowledgement via mobile app.',
    )
    driver_response_date = fields.Datetime(
        string='Response Date',
        readonly=True,
        copy=False,
        tracking=True,
    )
    driver_rejection_reason = fields.Text(
        string='Driver Rejection Reason',
        copy=False,
        help='Reason provided by driver when rejecting the trip via mobile app.',
    )
    responded_by = fields.Many2one(
        comodel_name='res.users',
        string='Responded By',
        readonly=True,
        copy=False,
        help='User who recorded the driver response '
             '(driver via mobile app or manager on behalf).',
    )

    # ── Execution ────────────────────────────────────────────────
    actual_departure = fields.Datetime(
        string='Actual Departure',
        tracking=True,
    )
    actual_arrival = fields.Datetime(
        string='Actual Arrival',
        tracking=True,
    )
    departure_odometer = fields.Float(
        string='Departure Odometer (km)',
        tracking=True,
        help='Odometer reading at trip start',
    )
    arrival_odometer = fields.Float(
        string='Arrival Odometer (km)',
        tracking=True,
        help='Odometer reading at trip end',
    )
    actual_distance = fields.Float(
        string='Actual Distance (km)',
        compute='_compute_actual_distance',
        inverse='_inverse_actual_distance',
        store=True,
        tracking=True,
        help='Computed from odometer difference. '
             'Can be entered manually if odometer not recorded.',
    )
    distance_source = fields.Selection(
        selection=[
            ('odometer', 'From Odometer'),
            ('manual', 'Manual Entry'),
        ],
        string='Distance Source',
        default='odometer',
        readonly=True,
        help='Whether actual distance came from odometer or manual entry',
    )

    # ── Fare ─────────────────────────────────────────────────────
    estimated_fare = fields.Monetary(
        string='Estimated Fare',
        currency_field='currency_id',
        readonly=True,
        help='Copied from request at trip generation',
    )
    actual_fare = fields.Monetary(
        string='Actual Fare',
        compute='_compute_actual_fare',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Computed using actual distance × fare per km',
    )
    surcharge_ids = fields.Many2many(
        comodel_name='fleet.transport.pricing.surcharge',
        relation='fleet_trip_surcharge_rel',
        column1='trip_id',
        column2='surcharge_id',
        string='Post Trip Surcharges',
        domain=[('application_time', '=', 'post_trip')],
        help='Additional charges after trip e.g. Toll, Airport fee',
    )
    total_surcharges = fields.Monetary(
        string='Total Surcharges',
        compute='_compute_total_surcharges',
        store=True,
        currency_field='currency_id',
    )
    final_fare = fields.Monetary(
        string='Final Fare',
        compute='_compute_final_fare',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='actual_fare + total_surcharges',
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='request_id.currency_id',
        store=True,
    )

    # ── Driver Payout ────────────────────────────────────────────
    driver_payout = fields.Monetary(
        string='Driver Payout',
        compute='_compute_driver_payout',
        store=True,
        currency_field='currency_id',
        tracking=True,
        help='Computed from active driver agreement rate × actual distance',
    )
    settlement_id = fields.Many2one(
        comodel_name='fleet.transport.driver.settlement',
        string='Settlement',
        readonly=True,
        copy=False,
        help='Settlement batch this trip payout is included in',
    )
    is_settled = fields.Boolean(
        string='Is Settled',
        compute='_compute_is_settled',
        store=True,
    )

    # ── Status ───────────────────────────────────────────────────
    state = fields.Selection(
        selection=TRIP_STATES,
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )
    cancellation_reason = fields.Text(
        string='Cancellation Reason',
        copy=False,
    )
    cancelled_by = fields.Many2one(
        comodel_name='res.users',
        string='Cancelled By',
        readonly=True,
        copy=False,
    )
    cancelled_date = fields.Datetime(
        string='Cancelled Date',
        readonly=True,
        copy=False,
    )

    # ── Notes ────────────────────────────────────────────────────
    notes = fields.Text(string='Notes')

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('driver_response', 'driver_rejection_reason')
    def _check_driver_rejection_reason(self):
        for record in self:
            if record.driver_response == 'rejected' and not record.driver_rejection_reason:
                raise ValidationError(_(
                    'Driver rejection reason is required for trip %s.',
                    record.name,
                ))

    @api.constrains('actual_departure', 'actual_arrival')
    def _check_arrival_after_departure(self):
        for record in self:
            if record.actual_departure and record.actual_arrival:
                if record.actual_arrival <= record.actual_departure:
                    raise ValidationError(_(
                        'Actual arrival must be after actual departure on trip %s.',
                        record.name,
                    ))

    @api.constrains('departure_odometer', 'arrival_odometer')
    def _check_odometer_values(self):
        for record in self:
            if record.departure_odometer and record.arrival_odometer:
                if record.arrival_odometer < record.departure_odometer:
                    raise ValidationError(_(
                        'Arrival odometer cannot be less than departure odometer on trip %s.',
                        record.name,
                    ))

    @api.constrains('state', 'cancellation_reason')
    def _check_cancellation_reason(self):
        for record in self:
            if record.state == 'cancelled' and not record.cancellation_reason:
                raise ValidationError(_(
                    'Cancellation reason is required for trip %s.',
                    record.name,
                ))

    @api.constrains('override_reason', 'trip_version')
    def _check_override_reason(self):
        for record in self:
            if record.trip_version > 1 and not record.override_reason:
                raise ValidationError(_(
                    'Override reason is mandatory when creating a new trip version. '
                    'Trip: %s V%s',
                    record.name,
                    record.trip_version,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('driver_id')
    def _compute_driver_user_id(self):
        for record in self:
            record.driver_user_id = record.driver_id.user_ids[:1] if record.driver_id else False

    @api.depends('child_trip_ids', 'child_trip_ids.active')
    def _compute_is_latest(self):
        for record in self:
            active_children = record.with_context(active_test=False).child_trip_ids.filtered('active')
            record.is_latest = not bool(active_children)

    @api.depends('departure_odometer', 'arrival_odometer', 'distance_source')
    def _compute_actual_distance(self):
        for record in self:
            if record.distance_source == 'odometer' \
                    and record.departure_odometer \
                    and record.arrival_odometer \
                    and record.arrival_odometer > record.departure_odometer:
                record.actual_distance = record.arrival_odometer - record.departure_odometer
            elif record.distance_source == 'manual':
                pass  # Keep manually entered value
            else:
                record.actual_distance = 0.0

    def _inverse_actual_distance(self):
        """When actual_distance set without odometer → mark as manual."""
        for record in self:
            if not (record.departure_odometer and record.arrival_odometer):
                record.distance_source = 'manual'

    @api.depends('actual_distance', 'vehicle_id.effective_fare_per_km')
    def _compute_actual_fare(self):
        for record in self:
            fare_per_km = record.vehicle_id.effective_fare_per_km or 0.0
            record.actual_fare = fare_per_km * record.actual_distance

    @api.depends('surcharge_ids', 'actual_fare')
    def _compute_total_surcharges(self):
        for record in self:
            total = 0.0
            for surcharge in record.surcharge_ids:
                total += surcharge.compute_surcharge_amount(record.actual_fare)
            record.total_surcharges = total

    @api.depends('actual_fare', 'total_surcharges')
    def _compute_final_fare(self):
        for record in self:
            record.final_fare = record.actual_fare + record.total_surcharges

    @api.depends('driver_id', 'vehicle_id', 'actual_distance')
    def _compute_driver_payout(self):
        for record in self:
            if not record.driver_id or not record.actual_distance:
                record.driver_payout = 0.0
                continue
            agreement = self.env['fleet.transport.driver.agreement'].search([
                ('driver_id', '=', record.driver_id.id),
                ('vehicle_id', '=', record.vehicle_id.id),
                ('state', '=', 'active'),
            ], limit=1)
            record.driver_payout = agreement.get_payout_for_km(
                record.actual_distance
            ) if agreement else 0.0

    @api.depends('settlement_id')
    def _compute_is_settled(self):
        for record in self:
            record.is_settled = bool(record.settlement_id)

    # ── ORM Overrides ────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        trips = super().create(vals_list)
        for trip in trips:
            if not trip.name:
                trip.name = '%s/T%03d-V%d' % (
                    trip.request_id.name,
                    trip.sequence,
                    trip.vehicle_sequence,
                )
        return trips

    # ── Override Action ──────────────────────────────────────────
    def action_override(self, new_driver_id, new_vehicle_id, override_reason):
        """
        Creates a new child trip version superseding the current one.

        Steps:
        1. Deactivate current trip (becomes inactive parent)
        2. Create new child trip with updated driver/vehicle
        3. Notify deactivated driver via Odoo activity

        Usage:
            trip.action_override(
                new_driver_id=sara.id,
                new_vehicle_id=cultus.id,
                override_reason='Ahmed Khan sick',
            )
        """
        self.ensure_one()

        if self.state in ('completed', 'cancelled', 'in_progress'):
            raise UserError(_(
                'Cannot override a %s trip.', self.state
            ))

        if not override_reason:
            raise UserError(_('Override reason is required.'))

        previous_driver = self.driver_id

        # Step 1 — Deactivate current trip
        self.with_context(skip_override_check=True).write({'active': False})

        # Step 2 — Create new child trip (copy all fields, update driver/vehicle)
        new_trip = self.with_context(active_test=False).copy({
            'parent_trip_id': self.id,
            'trip_version': self.trip_version + 1,
            'driver_id': new_driver_id,
            'vehicle_id': new_vehicle_id,
            'override_reason': override_reason,
            'overridden_by': self.env.user.id,
            'overridden_date': fields.Datetime.now(),
            'active': True,
            'state': self.state,
            # Reset execution fields — new driver starts fresh
            'actual_departure': False,
            'actual_arrival': False,
            'departure_odometer': False,
            'arrival_odometer': False,
            'actual_distance': 0.0,
            'distance_source': 'odometer',
            'settlement_id': False,
            # Reset driver response — new driver must accept/reject fresh
            'driver_response': 'pending',
            'driver_response_date': False,
            'driver_rejection_reason': False,
            'responded_by': False,
        })

        # Step 3 — Close removed driver's pending accept/reject activity
        self.with_context(active_test=False).activity_feedback(
            ['mail.mail_activity_data_todo'],
            user_id=self.driver_user_id.id if self.driver_user_id else None,
            feedback=_('Driver replaced by override. Reason: %s', override_reason),
        )

        # Step 4 — Notify removed driver on the OLD trip (self), not new_trip
        if previous_driver and previous_driver.user_ids:
            self.with_context(active_test=False).activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=previous_driver.user_ids[0].id,
                note=_(
                    'You have been removed from trip %s scheduled for %s.\n'
                    'Reason: %s\n'
                    'Please contact your fleet manager.',
                    self.name,
                    self.scheduled_datetime,
                    override_reason,
                ),
            )

        # Step 5 — Notify new driver on new_trip
        new_driver = self.env['res.partner'].browse(new_driver_id)
        if new_driver and new_driver.user_ids:
            new_trip.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=new_driver.user_ids[0].id,
                note=_(
                    'Trip %s has been assigned to you.\n'
                    'Scheduled: %s\n'
                    'Please accept or reject via the mobile app.',
                    new_trip.name,
                    new_trip.scheduled_datetime,
                ),
            )

        # Log on new trip chatter
        new_trip.message_post(
            body=_(
                'Trip overridden from V%s to V%s. '
                'Previous driver: %s. New driver: %s. Reason: %s',
                self.trip_version,
                new_trip.trip_version,
                previous_driver.name,
                new_trip.driver_id.name,
                override_reason,
            )
        )

        return new_trip

    # ── State Actions ────────────────────────────────────────────
    def action_confirm(self):
        for record in self:
            if record.state != 'draft':
                raise UserError(_('Only draft trips can be confirmed.'))
        self.write({'state': 'confirmed'})
        for record in self:
            # Close any stale pending activities on this trip
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                feedback=_('Trip confirmed.'),
            )
            # Notify driver via mobile app
            if record.driver_user_id:
                record.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=record.driver_user_id.id,
                    note=_(
                        'Trip %s has been assigned to you.\n'
                        'Scheduled: %s\n'
                        'Please accept or reject via the mobile app.',
                        record.name,
                        record.scheduled_datetime,
                    ),
                )

    def action_mark_driver_accepted(self):
        for record in self:
            if record.state != 'confirmed':
                raise UserError(_('Only confirmed trips can be accepted by driver.'))
        self.write({
            'state': 'driver_accepted',
            'driver_response': 'accepted',
            'driver_response_date': fields.Datetime.now(),
            'responded_by': self.env.user.id,
        })
        for record in self:
            # Close driver's pending accept/reject activity
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                user_id=record.driver_user_id.id if record.driver_user_id else None,
                feedback=_('Driver accepted the trip.'),
            )
            # Notify manager that driver accepted
            responsible = record.request_id.approved_by or self.env.user
            record.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=responsible.id,
                note=_(
                    'Driver %s has accepted trip %s scheduled for %s.',
                    record.driver_id.name,
                    record.name,
                    record.scheduled_datetime,
                ),
            )

    def action_mark_driver_rejected(self):
        for record in self:
            if record.state != 'confirmed':
                raise UserError(_('Only confirmed trips can be rejected by driver.'))
            if not record.driver_rejection_reason:
                raise UserError(_(
                    'Please provide driver rejection reason for trip %s.',
                    record.name,
                ))
        self.write({
            'state': 'driver_rejected',
            'driver_response': 'rejected',
            'driver_response_date': fields.Datetime.now(),
            'responded_by': self.env.user.id,
        })
        for record in self:
            # Close driver's pending accept/reject activity
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                user_id=record.driver_user_id.id if record.driver_user_id else None,
                feedback=_('Driver rejected the trip.'),
            )
            # Notify fleet manager to reassign
            responsible = record.request_id.approved_by or self.env.user
            record.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=responsible.id,
                note=_(
                    'Driver %s rejected trip %s scheduled for %s.\n'
                    'Reason: %s\n'
                    'Please reassign.',
                    record.driver_id.name,
                    record.name,
                    record.scheduled_datetime,
                    record.driver_rejection_reason,
                ),
            )

    def action_start(self):
        for record in self:
            if record.state != 'driver_accepted':
                raise UserError(_('Trip must be accepted by driver before starting.'))
            record.write({
                'state': 'in_progress',
                'actual_departure': record.actual_departure or fields.Datetime.now(),
            })
            # Close manager's "driver accepted" activity
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                feedback=_('Trip started.'),
            )
            # Notify manager trip has started
            responsible = record.request_id.approved_by or self.env.user
            record.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=responsible.id,
                note=_(
                    'Trip %s has started.\n'
                    'Driver: %s\n'
                    'Departed: %s',
                    record.name,
                    record.driver_id.name,
                    record.actual_departure,
                ),
            )

    def action_complete(self):
        for record in self:
            if record.state != 'in_progress':
                raise UserError(_('Only in progress trips can be completed.'))
            record.write({
                'state': 'completed',
                'actual_arrival': record.actual_arrival or fields.Datetime.now(),
            })
            # Close ALL pending activities on this trip
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                feedback=_('Trip completed.'),
            )
            # Notify manager trip completed
            responsible = record.request_id.approved_by or self.env.user
            record.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=responsible.id,
                note=_(
                    'Trip %s has been completed.\n'
                    'Driver: %s\n'
                    'Arrived: %s\n'
                    'Distance: %s km\n'
                    'Final Fare: %s',
                    record.name,
                    record.driver_id.name,
                    record.actual_arrival,
                    record.actual_distance,
                    record.final_fare,
                ),
            )

    def action_cancel(self):
        for record in self:
            if record.state in ('completed', 'cancelled'):
                raise UserError(_(
                    'Completed or already cancelled trips cannot be cancelled.'
                ))
            if not record.cancellation_reason:
                raise UserError(_(
                    'Please provide a cancellation reason before cancelling trip %s.',
                    record.name,
                ))
            record.write({
                'state': 'cancelled',
                'cancelled_by': self.env.user.id,
                'cancelled_date': fields.Datetime.now(),
            })
            # Close ALL pending activities on this trip
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                feedback=_('Trip cancelled. Reason: %s', record.cancellation_reason),
            )
            # Notify driver if they had accepted (trip pulled from under them)
            if record.driver_user_id and record.state in (
                'confirmed', 'driver_accepted'
            ):
                record.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=record.driver_user_id.id,
                    note=_(
                        'Trip %s scheduled for %s has been cancelled.\n'
                        'Reason: %s',
                        record.name,
                        record.scheduled_datetime,
                        record.cancellation_reason,
                    ),
                )

    def action_reset_to_draft(self):
        for record in self:
            if record.state not in ('confirmed', 'cancelled', 'driver_rejected'):
                raise UserError(_(
                    'Only confirmed, cancelled or driver rejected trips '
                    'can be reset to draft.'
                ))
        self.write({
            'state': 'draft',
            'driver_response': 'pending',
            'driver_response_date': False,
            'driver_rejection_reason': False,
            'responded_by': False,
        })

    # ── Helper Methods ───────────────────────────────────────────
    def get_trip_chain(self):
        """
        Returns all versions of this trip (oldest to newest).

        Usage:
            chain = trip.get_trip_chain()
            for version in chain:
                print(version.trip_version, version.driver_id.name)
        """
        self.ensure_one()
        # Walk up to root (V1)
        root = self
        while root.with_context(active_test=False).parent_trip_id:
            root = root.with_context(active_test=False).parent_trip_id
        # Collect entire chain recursively
        chain = self.with_context(active_test=False).browse()
        node = root
        while node:
            chain |= node
            children = node.with_context(active_test=False).child_trip_ids
            node = children[0] if children else False
        return chain

    @api.model
    def generate_trips_for_request(self, request):
        """
        Generates trip records for a transport request.

        One-time  → trips per vehicle (1 occurrence × N vehicles)
        Recurring → trips per vehicle per occurrence (N dates × M vehicles)

        Naming: TR/2026/005/T001-V1, T001-V2, T001-V3
                            ^^^^ occurrence   ^ vehicle
        """
        AllocationModel = self.env['fleet.transport.request.allocation']
        trips_to_create = []
        occurrence_dates = request._get_occurrence_dates()

        for seq, trip_date in enumerate(occurrence_dates, start=1):
            # Collect ALL allocations active for this date
            # grouped by type, ordered by vehicle_sequence
            passenger_allocs = AllocationModel.search([
                ('request_id', '=', request.id),
                ('allocation_type', '=', 'passenger'),
                ('effective_from', '<=', trip_date),
                '|',
                ('effective_to', '>=', trip_date),
                ('effective_to', '=', False),
            ], order='vehicle_sequence asc')

            cargo_allocs = AllocationModel.search([
                ('request_id', '=', request.id),
                ('allocation_type', '=', 'cargo'),
                ('effective_from', '<=', trip_date),
                '|',
                ('effective_to', '>=', trip_date),
                ('effective_to', '=', False),
            ], order='vehicle_sequence asc') if request.service_type in (
                'passenger_luggage', 'cargo', 'mixed'
            ) else AllocationModel.browse()

            all_allocs = passenger_allocs | cargo_allocs

            if not all_allocs:
                continue

            for alloc in all_allocs:
                trips_to_create.append({
                    'request_id': request.id,
                    'sequence': seq,
                    'vehicle_sequence': alloc.vehicle_sequence,
                    'trip_version': 1,
                    'scheduled_datetime': fields.Datetime.from_string(
                        '%s %s' % (
                            trip_date,
                            request.pickup_datetime.strftime('%H:%M:%S'),
                        )
                    ),
                    'allocation_id': alloc.id,
                    'vehicle_id': alloc.vehicle_id.id,
                    'driver_id': alloc.driver_id.id,
                    'estimated_fare': request.estimated_fare,
                    'active': True,
                    'state': 'draft',
                })

        return self.create(trips_to_create)