from odoo import api, fields, models, _
from odoo.exceptions import UserError


class GuaranteeReleaseWizard(models.TransientModel):
    _name = 'guarantee.release.wizard'
    _description = 'Release Guarantee Deposit'

    # ── Core ──────────────────────────────────────────────────────────────
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
    )

    # ── Summary (Read-Only) ───────────────────────────────────────────────
    guarantee_balance = fields.Monetary(
        string='Guarantee Balance',
        compute='_compute_summary',
        currency_field='currency_id',
    )
    total_receivables = fields.Monetary(
        string='Outstanding Receivables',
        compute='_compute_summary',
        currency_field='currency_id',
    )
    credit_limit = fields.Monetary(
        string='Credit Limit',
        related='partner_id.credit_limit_amount',
        currency_field='currency_id',
    )
    credit_risk_score = fields.Integer(
        related='partner_id.credit_risk_score',
    )

    # ── Release Options ───────────────────────────────────────────────────
    release_type = fields.Selection(
        selection=[
            ('full', 'Release Full Balance'),
            ('partial', 'Release Partial Amount'),
        ],
        string='Release Type',
        default='full',
        required=True,
    )
    release_amount = fields.Monetary(
        string='Release Amount',
        currency_field='currency_id',
    )

    # ── Payment Method ────────────────────────────────────────────────────
    refund_method = fields.Selection(
        selection=[
            ('bank_transfer', 'Outgoing Bank Transfer'),
            ('cheque', 'Cheque'),
            ('adjustment', 'Adjustment Against Future Invoices'),
        ],
        string='Refund Method',
        default='bank_transfer',
        required=True,
    )
    company_bank_journal_id = fields.Many2one(
        'account.journal',
        string='Company Bank Account',
        domain=[('type', '=', 'bank')],
    )
    partner_bank_id = fields.Many2one(
        'res.partner.bank',
        string='Customer Bank Account',
    )
    payment_date = fields.Date(
        string='Payment Date',
        default=fields.Date.context_today,
    )
    reference = fields.Char(
        string='Reference',
    )

    # ── Lock Warning ──────────────────────────────────────────────────────
    will_trigger_lock = fields.Boolean(
        string='Will Trigger Lock',
        compute='_compute_lock_warning',
    )
    lock_warning_message = fields.Text(
        string='Lock Warning',
        compute='_compute_lock_warning',
    )
    balance_after_release = fields.Monetary(
        string='Balance After Release',
        compute='_compute_lock_warning',
        currency_field='currency_id',
    )
    minimum_threshold = fields.Monetary(
        string='Minimum Threshold',
        compute='_compute_lock_warning',
        currency_field='currency_id',
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('partner_id')
    def _compute_summary(self):
        for wiz in self:
            wiz.guarantee_balance = wiz.partner_id.guarantee_deposit_amount if wiz.partner_id else 0.0
            wiz.total_receivables = wiz.partner_id.total_receivable if wiz.partner_id else 0.0

    @api.depends('release_amount', 'release_type', 'guarantee_balance', 'partner_id')
    def _compute_lock_warning(self):
        lock_threshold_pct = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.post_release_lock_threshold', default='50.0'
        ))
        for wiz in self:
            amount = wiz.guarantee_balance if wiz.release_type == 'full' else (wiz.release_amount or 0.0)
            limit = wiz.partner_id.credit_limit_amount if wiz.partner_id else 0.0
            threshold = limit * (lock_threshold_pct / 100.0)

            wiz.balance_after_release = wiz.guarantee_balance - amount
            wiz.minimum_threshold = threshold
            wiz.will_trigger_lock = wiz.balance_after_release < threshold

            if wiz.will_trigger_lock:
                wiz.lock_warning_message = _(
                    '⚠️ LIMIT LOCK WARNING\n\n'
                    'Current guarantee: %s\n'
                    'Amount to release: %s\n'
                    'Guarantee after release: %s\n\n'
                    'Minimum required to keep limit active: %s (%.0f%% of %s)\n\n'
                    'CONSEQUENCE: Credit limit of %s will be LOCKED immediately.\n'
                    'Limit will unlock when guarantee is restored to ≥ %s.'
                ) % (
                    wiz.guarantee_balance, amount, wiz.balance_after_release,
                    threshold, lock_threshold_pct, limit,
                    limit, threshold,
                )
            else:
                wiz.lock_warning_message = ''

    # ══════════════════════════════════════════════════════════════════════
    # ONCHANGE
    # ══════════════════════════════════════════════════════════════════════

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.release_amount = self.partner_id.guarantee_deposit_amount
            self.reference = _('Guarantee refund — %s') % self.partner_id.name
            # Filter partner banks
            return {
                'domain': {
                    'partner_bank_id': [('partner_id', '=', self.partner_id.id)],
                },
            }

    @api.onchange('release_type')
    def _onchange_release_type(self):
        if self.release_type == 'full':
            self.release_amount = self.guarantee_balance

    # ══════════════════════════════════════════════════════════════════════
    # CONFIRM
    # ══════════════════════════════════════════════════════════════════════

    def action_confirm(self):
        """Create outgoing payment, JE, log history, check post-release lock."""
        self.ensure_one()
        partner = self.partner_id

        # Validations
        if partner.total_receivable > 0:
            raise UserError(_(
                'Cannot release guarantee. Outstanding receivables of %s exist. '
                'Receivables must be zero before releasing.'
            ) % partner.total_receivable)

        amount = self.guarantee_balance if self.release_type == 'full' else self.release_amount
        if amount <= 0:
            raise UserError(_('Release amount must be greater than zero.'))
        if amount > self.guarantee_balance:
            raise UserError(_(
                'Release amount (%s) exceeds guarantee balance (%s).'
            ) % (amount, self.guarantee_balance))

        if self.refund_method == 'bank_transfer' and not self.company_bank_journal_id:
            raise UserError(_('Please select a company bank account.'))

        # Snapshot before
        bal_before = partner.guarantee_deposit_amount

        # Create outgoing payment
        payment_vals = {
            'payment_type': 'outbound',
            'partner_type': 'customer',
            'partner_id': partner.id,
            'amount': amount,
            'date': self.payment_date,
            'ref': self.reference,
        }

        if self.refund_method == 'bank_transfer' and self.company_bank_journal_id:
            payment_vals['journal_id'] = self.company_bank_journal_id.id
        if self.partner_bank_id:
            payment_vals['partner_bank_id'] = self.partner_bank_id.id

        payment = self.env['account.payment'].create(payment_vals)
        payment.action_post()

        bal_after = partner.guarantee_deposit_amount  # recomputed after payment

        # Log to history
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'guarantee_released',
            'user_id': self.env.uid,
            'amount': amount,
            'guarantee_bal_before': bal_before,
            'guarantee_bal_after': bal_after,
            'receivable_before': 0.0,
            'receivable_after': 0.0,
            'credit_score_before': partner.credit_risk_score,
            'credit_score_after': partner.credit_risk_score,
            'payment_id': payment.id,
            'notes': _(
                'Guarantee released: %s. Method: %s. '
                'Bank: %s → %s. Ref: %s'
            ) % (
                amount,
                dict(self._fields['refund_method'].selection).get(self.refund_method),
                self.company_bank_journal_id.name or 'N/A',
                self.partner_bank_id.acc_number or 'N/A',
                self.reference or '',
            ),
        })

        partner.message_post(
            body=_('🔓 Guarantee of %s released to %s by %s.\n'
                   'Method: %s\nPayment: %s') % (
                amount,
                self.partner_bank_id.acc_number or 'customer',
                self.env.user.name,
                dict(self._fields['refund_method'].selection).get(self.refund_method),
                payment.name,
            ),
            message_type='notification',
        )

        # Check post-release lock
        if self.will_trigger_lock:
            partner._apply_credit_lock(
                reason='post_release_threshold',
                notes=_(
                    'Guarantee balance (%s) fell below %.0f%% threshold (%s) '
                    'after release of %s. Lock triggered automatically.'
                ) % (
                    bal_after,
                    float(self.env['ir.config_parameter'].sudo().get_param(
                        'guarantee_deposit.post_release_lock_threshold', '50.0'
                    )),
                    self.minimum_threshold,
                    amount,
                ),
            )

        return {'type': 'ir.actions.act_window_close'}
