# -*- coding: utf-8 -*-
from odoo import fields, models

DAYS_OF_WEEK = [
    ('0', 'Monday'),
    ('1', 'Tuesday'),
    ('2', 'Wednesday'),
    ('3', 'Thursday'),
    ('4', 'Friday'),
    ('5', 'Saturday'),
    ('6', 'Sunday'),
]


class FleetTransportRecurrenceDay(models.Model):
    _name = 'fleet.transport.recurrence.day'
    _description = 'Recurrence Day'
    _order = 'day_of_week'

    name = fields.Char(string='Day', compute='_compute_name', store=True)
    day_of_week = fields.Integer(string='Day of Week', required=True)  # 0=Mon ... 6=Sun

    def _compute_name(self):
        day_names = dict(DAYS_OF_WEEK)
        for rec in self:
            rec.name = day_names.get(str(rec.day_of_week), str(rec.day_of_week))
