from odoo import api, fields, models, _


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    guarantee_installment_id = fields.Many2one(
        'guarantee.installment',
        string='Guarantee Installment',
        help='If this payment is for a guarantee installment, link it here',
    )

    def action_post(self):
        """Override to auto-detect and update guarantee installments."""
        res = super().action_post()

        for payment in self:
            if payment.payment_type != 'inbound' or payment.partner_type != 'customer':
                continue

            # Check if this payment is reconciled against a guarantee invoice
            # This is handled automatically by Odoo's reconciliation engine
            # when the user pays against the guarantee invoice.
            # We also check if explicitly linked to an installment.
            if payment.guarantee_installment_id:
                installment = payment.guarantee_installment_id
                if installment.status != 'received':
                    installment.write({
                        'received_amount': installment.planned_amount,
                        'status': 'received',
                        'payment_id': payment.id,
                    })
                    installment._post_receive_actions()

        return res


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def reconcile(self):
        """Override reconcile to detect guarantee invoice payments."""
        res = super().reconcile()

        # After reconciliation, check if any guarantee invoices were paid
        deposit_account_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id', default=False
        )
        if not deposit_account_id:
            return res

        for line in self:
            if (
                line.move_id.move_type == 'out_invoice'
                and line.account_id.id == int(deposit_account_id)
                and line.move_id.payment_state in ('paid', 'in_payment')
            ):
                # Find the installment linked to this invoice
                installment = self.env['guarantee.installment'].search([
                    ('invoice_id', '=', line.move_id.id),
                    ('status', '!=', 'received'),
                ], limit=1)

                if installment:
                    # Find the payment that reconciled this
                    payment = False
                    if line.matched_credit_ids:
                        credit_line = line.matched_credit_ids[0].credit_move_id
                        if credit_line.payment_id:
                            payment = credit_line.payment_id

                    installment.write({
                        'received_amount': installment.planned_amount,
                        'status': 'received',
                        'payment_id': payment.id if payment else False,
                    })
                    installment._post_receive_actions()

        return res
