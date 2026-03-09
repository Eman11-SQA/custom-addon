from odoo import models, fields, api

class FleetRequest(models.Model):
    _name = 'fleet.request'
    _description = 'Fleet Request'

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], string='Status', default='draft')

    pickup_location = fields.Char(string='Pickup Location')
    drop_location = fields.Char(string='Drop Location')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    requester_id = fields.Many2one('res.users', string='Requester')
    driver_id = fields.Many2one('res.partner', string='Driver')

    def action_submit(self):
        for rec in self:
            rec.state = 'submitted'

    def action_approve(self):
        for rec in self:
            rec.state = 'approved'

    def action_reject(self):
        for rec in self:
            rec.state = 'rejected'