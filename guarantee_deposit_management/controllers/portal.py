from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class GuaranteePortal(CustomerPortal):

    # ══════════════════════════════════════════════════════════════════════
    # PORTAL HOME COUNT
    # ══════════════════════════════════════════════════════════════════════

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'guarantee_count' in counters:
            partner = request.env.user.partner_id.commercial_partner_id
            values['guarantee_count'] = request.env['guarantee.request'].sudo().search_count([
                ('partner_id', '=', partner.id),
                ('status', 'in', ['in_progress', 'complete']),
            ])
        return values

    # ══════════════════════════════════════════════════════════════════════
    # GUARANTEE LIST PAGE
    # ══════════════════════════════════════════════════════════════════════

    @http.route(['/my/guarantee', '/my/guarantee/page/<int:page>'],
                type='http', auth='user', website=True)
    def portal_my_guarantees(self, page=1, **kw):
        partner = request.env.user.partner_id.commercial_partner_id

        domain = [
            ('partner_id', '=', partner.id),
            ('status', 'in', ['in_progress', 'complete']),
        ]

        GuaranteeRequest = request.env['guarantee.request'].sudo()
        guarantee_count = GuaranteeRequest.search_count(domain)

        pager = portal_pager(
            url='/my/guarantee',
            total=guarantee_count,
            page=page,
            step=10,
        )

        guarantees = GuaranteeRequest.search(
            domain,
            order='create_date desc',
            limit=10,
            offset=pager['offset'],
        )

        values = {
            'guarantees': guarantees,
            'page_name': 'guarantee',
            'pager': pager,
            'default_url': '/my/guarantee',
        }
        return request.render(
            'guarantee_deposit_management.portal_my_guarantees', values
        )

    # ══════════════════════════════════════════════════════════════════════
    # GUARANTEE DETAIL PAGE
    # ══════════════════════════════════════════════════════════════════════

    @http.route(['/my/guarantee/<int:guarantee_id>'],
                type='http', auth='user', website=True)
    def portal_guarantee_detail(self, guarantee_id, **kw):
        partner = request.env.user.partner_id.commercial_partner_id

        guarantee = request.env['guarantee.request'].sudo().search([
            ('id', '=', guarantee_id),
            ('partner_id', '=', partner.id),
        ], limit=1)

        if not guarantee:
            return request.redirect('/my/guarantee')

        values = {
            'guarantee': guarantee,
            'installments': guarantee.installment_ids.sorted('sequence'),
            'page_name': 'guarantee',
        }
        return request.render(
            'guarantee_deposit_management.portal_guarantee_detail', values
        )
