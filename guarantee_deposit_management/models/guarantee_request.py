from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from dateutil.relativedelta import relativedelta


class GuaranteeRequest(models.Model):
    _name = 'guarantee.request'
    _description = 'Guarantee Deposit Request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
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
    guarantor_id = fields.Many2one(
        'res.partner',
        string='Guarantor',
        tracking=True,
        domain=[('is_guarantor', '=', True)],
        help='Guarantor backing this guarantee deposit',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='company_id.currency_id',
        store=True,
    )

    # ── Trigger & Amounts ─────────────────────────────────────────────────
    trigger = fields.Selection(
        selection=[
            ('initial', 'Initial Setup'),
            ('limit_increase', 'Limit Increase'),
        ],
        string='Trigger',
        required=True,
        tracking=True,
        default='initial',
    )
    required_amount = fields.Monetary(
        string='Required Amount',
        required=True,
        tracking=True,
        currency_field='currency_id',
    )
    collected_amount = fields.Monetary(
        string='Collected Amount',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    shortfall = fields.Monetary(
        string='Shortfall',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    previous_limit = fields.Monetary(
        string='Previous Limit',
        currency_field='currency_id',
        help='Credit limit before this request (used for gate logic)',
    )
    collection_rate = fields.Float(
        string='Collection Rate (%)',
        default=0.0,
        help='Monthly collection rate %. If 0, uses partner or system default.',
    )
    num_installments = fields.Integer(
        string='Number of Installments',
        compute='_compute_num_installments',
        store=True,
    )

    # ── Status ────────────────────────────────────────────────────────────
    status = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('in_progress', 'In Progress'),
            ('complete', 'Complete'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )

    # ── Collection Plan ───────────────────────────────────────────────────
    start_date = fields.Date(
        string='First Installment Date',
        default=fields.Date.context_today,
    )

    # ── Relational ────────────────────────────────────────────────────────
    installment_ids = fields.One2many(
        'guarantee.installment', 'request_id',
        string='Installments',
    )
    limit_increase_request_id = fields.Many2one(
        'guarantee.limit.increase.request',
        string='Limit Increase Request',
        help='Related limit increase request if trigger is limit_increase',
    )

    # ── Progress ──────────────────────────────────────────────────────────
    progress = fields.Float(
        string='Collection Progress',
        compute='_compute_amounts',
        store=True,
    )

    # ══════════════════════════════════════════════════════════════════════
    # COMPUTED METHODS
    # ══════════════════════════════════════════════════════════════════════

    @api.depends('installment_ids.received_amount', 'installment_ids.status', 'required_amount')
    def _compute_amounts(self):
        for request in self:
            collected = sum(request.installment_ids.mapped('received_amount'))
            request.collected_amount = collected
            request.shortfall = max(0.0, request.required_amount - collected)
            request.progress = (
                (collected / request.required_amount * 100.0)
                if request.required_amount else 0.0
            )

    @api.depends('required_amount', 'collection_rate')
    def _compute_num_installments(self):
        default_rate = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.default_collection_rate', default='20.0'
        ))
        for request in self:
            rate = request.collection_rate or default_rate
            if rate > 0 and request.required_amount > 0:
                import math
                request.num_installments = math.ceil(100.0 / rate)
            else:
                request.num_installments = 0

    # ══════════════════════════════════════════════════════════════════════
    # CRUD
    # ══════════════════════════════════════════════════════════════════════

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'guarantee.request'
                ) or 'New'
        return super().create(vals_list)

    # ══════════════════════════════════════════════════════════════════════
    # ACTIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_generate_installments(self):
        """Generate installment lines based on collection rate and amount."""
        self.ensure_one()
        if self.installment_ids:
            raise UserError(_('Installments already exist. Delete them first to regenerate.'))
        if not self.start_date:
            raise UserError(_('Please set the first installment date.'))

        default_rate = float(self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.default_collection_rate', default='20.0'
        ))
        rate = self.collection_rate or self.partner_id.credit_guarantee_rate or default_rate
        if rate <= 0:
            raise UserError(_('Collection rate must be greater than 0.'))

        installment_amount = self.required_amount * (rate / 100.0)
        remaining = self.required_amount
        sequence = 1
        current_date = self.start_date

        lines = []
        while remaining > 0.01:  # float precision
            amount = min(installment_amount, remaining)
            lines.append((0, 0, {
                'sequence': sequence,
                'planned_date': current_date,
                'planned_amount': amount,
                'received_amount': 0.0,
                'status': 'pending',
            }))
            remaining -= amount
            sequence += 1
            current_date += relativedelta(months=1)

        self.write({'installment_ids': lines})
        return True

    def action_confirm(self):
        """Confirm the request: generate guarantee invoices per installment."""
        self.ensure_one()
        if not self.installment_ids:
            raise UserError(_('Please generate installments before confirming.'))

        deposit_account_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id', default=False
        )
        if not deposit_account_id:
            raise UserError(_(
                'Guarantee Deposit Account not configured. '
                'Go to Settings > Accounting > Guarantee Deposit Configuration.'
            ))

        deposit_account = self.env['account.account'].browse(int(deposit_account_id))
        if not deposit_account.exists():
            raise UserError(_('Configured Guarantee Deposit Account does not exist.'))

        # Generate one invoice per installment
        for installment in self.installment_ids:
            if installment.invoice_id:
                continue  # already has invoice

            invoice = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': self.partner_id.id,
                'invoice_date': installment.planned_date,
                'invoice_date_due': installment.planned_date,
                'ref': '%s - Installment #%s' % (self.name, installment.sequence),
                'invoice_line_ids': [(0, 0, {
                    'name': 'Guarantee Deposit - %s Installment #%s' % (
                        self.name, installment.sequence
                    ),
                    'quantity': 1,
                    'price_unit': installment.planned_amount,
                    'account_id': deposit_account.id,
                    'tax_ids': [(5, 0, 0)],  # no taxes on security deposits
                })],
            })
            installment.invoice_id = invoice.id

        self.status = 'in_progress'

        # Log to history
        self.env['guarantee.history'].create({
            'partner_id': self.partner_id.id,
            'event_date': fields.Datetime.now(),
            'event_type': 'deposit_received',
            'user_id': self.env.uid,
            'amount': 0.0,
            'guarantee_bal_before': self.partner_id.guarantee_deposit_amount,
            'guarantee_bal_after': self.partner_id.guarantee_deposit_amount,
            'receivable_before': self.partner_id.total_receivable,
            'receivable_after': self.partner_id.total_receivable,
            'notes': _('Guarantee request %s confirmed. %s invoices generated.') % (
                self.name, len(self.installment_ids)
            ),
        })

        self.partner_id.message_post(
            body=_('Guarantee request %s confirmed with %s installments of %s each.') % (
                self.name, len(self.installment_ids),
                self.installment_ids[0].planned_amount if self.installment_ids else 0,
            ),
            message_type='notification',
        )

    def action_mark_complete(self):
        """Mark request as complete when all installments received."""
        self.ensure_one()
        if self.shortfall > 0:
            raise UserError(_(
                'Cannot mark complete. Shortfall of %s remains.'
            ) % self.shortfall)
        self.status = 'complete'

    def action_cancel(self):
        self.ensure_one()
        if self.collected_amount > 0:
            raise UserError(_(
                'Cannot cancel: %s has already been collected. '
                'Process a release instead.'
            ) % self.collected_amount)
        self.status = 'cancelled'

    def action_reset_to_draft(self):
        self.ensure_one()
        self.status = 'draft'

    # ══════════════════════════════════════════════════════════════════════
    # CRON: CHECK COMPLETION
    # ══════════════════════════════════════════════════════════════════════

    @api.model
    def _cron_check_completion(self):
        """Auto-mark requests as complete when all installments are received."""
        in_progress = self.search([('status', '=', 'in_progress')])
        for request in in_progress:
            if request.shortfall <= 0 and all(
                inst.status == 'received' for inst in request.installment_ids
            ):
                request.status = 'complete'
                request.partner_id.message_post(
                    body=_('🎉 Guarantee request %s is now complete! '
                           'Full amount of %s collected.') % (
                        request.name, request.required_amount
                    ),
                    message_type='notification',
                )
