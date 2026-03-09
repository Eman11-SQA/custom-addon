from odoo import api, fields, models, _


class GuaranteeHistory(models.Model):
    _name = 'guarantee.history'
    _description = 'Guarantee Deposit History / Audit Log'
    _order = 'event_date desc, id desc'
    _rec_name = 'display_name'

    # ── Core Fields ───────────────────────────────────────────────────────
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        index=True,
        ondelete='cascade',
    )
    event_date = fields.Datetime(
        string='Event Date',
        required=True,
        default=fields.Datetime.now,
        index=True,
    )
    event_type = fields.Selection(
        selection=[
            ('deposit_received', 'Deposit Received'),
            ('limit_activated', 'Limit Activated'),
            ('limit_locked', 'Limit Locked'),
            ('limit_restored', 'Limit Restored'),
            ('guarantee_applied', 'Guarantee Applied'),
            ('guarantee_released', 'Guarantee Released'),
            ('credit_override', 'Credit Override'),
            ('limit_increase_requested', 'Limit Increase Requested'),
            ('limit_increase_approved', 'Limit Increase Approved'),
            ('limit_increase_rejected', 'Limit Increase Rejected'),
            ('risk_rating_changed', 'Risk Rating Changed'),
        ],
        string='Event Type',
        required=True,
        index=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='User',
        default=lambda self: self.env.uid,
    )

    # ── Amounts ───────────────────────────────────────────────────────────
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        related='partner_id.company_id',
        store=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
    )
    amount = fields.Monetary(
        string='Amount',
        currency_field='currency_id',
    )

    # ── Snapshot Values (captured at moment of event, NOT live) ────────────
    guarantee_bal_before = fields.Monetary(
        string='Guarantee Before',
        currency_field='currency_id',
        help='Guarantee balance at the moment of this event (snapshot)',
    )
    guarantee_bal_after = fields.Monetary(
        string='Guarantee After',
        currency_field='currency_id',
        help='Guarantee balance after this event (snapshot)',
    )
    receivable_before = fields.Monetary(
        string='Receivables Before',
        currency_field='currency_id',
        help='Outstanding receivables at the moment of this event (snapshot)',
    )
    receivable_after = fields.Monetary(
        string='Receivables After',
        currency_field='currency_id',
        help='Outstanding receivables after this event (snapshot)',
    )
    credit_score_before = fields.Integer(
        string='Score Before',
    )
    credit_score_after = fields.Integer(
        string='Score After',
    )

    # ── References ────────────────────────────────────────────────────────
    move_id = fields.Many2one(
        'account.move',
        string='Journal Entry',
        help='Related journal entry',
    )
    payment_id = fields.Many2one(
        'account.payment',
        string='Payment',
        help='Related payment record',
    )
    applied_invoice_ids = fields.Many2many(
        'account.move',
        'guarantee_history_applied_invoices_rel',
        'history_id', 'move_id',
        string='Applied Invoices',
        help='Invoices affected by this event',
    )

    # ── Notes ─────────────────────────────────────────────────────────────
    notes = fields.Text(
        string='Notes',
    )
    allocation_method = fields.Selection(
        selection=[
            ('fifo', 'FIFO'),
            ('largest', 'Largest First'),
            ('manual', 'Manual'),
        ],
        string='Allocation Method',
        help='Only applicable for guarantee_applied events',
    )

    # ── Display ───────────────────────────────────────────────────────────
    display_name = fields.Char(
        compute='_compute_display_name',
    )

    def _compute_display_name(self):
        type_labels = dict(self._fields['event_type'].selection)
        for record in self:
            record.display_name = '%s - %s - %s' % (
                record.event_date.strftime('%Y-%m-%d %H:%M') if record.event_date else '',
                type_labels.get(record.event_type, ''),
                record.partner_id.name or '',
            )
