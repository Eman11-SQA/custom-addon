from odoo import api, fields, models, _
from odoo.exceptions import UserError


class GuaranteeApplyWizard(models.TransientModel):
    _name = 'guarantee.apply.wizard'
    _description = 'Apply Guarantee to Receivables'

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

    # ── Read-Only Summary ─────────────────────────────────────────────────
    guarantee_balance = fields.Monetary(
        string='Guarantee Balance',
        compute='_compute_summary',
        currency_field='currency_id',
    )
    total_outstanding = fields.Monetary(
        string='Total Outstanding',
        compute='_compute_summary',
        currency_field='currency_id',
    )
    utilization_percent = fields.Float(
        string='Utilization %',
        compute='_compute_summary',
    )
    credit_risk_score = fields.Integer(
        related='partner_id.credit_risk_score',
    )

    # ── User Inputs ───────────────────────────────────────────────────────
    amount_to_apply = fields.Monetary(
        string='Amount to Apply',
        currency_field='currency_id',
    )
    allocation_method = fields.Selection(
        selection=[
            ('fifo', 'FIFO — Oldest First'),
            ('largest', 'Largest First'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
        default='fifo',
        required=True,
    )

    # ── Allocation Lines ──────────────────────────────────────────────────
    line_ids = fields.One2many(
        'guarantee.apply.wizard.line', 'wizard_id',
        string='Invoice Allocation',
    )

    # ── Post-Apply Preview ────────────────────────────────────────────────
    balance_after = fields.Monetary(
        string='Guarantee After',
        compute='_compute_preview',
        currency_field='currency_id',
    )
    receivables_after = fields.Monetary(
        string='Receivables After',
        compute='_compute_preview',
        currency_field='currency_id',
    )
    utilization_after = fields.Float(
        string='Utilization % After',
        compute='_compute_preview',
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('partner_id')
    def _compute_summary(self):
        for wiz in self:
            if wiz.partner_id:
                wiz.guarantee_balance = wiz.partner_id.guarantee_deposit_amount
                wiz.total_outstanding = wiz.partner_id.total_receivable
                limit = wiz.partner_id.credit_limit_amount or 1.0
                wiz.utilization_percent = (wiz.partner_id.total_receivable / limit) * 100.0
            else:
                wiz.guarantee_balance = 0.0
                wiz.total_outstanding = 0.0
                wiz.utilization_percent = 0.0

    @api.depends('amount_to_apply', 'guarantee_balance', 'total_outstanding')
    def _compute_preview(self):
        for wiz in self:
            apply_amount = min(wiz.amount_to_apply, wiz.guarantee_balance)
            wiz.balance_after = wiz.guarantee_balance - apply_amount
            wiz.receivables_after = wiz.total_outstanding - apply_amount
            limit = wiz.partner_id.credit_limit_amount or 1.0
            wiz.utilization_after = (wiz.receivables_after / limit) * 100.0

    # ══════════════════════════════════════════════════════════════════════
    # ONCHANGE
    # ══════════════════════════════════════════════════════════════════════

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.amount_to_apply = self.partner_id.guarantee_deposit_amount
            self._load_invoices()

    @api.onchange('allocation_method', 'amount_to_apply')
    def _onchange_allocation(self):
        self._load_invoices()

    def _load_invoices(self):
        """Load open invoices and suggest allocation based on method."""
        if not self.partner_id:
            return

        open_invoices = self.env['account.move'].search([
            ('partner_id', '=', self.partner_id.id),
            ('move_type', '=', 'out_invoice'),
            ('payment_state', 'not in', ['paid', 'reversed']),
            ('state', '=', 'posted'),
        ])

        # Exclude guarantee invoices (those posted to the deposit account)
        deposit_account_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id', default=False
        )
        if deposit_account_id:
            open_invoices = open_invoices.filtered(
                lambda inv: not any(
                    line.account_id.id == int(deposit_account_id)
                    for line in inv.invoice_line_ids
                )
            )

        # Sort based on allocation method
        if self.allocation_method == 'fifo':
            open_invoices = open_invoices.sorted('invoice_date')
        elif self.allocation_method == 'largest':
            open_invoices = open_invoices.sorted('amount_residual', reverse=True)

        # Build allocation lines
        lines = []
        remaining = self.amount_to_apply or 0.0

        for inv in open_invoices:
            if self.allocation_method == 'manual':
                apply_amount = 0.0
            else:
                apply_amount = min(remaining, inv.amount_residual)
                remaining -= apply_amount

            lines.append((0, 0, {
                'invoice_id': inv.id,
                'invoice_date': inv.invoice_date,
                'due_date': inv.invoice_date_due,
                'outstanding': inv.amount_residual,
                'apply_amount': apply_amount,
            }))

        self.line_ids = [(5, 0, 0)] + lines

    # ══════════════════════════════════════════════════════════════════════
    # CONFIRM
    # ══════════════════════════════════════════════════════════════════════

    def action_confirm(self):
        """Create JE, reconcile against invoices, log history."""
        self.ensure_one()

        total_apply = sum(self.line_ids.mapped('apply_amount'))
        if total_apply <= 0:
            raise UserError(_('No amount allocated. Please set amounts on invoice lines.'))
        if total_apply > self.guarantee_balance:
            raise UserError(_(
                'Total allocation (%s) exceeds guarantee balance (%s).'
            ) % (total_apply, self.guarantee_balance))

        # Validate per-line amounts
        for line in self.line_ids:
            if line.apply_amount > line.outstanding:
                raise UserError(_(
                    'Apply amount (%s) exceeds outstanding (%s) on invoice %s.'
                ) % (line.apply_amount, line.outstanding, line.invoice_id.name))

        partner = self.partner_id
        deposit_account_id = int(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id'
        ))
        journal_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.journal_id', default=False
        )
        receivable_account = partner.property_account_receivable_id

        if not journal_id:
            raise UserError(_('Guarantee Journal not configured in Settings.'))

        # Create Journal Entry: Dr Guarantee Deposits / Cr Receivable
        narration_lines = []
        for line in self.line_ids.filtered('apply_amount'):
            narration_lines.append('%s (%s)' % (line.invoice_id.name, line.apply_amount))

        move = self.env['account.move'].create({
            'journal_id': int(journal_id),
            'ref': _('Guarantee applied — %s') % partner.name,
            'narration': _(
                'Guarantee applied — %s\n'
                'Allocation: %s\n'
                'Invoices: %s'
            ) % (partner.name, self.allocation_method, ', '.join(narration_lines)),
            'line_ids': [
                (0, 0, {
                    'account_id': deposit_account_id,
                    'partner_id': partner.id,
                    'debit': total_apply,
                    'credit': 0.0,
                    'name': _('Guarantee deposit applied'),
                }),
                (0, 0, {
                    'account_id': receivable_account.id,
                    'partner_id': partner.id,
                    'debit': 0.0,
                    'credit': total_apply,
                    'name': _('Guarantee applied to receivables'),
                }),
            ],
        })
        move.action_post()

        # Reconcile the credit (receivable) line against invoice move lines
        credit_line = move.line_ids.filtered(
            lambda l: l.account_id == receivable_account
        )
        for wiz_line in self.line_ids.filtered('apply_amount'):
            invoice = wiz_line.invoice_id
            invoice_receivable_lines = invoice.line_ids.filtered(
                lambda l: l.account_id == receivable_account
                and not l.reconciled
                and l.amount_residual > 0
            )
            if invoice_receivable_lines:
                (credit_line + invoice_receivable_lines).reconcile()

        # Snapshot values
        bal_before = partner.guarantee_deposit_amount + total_apply  # before the JE
        bal_after = partner.guarantee_deposit_amount
        recv_before = partner.total_receivable + total_apply
        recv_after = partner.total_receivable

        # Log to history
        applied_invoice_ids = self.line_ids.filtered('apply_amount').mapped('invoice_id').ids
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'guarantee_applied',
            'user_id': self.env.uid,
            'amount': total_apply,
            'guarantee_bal_before': bal_before,
            'guarantee_bal_after': bal_after,
            'receivable_before': recv_before,
            'receivable_after': recv_after,
            'credit_score_before': partner.credit_risk_score,
            'credit_score_after': partner.credit_risk_score,
            'move_id': move.id,
            'allocation_method': self.allocation_method,
            'applied_invoice_ids': [(6, 0, applied_invoice_ids)],
            'notes': _('Applied %s via %s allocation. Invoices: %s') % (
                total_apply, self.allocation_method, ', '.join(narration_lines),
            ),
        })

        partner.message_post(
            body=_('💰 Guarantee of %s applied to receivables by %s.\n'
                   'Method: %s\nInvoices: %s\n'
                   'Balance after: %s | Receivables after: %s') % (
                total_apply, self.env.user.name,
                self.allocation_method,
                ', '.join(narration_lines),
                bal_after, recv_after,
            ),
            message_type='notification',
        )

        return {'type': 'ir.actions.act_window_close'}


class GuaranteeApplyWizardLine(models.TransientModel):
    _name = 'guarantee.apply.wizard.line'
    _description = 'Apply Wizard Invoice Line'

    wizard_id = fields.Many2one(
        'guarantee.apply.wizard',
        ondelete='cascade',
    )
    currency_id = fields.Many2one(
        related='wizard_id.currency_id',
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Invoice',
    )
    invoice_date = fields.Date(
        string='Invoice Date',
    )
    due_date = fields.Date(
        string='Due Date',
    )
    outstanding = fields.Monetary(
        string='Outstanding',
        currency_field='currency_id',
    )
    apply_amount = fields.Monetary(
        string='Apply Amount',
        currency_field='currency_id',
    )
    age_days = fields.Integer(
        string='Age (Days)',
        compute='_compute_age',
    )

    def _compute_age(self):
        today = fields.Date.today()
        for line in self:
            if line.due_date:
                line.age_days = max(0, (today - line.due_date).days)
            else:
                line.age_days = 0
