import json
from odoo import api, fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    restriction_profile_id = fields.Many2one(
        'fsz.restriction.profile',
        string='Restriction Profile',
    )
    restriction_override_id = fields.Many2one(
        'fsz.user.restriction.override',
        string='Restriction Override',
        compute='_compute_restriction_override_id',
    )
    is_restriction_active = fields.Boolean(
        string='Restriction Active',
        compute='_compute_is_restriction_active',
    )
    restriction_summary = fields.Char(
        string='Restriction Summary',
        compute='_compute_restriction_summary',
    )

    @api.depends('restriction_profile_id')
    def _compute_restriction_override_id(self):
        Override = self.env['fsz.user.restriction.override'].sudo()
        for user in self:
            override = Override.search([('user_id', '=', user.id)], limit=1)
            user.restriction_override_id = override.id if override else False

    @api.depends('restriction_profile_id', 'restriction_override_id')
    def _compute_is_restriction_active(self):
        engine = self.env['fsz.restriction.engine'].sudo()
        for user in self:
            config = engine._compute_effective_config(user)
            user.is_restriction_active = config['active']

    @api.depends('restriction_profile_id', 'restriction_override_id')
    def _compute_restriction_summary(self):
        for user in self:
            parts = []
            if user.restriction_profile_id:
                parts.append(f"Profile: {user.restriction_profile_id.name}")
            if user.restriction_override_id:
                overrides = []
                if user.restriction_override_id.override_company:
                    overrides.append('Company')
                if user.restriction_override_id.override_modules:
                    overrides.append('Module')
                if user.restriction_override_id.override_menus:
                    overrides.append('Menu')
                if overrides:
                    parts.append(f"Overrides: {', '.join(overrides)}")
            user.restriction_summary = ' | '.join(parts) if parts else 'No Restrictions'

    def action_open_restriction_override(self):
        """Open or create the restriction override for this user."""
        self.ensure_one()
        override = self.env['fsz.user.restriction.override'].sudo().search(
            [('user_id', '=', self.id)], limit=1
        )
        if override:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'fsz.user.restriction.override',
                'view_mode': 'form',
                'res_id': override.id,
                'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'fsz.user.restriction.override',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_user_id': self.id},
        }

    def write(self, vals):
        if 'restriction_profile_id' in vals:
            for user in self:
                old_profile = user.restriction_profile_id
                self.env['fsz.restriction.audit.log'].sudo().create({
                    'admin_user_id': self.env.uid,
                    'target_user_id': user.id,
                    'action': 'write',
                    'level': 'profile',
                    'old_value': json.dumps({
                        'profile_id': old_profile.id,
                        'profile_name': old_profile.name,
                    }) if old_profile else '{}',
                    'new_value': json.dumps({'profile_id': vals['restriction_profile_id']}),
                    'description': f"Changed restriction profile for user '{user.name}'",
                })
        res = super().write(vals)
        if 'restriction_profile_id' in vals:
            self.env['fsz.restriction.engine'].sudo().clear_cache()
        return res
