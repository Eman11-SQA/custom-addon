# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from datetime import timedelta


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Credit Management Fields
    credit_limit_amount = fields.Monetary(
        string='Credit Limit',
        currency_field='currency_id',
        default=0.0,
        tracking=True,
        help="Restricts confirmation of any sales order that exceeds this value. "
             "If set to 0, no credit limit is assigned.",
    )
    total_credit_used = fields.Monetary(
        string='Total Credit Used',
        currency_field='currency_id',
        compute='_compute_total_credit_used',
        store=False,
        help="Computed based on confirmed sales orders, partially/completely "
             "delivered orders, and draft/unpaid invoices.",
    )
    credit_hold = fields.Boolean(
        string='Credit Hold',
        default=False,
        tracking=True,
        help="When enabled, the user cannot confirm any new sales orders for "
             "any amount and cannot process any open delivery orders.",
    )
    has_overdue_invoices = fields.Boolean(
        string='Has Overdue Invoices',
        compute='_compute_has_overdue_invoices',
        store=True,
        help="Automatically marked true when invoice(s) have not been paid by due date.",
    )
    override_credit_threshold = fields.Monetary(
        string='Override Credit Threshold',
        currency_field='currency_id',
        default=0.0,
        tracking=True,
        help="Allows sales orders below this threshold to be confirmed even when "
             "credit limit has been hit. If zero, no threshold exists.",
    )
    hold_delivery_till_payment = fields.Boolean(
        string='Hold Delivery Till Payment',
        default=False,
        tracking=True,
        help="If enabled, delivery orders will be held until payment is processed. "
             "Applies to all sales orders for this customer.",
    )
    is_partner_credit = fields.Boolean(
        string='Is Partner Credit',
        default=False,
        help="Enable to manage partner credit limits per company in multi-company setup.",
    )
    partner_credit_limit_ids = fields.One2many(
        'partner.credit.limit',
        'partner_id',
        string='Partner Credit Limits',
        help="Credit limits per company for multi-company setups.",
    )

    @api.depends_context('company')
    def _compute_total_credit_used(self):
        """Compute total credit used based on:
        - Confirmed sales orders (not yet invoiced)
        - Sales orders with items partially or completely delivered
        - Sales orders with draft invoice(s)
        - Sales orders with posted and unpaid invoice(s)
        """
        for partner in self:
            total = 0.0
            partner_ids = partner.ids + partner.child_ids.ids

            # 1. Confirmed/in-progress sale orders - uninvoiced amounts
            sale_orders = self.env['sale.order'].search([
                ('partner_id', 'in', partner_ids),
                ('state', 'in', ['sale', 'done']),
                ('company_id', '=', self.env.company.id),
            ])
            for order in sale_orders:
                total += order.amount_total - order.amount_invoiced

            # 2. Draft invoices (not yet posted)
            draft_invoices = self.env['account.move'].search([
                ('partner_id', 'in', partner_ids),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'draft'),
                ('company_id', '=', self.env.company.id),
            ])
            for invoice in draft_invoices:
                total += invoice.amount_total

            # 3. Posted and unpaid invoices
            unpaid_invoices = self.env['account.move'].search([
                ('partner_id', 'in', partner_ids),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('company_id', '=', self.env.company.id),
            ])
            for invoice in unpaid_invoices:
                total += invoice.amount_residual

            partner.total_credit_used = total

    @api.depends('invoice_ids.payment_state', 'invoice_ids.invoice_date_due')
    def _compute_has_overdue_invoices(self):
        """Check if partner has overdue invoices based on configured overdue days."""
        overdue_days = int(self.env['ir.config_parameter'].sudo().get_param(
            'credit_management.overdue_days', default='0'
        ))
        today = fields.Date.context_today(self)
        overdue_date = today - timedelta(days=overdue_days)

        for partner in self:
            partner_ids = partner.ids + partner.child_ids.ids
            overdue_invoices = self.env['account.move'].search_count([
                ('partner_id', 'in', partner_ids),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial']),
                ('invoice_date_due', '<=', overdue_date),
                ('company_id', '=', self.env.company.id),
            ])
            partner.has_overdue_invoices = overdue_invoices > 0

    def _get_credit_limit_for_company(self, company=None):
        """Get the credit limit for a specific company in multi-company setup."""
        self.ensure_one()
        if not company:
            company = self.env.company

        if self.is_partner_credit and self.partner_credit_limit_ids:
            company_limit = self.partner_credit_limit_ids.filtered(
                lambda l: l.company_id == company
            )
            if company_limit:
                return company_limit[0].credit_limit
        return self.credit_limit_amount

    def _check_credit_available(self, amount=0.0):
        """Check if credit is available for the given amount.
        Returns: (bool: is_allowed, str: warning_message)
        """
        self.ensure_one()
        partner = self.commercial_partner_id or self

        # Check Credit Hold first - cannot be overridden
        if partner.credit_hold:
            return False, _("Customer '%s' is on Credit Hold. No sales orders can be confirmed.") % partner.name

        credit_limit = partner._get_credit_limit_for_company()

        # If credit limit is 0, no limit is assigned
        if credit_limit == 0.0:
            return True, ''

        total_credit = partner.total_credit_used + amount

        # Check override credit threshold
        if partner.override_credit_threshold > 0 and amount <= partner.override_credit_threshold:
            return True, ''

        if total_credit > credit_limit:
            return False, _(
                "Customer '%s' has exceeded their credit limit.\n"
                "Credit Limit: %s\n"
                "Total Credit Used: %s\n"
                "Current Order Amount: %s\n"
                "Total After This Order: %s"
            ) % (
                partner.name,
                credit_limit,
                partner.total_credit_used,
                amount,
                total_credit,
            )

        return True, ''

    def action_update_overdue_invoices(self):
        """Scheduled action to update overdue invoices for all partners."""
        partners = self.search([])
        partners._compute_has_overdue_invoices()
