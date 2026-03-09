from odoo import api, fields, models


class FszRestrictionModuleLine(models.Model):
    _name = 'fsz.restriction.module.line'
    _description = 'Module Restriction Line'

    profile_id = fields.Many2one(
        'fsz.restriction.profile',
        string='Profile',
        ondelete='cascade',
    )
    user_override_id = fields.Many2one(
        'fsz.user.restriction.override',
        string='User Override',
        ondelete='cascade',
    )
    module_id = fields.Many2one(
        'ir.module.module',
        string='Module',
        required=True,
        ondelete='cascade',
        domain=[('state', '=', 'installed')],
    )
    model_ids = fields.Many2many(
        'ir.model',
        'fsz_module_line_model_rel',
        'line_id',
        'model_id',
        string='Models',
        help='Models belonging to this module. Auto-populated when a module is selected.',
    )

    @api.onchange('module_id')
    def _onchange_module_id(self):
        """Auto-populate model_ids when a module is selected."""
        if self.module_id:
            self.model_ids = self._get_module_models(self.module_id)
        else:
            self.model_ids = [(5, 0, 0)]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.module_id and not rec.model_ids:
                rec.model_ids = self._get_module_models(rec.module_id)
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'module_id' in vals:
            for rec in self:
                if rec.module_id:
                    rec.model_ids = self._get_module_models(rec.module_id)
        return res

    def _get_module_models(self, module):
        """Get all models registered by a given module."""
        models_data = self.env['ir.model.data'].sudo().search([
            ('module', '=', module.name),
            ('model', '=', 'ir.model'),
        ])
        model_ids = self.env['ir.model']
        for data in models_data:
            try:
                model_rec = self.env['ir.model'].sudo().browse(data.res_id)
                if model_rec.exists():
                    model_ids |= model_rec
            except Exception:
                continue
        # Also search by model name prefix convention (module_name.model)
        # Many models follow the naming convention module_name_model
        module_models = self.env['ir.model'].sudo().search([
            ('modules', 'like', module.name),
        ])
        model_ids |= module_models
        return model_ids
