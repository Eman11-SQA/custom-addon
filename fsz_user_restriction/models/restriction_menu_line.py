from odoo import fields, models


class FszRestrictionMenuLine(models.Model):
    _name = 'fsz.restriction.menu.line'
    _description = 'Menu Restriction Line'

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
    menu_id = fields.Many2one(
        'ir.ui.menu',
        string='Menu Item',
        required=True,
    )
    restriction_type = fields.Selection(
        [
            ('hide', 'Hide Completely'),
            ('block', 'Show with Access Denied'),
        ],
        string='Restriction Type',
        required=True,
        default='hide',
        help="'Hide' removes the menu from the UI entirely. "
             "'Block' shows the menu but displays 'Access Denied' on click.",
    )
    menu_complete_name = fields.Char(
        related='menu_id.complete_name',
        string='Menu Path',
        readonly=True,
    )
