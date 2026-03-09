import json
from odoo import api, fields, models


class FszUserRestrictionOverride(models.Model):
    _name = 'fsz.user.restriction.override'
    _description = 'Per-User Restriction Override'

    user_id = fields.Many2one(
        'res.users',
        string='User',
        required=True,
        ondelete='cascade',
    )
    override_company = fields.Boolean(
        string='Override Company Restrictions',
        help='When enabled, the company list below replaces the profile company list.',
    )
    company_ids = fields.Many2many(
        'res.company',
        'fsz_override_company_rel',
        'override_id',
        'company_id',
        string='Allowed Companies',
    )
    override_modules = fields.Boolean(
        string='Override Module Restrictions',
        help='When enabled, the module restrictions below replace the profile module restrictions.',
    )
    module_restriction_ids = fields.One2many(
        'fsz.restriction.module.line',
        'user_override_id',
        string='Module Restrictions',
    )
    override_menus = fields.Boolean(
        string='Override Menu Restrictions',
        help='When enabled, the menu restrictions below replace the profile menu restrictions.',
    )
    menu_restriction_ids = fields.One2many(
        'fsz.restriction.menu.line',
        'user_override_id',
        string='Menu Restrictions',
    )

    _sql_constraints = [
        ('user_id_uniq', 'unique(user_id)', 'A user can only have one restriction override.'),
    ]

    def _get_snapshot(self):
        """Return a JSON-serializable snapshot for audit logging."""
        self.ensure_one()
        return {
            'user_id': self.user_id.id,
            'user_name': self.user_id.name,
            'override_company': self.override_company,
            'company_ids': self.company_ids.ids,
            'override_modules': self.override_modules,
            'module_restrictions': [
                {'module_id': line.module_id.id, 'module_name': line.module_id.name}
                for line in self.module_restriction_ids
            ],
            'override_menus': self.override_menus,
            'menu_restrictions': [
                {
                    'menu_id': line.menu_id.id,
                    'menu_name': line.menu_id.complete_name,
                    'restriction_type': line.restriction_type,
                }
                for line in self.menu_restriction_ids
            ],
        }

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'target_user_id': rec.user_id.id,
                'action': 'create',
                'level': 'override',
                'new_value': json.dumps(rec._get_snapshot()),
                'description': f"Created restriction override for user '{rec.user_id.name}'",
            })
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return records

    def write(self, vals):
        old_snapshots = {rec.id: rec._get_snapshot() for rec in self}
        res = super().write(vals)
        for rec in self:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'target_user_id': rec.user_id.id,
                'action': 'write',
                'level': 'override',
                'old_value': json.dumps(old_snapshots[rec.id]),
                'new_value': json.dumps(rec._get_snapshot()),
                'description': f"Modified restriction override for user '{rec.user_id.name}'",
            })
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return res

    def unlink(self):
        for rec in self:
            self.env['fsz.restriction.audit.log'].sudo().create({
                'admin_user_id': self.env.uid,
                'target_user_id': rec.user_id.id,
                'action': 'unlink',
                'level': 'override',
                'old_value': json.dumps(rec._get_snapshot()),
                'description': f"Deleted restriction override for user '{rec.user_id.name}'",
            })
        res = super().unlink()
        self.env['fsz.restriction.engine'].sudo().clear_cache()
        return res
