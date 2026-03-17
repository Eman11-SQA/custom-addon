# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.
 
from odoo import api, fields, models
 
class FleetVehicleLogServices(models.Model):
    _inherit = 'fleet.vehicle.log.services'
 
    ownership_id = fields.Many2one(
        comodel_name='fleet.vehicle.ownership',
        string='Ownership Period',
        readonly=True,
        ondelete='set null',
        help='Ownership period (plate + owner) active at the time '
             'this service was logged.',
    )
    ownership_license_plate = fields.Char(
        string='Plate at Service',
        related='ownership_id.license_plate',
        store=True,
        readonly=True,
        help='License plate that was active when this service was performed.',
    )
    ownership_owner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Owner at Service',
        related='ownership_id.owner_id',
        store=True,
        readonly=True,
        help='Owner who held the vehicle when this service was performed.',
    )
 
    @api.model_create_multi
    def create(self, vals_list):
        OwnershipModel = self.env['fleet.vehicle.ownership']
        today = fields.Date.today()
        for vals in vals_list:
            if vals.get('vehicle_id') and not vals.get('ownership_id'):
                # Use service date if provided, else today
                target_date = vals.get('date') or today
                ownership = OwnershipModel.get_ownership_for_date(
                    vehicle_id=vals['vehicle_id'],
                    target_date=target_date,
                )
                if ownership:
                    vals['ownership_id'] = ownership.id
 
            # Preserve base create() behaviour: remove zero odometer
            # (already handled in base but kept here for clarity — super() calls it)
 
        return super().create(vals_list)
 