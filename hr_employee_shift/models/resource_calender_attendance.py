# -*- coding: utf-8 -*-
from odoo import models, fields

class ResourceCalendarAttendance(models.Model):
    _inherit = 'resource.calendar.attendance'  # Extend core model

    # Add your custom fields here if needed
    # Example:
    # custom_note = fields.Char(string='Custom Note', help="Optional note for this attendance")
