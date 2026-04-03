from odoo import models, api

DRUG_LABEL = {
    'tablet': 'Tablet', 'syrup': 'Syrup', 'injection': 'Injection',
    'capsule': 'Capsule', 'ointment': 'Ointment', 'drops': 'Drops', 'other': 'Other',
}


class PharmacyProductList(models.TransientModel):
    _name = 'pharmacy.product.list'
    _description = 'Pharmacy Product List'

    @api.model
    def get_product_list_data(self, search='', category_id=None):
        Medicine = self.env['product.template']
        Product  = self.env['product.product']
        currency = self.env.company.currency_id.symbol or 'Rs.'

        # ── summary ────────────────────────────────────────────
        total = Medicine.search_count([('is_medicine', '=', True)])
        all_variants = Product.search([('product_tmpl_id.is_medicine', '=', True)])
        low_stock    = sum(1 for p in all_variants if 0 < p.qty_available < 10)
        out_of_stock = sum(1 for p in all_variants if p.qty_available <= 0)

        # ── categories (group by drug_category) ────────────────
        cat_data = {}
        for tmpl in Medicine.search([('is_medicine', '=', True)]):
            key = tmpl.drug_category or 'other'
            label = DRUG_LABEL.get(key, key.capitalize())
            cat_data.setdefault(key, {'id': key, 'name': label, 'count': 0})
            cat_data[key]['count'] += 1
        categories = sorted(cat_data.values(), key=lambda x: -x['count'])[:8]

        # ── products ───────────────────────────────────────────
        domain = [('is_medicine', '=', True)]
        if search:
            domain.append(('name', 'ilike', search))
        if category_id:
            domain.append(('drug_category', '=', category_id))

        templates = Medicine.search(domain, limit=50, order='name')
        products = []
        for idx, tmpl in enumerate(templates, start=1):
            variant = tmpl.product_variant_ids[:1]
            qty = variant.qty_available if variant else 0.0

            if qty > 10:
                status = 'in_stock'
                status_label = 'In Stock'
            elif qty > 0:
                status = 'low_stock'
                status_label = 'Low Stock'
            else:
                status = 'out_of_stock'
                status_label = 'Out of Stock'

            products.append({
                'id':           tmpl.id,
                'ref':          '#%03d' % idx,
                'name':         tmpl.name,
                'generic_name': tmpl.generic_name or '',
                'category':     DRUG_LABEL.get(tmpl.drug_category, '') or (tmpl.categ_id.name if tmpl.categ_id else ''),
                'qty':          '%g Units' % qty,
                'price':        '%s %.2f' % (currency, tmpl.list_price),
                'status':       status,
                'status_label': status_label,
                'prescription': tmpl.prescription_required,
            })

        return {
            'total':       total,
            'low_stock':   low_stock,
            'out_of_stock': out_of_stock,
            'categories':  categories,
            'products':    products,
            'currency':    currency,
        }
