from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class GuaranteeLimitIncreaseRequest(models.Model):
    _name = 'guarantee.limit.increase.request'
    _description = 'Credit Limit Increase Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'
    _rec_name = 'name'

    # ── Core Fields ───────────────────────────────────────────────────────
    name = fields.Char(
        string='Reference',
        readonly=True,
        default='New',
        copy=False,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        required=True,
        tracking=True,
        domain=[('is_partner_credit', '=', True)],
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
    )

    # ── Limit Details ─────────────────────────────────────────────────────
    current_limit = fields.Monetary(
        string='Current Limit',
        currency_field='currency_id',
    )
    requested_limit = fields.Monetary(
        string='Requested Limit',
        required=True,
        tracking=True,
        currency_field='currency_id',
    )
    increase_amount = fields.Monetary(
        string='Increase Amount',
        compute='_compute_increase',
        store=True,
        currency_field='currency_id',
    )
    additional_guarantee_required = fields.Monetary(
        string='Additional Guarantee Required',
        compute='_compute_increase',
        store=True,
        currency_field='currency_id',
    )

    # ── Current Customer Snapshot ─────────────────────────────────────────
    current_guarantee_held = fields.Monetary(
        string='Current Guarantee Held',
        currency_field='currency_id',
    )
    current_receivables = fields.Monetary(
        string='Current Receivables',
        currency_field='currency_id',
    )
    current_credit_score = fields.Integer(
        string='Credit Score',
    )
    current_risk_rating = fields.Selection(
        related='partner_id.credit_risk_rating',
    )
    shortfall_on_existing = fields.Monetary(
        string='Existing Shortfall',
        currency_field='currency_id',
        help='Shortfall on the current guarantee (before increase)',
    )

    # ── Approval Fields ───────────────────────────────────────────────────
    shortfall_percentage = fields.Float(
        string='Shortfall % of Increase',
        compute='_compute_shortfall_percentage',
        store=True,
    )
    requires_cfo = fields.Boolean(
        string='Requires CFO Approval',
        compute='_compute_shortfall_percentage',
        store=True,
    )
    requested_by = fields.Many2one(
        'res.users',
        string='Requested By',
        default=lambda self: self.env.uid,
        tracking=True,
    )
    cm_approved_by = fields.Many2one(
        'res.users',
        string='CM Approved By',
        tracking=True,
    )
    cm_approved_date = fields.Datetime(
        string='CM Approval Date',
    )
    cm_notes = fields.Text(
        string='CM Notes',
    )
    cfo_approved_by = fields.Many2one(
        'res.users',
        string='CFO Approved By',
        tracking=True,
    )
    cfo_approved_date = fields.Datetime(
        string='CFO Approval Date',
    )
    cfo_notes = fields.Text(
        string='CFO Notes',
    )
    rejection_reason = fields.Text(
        string='Rejection Reason',
    )

    # ── Collection Plan for New Guarantee ─────────────────────────────────
    collection_rate = fields.Float(
        string='Collection Rate (%)',
        default=0.0,
        help='Monthly collection rate for the additional guarantee. 0 = use default.',
    )
    notes = fields.Text(
        string='Request Notes',
        help='Justification for the limit increase',
    )

    # ── Resulting Guarantee Request ───────────────────────────────────────
    guarantee_request_id = fields.Many2one(
        'guarantee.request',
        string='Guarantee Request',
        help='The guarantee request created after approval',
    )

    # ── State Machine ─────────────────────────────────────────────────────
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('pending_cm', 'Pending Credit Manager'),
            ('pending_cfo', 'Pending CFO'),
            ('approved', 'Approved'),
            ('activated', 'Activated'),
            ('rejected', 'Rejected'),
        ],
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('current_limit', 'requested_limit')
    def _compute_increase(self):
        guarantee_rate = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.guarantee_rate', default='100.0'
        ))
        for rec in self:
            rec.increase_amount = max(0.0, rec.requested_limit - rec.current_limit)
            rec.additional_guarantee_required = rec.increase_amount * (guarantee_rate / 100.0)

    @api.depends('additional_guarantee_required', 'increase_amount')
    def _compute_shortfall_percentage(self):
        cm_ceiling = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.cm_approval_ceiling', default='50.0'
        ))
        for rec in self:
            if rec.increase_amount > 0:
                # Shortfall on the additional guarantee is always 100% at request time
                # (new guarantee hasn't been collected yet)
                rec.shortfall_percentage = 100.0
            else:
                rec.shortfall_percentage = 0.0
            rec.requires_cfo = rec.shortfall_percentage > cm_ceiling

    # ══════════════════════════════════════════════════════════════════════
    # CRUD
    # ══════════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'guarantee.limit.increase.request'
                ) or 'New'
        return super().create(vals_list)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.current_limit = self.partner_id.credit_limit_amount
            self.current_guarantee_held = self.partner_id.guarantee_deposit_amount
            self.current_receivables = self.partner_id.total_receivable
            self.current_credit_score = self.partner_id.credit_risk_score
            self.shortfall_on_existing = self.partner_id.guarantee_shortfall

    # ══════════════════════════════════════════════════════════════════════
    # STATE TRANSITIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_submit(self):
        """Submit for approval. Validates hard blocks."""
        self.ensure_one()
        partner = self.partner_id

        # Hard block: No collection plan exists
        if not partner.guarantee_request_ids:
            raise UserError(_(
                'Cannot submit: No guarantee collection plan exists for %s. '
                'Create an initial guarantee request first.'
            ) % partner.name)

        # Hard block: Zero installments received on existing plan
        existing_received = partner.guarantee_request_ids.mapped('installment_ids').filtered(
            lambda i: i.status == 'received'
        )
        if not existing_received:
            raise UserError(_(
                'Cannot submit: No installments have been received yet. '
                'At least one installment must be collected before requesting a limit increase.'
            ))

        if self.requested_limit <= self.current_limit:
            raise UserError(_(
                'Requested limit (%s) must be greater than current limit (%s).'
            ) % (self.requested_limit, self.current_limit))

        # Snapshot current state
        self.write({
            'current_guarantee_held': partner.guarantee_deposit_amount,
            'current_receivables': partner.total_receivable,
            'current_credit_score': partner.credit_risk_score,
            'shortfall_on_existing': partner.guarantee_shortfall,
            'state': 'pending_cm',
        })

        # Log to history
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'limit_increase_requested',
            'user_id': self.env.uid,
            'amount': self.increase_amount,
            'guarantee_bal_before': partner.guarantee_deposit_amount,
            'guarantee_bal_after': partner.guarantee_deposit_amount,
            'receivable_before': partner.total_receivable,
            'receivable_after': partner.total_receivable,
            'notes': _('Limit increase requested: %s → %s. Ref: %s') % (
                self.current_limit, self.requested_limit, self.name,
            ),
        })

        # Schedule activity for Credit Manager
        credit_manager_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.credit_manager_id', default=False
        )
        if credit_manager_id:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=int(credit_manager_id),
                summary=_('Limit increase approval needed: %s (%s → %s)') % (
                    partner.name, self.current_limit, self.requested_limit,
                ),
            )

    def action_cm_approve(self):
        """Credit Manager approves. Routes to CFO if needed."""
        self.ensure_one()
        self.write({
            'cm_approved_by': self.env.uid,
            'cm_approved_date': fields.Datetime.now(),
        })
        self.activity_feedback(['mail.mail_activity_data_todo'])

        if self.requires_cfo:
            self.state = 'pending_cfo'
            # TODO: Schedule activity for CFO user (configurable)
        else:
            self._finalize_approval()

    def action_cfo_approve(self):
        """CFO approves the request."""
        self.ensure_one()
        self.write({
            'cfo_approved_by': self.env.uid,
            'cfo_approved_date': fields.Datetime.now(),
        })
        self.activity_feedback(['mail.mail_activity_data_todo'])
        self._finalize_approval()

    def _finalize_approval(self):
        """Create the new guarantee request and update the credit limit."""
        self.ensure_one()
        partner = self.partner_id

        # Update credit limit
        partner.credit_limit_amount = self.requested_limit

        # Create new guarantee request for the additional amount
        guarantee_request = self.env['guarantee.request'].create({
            'partner_id': partner.id,
            'trigger': 'limit_increase',
            'required_amount': self.additional_guarantee_required,
            'previous_limit': self.current_limit,
            'collection_rate': self.collection_rate,
            'limit_increase_request_id': self.id,
        })

        self.write({
            'state': 'approved',
            'guarantee_request_id': guarantee_request.id,
        })

        # Log
        self.env['guarantee.history'].create({
            'partner_id': partner.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'limit_increase_approved',
            'user_id': self.env.uid,
            'amount': self.increase_amount,
            'guarantee_bal_before': partner.guarantee_deposit_amount,
            'guarantee_bal_after': partner.guarantee_deposit_amount,
            'notes': _('Limit increase approved: %s → %s. '
                       'CM: %s. CFO: %s. New guarantee request: %s') % (
                self.current_limit, self.requested_limit,
                self.cm_approved_by.name or 'N/A',
                self.cfo_approved_by.name or 'N/A',
                guarantee_request.name,
            ),
        })

        partner.message_post(
            body=_('Credit limit increased from %s to %s. '
                   'New guarantee request %s created. '
                   'Limit will activate after first installment is received.') % (
                self.current_limit, self.requested_limit, guarantee_request.name,
            ),
            message_type='notification',
        )

    def action_reject(self):
        """Reject the limit increase request."""
        self.ensure_one()
        if not self.rejection_reason:
            raise UserError(_('Please provide a rejection reason.'))

        self.state = 'rejected'
        self.activity_feedback(['mail.mail_activity_data_todo'])

        self.env['guarantee.history'].create({
            'partner_id': self.partner_id.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'limit_increase_rejected',
            'user_id': self.env.uid,
            'amount': self.increase_amount,
            'notes': _('Limit increase rejected. Reason: %s') % self.rejection_reason,
        })

    def action_reset_to_draft(self):
        self.ensure_one()
        self.state = 'draft'
