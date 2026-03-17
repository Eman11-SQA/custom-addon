# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

# Fields to auto-copy from vehicle model to vehicle
# Extends base MODEL_FIELDS_TO_VEHICLE in fleet_vehicle.py
TRANSPORT_MODEL_FIELDS_TO_VEHICLE = {
    'is_cargo_capable':       'is_cargo_capable',
    'cargo_capacity_weight':  'cargo_capacity_weight',
    'cargo_capacity_volume':  'cargo_capacity_volume',
    'has_refrigeration':      'has_refrigeration',
    'has_hazmat_clearance':   'has_hazmat_clearance',
}


class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'

    # ── Ownership ─────────────────────────────────────────────────
    ownership_ids = fields.One2many(
        comodel_name='fleet.vehicle.ownership',
        inverse_name='vehicle_id',
        string='Ownership History',
    )
    current_ownership_id = fields.Many2one(
        comodel_name='fleet.vehicle.ownership',
        string='Current Ownership',
        compute='_compute_current_ownership',
        store=True,
        help='Active ownership period (no end date)',
    )
    current_owner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Current Owner',
        compute='_compute_current_ownership',
        store=True,
        help='Owner from current ownership period',
    )
    ownership_type = fields.Selection(
        selection=[
            ('company', 'Company Owned'),
            ('driver', 'Driver Owned'),
            ('leased', 'Leased'),
        ],
        string='Ownership Type',
        compute='_compute_current_ownership',
        store=True,
        help='Ownership type from current ownership period',
    )

    # ── Cargo Capability ──────────────────────────────────────────
    is_cargo_capable = fields.Boolean(
        string='Cargo Capable',
        compute='_compute_cargo_from_model',
        store=True,
        readonly=False,
        tracking=True,
        help='Whether this vehicle can carry cargo. '
             'Copied from model, can be overridden per vehicle.',
    )
    cargo_capacity_weight = fields.Float(
        string='Cargo Capacity (kg)',
        compute='_compute_cargo_from_model',
        store=True,
        readonly=False,
        digits=(10, 2),
        tracking=True,
        help='Maximum cargo weight in kg. '
             'Copied from model, can be overridden per vehicle.',
    )
    cargo_capacity_volume = fields.Float(
        string='Cargo Volume (m³)',
        compute='_compute_cargo_from_model',
        store=True,
        readonly=False,
        digits=(10, 3),
        tracking=True,
        help='Maximum cargo volume in m³. '
             'Copied from model, can be overridden per vehicle.',
    )
    has_refrigeration = fields.Boolean(
        string='Has Refrigeration',
        compute='_compute_cargo_from_model',
        store=True,
        readonly=False,
        tracking=True,
    )
    has_hazmat_clearance = fields.Boolean(
        string='Hazmat Clearance',
        compute='_compute_cargo_from_model',
        store=True,
        readonly=False,
        tracking=True,
    )

    # ── Transport Pricing ─────────────────────────────────────────
    fare_per_km = fields.Float(
        string='Fare per KM Override',
        digits=(10, 4),
        tracking=True,
        help='Vehicle level fare per km override. '
             'If set, used instead of model/category computed fare. '
             'Leave 0 to use model/category fare.',
    )
    use_vehicle_fare = fields.Boolean(
        string='Use Vehicle Fare Override',
        default=False,
        tracking=True,
        help='If True, fare_per_km on this vehicle is used instead of '
             'the fare computed from model/category pricing.',
    )
    effective_fare_per_km = fields.Float(
        string='Effective Fare per KM',
        compute='_compute_effective_fare_per_km',
        digits=(10, 4),
        help='Resolved fare per km: vehicle override → model → category.',
    )
    fare_source = fields.Char(
        string='Fare Source',
        compute='_compute_effective_fare_per_km',
        help='Indicates where the effective fare per km comes from.',
    )

    # ── Availability ──────────────────────────────────────────────
    is_available = fields.Boolean(
        string='Available',
        compute='_compute_availability',
        store=True,
        help='True if no active (confirmed/in_progress) trip is assigned '
             'and vehicle state is not in maintenance.',
    )
    current_trip_id = fields.Many2one(
        comodel_name='fleet.transport.request.trip',
        string='Current Trip',
        compute='_compute_availability',
        store=True,
        help='Active trip currently assigned to this vehicle, if any.',
    )
    next_available_datetime = fields.Datetime(
        string='Next Available',
        compute='_compute_availability',
        store=True,
        help='Scheduled departure of current trip, indicating when vehicle '
             'will be free.',
    )

    # ── Transport Stats ───────────────────────────────────────────
    transport_trip_count = fields.Integer(
        string='Total Trips',
        compute='_compute_transport_stats',
        help='Total completed transport trips for this vehicle '
             'across all ownership periods.',
    )
    total_transport_distance = fields.Float(
        string='Total Transport Distance (km)',
        compute='_compute_transport_stats',
        digits=(10, 2),
        help='Total km covered in completed transport trips '
             'across all ownership periods.',
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('is_cargo_capable', 'cargo_capacity_weight')
    def _check_cargo_capacity(self):
        for record in self:
            if record.is_cargo_capable and record.cargo_capacity_weight <= 0:
                raise ValidationError(_(
                    'Cargo capacity weight must be greater than 0 '
                    'when vehicle is cargo capable. Vehicle: %s',
                    record.name,
                ))

    @api.constrains('has_refrigeration', 'has_hazmat_clearance', 'is_cargo_capable')
    def _check_cargo_features(self):
        for record in self:
            if (record.has_refrigeration or record.has_hazmat_clearance) \
                    and not record.is_cargo_capable:
                raise ValidationError(_(
                    'Refrigeration and Hazmat Clearance require the vehicle '
                    'to be cargo capable first. Vehicle: %s',
                    record.name,
                ))

    @api.constrains('use_vehicle_fare', 'fare_per_km')
    def _check_vehicle_fare(self):
        for record in self:
            if record.use_vehicle_fare and record.fare_per_km <= 0:
                raise ValidationError(_(
                    'Fare per km must be greater than 0 when vehicle fare '
                    'override is enabled. Vehicle: %s',
                    record.name,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('ownership_ids', 'ownership_ids.is_current',
                 'ownership_ids.owner_id', 'ownership_ids.ownership_type')
    def _compute_current_ownership(self):
        for vehicle in self:
            current = vehicle.ownership_ids.filtered('is_current')
            current = current[:1]  # Take first if multiple (shouldn't happen)
            vehicle.current_ownership_id = current
            vehicle.current_owner_id = current.owner_id
            vehicle.ownership_type = current.ownership_type or False

    @api.depends('model_id')
    def _compute_cargo_from_model(self):
        """Copy cargo specs from model when model is set."""
        for vehicle in self:
            if vehicle.model_id:
                for model_field, vehicle_field in TRANSPORT_MODEL_FIELDS_TO_VEHICLE.items():
                    model_val = vehicle.model_id[model_field]
                    if model_val:
                        vehicle[vehicle_field] = model_val

    @api.depends(
        'use_vehicle_fare', 'fare_per_km',
        'model_id.effective_driver_net_per_km',
        'model_id.effective_company_profit_per_km',
        'model_id.standard_mileage',
    )
    def _compute_effective_fare_per_km(self):
        """
        Resolves fare per km using three level hierarchy:
        Vehicle override → Model computed → Category computed
        """
        FuelPrice = self.env['fleet.transport.fuel.price']
        for vehicle in self:
            if vehicle.use_vehicle_fare and vehicle.fare_per_km:
                # Level 1 — Vehicle override
                vehicle.effective_fare_per_km = vehicle.fare_per_km
                vehicle.fare_source = _('Vehicle Override')
            elif vehicle.model_id and vehicle.model_id.standard_mileage:
                # Level 2 / 3 — Model or category computed fare
                fuel_price_rec = FuelPrice.get_current_price(
                    fuel_type=vehicle.fuel_type,
                    company_id=vehicle.company_id.id,
                )
                fuel_price = fuel_price_rec.price_per_litre if fuel_price_rec else 0.0
                computed_fare = vehicle.model_id.get_base_fare_per_km(fuel_price)
                vehicle.effective_fare_per_km = computed_fare
                vehicle.fare_source = vehicle.model_id.pricing_source
            else:
                vehicle.effective_fare_per_km = 0.0
                vehicle.fare_source = _('Not configured')

    @api.depends(
        'log_contracts.state',
        'log_contracts.expiration_date',
    )
    def _compute_availability(self):
        """
        Vehicle is available if:
        1. No active trip (confirmed or in_progress)
        2. Not in maintenance (checked via fleet state)
        """
        TripModel = self.env['fleet.transport.request.trip']
        for vehicle in self:
            active_trip = TripModel.search([
                ('vehicle_id', '=', vehicle.id),
                ('state', 'in', ('confirmed', 'in_progress')),
                ('is_latest', '=', True),
            ], order='scheduled_datetime asc', limit=1)

            if active_trip:
                vehicle.is_available = False
                vehicle.current_trip_id = active_trip
                vehicle.next_available_datetime = active_trip.scheduled_datetime
            else:
                vehicle.is_available = True
                vehicle.current_trip_id = False
                vehicle.next_available_datetime = False

    def _compute_transport_stats(self):
        TripModel = self.env['fleet.transport.request.trip']
        trip_data = TripModel._read_group(
            domain=[
                ('vehicle_id', 'in', self.ids),
                ('state', '=', 'completed'),
                ('is_latest', '=', True),
            ],
            groupby=['vehicle_id'],
            aggregates=['__count', 'actual_distance:sum'],
        )
        stats = {
            vehicle.id: (count, distance)
            for vehicle, count, distance in trip_data
        }
        for vehicle in self:
            count, distance = stats.get(vehicle.id, (0, 0.0))
            vehicle.transport_trip_count = count
            vehicle.total_transport_distance = distance or 0.0

    # ── Actions ──────────────────────────────────────────────────
    def action_view_transport_trips(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Transport Trips - %s', self.name),
            'view_mode': 'list,form',
            'res_model': 'fleet.transport.request.trip',
            'domain': [
                ('vehicle_id', '=', self.id),
                ('is_latest', '=', True),
            ],
            'context': {'default_vehicle_id': self.id},
        }

    def action_view_ownership_history(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Ownership History - %s', self.name),
            'view_mode': 'list,form',
            'res_model': 'fleet.vehicle.ownership',
            'domain': [('vehicle_id', '=', self.id)],
            'context': {'default_vehicle_id': self.id},
        }

    # ── Helper Methods ───────────────────────────────────────────
    def get_effective_driver_net_per_km(self):
        """
        Returns resolved driver net per km using three level hierarchy:
        Vehicle agreement → Model → Category

        Note: For transport trips, driver payout is determined
        by fleet.transport.driver.agreement. This helper is used
        for fare calculation only.
        """
        self.ensure_one()
        if self.model_id:
            return self.model_id.effective_driver_net_per_km
        return 0.0

    def get_effective_company_profit_per_km(self):
        """
        Returns resolved company profit per km using three level hierarchy:
        Vehicle override → Model → Category
        """
        self.ensure_one()
        if self.model_id:
            return self.model_id.effective_company_profit_per_km
        return 0.0