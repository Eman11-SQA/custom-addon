from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import timedelta


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # ══════════════════════════════════════════════════════════════════════
    # GUARANTEE DEPOSIT FIELDS
    # ══════════════════════════════════════════════════════════════════════

    is_guarantor = fields.Boolean(
        string='Is Guarantor',
        default=False,
        help='Can be selected as guarantor on guarantee deposit requests',
    )
    credit_guarantee_rate = fields.Float(
        string='Collection Rate (%)',
        help='Monthly collection rate as % of guarantee (overrides default if set)',
        default=0.0,
    )

    # ── Computed Guarantee Fields ─────────────────────────────────────────
    required_guarantee_amount = fields.Monetary(
        string='Required Guarantee',
        compute='_compute_guarantee_fields',
        store=True,
        currency_field='currency_id',
        help='Total guarantee required = credit_limit_amount × guarantee rate',
    )
    guarantee_deposit_amount = fields.Monetary(
        string='Guarantee Held',
        compute='_compute_guarantee_balance',
        currency_field='currency_id',
        help='Live guarantee balance from accounting (liability account)',
    )
    guarantee_shortfall = fields.Monetary(
        string='Guarantee Shortfall',
        compute='_compute_guarantee_fields',
        store=True,
        currency_field='currency_id',
        help='Required guarantee minus held',
    )

    # ── Active Credit Limit & Lock ────────────────────────────────────────
    active_credit_limit = fields.Monetary(
        string='Active Credit Limit',
        compute='_compute_active_credit_limit',
        store=True,
        currency_field='currency_id',
        help='Actual usable limit (respects all lock conditions)',
    )
    limit_lock_reason = fields.Selection(
        selection=[
            ('no_installment', 'First Installment Not Received'),
            ('consecutive_overdue', 'Consecutive Missed Installments'),
            ('post_release_threshold', 'Guarantee Below Minimum Threshold'),
        ],
        string='Lock Reason',
        tracking=True,
    )
    limit_lock_date = fields.Datetime(
        string='Lock Date',
    )

    # ── Threshold Flags ───────────────────────────────────────────────────
    receivable_over_threshold = fields.Boolean(
        string='>70% Threshold',
        compute='_compute_threshold_flags',
        help='True if outstanding receivables exceed apply threshold',
    )
    release_eligible = fields.Boolean(
        string='Release Eligible',
        compute='_compute_threshold_flags',
        help='True if receivables = 0 and guarantee balance > 0',
    )
    utilization_percent = fields.Float(
        string='Utilization %',
        compute='_compute_threshold_flags',
        help='Outstanding receivables as percentage of credit limit',
    )

    # ── Credit Risk Score ─────────────────────────────────────────────────
    credit_risk_score = fields.Integer(
        string='Credit Score',
        compute='_compute_credit_risk_score',
        store=True,
        help='Internal risk score (0-100)',
    )
    credit_risk_rating = fields.Selection(
        selection=[
            ('excellent', 'Excellent'),
            ('good', 'Good'),
            ('moderate', 'Moderate'),
            ('high_risk', 'High Risk'),
        ],
        string='Risk Rating',
        compute='_compute_credit_risk_score',
        store=True,
    )

    # ── Total Receivable (from accounting) ─────────────────────────────────
    total_receivable = fields.Monetary(
        string='Total Receivable',
        compute='_compute_aging_buckets',
        currency_field='currency_id',
        help='Total outstanding receivables from posted, unreconciled move lines',
    )

    # ── Aging Buckets ─────────────────────────────────────────────────────
    aging_0_30 = fields.Monetary(
        string='0-30 Days',
        compute='_compute_aging_buckets',
        currency_field='currency_id',
    )
    aging_31_60 = fields.Monetary(
        string='31-60 Days',
        compute='_compute_aging_buckets',
        currency_field='currency_id',
    )
    aging_61_90 = fields.Monetary(
        string='61-90 Days',
        compute='_compute_aging_buckets',
        currency_field='currency_id',
    )
    aging_90_plus = fields.Monetary(
        string='90+ Days',
        compute='_compute_aging_buckets',
        currency_field='currency_id',
    )

    # ── Relational Fields ─────────────────────────────────────────────────
    guarantee_request_ids = fields.One2many(
        'guarantee.request', 'partner_id',
        string='Guarantee Requests',
    )
    guarantee_history_ids = fields.One2many(
        'guarantee.history', 'partner_id',
        string='Guarantee History',
    )

    # ── Counts for Smart Buttons ──────────────────────────────────────────
    guarantee_request_count = fields.Integer(
        compute='_compute_guarantee_counts',
    )
    guarantee_history_count = fields.Integer(
        compute='_compute_guarantee_counts',
    )
    overdue_installment_count = fields.Integer(
        string='Overdue Installments',
        compute='_compute_guarantee_counts',
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED METHODS
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('credit_limit_amount')
    def _compute_guarantee_fields(self):
        guarantee_rate = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.guarantee_rate', default='100.0'
        ))
        for partner in self:
            partner.required_guarantee_amount = partner.credit_limit_amount * (guarantee_rate / 100.0)
            partner.guarantee_shortfall = max(
                0.0, partner.required_guarantee_amount - partner.guarantee_deposit_amount
            )

    def _compute_guarantee_balance(self):
        """Compute live guarantee balance from accounting (liability account)."""
        deposit_account_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id', default=False
        )
        for partner in self:
            balance = 0.0
            if deposit_account_id:
                domain = [
                    ('partner_id', '=', partner.id),
                    ('account_id', '=', int(deposit_account_id)),
                    ('parent_state', '=', 'posted'),
                ]
                lines = self.env['account.move.line'].sudo().search(domain)
                # Credit on liability = deposit received; Debit = applied/released
                balance = sum(lines.mapped('credit')) - sum(lines.mapped('debit'))
            partner.guarantee_deposit_amount = max(0.0, balance)

    @api.depends(
        'credit_limit_amount',
        'limit_lock_reason',
        'guarantee_request_ids.status',
        'guarantee_request_ids.installment_ids.status',
    )
    def _compute_active_credit_limit(self):
        """
        Compute the actual usable credit limit considering all lock conditions:
        1. First-installment gate (per guarantee request)
        2. Consecutive-miss lock
        3. Post-release threshold lock
        """
        for partner in self:
            # If explicitly locked for any reason, active limit = 0
            if partner.limit_lock_reason:
                partner.active_credit_limit = 0.0
                continue

            # Check first-installment gate for in-progress requests
            active_requests = partner.guarantee_request_ids.filtered(
                lambda r: r.status == 'in_progress'
            )
            if active_requests:
                # Check the latest (most recent) request
                latest_request = active_requests.sorted('create_date', reverse=True)[:1]
                first_received = any(
                    inst.status == 'received'
                    for inst in latest_request.installment_ids
                )
                if not first_received:
                    # Lock: first installment not yet received
                    # Active limit = previous limit (before this request)
                    partner.active_credit_limit = latest_request.previous_limit or 0.0
                    continue

            partner.active_credit_limit = partner.credit_limit_amount

    def _compute_threshold_flags(self):
        """Compute apply eligibility, release eligibility, and utilization %."""
        apply_threshold = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.apply_threshold', default='70.0'
        ))
        for partner in self:
            receivable = partner.total_receivable
            limit = partner.credit_limit_amount or 1.0  # avoid division by zero

            partner.utilization_percent = (receivable / limit) * 100.0 if limit else 0.0
            partner.receivable_over_threshold = (
                partner.utilization_percent > apply_threshold
                and partner.guarantee_deposit_amount > 0
            )
            partner.release_eligible = (
                receivable <= 0.0
                and partner.guarantee_deposit_amount > 0
            )

    @api.depends(
        'guarantee_history_ids',
        'guarantee_request_ids.installment_ids.status',
        'guarantee_request_ids.status',
    )
    def _compute_credit_risk_score(self):
        """
        Compute internal credit risk score (0-100).
        Scoring:
            +30  Base score
            +20  All installments on time (no overdue ever)
            +15  Guarantee fully collected (shortfall = 0)
            +10  Utilization consistently < 50%
            +10  Account age > 12 months
            +15  No locks in last 6 months
        Deductions:
            -10  Per overdue installment in last 6 months
            -20  Per consecutive-miss lock event
            -15  Per post-release lock event
            -5   Per late goods invoice payment in last 6 months
        """
        six_months_ago = fields.Datetime.now() - timedelta(days=180)

        for partner in self:
            score = 30  # base

            # All installments on time?
            all_installments = partner.guarantee_request_ids.mapped('installment_ids')
            has_any_overdue = any(inst.status == 'overdue' for inst in all_installments)
            if all_installments and not has_any_overdue:
                score += 20

            # Guarantee fully collected?
            if partner.required_guarantee_amount > 0 and partner.guarantee_shortfall <= 0:
                score += 15

            # Utilization < 50%?
            if partner.credit_limit_amount > 0:
                util = (partner.total_receivable / partner.credit_limit_amount) * 100.0
                if util < 50.0:
                    score += 10

            # Account age > 12 months?
            if partner.create_date and (fields.Datetime.now() - partner.create_date).days > 365:
                score += 10

            # No locks in last 6 months?
            recent_locks = partner.guarantee_history_ids.filtered(
                lambda h: h.event_type == 'limit_locked' and h.event_date >= six_months_ago
            )
            if not recent_locks:
                score += 15

            # Deductions: overdue installments in last 6 months
            recent_overdue = all_installments.filtered(
                lambda i: i.status == 'overdue'
                and i.planned_date
                and i.planned_date >= (fields.Date.today() - timedelta(days=180))
            )
            score -= len(recent_overdue) * 10

            # Deductions: lock events
            consecutive_locks = partner.guarantee_history_ids.filtered(
                lambda h: h.event_type == 'limit_locked'
                and h.notes and 'consecutive' in (h.notes or '').lower()
                and h.event_date >= six_months_ago
            )
            score -= len(consecutive_locks) * 20

            post_release_locks = partner.guarantee_history_ids.filtered(
                lambda h: h.event_type == 'limit_locked'
                and h.notes and 'threshold' in (h.notes or '').lower()
                and h.event_date >= six_months_ago
            )
            score -= len(post_release_locks) * 15

            # Clamp to 0-100
            score = max(0, min(100, score))
            partner.credit_risk_score = score

            # Rating bracket
            if score >= 80:
                partner.credit_risk_rating = 'excellent'
            elif score >= 60:
                partner.credit_risk_rating = 'good'
            elif score >= 40:
                partner.credit_risk_rating = 'moderate'
            else:
                partner.credit_risk_rating = 'high_risk'

    def _compute_aging_buckets(self):
        """Compute receivable aging buckets from posted, unreconciled move lines."""
        today = fields.Date.today()
        for partner in self:
            domain = [
                ('partner_id', '=', partner.id),
                ('account_id.account_type', '=', 'asset_receivable'),
                ('parent_state', '=', 'posted'),
                ('reconciled', '=', False),
                ('amount_residual', '>', 0),
            ]
            lines = self.env['account.move.line'].sudo().search(domain)

            bucket_0_30 = 0.0
            bucket_31_60 = 0.0
            bucket_61_90 = 0.0
            bucket_90_plus = 0.0

            for line in lines:
                maturity = line.date_maturity or line.date
                age = (today - maturity).days if maturity else 0
                residual = line.amount_residual

                if age <= 30:
                    bucket_0_30 += residual
                elif age <= 60:
                    bucket_31_60 += residual
                elif age <= 90:
                    bucket_61_90 += residual
                else:
                    bucket_90_plus += residual

            partner.aging_0_30 = bucket_0_30
            partner.aging_31_60 = bucket_31_60
            partner.aging_61_90 = bucket_61_90
            partner.aging_90_plus = bucket_90_plus
            partner.total_receivable = bucket_0_30 + bucket_31_60 + bucket_61_90 + bucket_90_plus

    def _compute_guarantee_counts(self):
        for partner in self:
            partner.guarantee_request_count = len(partner.guarantee_request_ids)
            partner.guarantee_history_count = len(partner.guarantee_history_ids)
            all_installments = partner.guarantee_request_ids.mapped('installment_ids')
            partner.overdue_installment_count = len(
                all_installments.filtered(lambda i: i.status == 'overdue')
            )

    # ══════════════════════════════════════════════════════════════════════
    # SMART BUTTON ACTIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_view_guarantee_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Guarantee Requests'),
            'res_model': 'guarantee.request',
            'view_mode': 'list,form,kanban',
            'domain': [('partner_id', '=', self.id)],
            'context': {'default_partner_id': self.id},
        }

    def action_view_guarantee_history(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Guarantee History'),
            'res_model': 'guarantee.history',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
        }

    def action_view_overdue_installments(self):
        self.ensure_one()
        installment_ids = self.guarantee_request_ids.mapped('installment_ids').filtered(
            lambda i: i.status in ('overdue', 'grace')
        ).ids
        return {
            'type': 'ir.actions.act_window',
            'name': _('Overdue Installments'),
            'res_model': 'guarantee.installment',
            'view_mode': 'list,form',
            'domain': [('id', 'in', installment_ids)],
        }

    def action_open_apply_wizard(self):
        self.ensure_one()
        if not self.receivable_over_threshold:
            raise UserError(_(
                'Apply is not available. Receivables must exceed the threshold '
                'and guarantee balance must be greater than zero.'
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Apply Guarantee to Receivables'),
            'res_model': 'guarantee.apply.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_partner_id': self.id},
        }

    def action_open_release_wizard(self):
        self.ensure_one()
        if not self.release_eligible:
            raise UserError(_(
                'Release is not available. Outstanding receivables must be zero '
                'and guarantee balance must be greater than zero.'
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Release Guarantee Deposit'),
            'res_model': 'guarantee.release.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_partner_id': self.id},
        }

    def action_restore_credit_limit(self):
        """Manual Credit Manager action to restore a locked credit limit."""
        self.ensure_one()
        if not self.limit_lock_reason:
            raise UserError(_('Credit limit is not currently locked.'))

        old_lock = self.limit_lock_reason

        self.write({
            'limit_lock_reason': False,
            'limit_lock_date': False,
        })

        # Log to history
        self.env['guarantee.history'].create({
            'partner_id': self.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'limit_restored',
            'user_id': self.env.uid,
            'guarantee_bal_before': self.guarantee_deposit_amount,
            'guarantee_bal_after': self.guarantee_deposit_amount,
            'receivable_before': self.total_receivable,
            'receivable_after': self.total_receivable,
            'credit_score_before': self.credit_risk_score,
            'credit_score_after': self.credit_risk_score,
            'notes': _('Lock reason was: %s. Manually restored by Credit Manager.') % old_lock,
        })

        # Post to chatter
        self.message_post(
            body=_('Credit limit restored by %s. Previous lock reason: %s')
            % (self.env.user.name, old_lock),
            message_type='notification',
        )

    # ══════════════════════════════════════════════════════════════════════
    # LOCK METHODS (called by cron and wizards)
    # ══════════════════════════════════════════════════════════════════════

    def _apply_credit_lock(self, reason, notes=''):
        """Apply a credit lock to this partner."""
        self.ensure_one()
        if self.limit_lock_reason:
            return  # already locked

        score_before = self.credit_risk_score
        self.write({
            'limit_lock_reason': reason,
            'limit_lock_date': fields.Datetime.now(),
        })

        self.env['guarantee.history'].create({
            'partner_id': self.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'limit_locked',
            'user_id': self.env.uid,
            'guarantee_bal_before': self.guarantee_deposit_amount,
            'guarantee_bal_after': self.guarantee_deposit_amount,
            'receivable_before': self.total_receivable,
            'receivable_after': self.total_receivable,
            'credit_score_before': score_before,
            'credit_score_after': self.credit_risk_score,
            'notes': notes or dict(self._fields['limit_lock_reason'].selection).get(reason, ''),
        })

        self.message_post(
            body=_('⚠️ Credit limit LOCKED. Reason: %s') % (notes or reason),
            message_type='notification',
        )
