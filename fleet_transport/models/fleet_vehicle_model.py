# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

# Fuel types that consume litres (non-electric)
LIQUID_FUEL_TYPES = [
    'diesel', 'gasoline', 'full_hybrid',
    'plug_in_hybrid_diesel', 'plug_in_hybrid_gasoline',
    'cng', 'lpg', 'hydrogen',
]


class FleetVehicleModelCategory(models.Model):
    _inherit = 'fleet.vehicle.model.category'

    # ── Category Type ─────────────────────────────────────────────
    category_type = fields.Selection(
        selection=[
            ('passenger', 'Passenger'),
            ('cargo', 'Cargo'),
            ('both', 'Passenger & Cargo'),
        ],
        string='Category Type',
        default='passenger',
        required=True,
        help='Defines what kind of transport this vehicle category supports. '
             'Used to validate allocation type on transport requests.',
    )

    # ── Default Seating ───────────────────────────────────────────
    standard_seats = fields.Integer(
        string='Standard Seats',
        help='Default seating capacity for this category. '
             'Copied to vehicle model on creation.',
    )

    # ── Transport Pricing Defaults ────────────────────────────────
    driver_net_per_km = fields.Float(
        string='Driver Net per KM',
        digits=(10, 4),
        help='Default driver earning per km for all models in this category. '
             'Can be overridden at model or vehicle level.',
    )
    company_profit_per_km = fields.Float(
        string='Company Profit per KM',
        digits=(10, 4),
        help='Default company margin per km for all models in this category. '
             'Can be overridden at model or vehicle level.',
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('driver_net_per_km', 'company_profit_per_km')
    def _check_pricing_positive(self):
        for record in self:
            if record.driver_net_per_km < 0:
                raise ValidationError(_(
                    'Driver net per km cannot be negative. Category: %s',
                    record.name,
                ))
            if record.company_profit_per_km < 0:
                raise ValidationError(_(
                    'Company profit per km cannot be negative. Category: %s',
                    record.name,
                ))


class FleetVehicleModel(models.Model):
    _inherit = 'fleet.vehicle.model'

    # ── Fuel Efficiency ───────────────────────────────────────────
    standard_mileage = fields.Float(
        string='Standard Mileage',
        digits=(10, 2),
        tracking=True,
        help='Manufacturer stated fuel efficiency. '
             'Used in fare calculation: fuel_cost_per_km = fuel_price ÷ standard_mileage.',
    )
    mileage_unit = fields.Selection(
        selection=[
            ('km_per_litre', 'km/l'),
            ('km_per_kwh', 'km/kWh'),
        ],
        string='Mileage Unit',
        compute='_compute_mileage_unit',
        store=True,
        readonly=False,
        help='Auto set based on fuel type. '
             'Electric → km/kWh. All others → km/l.',
    )

    # ── Cargo Specs ───────────────────────────────────────────────
    is_cargo_capable = fields.Boolean(
        string='Cargo Capable',
        default=False,
        tracking=True,
        help='Whether this model can carry cargo. '
             'Enables cargo capacity fields.',
    )
    cargo_capacity_weight = fields.Float(
        string='Cargo Capacity (kg)',
        digits=(10, 2),
        tracking=True,
        help='Maximum cargo weight this model can carry in kg.',
    )
    cargo_capacity_volume = fields.Float(
        string='Cargo Volume (m³)',
        digits=(10, 3),
        tracking=True,
        help='Maximum cargo volume this model can carry in m³.',
    )
    has_refrigeration = fields.Boolean(
        string='Has Refrigeration',
        default=False,
        tracking=True,
        help='Whether this model has a refrigeration unit for cold cargo.',
    )
    has_hazmat_clearance = fields.Boolean(
        string='Hazmat Clearance',
        default=False,
        tracking=True,
        help='Whether this model is certified to carry hazardous materials.',
    )

    # ── Transport Pricing Overrides ───────────────────────────────
    driver_net_per_km = fields.Float(
        string='Driver Net per KM',
        digits=(10, 4),
        tracking=True,
        help='Model level override for driver earning per km. '
             'If set, takes priority over category level value. '
             'Leave 0 to use category default.',
    )
    company_profit_per_km = fields.Float(
        string='Company Profit per KM',
        digits=(10, 4),
        tracking=True,
        help='Model level override for company margin per km. '
             'If set, takes priority over category level value. '
             'Leave 0 to use category default.',
    )

    # ── Effective Pricing (computed, for display) ─────────────────
    effective_driver_net_per_km = fields.Float(
        string='Effective Driver Net per KM',
        compute='_compute_effective_pricing',
        digits=(10, 4),
        help='Resolved driver net per km considering model → category hierarchy.',
    )
    effective_company_profit_per_km = fields.Float(
        string='Effective Company Profit per KM',
        compute='_compute_effective_pricing',
        digits=(10, 4),
        help='Resolved company profit per km considering model → category hierarchy.',
    )
    pricing_source = fields.Char(
        string='Pricing Source',
        compute='_compute_effective_pricing',
        help='Indicates whether pricing comes from model or category level.',
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('standard_mileage')
    def _check_standard_mileage(self):
        for record in self:
            if record.standard_mileage < 0:
                raise ValidationError(_(
                    'Standard mileage cannot be negative. Model: %s',
                    record.name,
                ))

    @api.constrains('is_cargo_capable', 'cargo_capacity_weight')
    def _check_cargo_capacity(self):
        for record in self:
            if record.is_cargo_capable and record.cargo_capacity_weight <= 0:
                raise ValidationError(_(
                    'Cargo capacity weight must be greater than 0 '
                    'when model is cargo capable. Model: %s',
                    record.name,
                ))

    @api.constrains('has_refrigeration', 'has_hazmat_clearance', 'is_cargo_capable')
    def _check_cargo_features_require_cargo_capable(self):
        for record in self:
            if (record.has_refrigeration or record.has_hazmat_clearance) \
                    and not record.is_cargo_capable:
                raise ValidationError(_(
                    'Refrigeration and Hazmat Clearance require the model '
                    'to be cargo capable first. Model: %s',
                    record.name,
                ))

    @api.constrains('driver_net_per_km', 'company_profit_per_km')
    def _check_pricing_positive(self):
        for record in self:
            if record.driver_net_per_km < 0:
                raise ValidationError(_(
                    'Driver net per km cannot be negative. Model: %s',
                    record.name,
                ))
            if record.company_profit_per_km < 0:
                raise ValidationError(_(
                    'Company profit per km cannot be negative. Model: %s',
                    record.name,
                ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('default_fuel_type')
    def _compute_mileage_unit(self):
        for record in self:
            if record.default_fuel_type == 'electric':
                record.mileage_unit = 'km_per_kwh'
            else:
                record.mileage_unit = 'km_per_litre'

    @api.depends(
        'driver_net_per_km',
        'company_profit_per_km',
        'category_id.driver_net_per_km',
        'category_id.company_profit_per_km',
    )
    def _compute_effective_pricing(self):
        for record in self:
            if record.driver_net_per_km or record.company_profit_per_km:
                # Model level override
                record.effective_driver_net_per_km = record.driver_net_per_km
                record.effective_company_profit_per_km = record.company_profit_per_km
                record.pricing_source = _('Model: %s', record.display_name)
            elif record.category_id:
                # Fall back to category
                record.effective_driver_net_per_km = record.category_id.driver_net_per_km
                record.effective_company_profit_per_km = record.category_id.company_profit_per_km
                record.pricing_source = _('Category: %s', record.category_id.name)
            else:
                record.effective_driver_net_per_km = 0.0
                record.effective_company_profit_per_km = 0.0
                record.pricing_source = _('Not configured')

    # ── Helper Methods ───────────────────────────────────────────
    def get_fuel_cost_per_km(self, fuel_price):
        """
        Computes fuel cost per km for this model.

        Formula:
            fuel_cost_per_km = fuel_price ÷ standard_mileage

        Usage:
            model = env['fleet.vehicle.model'].browse(model_id)
            fuel_cost = model.get_fuel_cost_per_km(fuel_price=280.0)
            # e.g. 280 ÷ 14 = 20 PKR/km
        """
        self.ensure_one()
        if not self.standard_mileage:
            return 0.0
        return fuel_price / self.standard_mileage

    def get_base_fare_per_km(self, fuel_price):
        """
        Computes full base fare per km for this model.

        Formula:
            fare_per_km = fuel_cost_per_km
                        + effective_driver_net_per_km
                        + effective_company_profit_per_km

        Usage:
            fare = model.get_base_fare_per_km(fuel_price=280.0)
            # e.g. 20 + 9 + 6 = 35 PKR/km
        """
        self.ensure_one()
        fuel_cost_per_km = self.get_fuel_cost_per_km(fuel_price)
        return (
            fuel_cost_per_km
            + self.effective_driver_net_per_km
            + self.effective_company_profit_per_km
        )