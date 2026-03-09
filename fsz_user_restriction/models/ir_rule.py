from odoo import api, models
from odoo.osv import expression
import logging

_logger = logging.getLogger(__name__)


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model
    def _compute_domain(self, model_name, mode='read'):
        domain = super()._compute_domain(model_name, mode=mode)
        if self.env.su:
            return domain

        engine = self.env['fsz.restriction.engine'].sudo()
        restricted, company_ids = engine.is_model_restricted(self.env.user, model_name)

        if not restricted:
            return domain

        Model = self.env.get(model_name)
        if Model is None or 'company_id' not in Model._fields:
            return domain

        if not company_ids:
            return expression.AND([domain, [('id', '=', 0)]])

        return expression.AND([domain, [('company_id', 'in', company_ids)]])