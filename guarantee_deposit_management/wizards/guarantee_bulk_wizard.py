import base64
import csv
import io
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class GuaranteeBulkPaymentImportWizard(models.TransientModel):
    _name = 'guarantee.bulk.payment.import.wizard'
    _description = 'Bulk Guarantee Payment Import'

    # ── Upload ────────────────────────────────────────────────────────────
    csv_file = fields.Binary(
        string='CSV File',
        required=True,
        help='CSV with columns: Customer Name, Amount, Payment Date, Payment Reference, Bank Reference',
    )
    csv_filename = fields.Char(
        string='Filename',
    )

    # ── Options ───────────────────────────────────────────────────────────
    journal_id = fields.Many2one(
        'account.journal',
        string='Payment Journal',
        domain=[('type', 'in', ['bank', 'cash'])],
        required=True,
    )
    auto_match = fields.Boolean(
        string='Auto-Match to Installments',
        default=True,
        help='Automatically match payments to the next pending/overdue installment for each customer',
    )

    # ── Results ───────────────────────────────────────────────────────────
    result_message = fields.Text(
        string='Import Result',
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ('upload', 'Upload'),
            ('preview', 'Preview'),
            ('done', 'Done'),
        ],
        default='upload',
    )
    preview_line_ids = fields.One2many(
        'guarantee.bulk.payment.import.line', 'wizard_id',
        string='Preview Lines',
    )

    # ══════════════════════════════════════════════════════════════════════
    # ACTIONS
    # ══════════════════════════════════════════════════════════════════════

    def action_preview(self):
        """Parse CSV and show preview before importing."""
        self.ensure_one()
        if not self.csv_file:
            raise UserError(_('Please upload a CSV file.'))

        try:
            content = base64.b64decode(self.csv_file).decode('utf-8-sig')
        except Exception as e:
            raise UserError(_('Could not read CSV file: %s') % str(e))

        reader = csv.DictReader(io.StringIO(content))
        required_cols = {'Customer Name', 'Amount', 'Payment Date'}
        if not required_cols.issubset(set(reader.fieldnames or [])):
            raise UserError(_(
                'CSV must contain columns: Customer Name, Amount, Payment Date. '
                'Optional: Payment Reference, Bank Reference.\n'
                'Found columns: %s'
            ) % ', '.join(reader.fieldnames or []))

        lines = []
        row_num = 1
        for row in reader:
            row_num += 1
            customer_name = (row.get('Customer Name') or '').strip()
            amount_str = (row.get('Amount') or '0').strip()
            date_str = (row.get('Payment Date') or '').strip()
            pay_ref = (row.get('Payment Reference') or '').strip()
            bank_ref = (row.get('Bank Reference') or '').strip()

            # Find partner
            partner = self.env['res.partner'].search([
                ('name', 'ilike', customer_name),
                ('is_partner_credit', '=', True),
            ], limit=1)

            # Parse amount
            try:
                amount = float(amount_str.replace(',', ''))
            except ValueError:
                amount = 0.0

            # Parse date
            payment_date = False
            if date_str:
                for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%m/%d/%Y'):
                    try:
                        from datetime import datetime
                        payment_date = datetime.strptime(date_str, fmt).date()
                        break
                    except ValueError:
                        continue

            # Find matching installment
            matched_installment = False
            match_status = 'no_match'
            if partner and self.auto_match:
                installment = self.env['guarantee.installment'].search([
                    ('partner_id', '=', partner.id),
                    ('status', 'in', ['overdue', 'grace', 'pending']),
                    ('request_id.status', '=', 'in_progress'),
                ], order='planned_date asc', limit=1)
                if installment:
                    matched_installment = installment.id
                    match_status = 'matched'
                else:
                    match_status = 'no_installment'

            if not partner:
                match_status = 'customer_not_found'

            lines.append((0, 0, {
                'row_number': row_num,
                'customer_name': customer_name,
                'partner_id': partner.id if partner else False,
                'amount': amount,
                'payment_date': payment_date,
                'payment_reference': pay_ref,
                'bank_reference': bank_ref,
                'installment_id': matched_installment,
                'match_status': match_status,
            }))

        self.write({
            'state': 'preview',
            'preview_line_ids': [(5, 0, 0)] + lines,
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_import(self):
        """Process the previewed lines and create payments."""
        self.ensure_one()
        success = 0
        errors = []

        for line in self.preview_line_ids:
            if line.match_status == 'customer_not_found':
                errors.append(_('Row %s: Customer "%s" not found.') % (
                    line.row_number, line.customer_name
                ))
                continue
            if not line.partner_id:
                errors.append(_('Row %s: No partner matched.') % line.row_number)
                continue
            if line.amount <= 0:
                errors.append(_('Row %s: Invalid amount.') % line.row_number)
                continue
            if not line.payment_date:
                errors.append(_('Row %s: Invalid date.') % line.row_number)
                continue

            try:
                payment = self.env['account.payment'].create({
                    'payment_type': 'inbound',
                    'partner_type': 'customer',
                    'partner_id': line.partner_id.id,
                    'amount': line.amount,
                    'date': line.payment_date,
                    'journal_id': self.journal_id.id,
                    'ref': line.payment_reference or line.bank_reference or '',
                    'guarantee_installment_id': line.installment_id.id if line.installment_id else False,
                })
                payment.action_post()
                success += 1
            except Exception as e:
                errors.append(_('Row %s (%s): %s') % (
                    line.row_number, line.customer_name, str(e)
                ))

        result_parts = [_('✅ Successfully imported: %s payments') % success]
        if errors:
            result_parts.append(_('\n❌ Errors (%s):') % len(errors))
            result_parts.extend(errors[:20])  # Limit error display
            if len(errors) > 20:
                result_parts.append(_('... and %s more errors') % (len(errors) - 20))

        self.write({
            'state': 'done',
            'result_message': '\n'.join(result_parts),
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class GuaranteeBulkPaymentImportLine(models.TransientModel):
    _name = 'guarantee.bulk.payment.import.line'
    _description = 'Bulk Payment Import Preview Line'

    wizard_id = fields.Many2one(
        'guarantee.bulk.payment.import.wizard',
        ondelete='cascade',
    )
    row_number = fields.Integer(string='Row #')
    customer_name = fields.Char(string='Customer (CSV)')
    partner_id = fields.Many2one('res.partner', string='Matched Customer')
    amount = fields.Float(string='Amount')
    payment_date = fields.Date(string='Payment Date')
    payment_reference = fields.Char(string='Payment Ref')
    bank_reference = fields.Char(string='Bank Ref')
    installment_id = fields.Many2one('guarantee.installment', string='Matched Installment')
    match_status = fields.Selection(
        selection=[
            ('matched', 'Matched ✅'),
            ('no_installment', 'No Pending Installment ⚠️'),
            ('customer_not_found', 'Customer Not Found ❌'),
            ('no_match', 'Not Matched'),
        ],
        string='Status',
    )


# ══════════════════════════════════════════════════════════════════════════
# BULK REMINDER WIZARD
# ══════════════════════════════════════════════════════════════════════════

class GuaranteeBulkReminderWizard(models.TransientModel):
    _name = 'guarantee.bulk.reminder.wizard'
    _description = 'Send Bulk Installment Reminders'

    partner_ids = fields.Many2many(
        'res.partner',
        string='Customers',
        help='Select customers to send reminders to. Leave empty to auto-select overdue.',
    )
    reminder_type = fields.Selection(
        selection=[
            ('overdue', 'Overdue Installments Only'),
            ('upcoming', 'Upcoming Installments (within 7 days)'),
            ('all_pending', 'All Pending Installments'),
        ],
        string='Reminder Type',
        default='overdue',
        required=True,
    )
    send_method = fields.Selection(
        selection=[
            ('chatter', 'Internal Note (Chatter)'),
            ('sms', 'SMS'),
            ('email', 'Email'),
        ],
        string='Send Method',
        default='chatter',
        required=True,
    )
    custom_message = fields.Text(
        string='Custom Message',
        help='Optional. Leave blank to use default template.',
    )

    # ── Result ────────────────────────────────────────────────────────────
    result_message = fields.Text(
        string='Result',
        readonly=True,
    )

    def action_send(self):
        """Send reminders based on selection."""
        self.ensure_one()
        from datetime import timedelta

        today = fields.Date.today()

        # Build installment domain
        domain = [('request_id.status', '=', 'in_progress')]

        if self.reminder_type == 'overdue':
            domain.append(('status', 'in', ['overdue', 'grace']))
        elif self.reminder_type == 'upcoming':
            domain.extend([
                ('status', '=', 'pending'),
                ('planned_date', '<=', today + timedelta(days=7)),
                ('planned_date', '>=', today),
            ])
        else:  # all_pending
            domain.append(('status', 'in', ['pending', 'grace', 'overdue']))

        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))

        installments = self.env['guarantee.installment'].search(domain)

        sent = 0
        failed = 0

        # Group by partner to avoid duplicate messages
        partner_installments = {}
        for inst in installments:
            pid = inst.partner_id.id
            if pid not in partner_installments:
                partner_installments[pid] = {
                    'partner': inst.partner_id,
                    'installments': [],
                }
            partner_installments[pid]['installments'].append(inst)

        for pid, data in partner_installments.items():
            partner = data['partner']
            insts = data['installments']

            # Build message
            if self.custom_message:
                body = self.custom_message
            else:
                inst_lines = []
                for inst in insts:
                    status_label = dict(inst._fields['status'].selection).get(inst.status, '')
                    inst_lines.append('  • #%s — %s %s — Due: %s — %s' % (
                        inst.sequence,
                        inst.currency_id.symbol,
                        inst.planned_amount,
                        inst.planned_date.strftime('%d %b %Y') if inst.planned_date else '',
                        status_label,
                    ))

                body = _(
                    'Guarantee Installment Reminder for %s:\n\n%s\n\n'
                    'Please arrange payment at your earliest convenience.\n'
                    'Contact us if you need assistance.'
                ) % (partner.name, '\n'.join(inst_lines))

            try:
                if self.send_method == 'chatter':
                    partner.message_post(
                        body=body,
                        message_type='comment',
                        subtype_xmlid='mail.mt_note',
                    )
                    sent += 1

                elif self.send_method == 'sms':
                    phone = partner.mobile or partner.phone
                    if phone:
                        self.env['sms.sms'].sudo().create({
                            'number': phone,
                            'body': body[:160],  # SMS limit
                        }).send()
                        sent += 1
                    else:
                        failed += 1

                elif self.send_method == 'email':
                    if partner.email:
                        mail = self.env['mail.mail'].create({
                            'subject': _('Guarantee Installment Reminder — %s') % partner.name,
                            'body_html': '<pre>%s</pre>' % body,
                            'email_to': partner.email,
                            'email_from': self.env.company.email or '',
                        })
                        mail.send()
                        sent += 1
                    else:
                        failed += 1

            except Exception:
                failed += 1

        self.result_message = _(
            '✅ Reminders sent: %s\n'
            '❌ Failed: %s\n'
            '📊 Total customers: %s\n'
            '📋 Total installments covered: %s'
        ) % (sent, failed, len(partner_installments), len(installments))

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


# ══════════════════════════════════════════════════════════════════════════
# BULK INVOICE GENERATION WIZARD
# ══════════════════════════════════════════════════════════════════════════

class GuaranteeBulkInvoiceWizard(models.TransientModel):
    _name = 'guarantee.bulk.invoice.wizard'
    _description = 'Bulk Generate Guarantee Invoices'

    target_month = fields.Date(
        string='Target Month',
        required=True,
        default=fields.Date.context_today,
        help='Generate invoices for installments due in this month',
    )
    partner_ids = fields.Many2many(
        'res.partner',
        string='Customers',
        help='Leave empty to process all customers',
    )
    include_overdue = fields.Boolean(
        string='Include Overdue (Past Months)',
        default=True,
        help='Also generate invoices for overdue installments from previous months',
    )
    result_message = fields.Text(
        string='Result',
        readonly=True,
    )

    def action_generate(self):
        """Generate guarantee invoices for installments missing invoices."""
        self.ensure_one()
        from dateutil.relativedelta import relativedelta

        deposit_account_id = self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.deposit_account_id', default=False
        )
        if not deposit_account_id:
            raise UserError(_('Guarantee Deposit Account not configured in Settings.'))

        deposit_account = self.env['account.account'].browse(int(deposit_account_id))

        # Find installments without invoices
        month_start = self.target_month.replace(day=1)
        month_end = month_start + relativedelta(months=1)

        domain = [
            ('invoice_id', '=', False),
            ('request_id.status', '=', 'in_progress'),
        ]

        if self.include_overdue:
            domain.append(('planned_date', '<', month_end))
        else:
            domain.extend([
                ('planned_date', '>=', month_start),
                ('planned_date', '<', month_end),
            ])

        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))

        installments = self.env['guarantee.installment'].search(domain)

        created = 0
        for inst in installments:
            try:
                invoice = self.env['account.move'].create({
                    'move_type': 'out_invoice',
                    'partner_id': inst.partner_id.id,
                    'invoice_date': inst.planned_date,
                    'invoice_date_due': inst.planned_date,
                    'ref': '%s - Installment #%s' % (inst.request_id.name, inst.sequence),
                    'invoice_line_ids': [(0, 0, {
                        'name': 'Guarantee Deposit - %s #%s' % (
                            inst.request_id.name, inst.sequence
                        ),
                        'quantity': 1,
                        'price_unit': inst.planned_amount,
                        'account_id': deposit_account.id,
                        'tax_ids': [(5, 0, 0)],
                    })],
                })
                inst.invoice_id = invoice.id
                created += 1
            except Exception:
                pass  # Skip failures, continue with rest

        self.result_message = _(
            '✅ Invoices generated: %s\n'
            '📋 Installments processed: %s\n'
            '📅 Target month: %s'
        ) % (created, len(installments), month_start.strftime('%B %Y'))

        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
