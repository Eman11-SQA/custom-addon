# -*- coding: utf-8 -*-
from odoo import api, fields, models, _


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    add_prepayment_test = fields.Boolean(
        string='Add Prepayment Test',
        config_parameter='credit_management.add_prepayment_test',
        help="When enabled, credit limit checks are performed even when "
             "the credit limit equals 0.",
    )
    credit_overdue_days = fields.Integer(
        string='No. of Overdue Days',
        config_parameter='credit_management.overdue_days',
        default=0,
        help="Number of days after the due date to consider an invoice as overdue.",
    )
    allow_do_check_availability = fields.Boolean(
        string='Allow DO Check Availability',
        config_parameter='credit_management.allow_do_check_availability',
        help="When enabled, allows check availability for all transfers including "
             "those with hold delivery till payment or credit hold.",
    )
