from odoo import models, api
from datetime import date, datetime


class PharmacyDashboard(models.TransientModel):
    _name = 'pharmacy.dashboard'
    _description = 'Pharmacy Dashboard'

    @api.model
    def get_dashboard_data(self):
        today = date.today()
        month_start = date(today.year, today.month, 1)
        today_start = datetime.combine(today, datetime.min.time())

        Medicine = self.env['product.template']
        Product  = self.env['product.product']
        Sale     = self.env['sale.order']
        Invoice  = self.env['account.move']
        Quant    = self.env['stock.quant']

        # ── counts ──────────────────────────────────────────
        medicine_count = Medicine.search_count([('is_medicine', '=', True)])
        vaccine_count  = Medicine.search_count([('is_vaccination', '=', True)])

        sales_today = Sale.search_count([
            ('date_order', '>=', today_start),
            ('state', 'in', ['sale', 'done']),
        ])
        sales_month = Sale.search_count([
            ('date_order', '>=', month_start),
            ('state', 'in', ['sale', 'done']),
        ])

        invoices_month = Invoice.search([
            ('invoice_date', '>=', month_start),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ])
        invoice_count  = len(invoices_month)
        revenue_month  = sum(invoices_month.mapped('amount_total'))

        quants = Quant.search([
            ('location_id.usage', '=', 'internal'),
            ('product_id.product_tmpl_id.is_medicine', '=', True),
        ])
        total_stock_qty = int(sum(quants.mapped('quantity')))

        # ── low / out of stock ───────────────────────────────
        medicine_products = Product.search([
            ('product_tmpl_id.is_medicine', '=', True),
        ])
        low_stock_count    = sum(1 for p in medicine_products if 0 < p.qty_available < 10)
        out_of_stock_count = sum(1 for p in medicine_products if p.qty_available <= 0)

        # ── category stats ───────────────────────────────────
        category_stats = []
        categories = Medicine.search([
            ('is_medicine', '=', True), ('categ_id', '!=', False),
        ]).mapped('categ_id')
        seen = set()
        for cat in categories:
            if cat.id in seen:
                continue
            seen.add(cat.id)
            count = Medicine.search_count([
                ('is_medicine', '=', True), ('categ_id', '=', cat.id),
            ])
            category_stats.append({'name': cat.name, 'count': count})
        category_stats = sorted(category_stats, key=lambda x: -x['count'])[:8]

        # ── recent orders ────────────────────────────────────
        state_labels = {
            'draft': 'Quotation', 'sent': 'Sent',
            'sale': 'Sale Order', 'done': 'Done', 'cancel': 'Cancelled',
        }
        recent = Sale.search([], order='date_order desc', limit=8)
        recent_orders = [{
            'id': o.id,
            'name': o.name,
            'partner': o.partner_id.name or '',
            'date': o.date_order.strftime('%d %b %Y') if o.date_order else '',
            'amount': o.amount_total,
            'state': state_labels.get(o.state, o.state),
            'state_key': o.state,
        } for o in recent]

        return {
            'medicine_count': medicine_count,
            'vaccine_count': vaccine_count,
            'sales_today': sales_today,
            'sales_month': sales_month,
            'invoice_count': invoice_count,
            'revenue_month': revenue_month,
            'total_stock_qty': total_stock_qty,
            'low_stock_count': low_stock_count,
            'out_of_stock_count': out_of_stock_count,
            'currency_symbol': self.env.company.currency_id.symbol or 'Rs.',
            'recent_orders': recent_orders,
            'category_stats': category_stats,
        }
