from odoo import models, fields, api
from odoo.exceptions import UserError


class PharmacyBillWizardLine(models.TransientModel):
    _name = 'pharmacy.bill.wizard.line'
    _description = 'Pharmacy Bill Line'

    wizard_id = fields.Many2one('pharmacy.bill.wizard', ondelete='cascade')
    product_id = fields.Many2one(
        'product.product',
        string='Medicine / Product',
        domain="[('sale_ok', '=', True)]",
        required=True,
    )
    quantity  = fields.Float('Qty', default=1.0)
    price_unit = fields.Float('Unit Price')
    tax_ids = fields.Many2many(
        'account.tax', string='Tax',
        domain=[('type_tax_use', '=', 'sale')],
    )
    subtotal   = fields.Float('Subtotal',  compute='_compute_amounts', store=True)
    tax_amount = fields.Float('Tax',       compute='_compute_amounts', store=True)
    total_line = fields.Float('Total',     compute='_compute_amounts', store=True)

    @api.depends('quantity', 'price_unit', 'tax_ids')
    def _compute_amounts(self):
        for line in self:
            sub = line.quantity * line.price_unit
            line.subtotal = sub
            if line.tax_ids:
                taxes = line.tax_ids.compute_all(
                    line.price_unit, quantity=line.quantity,
                    product=line.product_id,
                )
                line.tax_amount = taxes['total_included'] - taxes['total_excluded']
                line.total_line = taxes['total_included']
            else:
                line.tax_amount = 0.0
                line.total_line = sub

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.price_unit = self.product_id.lst_price
            self.tax_ids = self.product_id.taxes_id.filtered(
                lambda t: t.company_id == self.env.company
            )


class PharmacyBillWizard(models.TransientModel):
    _name = 'pharmacy.bill.wizard'
    _description = 'Pharmacy Quick Bill'

    is_delivery   = fields.Boolean('Delivery Order', default=False)
    partner_id    = fields.Many2one('res.partner', 'Customer')
    delivery_name = fields.Char('Customer Name')
    delivery_phone = fields.Char('Phone Number')
    delivery_address = fields.Text('Delivery Address')
    line_ids      = fields.One2many('pharmacy.bill.wizard.line', 'wizard_id', 'Medicines')

    pharmacy_name   = fields.Char(compute='_compute_pharmacy_name')
    bill_date_time  = fields.Char(compute='_compute_bill_date_time')
    amount_subtotal = fields.Float('Subtotal', compute='_compute_total')
    amount_tax      = fields.Float('Tax',      compute='_compute_total')
    amount_total    = fields.Float('Total',    compute='_compute_total')

    def _compute_bill_date_time(self):
        from datetime import datetime
        now = datetime.now()
        for w in self:
            w.bill_date_time = now.strftime('%d/%m/%Y  |  %I:%M %p')

    def _compute_pharmacy_name(self):
        pharmacy = self.env['pharmacy.config'].search([], limit=1)
        for w in self:
            w.pharmacy_name = pharmacy.pharmacy_name if pharmacy else self.env.company.name

    @api.depends('line_ids.subtotal', 'line_ids.tax_amount', 'line_ids.total_line')
    def _compute_total(self):
        for w in self:
            w.amount_subtotal = sum(w.line_ids.mapped('subtotal'))
            w.amount_tax      = sum(w.line_ids.mapped('tax_amount'))
            w.amount_total    = sum(w.line_ids.mapped('total_line'))

    def _get_partner(self):
        if self.partner_id:
            return self.partner_id
        if self.is_delivery and self.delivery_name:
            partner = self.env['res.partner'].search(
                [('name', '=ilike', self.delivery_name)], limit=1
            )
            if not partner:
                partner = self.env['res.partner'].create({
                    'name': self.delivery_name,
                    'phone': self.delivery_phone or False,
                    'street': self.delivery_address or False,
                    'customer_rank': 1,
                })
            return partner
        walk_in = self.env['res.partner'].search(
            [('name', '=', 'Walk-in Customer')], limit=1
        )
        if not walk_in:
            walk_in = self.env['res.partner'].create({
                'name': 'Walk-in Customer', 'customer_rank': 1,
            })
        return walk_in

    def action_create_invoice(self):
        if not self.line_ids:
            raise UserError('Please add at least one medicine before creating the bill.')

        partner = self._get_partner()

        sale_vals = {
            'partner_id': partner.id,
            'order_line': [(0, 0, {
                'product_id': line.product_id.id,
                'product_uom_qty': line.quantity,
                'price_unit': line.price_unit,
                'tax_id': [(6, 0, line.tax_ids.ids)],
            }) for line in self.line_ids if line.product_id],
        }
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1
        )
        if warehouse:
            sale_vals['warehouse_id'] = warehouse.id

        sale = self.env['sale.order'].create(sale_vals)
        sale.action_confirm()

        for picking in sale.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')
        ):
            for move in picking.move_ids.filtered(
                lambda m: m.state not in ('done', 'cancel')
            ):
                move.quantity = move.product_uom_qty
            picking.with_context(skip_backorder=True).button_validate()

        sale._create_invoices()
        invoice = sale.invoice_ids[:1]
        if invoice:
            invoice.action_post()

        return {
            'type': 'ir.actions.act_window',
            'name': 'Pharmacy Invoice',
            'res_model': 'account.move',
            'views': [[False, 'form']],
            'res_id': invoice.id,
            'target': 'current',
        }
