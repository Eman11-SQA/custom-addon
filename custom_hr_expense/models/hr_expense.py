# from odoo import models, fields

# class HrExpense(models.Model):
#     _inherit = "hr.expense"

#     expense_datetime = fields.Datetime(
#         string="Expense Date and Time",
#         default=fields.Datetime.now,
        
#     )
#     companycard = fields.Char(string="companycard")
#     purchase = fields.Char(string=" purchase")
#     borrow = fields.Integer(string=" borrow ")
#     # details = fields.date(string="details")

#     expense_document_ids = fields.Many2many(
#         'ir.attachment',
#         string="Attachment",
#         relation='hr_expense_document_rel',
#         column1='expense_id',
#         column2='attachment_id',
#     )

#     # Credit card info
#     credit_card_number = fields.Char(string="Credit Card Number")
#     credit_card_holder = fields.Char(string="Card Holder Name")
#     credit_card_expiry = fields.Date(string="Expiry Date")
#     credit_card_cvv = fields.Char(string="CVV")
from odoo import models, fields

class CreditCardType(models.Model):
    _name = 'credit.card.type'
    _description = 'Credit Card Type'

    name = fields.Char(string="Card Type", required=True)


class BankName(models.Model):
    _name = 'bank.name'
    _description = 'Bank Name'

    name = fields.Char(string="Bank Name", required=True)

class HrExpense(models.Model):
    _inherit = "hr.expense"

    # Expense datetime
    expense_datetime = fields.Datetime(
        string="Expense Date and Time",
        default=fields.Datetime.now,
    )

    # Extra Details
    companycard = fields.Char(string="Company Card")
    purchase = fields.Char(string="Purchase")
    borrow = fields.Integer(string="Borrow")

    # Multiple file upload
    expense_document_ids = fields.Many2many(
        'ir.attachment',
        string="Attachments",
        relation='hr_expense_document_rel',
        column1='expense_id',
        column2='attachment_id',
    )

    # Credit Card Info
    credit_card_number = fields.Char(string="Credit Card Number")
    credit_card_holder = fields.Char(string="Card Holder Name")
    credit_card_expiry = fields.Date(string="Expiry Date")
    credit_card_cvv = fields.Char(string="CVV")

    # Dropdown fields
    credit_card_type_id = fields.Many2one(
        'credit.card.type', string="Card Type", required=True
    )
    bank_id = fields.Many2one(
        'bank.name', string="Bank Name", required=True
    )
