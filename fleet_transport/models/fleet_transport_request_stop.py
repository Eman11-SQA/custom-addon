# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


STOP_TYPES = [
    ('pickup', 'Pickup'),
    ('waypoint', 'Waypoint'),
    ('dropoff', 'Dropoff'),
]


class FleetTransportRequestStop(models.Model):
    _name = 'fleet.transport.request.stop'
    _description = 'Fleet Transport Request Stop'
    _order = 'request_id, sequence asc'

    request_id = fields.Many2one(
        comodel_name='fleet.transport.request',
        string='Transport Request',
        required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Order of this stop in the trip',
    )
    stop_type = fields.Selection(
        selection=STOP_TYPES,
        string='Stop Type',
        required=True,
        default='waypoint',
    )
    location = fields.Char(
        string='Location',
        required=True,
        help='Human readable address of this stop',
    )
    latitude = fields.Float(
        string='Latitude',
        digits=(10, 7),
    )
    longitude = fields.Float(
        string='Longitude',
        digits=(10, 7),
    )
    actual_arrival = fields.Datetime(
        string='Actual Arrival',
        help='Actual arrival time logged by driver',
    )
    distance_to_next = fields.Float(
        string='Distance to Next Stop (km)',
        default=0.0,
        help='Distance in km from this stop to the next stop',
    )
    notes = fields.Text(
        string='Notes',
        help='Special instructions for this stop',
    )

    # ── Calculated Fields ────────────────────────────────────────
    is_first_stop = fields.Boolean(
        string='Is First Stop',
        compute='_compute_stop_position',
        store=True,
    )
    is_last_stop = fields.Boolean(
        string='Is Last Stop',
        compute='_compute_stop_position',
        store=True,
    )

    # ── Constraints ──────────────────────────────────────────────
    @api.constrains('stop_type', 'sequence', 'request_id')
    def _check_stop_type_order(self):
        for record in self:
            stops = record.request_id.stop_ids.sorted('sequence')
            if not stops:
                continue

            first_stop = stops[0]
            last_stop = stops[-1]

            # First stop must be pickup
            if first_stop.id == record.id and record.stop_type != 'pickup':
                raise ValidationError(_(
                    'The first stop must be a Pickup stop for request %s.',
                    record.request_id.name
                ))

            # Last stop must be dropoff
            if last_stop.id == record.id and record.stop_type != 'dropoff':
                raise ValidationError(_(
                    'The last stop must be a Dropoff stop for request %s.',
                    record.request_id.name
                ))

            # Middle stops must be waypoints
            if first_stop.id != record.id and last_stop.id != record.id \
                    and record.stop_type != 'waypoint':
                raise ValidationError(_(
                    'Intermediate stops must be Waypoint type for request %s.',
                    record.request_id.name
                ))

    @api.constrains('request_id', 'stop_type')
    def _check_single_pickup_dropoff(self):
        for record in self:
            if record.stop_type == 'pickup':
                duplicate = self.search([
                    ('request_id', '=', record.request_id.id),
                    ('stop_type', '=', 'pickup'),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        'Request %s can only have one Pickup stop.',
                        record.request_id.name
                    ))
            if record.stop_type == 'dropoff':
                duplicate = self.search([
                    ('request_id', '=', record.request_id.id),
                    ('stop_type', '=', 'dropoff'),
                    ('id', '!=', record.id),
                ])
                if duplicate:
                    raise ValidationError(_(
                        'Request %s can only have one Dropoff stop.',
                        record.request_id.name
                    ))

    # ── Computed Methods ─────────────────────────────────────────
    @api.depends('request_id.stop_ids', 'sequence')
    def _compute_stop_position(self):
        for record in self:
            stops = record.request_id.stop_ids.sorted('sequence')
            if stops:
                record.is_first_stop = stops[0].id == record.id
                record.is_last_stop = stops[-1].id == record.id
            else:
                record.is_first_stop = False
                record.is_last_stop = False