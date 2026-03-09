from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import timedelta


class GuaranteeInstallment(models.Model):
    _name = 'guarantee.installment'
    _description = 'Guarantee Installment'
    _order = 'planned_date asc, sequence asc'
    _rec_name = 'display_name'

    # ── Core Fields ───────────────────────────────────────────────────────
    request_id = fields.Many2one(
        'guarantee.request',
        string='Guarantee Request',
        required=True,
        ondelete='cascade',
        index=True,
    )
    partner_id = fields.Many2one(
        related='request_id.partner_id',
        store=True,
        index=True,
    )
    company_id = fields.Many2one(
        related='request_id.company_id',
        store=True,
    )
    currency_id = fields.Many2one(
        related='request_id.currency_id',
        store=True,
    )
    sequence = fields.Integer(
        string='#',
        default=10,
    )

    # ── Plan & Actual ─────────────────────────────────────────────────────
    planned_date = fields.Date(
        string='Due Date',
        required=True,
    )
    planned_amount = fields.Monetary(
        string='Planned Amount',
        required=True,
        currency_field='currency_id',
    )
    received_amount = fields.Monetary(
        string='Received Amount',
        currency_field='currency_id',
        default=0.0,
    )

    # ── Status ────────────────────────────────────────────────────────────
    status = fields.Selection(
        selection=[
            ('pending', 'Pending'),
            ('grace', 'Grace Period'),
            ('overdue', 'Overdue'),
            ('partial', 'Partial'),
            ('received', 'Received'),
        ],
        string='Status',
        default='pending',
        tracking=True,
    )

    # ── Linked Documents ──────────────────────────────────────────────────
    invoice_id = fields.Many2one(
        'account.move',
        string='Guarantee Invoice',
        help='Auto-generated guarantee invoice for this installment',
    )
    payment_id = fields.Many2one(
        'account.payment',
        string='Payment',
        help='Payment that settled this installment',
    )

    # ── Computed ──────────────────────────────────────────────────────────
    remaining_amount = fields.Monetary(
        string='Remaining',
        compute='_compute_remaining',
        currency_field='currency_id',
    )
    days_overdue = fields.Integer(
        string='Days Overdue',
        compute='_compute_days_overdue',
    )
    display_name = fields.Char(
        compute='_compute_display_name',
    )
    invoice_state = fields.Selection(
        related='invoice_id.state',
        string='Invoice Status',
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED
    # ══════════════════════════════════════════════════════════════════════

    def _compute_remaining(self):
        for inst in self:
            inst.remaining_amount = max(0.0, inst.planned_amount - inst.received_amount)

    def _compute_days_overdue(self):
        today = fields.Date.today()
        for inst in self:
            if inst.planned_date and today > inst.planned_date and inst.status != 'received':
                inst.days_overdue = (today - inst.planned_date).days
            else:
                inst.days_overdue = 0

    def _compute_display_name(self):
        for inst in self:
            inst.display_name = '%s - #%s (%s)' % (
                inst.request_id.name or '',
                inst.sequence,
                dict(inst._fields['status'].selection).get(inst.status, ''),
            )

    # ══════════════════════════════════════════════════════════════════════
    # ACTIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_mark_received(self):
        """Manually mark installment as received (with full amount)."""
        for inst in self:
            if inst.status == 'received':
                continue
            old_status = inst.status
            inst.write({
                'received_amount': inst.planned_amount,
                'status': 'received',
            })
            inst._post_receive_actions()

    def action_view_invoice(self):
        """Open the linked guarantee invoice."""
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_('No guarantee invoice linked to this installment.'))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _post_receive_actions(self):
        """Actions after an installment is marked as received."""
        self.ensure_one()
        partner = self.partner_id

        # Log to history
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'deposit_received',
            'user_id': self.env.uid,
            'amount': self.received_amount,
            'guarantee_bal_before': partner.guarantee_deposit_amount - self.received_amount,
            'guarantee_bal_after': partner.guarantee_deposit_amount,
            'receivable_before': partner.total_receivable,
            'receivable_after': partner.total_receivable,
            'payment_id': self.payment_id.id if self.payment_id else False,
            'notes': _('Installment #%s of %s (%s) received. Amount: %s') % (
                self.sequence, self.request_id.name,
                self.request_id.get_trigger_display() if hasattr(self.request_id, 'get_trigger_display') else self.request_id.trigger,
                self.received_amount,
            ),
        })

        # Check if this is the first installment → activate limit
        request = self.request_id
        received_installments = request.installment_ids.filtered(
            lambda i: i.status == 'received'
        )
        if len(received_installments) == 1 and received_installments[0].id == self.id:
            # This is the first received installment — limit activation gate
            self.env['guarantee.history'].create({
                'partner_id': partner.id,
                'event_date': fields.Datetime.now(),
                'event_type': 'limit_activated',
                'user_id': self.env.uid,
                'guarantee_bal_before': partner.guarantee_deposit_amount,
                'guarantee_bal_after': partner.guarantee_deposit_amount,
                'notes': _('First installment received on %s. Credit limit activated to %s.') % (
                    request.name, partner.credit_limit_amount,
                ),
            })
            partner.message_post(
                body=_('✅ Credit limit activated! First installment of %s received on %s.') % (
                    self.received_amount, request.name,
                ),
                message_type='notification',
            )

        # Check request completion
        if all(i.status == 'received' for i in request.installment_ids):
            request.status = 'complete'

    # ══════════════════════════════════════════════════════════════════════
    # CRON: UPDATE STATUSES + CONSECUTIVE MISS CHECK
    # ══════════════════════════════════════════════════════════════════════

    @api.model
    def _cron_update_installment_statuses(self):
        """
        Nightly cron to:
        1. Update installment statuses (pending → grace → overdue)
        2. Check consecutive overdue → lock credit limit
        """
        today = fields.Date.today()
        grace_days = int(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.grace_period_days', default='7'
        ))
        consecutive_threshold = int(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.consecutive_miss_lock', default='2'
        ))

        # ── Step 1: Update statuses ──────────────────────────────────────
        pending_or_grace = self.search([
            ('status', 'in', ['pending', 'grace']),
            ('request_id.status', '=', 'in_progress'),
        ])

        for inst in pending_or_grace:
            if not inst.planned_date:
                continue

            grace_deadline = inst.planned_date + timedelta(days=grace_days)

            if today > grace_deadline and inst.received_amount < inst.planned_amount:
                # Past grace period → overdue
                if inst.received_amount > 0:
                    inst.status = 'partial'
                else:
                    inst.status = 'overdue'
            elif today > inst.planned_date and inst.received_amount < inst.planned_amount:
                # Past due date but within grace → grace
                inst.status = 'grace'

        # ── Step 2: Consecutive overdue check per partner ────────────────
        active_requests = self.env['guarantee.request'].search([
            ('status', '=', 'in_progress'),
        ])

        checked_partners = set()
        for request in active_requests:
            partner = request.partner_id
            if partner.id in checked_partners:
                continue
            checked_partners.add(partner.id)

            if partner.limit_lock_reason:
                continue  # already locked

            # Gather all installments across all requests for this partner
            all_installments = partner.guarantee_request_ids.filtered(
                lambda r: r.status == 'in_progress'
            ).mapped('installment_ids').sorted('planned_date')

            consecutive = 0
            max_consecutive = 0
            for inst in all_installments:
                if inst.status == 'overdue':
                    consecutive += 1
                    max_consecutive = max(max_consecutive, consecutive)
                else:
                    consecutive = 0

            if max_consecutive >= consecutive_threshold:
                # Find the overdue installment references for the lock message
                overdue_refs = all_installments.filtered(
                    lambda i: i.status == 'overdue'
                ).mapped(lambda i: '#%s (due %s)' % (i.sequence, i.planned_date))

                partner._apply_credit_lock(
                    reason='consecutive_overdue',
                    notes=_('%s consecutive overdue installments detected. Overdue: %s') % (
                        max_consecutive, ', '.join(overdue_refs[:5]),
                    ),
                )

    # ══════════════════════════════════════════════════════════════════════
    # CRON: SEND SMS REMINDERS
    # ══════════════════════════════════════════════════════════════════════

    @api.model
    def _cron_send_installment_reminders(self):
        """Send SMS reminders N days before installment due date."""
        enable_sms = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.enable_sms', default='False'
        )
        if enable_sms != 'True':
            return

        reminder_days = int(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.sms_reminder_days', default='3'
        ))
        today = fields.Date.today()
        target_date = today + timedelta(days=reminder_days)

        upcoming = self.search([
            ('status', '=', 'pending'),
            ('planned_date', '=', target_date),
            ('request_id.status', '=', 'in_progress'),
        ])

        for inst in upcoming:
            partner = inst.partner_id
            if not partner.mobile and not partner.phone:
                continue

            phone = partner.mobile or partner.phone
            body = _(
                'Reminder: Guarantee installment of %s %s due on %s. '
                'Please arrange payment. — %s'
            ) % (
                inst.currency_id.symbol,
                inst.planned_amount,
                inst.planned_date.strftime('%d %b %Y'),
                inst.company_id.name,
            )

            try:
                self.env['sms.sms'].sudo().create({
                    'number': phone,
                    'body': body,
                }).send()
            except Exception:
                pass  # Don't block cron on SMS failures
