from odoo import models, fields, api

class CrmLeadDashboard(models.Model):
    _name = 'crm.lead.dashboard'
    _description = 'CRM Leads Dashboard'
    
    @api.model
    def get_lead_data(self):
        """Returns data for cards and bar graph"""
        lead_model = self.env['crm.lead']
        
        total_leads = lead_model.search_count([])
        
        # Leads by platform/source
        sources = self.env['crm.lead'].read_group(
            [], ['source_id'], ['source_id'])
        platform_data = {s['source_id'][1] if s['source_id'] else 'Unknown': s['__count'] for s in sources}
        
        # Leads by stage
        stages = self.env['crm.lead'].read_group(
            [], ['stage_id'], ['stage_id'])
        stage_data = {s['stage_id'][1] if s['stage_id'] else 'Unknown': s['__count'] for s in stages}
        
        return {
            'total_leads': total_leads,
            'platform_data': platform_data,
            'stage_data': stage_data
        }
