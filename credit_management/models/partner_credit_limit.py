# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class PartnerCreditLimit(models.Model):
    _name = 'partner.credit.limit'
    _description = 'Partner Credit Limit per Company'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one(
        'res.partner',
        string='Partner',
        required=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company,
    )
    credit_limit = fields.Monetary(
        string='Credit Limit',
        currency_field='currency_id',
        default=0.0,
        help="Credit limit for this partner in the selected company.",
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )

    _sql_constraints = [
        (
            'unique_partner_company',
            'UNIQUE(partner_id, company_id)',
            'A credit limit already exists for this partner and company combination.'
        ),
    ]
