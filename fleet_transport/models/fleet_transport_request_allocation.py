# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


ALLOCATION_TYPES = [
    ('passenger', 'Passenger'),
    ('cargo', 'Cargo'),
]

ALLOCATION_STATES = [
    ('active', 'Active'),
    ('superseded', 'Superseded'),
]

# Allowed allocation types per request service type
SERVICE_ALLOCATION_MAP = {
    'passenger':         ['passenger'],
    'passenger_luggage': ['passenger', 'cargo'],
    'cargo':             ['cargo'],
    'mixed':             ['passenger', 'cargo'],
}


class FleetTransportRequestAllocation(models.Model):
    _name = 'fleet.transport.request.allocation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Fleet Transport Request Allocation'
    _order = 'request_id, version desc'

    # ── Core Fields ──────────────────────────────────────────────
    request_id = fields.Many2one(
        comodel_name='fleet.transport.request',
        string='Transport Request',
        required=True,
        ondelete='cascade',
        tracking=True,
    )
    version = fields.Integer(
        string='Version',
        default=1,
        readonly=True,
        help='Auto incremented version number per allocation type e.g. V1, V2, V3',
    )
    allocation_type = fields.Selection(
        selection=ALLOCATION_TYPES,
        string='Allocation Type',
        required=True,
        default='passenger',
        tracking=True,
    )

    # ── Vehicle & Driver ─────────────────────────────────────────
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
    vehicle_sequence = fields.Integer(
        string='Vehicle No.',
        default=1,
        help='Vehicle number within this allocation e.g. 1, 2, 3. '
             'Used to generate trip name suffix V1, V2, V3.',
    )

    # ── Passenger Info ───────────────────────────────────────────
    passenger_count = fields.Integer(
        string='Passenger Count',
        default=0,
        help='Applicable for Passenger allocation type only',
    )

    # ── Cargo Info ───────────────────────────────────────────────
    cargo_weight = fields.Float(
        string='Cargo Weight (kg)',
        default=0.0,
        help='Applicable for Cargo allocation type only',
    )
    cargo_volume = fields.Float(
        string='Cargo Volume (m³)',
        default=0.0,
        help='Applicable for Cargo allocation type only',
    )

    # ── Effectivity ──────────────────────────────────────────────
    effective_from = fields.Date(
        string='Effective From',
        required=True,
        tracking=True,
        help='Trips from this date onwards will use this allocation',
    )
    effective_to = fields.Date(
        string='Effective To',
        compute='_compute_effective_to',
        store=True,
        help='Auto computed as one day before the next allocation of same type starts. '
             'If no next allocation exists, uses the request recurrence end date.',
    )

    # ── Audit ────────────────────────────────────────────────────
    allocated_by = fields.Many2one(
        comodel_name='res.users',
        string='Allocated By',
        readonly=True,
        default=lambda self: self.env.user,
        tracking=True,
    )
    allocated_date = fields.Datetime(
        string='Allocated Date',
        readonly=True,
        default=fields.Datetime.now,
    )
    reason = fields.Text(
        string='Reason',
        help='Reason for creating this allocation version '
             'e.g. Driver sick, Vehicle in maintenance, Extra passengers',
    )

    # ── Status ───────────────────────────────────────────────────
    state = fields.Selection(
        selection=ALLOCATION_STATES,
        string='Status',
        default='active',
        tracking=True,
        copy=False,
    )

    # ── Computed / Related ───────────────────────────────────────
    vehicle_seats = fields.Integer(
        string='Vehicle Seats',
        related='vehicle_id.seats',
        store=True,
    )
    vehicle_cargo_capacity = fields.Float(
        string='Vehicle Cargo Capacity (kg)',
        related='vehicle_id.cargo_capacity_weight',
        store=True,
    )
    is_overloaded = fields.Boolean(
        string='Is Overloaded',
        compute='_compute_is_overloaded',
        store=True,
        help='True if passenger count exceeds vehicle seats '
             'or cargo weight exceeds vehicle capacity',
    )

    # ── Onchange Helpers ──────────────────────────────────────────
    @api.onchange('vehicle_id')
    def _onchange_vehicle_id_set_driver(self):
        """
        When a vehicle is selected, auto-fill the driver from the vehicle's
        current driver (fleet.vehicle.driver_id). User can still override.
        """
        for record in self:
            if record.vehicle_id and record.vehicle_id.driver_id:
                record.driver_id = record.vehicle_id.driver_id

    # ── ORM: ensure driver is updated when vehicle changes ─────────
    def write(self, vals):
        """When vehicle_id is updated, set driver_id from the new vehicle if not explicitly given."""
        if 'vehicle_id' in vals and 'driver_id' not in vals:
            vehicle = self.env['fleet.vehicle'].browse(vals['vehicle_id'])
            if vehicle and vehicle.driver_id:
                vals = dict(vals, driver_id=vehicle.driver_id.id)
        return super().write(vals)

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('allocation_type', 'request_id')
    def _check_allocation_type_vs_service_type(self):
        """Allocation type must be compatible with request service type."""
        for record in self:
            service_type = record.request_id.service_type
            allowed = SERVICE_ALLOCATION_MAP.get(service_type, [])
            if record.allocation_type not in allowed:
                raise ValidationError(_(
                    'Allocation type "%s" is not allowed for a "%s" service request.\n'
                    'Request: %s',
                    dict(ALLOCATION_TYPES)[record.allocation_type],
                    service_type,
                    record.request_id.name,
                ))

    @api.constrains('allocation_type', 'passenger_count', 'cargo_weight')
    def _check_allocation_values(self):
        """Ensure correct values are set per allocation type."""
        for record in self:
            if record.allocation_type == 'passenger' and record.passenger_count <= 0:
                raise ValidationError(_(
                    'Passenger allocation for request %s must have at least 1 passenger.',
                    record.request_id.name,
                ))
            if record.allocation_type == 'cargo' and record.cargo_weight <= 0:
                raise ValidationError(_(
                    'Cargo allocation for request %s must have cargo weight greater than 0.',
                    record.request_id.name,
                ))

    @api.constrains('allocation_type', 'vehicle_id')
    def _check_cargo_vehicle_capability(self):
        """Cargo allocation must use a cargo capable vehicle."""
        for record in self:
            if record.allocation_type == 'cargo' and not record.vehicle_id.is_cargo_capable:
                raise ValidationError(_(
                    'Vehicle %s is not cargo capable. '
                    'Please select a cargo capable vehicle.',
                    record.vehicle_id.name,
                ))

    @api.constrains('request_id', 'allocation_type', 'passenger_count')
    def _check_passenger_allocations_not_exceeding_request(self):
        """
        Total passengers in passenger allocations must not exceed the request's
        passenger count. E.g. if request needs 1 passenger, do not allow a second
        allocation when one vehicle already covers that need.
        """
        for record in self:
            if record.allocation_type != 'passenger':
                continue
            request = record.request_id
            same_request_passenger = self.search([
                ('request_id', '=', request.id),
                ('allocation_type', '=', 'passenger'),
            ])
            total_allocated = sum(same_request_passenger.mapped('passenger_count'))
            if total_allocated > request.passenger_count:
                raise ValidationError(_(
                    'Total passengers in allocations (%s) cannot exceed the request '
                    'passenger count (%s) for request %s. One vehicle is enough for %s passenger(s).',
                    total_allocated,
                    request.passenger_count,
                    request.name,
                    request.passenger_count,
                ))

    @api.constrains('allocated_by', 'request_id', 'version')
    def _check_first_allocation_by_approver(self):
        """First allocation (V1) must be created by the approving manager."""
        for record in self:
            if record.version == 1 \
                    and record.request_id.approved_by \
                    and record.allocated_by != record.request_id.approved_by:
                raise ValidationError(_(
                    'Only the approving manager (%s) can create '
                    'the initial allocation for request %s.',
                    record.request_id.approved_by.name,
                    record.request_id.name,
                ))

    @api.constrains('effective_from', 'request_id', 'allocation_type')
    def _check_effective_from_unique(self):
        """No two allocations of the same type can share the same effective_from."""
        for record in self:
            duplicate = self.search([
                ('request_id', '=', record.request_id.id),
                ('allocation_type', '=', record.allocation_type),
                ('effective_from', '=', record.effective_from),
                ('id', '!=', record.id),
            ])
            if duplicate:
                raise ValidationError(_(
                    'A %s allocation for request %s already exists '
                    'effective from %s.',
                    dict(ALLOCATION_TYPES)[record.allocation_type],
                    record.request_id.name,
                    record.effective_from,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends(
        'request_id.allocation_ids.effective_from',
        'allocation_type',
        'effective_from',
    )
    def _compute_effective_to(self):
        """
        Effective to = day before next allocation of same type starts.
        If no next allocation → uses request recurrence end date.
        """
        for record in self:
            next_alloc = self.search([
                ('request_id', '=', record.request_id.id),
                ('allocation_type', '=', record.allocation_type),
                ('effective_from', '>', record.effective_from),
            ], order='effective_from asc', limit=1)

            if next_alloc:
                record.effective_to = next_alloc.effective_from - timedelta(days=1)
            else:
                record.effective_to = record.request_id.recurrence_end_date or False

    @api.depends(
        'allocation_type',
        'passenger_count', 'vehicle_id.seats',
        'cargo_weight', 'vehicle_id.cargo_capacity_weight',
    )
    def _compute_is_overloaded(self):
        for record in self:
            if record.allocation_type == 'passenger':
                seats = record.vehicle_id.seats or 0
                record.is_overloaded = seats > 0 and record.passenger_count > seats
            elif record.allocation_type == 'cargo':
                capacity = record.vehicle_id.cargo_capacity_weight or 0
                record.is_overloaded = capacity > 0 and record.cargo_weight > capacity
            else:
                record.is_overloaded = False

    # ── ORM Overrides ────────────────────────────────────────────
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # When vehicle is set but driver is not, set driver from vehicle
            if vals.get('vehicle_id') and not vals.get('driver_id'):
                vehicle = self.env['fleet.vehicle'].browse(vals['vehicle_id'])
                if vehicle.driver_id:
                    vals['driver_id'] = vehicle.driver_id.id

            request_id = vals.get('request_id')
            allocation_type = vals.get('allocation_type', 'passenger')

            if request_id:
                # Auto increment version per allocation type
                last = self.search([
                    ('request_id', '=', request_id),
                    ('allocation_type', '=', allocation_type),
                ], order='version desc', limit=1)

                vals['version'] = (last.version + 1) if last else 1

                # Supersede previous active allocation of same type
                if last and last.state == 'active':
                    last.write({'state': 'superseded'})

        return super().create(vals_list)

    # ── Actions ───────────────────────────────────────────────────
    def action_open_form(self):
        """Open allocation in main window (full form with chatter), not in a dialog."""
        self.ensure_one()
        return {
            'name': self.display_name,
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ── Helper Methods ───────────────────────────────────────────
    @api.model
    def get_allocation_for_date(self, request_id, trip_date, allocation_type='passenger'):
        """
        Returns the correct allocation for a given trip date.
        Used by trip generation logic.

        Example:
            allocation = self.env['fleet.transport.request.allocation']\\
                .get_allocation_for_date(
                    request_id=request.id,
                    trip_date=date(2026, 3, 20),
                    allocation_type='passenger',
                )
            driver = allocation.driver_id
            vehicle = allocation.vehicle_id
        """
        return self.search([
            ('request_id', '=', request_id),
            ('allocation_type', '=', allocation_type),
            ('effective_from', '<=', trip_date),
            '|',
            ('effective_to', '>=', trip_date),
            ('effective_to', '=', False),
        ], order='version desc', limit=1)