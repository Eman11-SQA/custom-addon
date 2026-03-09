from odoo import api, fields, models


class FszAssignProfileWizard(models.TransientModel):
    _name = 'fsz.assign.profile.wizard'
    _description = 'Assign Restriction Profile to Users'

    profile_id = fields.Many2one(
        'fsz.restriction.profile',
        string='Restriction Profile',
        required=True,
    )
    user_ids = fields.Many2many(
        'res.users',
        'fsz_assign_wizard_user_rel',
        'wizard_id',
        'user_id',
        string='Users',
        required=True,
    )
    replace_existing = fields.Boolean(
        string='Replace Existing Profile',
        default=False,
        help='If checked, users who already have a profile assigned will have it replaced. '
             'If unchecked, users with an existing profile will be skipped.',
    )

    def action_assign(self):
        """Assign the selected profile to all selected users."""
        for user in self.user_ids:
            if user.restriction_profile_id and not self.replace_existing:
                continue
            user.restriction_profile_id = self.profile_id.id
        # Also sync the profile's user_ids
        self.profile_id.user_ids = [(4, uid) for uid in self.user_ids.ids]
        return {'type': 'ir.actions.act_window_close'}
