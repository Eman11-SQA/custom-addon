from odoo import api, models, tools


class FszRestrictionEngine(models.AbstractModel):
    _name = 'fsz.restriction.engine'
    _description = 'FSZ Restriction Resolution Engine'

    @api.model
    @tools.ormcache('user_id')
    def _get_effective_config_cached(self, user_id):
        """Cached version of effective config resolution. Returns dict."""
        user = self.env['res.users'].sudo().browse(user_id)
        if not user.exists():
            return {
                'active': False,
                'company_ids': [],
                'module_restrictions': [],
                'menu_restrictions': [],
            }
        return self._compute_effective_config(user)

    def _compute_effective_config(self, user):
        """
        Compute the resolved restriction configuration for a user.
        Override takes precedence over profile at each level.
        """
        profile = user.restriction_profile_id
        override = user.restriction_override_id
        result = {
            'active': False,
            'company_ids': [],
            'restricted_model_names': [],
            'menu_restrictions': [],
        }

        # --- Company Level ---
        if override and override.override_company:
            result['company_ids'] = override.company_ids.ids
            result['active'] = True
        elif profile and profile.company_ids:
            result['company_ids'] = profile.company_ids.ids
            result['active'] = True

        # --- Module Level ---
        module_lines = False
        if override and override.override_modules:
            module_lines = override.module_restriction_ids
            result['active'] = True
        elif profile and profile.module_restriction_ids:
            module_lines = profile.module_restriction_ids
            result['active'] = True

        if module_lines:
            model_names = []
            for line in module_lines:
                model_names.extend(line.model_ids.mapped('model'))
            result['restricted_model_names'] = model_names

        # --- Menu Level ---
        menu_lines = False
        if override and override.override_menus:
            menu_lines = override.menu_restriction_ids
            result['active'] = True
        elif profile and profile.menu_restriction_ids:
            menu_lines = profile.menu_restriction_ids
            result['active'] = True

        if menu_lines:
            result['menu_restrictions'] = [
                {
                    'menu_id': line.menu_id.id,
                    'restriction_type': line.restriction_type,
                }
                for line in menu_lines
            ]

        return result

    @api.model
    def get_effective_config(self, user):
        """Public API to get effective restriction config for a user."""
        return self._get_effective_config_cached(user.id)

    @api.model
    def is_model_restricted(self, user, model_name):
        """
        Check if a specific model falls under module restriction.
        Returns: (is_restricted: bool, allowed_company_ids: list)
        """
        config = self.get_effective_config(user)
        if not config['active'] or not config['restricted_model_names']:
            return False, []

        if model_name in config['restricted_model_names']:
            return True, config['company_ids']

        return False, []

    @api.model
    def get_hidden_menu_ids(self, user):
        """Return list of menu IDs that should be hidden for the user."""
        config = self.get_effective_config(user)
        if not config['active'] or not config['menu_restrictions']:
            return []
        return [
            m['menu_id']
            for m in config['menu_restrictions']
            if m['restriction_type'] == 'hide'
        ]

    @api.model
    def get_blocked_menu_ids(self, user):
        """Return list of menu IDs that should show 'Access Denied' for the user."""
        config = self.get_effective_config(user)
        if not config['active'] or not config['menu_restrictions']:
            return []
        return [
            m['menu_id']
            for m in config['menu_restrictions']
            if m['restriction_type'] == 'block'
        ]

    @api.model
    def clear_cache(self):
        """Clear the restriction config cache. Call after profile/override changes."""
        self.env.registry.clear_cache()
