# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class AccountMove(models.Model):
    _inherit = 'account.move'

    fleet_agreement_id = fields.Many2one(
        comodel_name='fleet.transport.agreement',
        string='Transport Agreement',
        ondelete='set null',
        tracking=True,
        index=True,
        copy=False,
        help='Transport client agreement this invoice belongs to. '
             'Used to compute outstanding balance and credit limit.',
    )
    fleet_trip_id = fields.Many2one(
        comodel_name='fleet.transport.request.trip',
        string='Transport Trip',
        ondelete='set null',
        tracking=True,
        index=True,
        copy=False,
        help='Trip this invoice was generated for. '
             'Applicable when invoice frequency is Per Trip.',
    )
    fleet_request_id = fields.Many2one(
        comodel_name='fleet.transport.request',
        string='Transport Request',
        related='fleet_trip_id.request_id',
        store=True,
        readonly=True,
        help='Transport request linked via trip.',
    )

    # ── Computed ─────────────────────────────────────────────────
    is_fleet_transport_invoice = fields.Boolean(
        string='Is Fleet Transport Invoice',
        compute='_compute_is_fleet_transport_invoice',
        store=True,
        help='True if this invoice is linked to a fleet transport agreement.',
    )

    @api.depends('fleet_agreement_id')
    def _compute_is_fleet_transport_invoice(self):
        for record in self:
            record.is_fleet_transport_invoice = bool(record.fleet_agreement_id)