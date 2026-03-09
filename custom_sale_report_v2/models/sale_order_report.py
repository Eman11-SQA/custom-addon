from odoo import models

class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Optional: Only if you want type="object" button
    def print_custom_report(self):
        return self.env.ref('custom_sale_report.action_report_custom_saleorder').report_action(self)
