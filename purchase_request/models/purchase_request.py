from odoo import models, fields
from odoo.exceptions import UserError

class PurchaseRequest(models.Model):
    _name = "purchase.request"
    _description = "Purchase Request"

    name = fields.Char("Request Title", required=True)
    product = fields.Char("Product Name", required=True)
    quantity = fields.Integer("Quantity", required=True)
    department = fields.Char("Department")
    state = fields.Selection([
    ('draft', 'Draft'),
    ('submitted', 'Submitted'),
    ('approved', 'Approved'),
    ('rejected', 'Rejected')
], default='draft', string="Status",
   tracking=True,
   group_expand='_read_group_stage_ids')
    document_ids = fields.One2many(
        'purchase.request.document',
        'request_id',
        string="Documents"
    )


    # Submit request
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError("Only Draft requests can be submitted.")
            rec.state = 'submitted'

    # Approve request
    def action_approve(self):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError("Only Submitted requests can be approved.")
            rec.state = 'approved'

    # Reject request
    def action_reject(self):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError("Only Submitted requests can be rejected.")
            rec.state = 'rejected'
def _read_group_stage_ids(self, stages, domain, order):
    """Define color for each stage for statusbar."""
    return [
        {'id': 'draft', 'name': 'Draft', 'sequence': 1, 'color': 'blue'},
        {'id': 'submitted', 'name': 'Submitted', 'sequence': 2, 'color': 'orange'},
        {'id': 'approved', 'name': 'Approved', 'sequence': 3, 'color': 'green'},
        {'id': 'rejected', 'name': 'Rejected', 'sequence': 4, 'color': 'red'},
    ]
class PurchaseRequestDocument(models.Model):
    _name = "purchase.request.document"
    _description = "Purchase Request Document"

    request_id = fields.Many2one(
        'purchase.request',
        string="Purchase Request",
        ondelete="cascade"
    )

    # description = fields.Char("Description")
    file = fields.Binary("Upload File", required=True)
    # file_name = fields.Char("File Name")