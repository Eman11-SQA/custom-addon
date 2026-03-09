from odoo import api, SUPERUSER_ID

def post_init_hook(cr, registry):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['attendance.request.line'].search([])

    for line in lines:
        if line.check_in:  # old Datetime
            dt = line.check_in
            time_float = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
            line.check_in = time_float  # now Float

        if line.check_out:
            dt = line.check_out
            time_float = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
            line.check_out = time_float

        if line.break_in:
            dt = line.break_in
            time_float = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
            line.break_in = time_float

        if line.break_out:
            dt = line.break_out
            time_float = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
            line.break_out = time_float

    # Now change the field types back to Float in code (next step)
