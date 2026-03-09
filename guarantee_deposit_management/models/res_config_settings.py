from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # ── Policy Rules ──────────────────────────────────────────────────────
    guarantee_rate = fields.Float(
        string='Guarantee Rate (%)',
        help='Percentage of credit limit required as guarantee (e.g. 100 = 100%)',
        config_parameter='guarantee_deposit.guarantee_rate',
        default=100.0,
    )
    collection_rate = fields.Float(
        string='Default Collection Rate (%)',
        help='Monthly collection rate as percentage of guarantee (e.g. 20 = 20% per month)',
        config_parameter='guarantee_deposit.default_collection_rate',
        default=20.0,
    )
    apply_threshold = fields.Float(
        string='Apply Threshold (%)',
        help='Receivables must exceed this % of credit limit before guarantee can be applied',
        config_parameter='guarantee_deposit.apply_threshold',
        default=70.0,
    )
    post_release_lock_threshold = fields.Float(
        string='Post-Release Lock Threshold (%)',
        help='If guarantee balance drops below this % of credit limit, limit is locked',
        config_parameter='guarantee_deposit.post_release_lock_threshold',
        default=50.0,
    )
    consecutive_miss_lock = fields.Integer(
        string='Consecutive Misses to Lock',
        help='Number of consecutive overdue installments that triggers automatic credit lock',
        config_parameter='guarantee_deposit.consecutive_miss_lock',
        default=2,
    )
    grace_period_days = fields.Integer(
        string='Grace Period (Days)',
        help='Number of days after planned date before installment is marked overdue',
        config_parameter='guarantee_deposit.grace_period_days',
        default=7,
    )

    # ── Approval Thresholds ───────────────────────────────────────────────
    cm_approval_ceiling = fields.Float(
        string='CM-Only Approval Ceiling (%)',
        help='Shortfall up to this % of increase amount requires Credit Manager approval only',
        config_parameter='guarantee_deposit.cm_approval_ceiling',
        default=50.0,
    )

    # ── Accounts ──────────────────────────────────────────────────────────
    guarantee_deposit_account_id = fields.Many2one(
        'account.account',
        string='Guarantee Deposit Account',
        help='Liability account for holding customer guarantee deposits',
        config_parameter='guarantee_deposit.deposit_account_id',
    )
    guarantee_journal_id = fields.Many2one(
        'account.journal',
        string='Guarantee Journal',
        help='Journal used for guarantee apply/release journal entries',
        config_parameter='guarantee_deposit.journal_id',
    )

    # ── Notification Settings ─────────────────────────────────────────────
    guarantee_credit_manager_id = fields.Many2one(
        'res.users',
        string='Credit Manager',
        help='Default Credit Manager for notifications and approvals',
        config_parameter='guarantee_deposit.credit_manager_id',
    )
    guarantee_sms_reminder_days = fields.Integer(
        string='SMS Reminder Days Before Due',
        help='Number of days before installment due date to send SMS reminder',
        config_parameter='guarantee_deposit.sms_reminder_days',
        default=3,
    )
    guarantee_enable_sms = fields.Boolean(
        string='Enable SMS Reminders',
        config_parameter='guarantee_deposit.enable_sms',
        default=False,
    )
