from odoo import models, fields, api
from odoo.exceptions import ValidationError
import requests

class FleetVehicle(models.Model):
    _inherit = 'fleet.vehicle'
    luggage_required = fields.Boolean(string="Luggage Required?")

    category = fields.Selection([
        ('basic', 'Basic'),
        ('premium', 'Premium'),
        ('luxury', 'Luxury'),
    ], string='Category', default='basic')
    
    luggage_weight = fields.Float(string="Luggage Weight (kg)", default=0.0)  # NEW
    luggage_capacity = fields.Float(string="Luggage Capacity (kg)", default=20.0)
    
    price_per_km_category = fields.Float(string='Price per KM', default=50.0)
    base_fare_category = fields.Float(string='Base Fare', default=200.0)


class FleetRequest(models.Model):
    _name = 'fleet.request'
    _description = 'Fleet Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    luggage_required = fields.Boolean(string="Luggage Required?") 

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft', required=True, tracking=True)

    pickup_location = fields.Char(string='Pickup Location', required=True)
    drop_location = fields.Char(string='Drop Location', required=True)

    vehicle_category = fields.Selection([
        ('basic', 'Basic'),
        ('premium', 'Premium'),
        ('luxury', 'Luxury'),
    ], string='Vehicle Category', required=True, default='basic')

    vehicle_id = fields.Many2one(
        'fleet.vehicle',
        string='Vehicle',
        required=True,
        domain="[('category','=',vehicle_category)]"
    )

    requester_id = fields.Many2one('res.users', string='Requester',
                                   default=lambda self: self.env.user,
                                   required=True)
    driver_id = fields.Many2one('res.partner', string='Driver')
    # luggage_required = fields.Boolean(string="Luggage Required?")
    luggage_weight = fields.Float(string="Luggage Weight (kg)", default=0.0)
    luggage_capacity = fields.Float(
    string="Vehicle Luggage Capacity (kg)",
    related="vehicle_id.luggage_capacity",
    readonly=True
)

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )

    estimated_distance_km = fields.Float(
        string='Estimated Distance (km)',
        compute="_compute_fare",
        digits=(12,1),
        store=True
    )

    estimated_price = fields.Monetary(
        string='Estimated Price',
        compute="_compute_fare",
        currency_field='currency_id',
        store=True
    )

    # --- Onchange: Vehicle selection updates pricing ---
    @api.onchange('vehicle_id')
    def _onchange_vehicle_pricing(self):
        if self.vehicle_id and self.pickup_location and self.drop_location:
            self._compute_fare()

    # --- Onchange luggage for warning in form ---
    @api.onchange('vehicle_id', 'luggage_weight')
    def _onchange_luggage_capacity(self):
        if self.vehicle_id and self.luggage_weight:
            if self.luggage_weight > self.vehicle_id.luggage_capacity:
                return {
                    'warning': {
                        'title': "Luggage Capacity Exceeded",
                        'message': f"Selected vehicle '{self.vehicle_id.name}' allows maximum {self.vehicle_id.luggage_capacity} kg luggage. You entered {self.luggage_weight} kg."
                    },
                    'value': {
                        'luggage_weight': self.vehicle_id.luggage_capacity
                    }
                }

    # --- Constrain: save-time validation ---
    @api.constrains('vehicle_id', 'luggage_weight')
    def _check_luggage_capacity(self):
        for rec in self:
            if rec.vehicle_id:
              if rec.luggage_weight > rec.vehicle_id.luggage_capacity:
                raise ValidationError(
                    f"Luggage weight {rec.luggage_weight} kg allowed nahi hai. "
                    f"Vehicle '{rec.vehicle_id.name}' maximum "
                    f"{rec.vehicle_id.luggage_capacity} kg luggage allow karta hai."
                )

    @api.depends(
    'pickup_location',
    'drop_location',
    'vehicle_id',
    'vehicle_id.base_fare_category',
    'vehicle_id.price_per_km_category'
)
    def _compute_fare(self):
        for rec in self:
            rec.estimated_distance_km = 0
            rec.estimated_price = 0
            if not (rec.pickup_location and rec.drop_location and rec.vehicle_id):
                continue

            try:
                nom_url = "https://nominatim.openstreetmap.org/search"
                headers = {'User-Agent': 'OdooFleetApp/1.0'}

                pickup = requests.get(
                    nom_url,
                    params={'q': rec.pickup_location, 'format': 'json', 'limit': 1},
                    headers=headers
                ).json()

                drop = requests.get(
                    nom_url,
                    params={'q': rec.drop_location, 'format': 'json', 'limit': 1},
                    headers=headers
                ).json()

                if pickup and drop:
                    p_lon = pickup[0]['lon']
                    p_lat = pickup[0]['lat']
                    d_lon = drop[0]['lon']
                    d_lat = drop[0]['lat']

                    osrm = f"http://router.project-osrm.org/route/v1/driving/{p_lon},{p_lat};{d_lon},{d_lat}?overview=false"
                    route = requests.get(osrm).json()

                    if route.get('code') == 'Ok':
                        distance = route['routes'][0]['distance'] / 1000
                        rec.estimated_distance_km = round(distance,1)

                        # Pricing based on selected vehicle
                        base_fare = rec.vehicle_id.base_fare_category
                        price_per_km = rec.vehicle_id.price_per_km_category
                        rec.estimated_price = base_fare + (distance * price_per_km)

            except Exception:
                rec.estimated_distance_km = 0
                rec.estimated_price = 0

    @api.onchange('pickup_location','drop_location','vehicle_id')
    def _onchange_location(self):
        self._compute_fare()

    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'
            rec.message_post(body="Request submitted by " + rec.requester_id.name)

    def action_approve(self):
        for rec in self:
            rec.state = 'approved'
            rec.message_post(body="Request approved")

    def action_reject(self):
        for rec in self:
            rec.state = 'rejected'
            rec.message_post(body="Request rejected")