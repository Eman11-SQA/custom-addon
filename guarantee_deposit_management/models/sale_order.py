from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # ── Credit Check Fields ───────────────────────────────────────────────
    credit_check_passed = fields.Boolean(
        string='Credit Check Passed',
        compute='_compute_credit_check',
    )
    credit_check_message = fields.Char(
        string='Credit Warning',
        compute='_compute_credit_check',
    )

    # ── Credit Override Fields ────────────────────────────────────────────
    credit_override = fields.Boolean(
        string='Credit Override',
        default=False,
        tracking=True,
        help='Override credit check to confirm this order despite credit issues',
    )
    credit_override_reason = fields.Text(
        string='Override Reason',
    )
    credit_override_by = fields.Many2one(
        'res.users',
        string='Overridden By',
    )
    credit_override_date = fields.Datetime(
        string='Override Date',
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('partner_id', 'amount_total')
    def _compute_credit_check(self):
        for order in self:
            partner = order.partner_id.commercial_partner_id
            if not partner or not partner.is_partner_credit or not partner.credit_limit_amount:
                order.credit_check_passed = True
                order.credit_check_message = ''
                continue

            # Check 1: Is the limit locked?
            if partner.limit_lock_reason:
                lock_label = dict(
                    partner._fields['limit_lock_reason'].selection
                ).get(partner.limit_lock_reason, 'Unknown')
                order.credit_check_passed = False
                order.credit_check_message = _(
                    'Credit limit LOCKED. Reason: %s'
                ) % lock_label
                continue

            # Check 2: Would this order exceed the active limit?
            total_exposure = partner.total_receivable + order.amount_total
            if total_exposure > partner.active_credit_limit:
                order.credit_check_passed = False
                order.credit_check_message = _(
                    'Order exceeds active credit limit. '
                    'Limit: %s, Current receivables: %s, This order: %s, Total: %s'
                ) % (
                    partner.active_credit_limit,
                    partner.total_receivable,
                    order.amount_total,
                    total_exposure,
                )
                continue

            order.credit_check_passed = True
            order.credit_check_message = ''

    # ══════════════════════════════════════════════════════════════════════
    # OVERRIDE CONFIRMATION
    # ══════════════════════════════════════════════════════════════════════

    def action_confirm(self):
        """Override SO confirmation to enforce credit limit checks."""
        for order in self:
            partner = order.partner_id.commercial_partner_id
            if not partner or not partner.is_partner_credit:
                continue

            # Skip check if credit override is approved
            if order.credit_override:
                continue

            # Check 1: Locked limit
            if partner.limit_lock_reason:
                lock_label = dict(
                    partner._fields['limit_lock_reason'].selection
                ).get(partner.limit_lock_reason, 'Unknown')
                raise UserError(_(
                    'Cannot confirm order. Credit limit is LOCKED for %s.\n\n'
                    'Reason: %s\n\n'
                    'To proceed, either:\n'
                    '• Resolve the lock condition and have Credit Manager restore the limit\n'
                    '• Request a Credit Override (requires Credit Manager approval)'
                ) % (partner.name, lock_label))

            # Check 2: Exceeds active limit
            total_exposure = partner.total_receivable + order.amount_total
            if partner.active_credit_limit > 0 and total_exposure > partner.active_credit_limit:
                raise UserError(_(
                    'Cannot confirm order. Exceeds active credit limit for %s.\n\n'
                    'Active Limit: %s\n'
                    'Current Receivables: %s\n'
                    'This Order: %s\n'
                    'Total Exposure: %s\n\n'
                    'To proceed, either:\n'
                    '• Collect outstanding receivables\n'
                    '• Request a limit increase\n'
                    '• Request a Credit Override (requires Credit Manager approval)'
                ) % (
                    partner.name,
                    partner.active_credit_limit,
                    partner.total_receivable,
                    order.amount_total,
                    total_exposure,
                ))

        return super().action_confirm()

    # ══════════════════════════════════════════════════════════════════════
    # CREDIT OVERRIDE ACTION
    # ══════════════════════════════════════════════════════════════════════

    def action_apply_credit_override(self):
        """Apply credit override — restricted to credit_manager group via XML."""
        self.ensure_one()
        if not self.credit_override_reason:
            raise UserError(_('Please provide a reason for the credit override.'))

        self.write({
            'credit_override': True,
            'credit_override_by': self.env.uid,
            'credit_override_date': fields.Datetime.now(),
        })

        partner = self.partner_id.commercial_partner_id

        # Log override in guarantee history
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'credit_override',
            'user_id': self.env.uid,
            'amount': self.amount_total,
            'guarantee_bal_before': partner.guarantee_deposit_amount,
            'guarantee_bal_after': partner.guarantee_deposit_amount,
            'receivable_before': partner.total_receivable,
            'receivable_after': partner.total_receivable,
            'credit_score_before': partner.credit_risk_score,
            'credit_score_after': partner.credit_risk_score,
            'notes': _('Credit override on SO %s. Amount: %s. Reason: %s') % (
                self.name, self.amount_total, self.credit_override_reason,
            ),
        })

        partner.message_post(
            body=_('⚠️ Credit override applied on SO %s by %s.\n'
                   'Amount: %s\nReason: %s') % (
                self.name, self.env.user.name,
                self.amount_total, self.credit_override_reason,
            ),
            message_type='notification',
        )
