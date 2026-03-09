import json
from odoo import api, fields, models


class FszRestrictionProfile(models.Model):
    _name = 'fsz.restriction.profile'
    _description = 'FSZ Restriction Profile'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Profile Name', required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    company_ids = fields.Many2many(
        'res.company',
        'fsz_profile_company_rel',
        'profile_id',
        'company_id',
        string='Allowed Companies',
        help='Level 1: Pool of allowed companies for users assigned to this profile.',
    )
    module_restriction_ids = fields.One2many(
        'fsz.restriction.module.line',
        'profile_id',
        string='Module Restrictions',
        help='Level 2: Modules that will be restricted to the allowed companies.',
    )
    menu_restriction_ids = fields.One2many(
        'fsz.restriction.menu.line',
        'profile_id',
        string='Menu Restrictions',
        help='Level 4: Menu items to hide or block for users in this profile.',
    )
    user_ids = fields.Many2many(
        'res.users',
        'fsz_profile_user_rel',
        'profile_id',
        'user_id',
        string='Assigned Users',
    )
    notes = fields.Html(string='Internal Notes')
    user_count = fields.Integer(compute='_compute_user_count', string='User Count')

    @api.depends('user_ids')
    def _compute_user_count(self):
        for rec in self:
            rec.user_count = len(rec.user_ids)

    def _get_snapshot(self):
        """Return a JSON-serializable snapshot of the profile for audit logging."""
        self.ensure_one()
        return {
            'name': self.name,
            'active': self.active,
            'company_ids': self.company_ids.ids,
            'module_restrictions': [
                {'module_id': line.module_id.id, 'module_name': line.module_id.name}
                for line in self.module_restriction_ids
            ],
            'menu_restrictions': [
                {
                    'menu_id': line.menu_id.id,
                    'menu_name': line.menu_id.complete_name,
                    'restriction_type': line.restriction_type,
                }
                for line in self.menu_restriction_ids
            ],
            'user_ids': self.user_ids.ids,
        }

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'action': 'create',
                'level': 'profile',
                'new_value': json.dumps(rec._get_snapshot()),
                'description': f"Created restriction profile '{rec.name}'",
            })
        records._sync_profile_to_users()
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return records

    def write(self, vals):
        old_snapshots = {rec.id: rec._get_snapshot() for rec in self}
        res = super().write(vals)
        for rec in self:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'action': 'write',
                'level': 'profile',
                'old_value': json.dumps(old_snapshots[rec.id]),
                'new_value': json.dumps(rec._get_snapshot()),
                'description': f"Modified restriction profile '{rec.name}'",
            })
        self._sync_profile_to_users()
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return res

    def unlink(self):
        for rec in self:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'action': 'unlink',
                'level': 'profile',
                'old_value': json.dumps(rec._get_snapshot()),
                'description': f"Deleted restriction profile '{rec.name}'",
            })
        res = super().unlink()
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return res

    def _sync_profile_to_users(self):
        """Sync the profile assignment back to res.users."""
        for profile in self:
            users_with_profile = self.env['res.users'].sudo().search([
                ('restriction_profile_id', '=', profile.id),
            ])
            users_to_add = profile.user_ids - users_with_profile
            users_to_remove = users_with_profile - profile.user_ids
            if users_to_add:
                users_to_add.sudo().write({'restriction_profile_id': profile.id})
            if users_to_remove:
                users_to_remove.sudo().write({'restriction_profile_id': False})
