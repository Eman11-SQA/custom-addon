from odoo import api, models
from odoo.exceptions import AccessError


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def _fsz_is_superuser(self):
        """Check if current user is superuser (skip restriction logic)."""
        user = self.env.user
        if getattr(user, '_is_superuser', None) and callable(user._is_superuser):
            return user._is_superuser()
        return user.id == 2 or user.has_group('base.group_system')

    @api.model
    def _visible_menu_ids(self, debug=False):
        """Override to exclude menus hidden by FSZ restriction."""
        visible_ids = None
        try:
            visible_ids = super()._visible_menu_ids(debug)
            if self._fsz_is_superuser():
                return visible_ids
            engine = self.env['fsz.restriction.engine'].sudo()
            hidden_menu_ids = engine.get_hidden_menu_ids(self.env.user)
            if hidden_menu_ids:
                visible_ids = set(visible_ids) - set(hidden_menu_ids)
            return visible_ids
        except Exception:
            if visible_ids is not None:
                return visible_ids
            raise

    def _check_fsz_blocked(self):
        """Check if the menu is blocked by FSZ restriction and raise AccessError."""
        try:
            if self._fsz_is_superuser():
                return
            engine = self.env['fsz.restriction.engine'].sudo()
            blocked_menu_ids = engine.get_blocked_menu_ids(self.env.user)
            for menu in self:
                if menu.id in blocked_menu_ids:
                    raise AccessError(
                        "Access Denied: You do not have permission to access this menu item. "
                        "Please contact your administrator."
                    )
        except AccessError:
            raise
        except Exception:
            pass
