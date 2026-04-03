# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


REQUESTER_TYPES = [
    ('individual', 'Individual'),
    ('corporate', 'Corporate'),
    ('internal', 'Internal Staff'),
]

SERVICE_TYPES = [
    ('passenger', 'Passenger Only'),
    ('passenger_luggage', 'Passenger + Luggage'),
    ('cargo', 'Cargo'),
    ('mixed', 'Mixed'),
]

REQUEST_TYPES = [
    ('one_time', 'One-time'),
    ('recurring', 'Recurring'),
]

RECURRENCE_PATTERNS = [
    ('daily', 'Daily'),
    ('weekly', 'Weekly'),
    ('monthly', 'Monthly'),
]

CARGO_HANDLING_TYPES = [
    ('normal', 'Normal'),
    ('fragile', 'Fragile'),
    ('perishable', 'Perishable'),
    ('hazardous', 'Hazardous'),
]

REQUEST_STATES = [
    ('draft', 'Draft'),
    ('submitted', 'Submitted'),
    ('pending_approval', 'Pending Approval'),
    ('confirmed', 'Confirmed'),
    ('driver_assigned', 'Driver Assigned'),
    ('in_progress', 'In Progress'),
    ('completed', 'Completed'),
    ('cancelled', 'Cancelled'),
    ('rejected', 'Rejected'),
]

CANCELLATION_BY = [
    ('customer', 'Customer'),
    ('manager', 'Manager'),
]

LUGGAGE_SIZES = [
    ('none', 'None'),
    ('small', 'Small'),
    ('medium', 'Medium'),
    ('large', 'Large'),
]


class FleetTransportRequest(models.Model):
    _name = 'fleet.transport.request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Request'
    _order = 'create_date desc'

    # ── Identity ────────────────────────────────────────────────
    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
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

    # ── Requester Info ───────────────────────────────────────────
    requester_type = fields.Selection(
        selection=REQUESTER_TYPES,
        string='Requester Type',
        required=True,
        default='individual',
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer / Staff',
        required=True,
        tracking=True,
    )
    agreement_id = fields.Many2one(
        comodel_name='fleet.transport.agreement',
        string='Corporate Agreement',
        tracking=True,
        domain="[('partner_id', '=', partner_id), ('state', '=', 'active')]",
        help='Applicable only for Corporate requesters',
    )

    # ── Service Classification ───────────────────────────────────
    service_type = fields.Selection(
        selection=SERVICE_TYPES,
        string='Service Type',
        required=True,
        default='passenger',
        tracking=True,
    )
    vehicle_category_id = fields.Many2one(
        comodel_name='fleet.vehicle.model.category',
        string='Vehicle Category',
        tracking=True,
    )
    request_type = fields.Selection(
        selection=REQUEST_TYPES,
        string='Request Type',
        required=True,
        default='one_time',
        tracking=True,
    )

    # ── Passenger Info ───────────────────────────────────────────
    passenger_count = fields.Integer(
        string='Passenger Count',
        default=1,
        tracking=True,
    )
    luggage_weight = fields.Float(
        string='Luggage Weight (kg)',
        help='Total luggage weight in kg. Used to determine if cargo vehicle is needed.',
    )

    # ── Cargo Info ───────────────────────────────────────────────
    cargo_description = fields.Char(
        string='Cargo Description',
        help='Description of goods being transported',
    )
    cargo_weight = fields.Float(
        string='Cargo Weight (kg)',
    )
    cargo_volume = fields.Float(
        string='Cargo Volume (m³)',
    )
    cargo_handling = fields.Selection(
        selection=CARGO_HANDLING_TYPES,
        string='Cargo Handling',
        default='normal',
    )
    requires_refrigeration = fields.Boolean(
        string='Requires Refrigeration',
        default=False,
    )

    # ── Scheduling — One-time ────────────────────────────────────
    pickup_datetime = fields.Datetime(
        string='Pickup Date & Time',
        tracking=True,
    )

    # ── Scheduling — Recurring ───────────────────────────────────
    recurrence_pattern = fields.Selection(
        selection=RECURRENCE_PATTERNS,
        string='Recurrence Pattern',
    )
    recurrence_days = fields.Many2many(
        comodel_name='fleet.transport.recurrence.day',
        string='Recurrence Days',
        help='Days of the week for weekly recurrence',
    )
    recurrence_start_date = fields.Date(
        string='Recurrence Start Date',
    )
    recurrence_end_date = fields.Date(
        string='Recurrence End Date',
    )

    # ── Approval ─────────────────────────────────────────────────
    approved_by = fields.Many2one(
        comodel_name='res.users',
        string='Approved By',
        readonly=True,
        tracking=True,
    )
    approved_date = fields.Datetime(
        string='Approved Date',
        readonly=True,
        tracking=True,
    )
    rejected_by = fields.Many2one(
        comodel_name='res.users',
        string='Rejected By',
        readonly=True,
        tracking=True,
    )
    rejected_date = fields.Datetime(
        string='Rejected Date',
        readonly=True,
        tracking=True,
    )
    rejection_reason = fields.Text(
        string='Rejection Reason',
        tracking=True,
    )

    # ── Financials ───────────────────────────────────────────────
    estimated_fare = fields.Monetary(
        string='Estimated Fare',
        compute='_compute_estimated_fare',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    actual_fare = fields.Monetary(
        string='Actual Fare',
        compute='_compute_actual_fare',
        store=True,
        currency_field='currency_id',
        tracking=True,
    )
    fare_difference = fields.Monetary(
        string='Fare Difference',
        compute='_compute_fare_difference',
        store=True,
        currency_field='currency_id',
    )
    surcharge_ids = fields.Many2many(
        comodel_name='fleet.transport.pricing.surcharge',
        string='Surcharges',
        domain="[('application_time', '=', 'pre_trip'), ('active', '=', True)]",
    )
    total_surcharge = fields.Monetary(
        string='Total Surcharge',
        compute='_compute_total_surcharge',
        store=True,
        currency_field='currency_id',
    )

    # ── Cancellation ─────────────────────────────────────────────
    cancellation_reason = fields.Text(
        string='Cancellation Reason',
        tracking=True,
    )
    cancelled_by = fields.Selection(
        selection=CANCELLATION_BY,
        string='Cancelled By',
        tracking=True,
    )
    cancellation_date = fields.Datetime(
        string='Cancellation Date',
        readonly=True,
        tracking=True,
    )

    # ── Status & Notes ───────────────────────────────────────────
    state = fields.Selection(
        selection=REQUEST_STATES,
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )
    notes = fields.Text(
        string='Notes',
        help='Special instructions from customer',
    )

    # ── Relationships ────────────────────────────────────────────
    stop_ids = fields.One2many(
        comodel_name='fleet.transport.request.stop',
        inverse_name='request_id',
        string='Stops',
    )
    allocation_ids = fields.One2many(
        comodel_name='fleet.transport.request.allocation',
        inverse_name='request_id',
        string='Allocations',
    )
    trip_ids = fields.One2many(
        comodel_name='fleet.transport.request.trip',
        inverse_name='request_id',
        string='Trips',
    )

    # ── Calculated Fields ────────────────────────────────────────
    stop_count = fields.Integer(
        string='Stop Count',
        compute='_compute_stop_count',
        store=True,
    )
    total_distance = fields.Float(
        string='Total Distance (km)',
        compute='_compute_total_distance',
        store=True,
    )
    vehicles_required = fields.Integer(
        string='Vehicles Required',
        compute='_compute_vehicles_required',
        store=True,
    )
    allocated_vehicle_count = fields.Integer(
        string='Allocated Vehicles',
        compute='_compute_allocation_stats',
        store=True,
    )
    is_fully_allocated = fields.Boolean(
        string='Fully Allocated',
        compute='_compute_allocation_stats',
        store=True,
    )
    remaining_passengers = fields.Integer(
        string='Remaining Passengers',
        compute='_compute_allocation_stats',
        store=True,
    )
    trip_count = fields.Integer(
        string='Trip Count',
        compute='_compute_trip_stats',
        store=True,
    )
    trips_completed = fields.Integer(
        string='Trips Completed',
        compute='_compute_trip_stats',
        store=True,
    )
    next_trip_date = fields.Date(
        string='Next Trip Date',
        compute='_compute_trip_stats',
        store=True,
    )
    is_recurring = fields.Boolean(
        string='Is Recurring',
        compute='_compute_is_recurring',
        store=True,
    )
    is_overdue = fields.Boolean(
        string='Is Overdue',
        compute='_compute_is_overdue',
        store=True,
    )

    # ── Sequence Generation ──────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                requester_type = vals.get('requester_type', 'individual')
                sequence_map = {
                    'individual': 'fleet.transport.request.individual',
                    'corporate':  'fleet.transport.request.corporate',
                    'internal':   'fleet.transport.request.internal',
                }
                seq_code = sequence_map.get(requester_type, 'fleet.transport.request.individual')
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or _('New')
        return super().create(vals_list)

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('requester_type', 'agreement_id')
    def _check_corporate_agreement(self):
        for record in self:
            if record.requester_type == 'corporate' and not record.agreement_id:
                raise ValidationError(_(
                    'Corporate request %s must have an active agreement.',
                    record.name
                ))

    @api.constrains('request_type', 'pickup_datetime', 'recurrence_start_date')
    def _check_scheduling(self):
        for record in self:
            if record.request_type == 'one_time' and not record.pickup_datetime:
                raise ValidationError(_(
                    'One-time request %s must have a pickup date and time.',
                    record.name
                ))
            if record.request_type == 'recurring' and not record.recurrence_start_date:
                raise ValidationError(_(
                    'Recurring request %s must have a recurrence start date.',
                    record.name
                ))

    @api.constrains('recurrence_start_date', 'recurrence_end_date')
    def _check_recurrence_dates(self):
        for record in self:
            if record.recurrence_start_date and record.recurrence_end_date:
                if record.recurrence_end_date < record.recurrence_start_date:
                    raise ValidationError(_(
                        'Recurrence end date cannot be before start date for request %s.',
                        record.name
                    ))

    @api.constrains('state', 'rejection_reason')
    def _check_rejection_reason(self):
        for record in self:
            if record.state == 'rejected' and not record.rejection_reason:
                raise ValidationError(_(
                    'Rejection reason is mandatory when rejecting request %s.',
                    record.name
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('stop_ids')
    def _compute_stop_count(self):
        for record in self:
            record.stop_count = len(record.stop_ids)

    @api.depends('stop_ids.distance_to_next')
    def _compute_total_distance(self):
        for record in self:
            record.total_distance = sum(record.stop_ids.mapped('distance_to_next'))

    @api.depends('passenger_count', 'allocation_ids', 'vehicle_category_id')
    def _compute_vehicles_required(self):
        for record in self:
            if record.passenger_count and record.vehicle_category_id:
                seats = record.vehicle_category_id.standard_seats or 4
                record.vehicles_required = -(-record.passenger_count // seats)  # ceiling division
            else:
                record.vehicles_required = 1

    @api.depends('allocation_ids', 'allocation_ids.passenger_count', 'passenger_count')
    def _compute_allocation_stats(self):
        for record in self:
            passenger_allocations = record.allocation_ids.filtered(
                lambda a: a.allocation_type == 'passenger'
            )
            allocated_pax = sum(passenger_allocations.mapped('passenger_count'))
            record.allocated_vehicle_count = len(record.allocation_ids)
            record.remaining_passengers = max(0, record.passenger_count - allocated_pax)
            record.is_fully_allocated = record.remaining_passengers == 0 and \
                                         record.allocated_vehicle_count > 0

    @api.depends('trip_ids', 'trip_ids.state', 'trip_ids.scheduled_datetime')
    def _compute_trip_stats(self):
        today = fields.Date.today()
        for record in self:
            record.trip_count = len(record.trip_ids)
            record.trips_completed = len(
                record.trip_ids.filtered(lambda t: t.state == 'completed')
            )
            upcoming = record.trip_ids.filtered(
                lambda t: t.scheduled_datetime and
                          t.scheduled_datetime.date() >= today and
                          t.state not in ('completed', 'cancelled')
            )
            if upcoming:
                record.next_trip_date = min(upcoming.mapped('scheduled_datetime')).date()
            else:
                record.next_trip_date = False

    @api.depends('request_type')
    def _compute_is_recurring(self):
        for record in self:
            record.is_recurring = record.request_type == 'recurring'

    @api.depends('pickup_datetime', 'state')
    def _compute_is_overdue(self):
        now = fields.Datetime.now()
        for record in self:
            record.is_overdue = bool(
                record.pickup_datetime and
                record.pickup_datetime < now and
                record.state not in ('in_progress', 'completed', 'cancelled', 'rejected')
            )

    @api.depends('surcharge_ids', 'surcharge_ids.charge_type',
                 'surcharge_ids.amount', 'surcharge_ids.percentage', 'estimated_fare')
    def _compute_total_surcharge(self):
        for record in self:
            total = 0.0
            for surcharge in record.surcharge_ids:
                total += surcharge.compute_surcharge_amount(record.estimated_fare)
            record.total_surcharge = total

    @api.depends(
        'total_distance', 'vehicle_category_id', 'allocation_ids',
        'agreement_id', 'agreement_id.pricing_type',
        'agreement_id.fixed_rate_per_km', 'agreement_id.discount_percentage',
    )
    def _compute_estimated_fare(self):
        """
        Estimated fare = (fare_per_km × total_distance) + pre_trip surcharges

        fare_per_km resolution:
        1. agreement_id set → use agreement.get_fare_for_request(base_fare_per_km)
           - Fixed      → agreement.fixed_rate_per_km
           - Discounted → base_fare × (1 - discount%)
           - Standard   → base_fare as-is
        2. No agreement → use vehicle.effective_fare_per_km directly
           (vehicle override → model → category hierarchy)
        """
        FuelPriceModel = self.env['fleet.transport.fuel.price']
        for record in self:
            fare = 0.0
            if not record.total_distance:
                record.estimated_fare = 0.0
                continue

            # ── Step 1: Resolve base fare per km from vehicle/model/category ──
            allocation = record.allocation_ids.filtered(
                lambda a: a.allocation_type == 'passenger'
            )[:1] or record.allocation_ids[:1]

            base_fare_per_km = 0.0
            if allocation and allocation.vehicle_id:
                vehicle = allocation.vehicle_id
                if vehicle.use_vehicle_fare and vehicle.fare_per_km:
                    # Vehicle level override
                    base_fare_per_km = vehicle.fare_per_km
                elif vehicle.model_id and vehicle.model_id.standard_mileage:
                    # Model/category computed fare
                    fuel_price_rec = FuelPriceModel.get_current_price(
                        fuel_type=vehicle.fuel_type,
                        company_id=record.company_id.id,
                    )
                    fuel_price = fuel_price_rec.price_per_litre if fuel_price_rec else 0.0
                    base_fare_per_km = vehicle.model_id.get_base_fare_per_km(fuel_price)
            elif record.vehicle_category_id:
                # No allocation yet — use category defaults as estimate
                category = record.vehicle_category_id
                base_fare_per_km = (
                    category.driver_net_per_km +
                    category.company_profit_per_km
                )

            # ── Step 2: Apply agreement pricing if agreement exists ──
            if record.agreement_id:
                fare_per_km = record.agreement_id.get_fare_for_request(base_fare_per_km)
            else:
                fare_per_km = base_fare_per_km

            fare = fare_per_km * record.total_distance
            record.estimated_fare = fare + record.total_surcharge

    @api.depends('trip_ids.actual_fare', 'trip_ids.state')
    def _compute_actual_fare(self):
        for record in self:
            completed_trips = record.trip_ids.filtered(lambda t: t.state == 'completed')
            record.actual_fare = sum(completed_trips.mapped('actual_fare'))

    @api.depends('actual_fare', 'estimated_fare')
    def _compute_fare_difference(self):
        for record in self:
            record.fare_difference = record.actual_fare - record.estimated_fare

    # ── Occurrence Dates ─────────────────────────────────────────
    def _get_occurrence_dates(self):
        """
        Returns a list of dates for trip generation based on request type
        and recurrence pattern.

        One-time  → [pickup_datetime.date()]
        Recurring → list of dates from recurrence_start_date to
                    recurrence_end_date matching recurrence_pattern
                    and recurrence_days

        Recurrence examples:
            Daily:   every day from start to end
            Weekly:  specific days e.g. Mon/Wed/Fri from start to end
            Monthly: same day of month from start to end
        """
        self.ensure_one()
        from datetime import timedelta, date
        from dateutil.relativedelta import relativedelta

        if self.request_type == 'one_time':
            if self.pickup_datetime:
                return [self.pickup_datetime.date()]
            return []

        # Recurring
        if not self.recurrence_start_date or not self.recurrence_end_date:
            return []

        occurrence_dates = []
        current = self.recurrence_start_date
        end = self.recurrence_end_date

        if self.recurrence_pattern == 'daily':
            while current <= end:
                occurrence_dates.append(current)
                current += timedelta(days=1)

        elif self.recurrence_pattern == 'weekly':
            # recurrence_days stores day_of_week integers (0=Mon ... 6=Sun)
            selected_days = set(
                self.recurrence_days.mapped('day_of_week')
            ) if self.recurrence_days else set()
            while current <= end:
                if current.weekday() in selected_days:
                    occurrence_dates.append(current)
                current += timedelta(days=1)

        elif self.recurrence_pattern == 'monthly':
            # Same day of month each month
            while current <= end:
                occurrence_dates.append(current)
                current += relativedelta(months=1)

        return occurrence_dates

    # ── State Actions ────────────────────────────────────────────
    def action_submit(self):
        for record in self:
            # ── Credit check at submission ──
            if record.agreement_id:
                record.agreement_id.check_credit_for_request(record.estimated_fare)

        self.write({'state': 'pending_approval'})
        # Notify all fleet managers via activity
        manager_group = self.env.ref('fleet_transport.group_fleet_manager', raise_if_not_found=False)
        if manager_group:
            for manager in manager_group.users:
                self.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=manager.id,
                    note=_('Transport request %s requires your approval.', self.name)
                )

    def action_approve(self):
        self.write({
            'state': 'confirmed',
            'approved_by': self.env.user.id,
            'approved_date': fields.Datetime.now(),
        })

    def action_reject(self):
        for record in self:
            if not record.rejection_reason:
                raise UserError(_('Please provide a rejection reason before rejecting.'))
        self.write({
            'state': 'rejected',
            'rejected_by': self.env.user.id,
            'rejected_date': fields.Datetime.now(),
        })

    def action_assign_driver(self):
        self.write({'state': 'driver_assigned'})

    def action_start(self):
        self.write({'state': 'in_progress'})

    def action_complete(self):
        self.write({'state': 'completed'})

    def action_cancel(self):
        for record in self:
            if not record.cancellation_reason:
                raise UserError(_('Please provide a cancellation reason before cancelling.'))
        self.write({
            'state': 'cancelled',
            'cancellation_date': fields.Datetime.now(),
        })

    def action_reset_draft(self):
        self.write({'state': 'draft'})