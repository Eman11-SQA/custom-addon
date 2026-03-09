# # -*- coding: utf-8 -*-
# from odoo import http
# from odoo.http import request
# import json

# class CrmDashboard(http.Controller):

#     @http.route('/crm_dashboard', auth='user', website=True)
#     def dashboard(self, **kw):
#         # Total leads
#         total_leads = request.env['crm.lead'].search_count([])

#         # Leads by platform (example data, update as needed)
#         platform_data = {}
#         leads = request.env['crm.lead'].search([])
#         for lead in leads:
#             platform = lead.medium_id.name if lead.medium_id else 'Other'
#             platform_data[platform] = platform_data.get(platform, 0) + 1

#         # Leads by stage
#         stage_data = {}
#         stages = request.env['crm.stage'].search([])
#         for stage in stages:
#             stage_count = request.env['crm.lead'].search_count([('stage_id','=',stage.id)])
#             stage_data[stage.name] = stage_count

#         return request.render('crm_dashboard_custom.crm_dashboard_template', {
#             'total_leads': total_leads,
#             'platform_data': platform_data,
#             'stage_data_json': json.dumps(stage_data),  # JSON string for JS
#         })
from odoo import http
from odoo.http import request
import json


class CRMDashboard(http.Controller):

    @http.route('/crm_dashboard', type='http', auth='user', website=True)
    def crm_dashboard(self, **kwargs):

        total_leads = request.env['crm.lead'].sudo().search_count([])

        stage_groups = request.env['crm.lead'].sudo().read_group(
            [],
            ['stage_id'],
            ['stage_id']
        )

        stage_data = {}
        for group in stage_groups:
            if group['stage_id']:
                stage_data[group['stage_id'][1]] = group['stage_id_count']

        platform_data = {
            'Website': 12,
            'Email': 8,
            'Facebook': 5,
            'WhatsApp': 7,
        }

        return request.render(
            'crm_dashboard_custom.crm_dashboard_template',
            {
                'total_leads': total_leads,
                'platform_data': platform_data,
                'stage_data_json': json.dumps(stage_data),
            }
        )

