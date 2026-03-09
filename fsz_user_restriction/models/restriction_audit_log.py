from odoo import fields, models


class FszRestrictionAuditLog(models.Model):
    _name = 'fsz.restriction.audit.log'
    _description = 'Restriction Audit Log'
    _order = 'timestamp desc'

    timestamp = fields.Datetime(
        string='Timestamp',
        default=fields.Datetime.now,
        readonly=True,
    )
    admin_user_id = fields.Many2one(
        'res.users',
        string='Changed By',
        readonly=True,
    )
    target_user_id = fields.Many2one(
        'res.users',
        string='Target User',
        readonly=True,
    )
    action = fields.Selection(
        [
            ('create', 'Created'),
            ('write', 'Modified'),
            ('unlink', 'Deleted'),
        ],
        string='Action',
        readonly=True,
    )
    level = fields.Selection(
        [
            ('company', 'Company'),
            ('module', 'Module'),
            ('menu', 'Menu'),
            ('profile', 'Profile'),
            ('override', 'Override'),
        ],
        string='Level',
        readonly=True,
    )
    old_value = fields.Text(string='Previous State (JSON)', readonly=True)
    new_value = fields.Text(string='New State (JSON)', readonly=True)
    description = fields.Char(string='Description', readonly=True)
