from odoo import api, fields, models, tools, _


class GuaranteeForecastReport(models.Model):
    _name = 'report.guarantee.forecast'
    _description = 'Guarantee Deposit Forecast Report'
    _auto = False  # SQL view — no physical table
    _order = 'forecast_month asc, partner_id asc'
    _rec_name = 'partner_id'

    # ── Dimensions ────────────────────────────────────────────────────────
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer',
        readonly=True,
    )
    request_id = fields.Many2one(
        'guarantee.request',
        string='Guarantee Request',
        readonly=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        readonly=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        readonly=True,
    )
    forecast_month = fields.Date(
        string='Month',
        readonly=True,
        help='First day of the forecast month',
    )

    # ── Measures ──────────────────────────────────────────────────────────
    expected_amount = fields.Monetary(
        string='Expected',
        readonly=True,
        currency_field='currency_id',
        help='Total planned amount for pending installments in this month',
    )
    overdue_amount = fields.Monetary(
        string='At Risk (Overdue)',
        readonly=True,
        currency_field='currency_id',
        help='Total planned amount for overdue installments in this month',
    )
    grace_amount = fields.Monetary(
        string='In Grace Period',
        readonly=True,
        currency_field='currency_id',
        help='Total planned amount for installments currently in grace period',
    )
    received_amount = fields.Monetary(
        string='Confirmed (Received)',
        readonly=True,
        currency_field='currency_id',
        help='Total received amount for installments in this month',
    )
    installment_count = fields.Integer(
        string='# Installments',
        readonly=True,
    )
    overdue_count = fields.Integer(
        string='# Overdue',
        readonly=True,
    )

    # ══════════════════════════════════════════════════════════════════════
    # SQL VIEW
    # ══════════════════════════════════════════════════════════════════════

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    -- Use a unique row id: combine installment id with a hash
                    gi.id AS id,

                    -- Dimensions
                    gi.partner_id AS partner_id,
                    gi.request_id AS request_id,
                    gr.company_id AS company_id,
                    rc.currency_id AS currency_id,

                    -- Forecast month (first day of the installment's planned month)
                    DATE_TRUNC('month', gi.planned_date)::date AS forecast_month,

                    -- Expected: all non-received installments
                    CASE
                        WHEN gi.status IN ('pending', 'grace', 'overdue', 'partial')
                        THEN gi.planned_amount - gi.received_amount
                        ELSE 0.0
                    END AS expected_amount,

                    -- At Risk: overdue installments only
                    CASE
                        WHEN gi.status = 'overdue'
                        THEN gi.planned_amount - gi.received_amount
                        ELSE 0.0
                    END AS overdue_amount,

                    -- Grace period
                    CASE
                        WHEN gi.status = 'grace'
                        THEN gi.planned_amount - gi.received_amount
                        ELSE 0.0
                    END AS grace_amount,

                    -- Confirmed / Received
                    CASE
                        WHEN gi.status = 'received'
                        THEN gi.received_amount
                        ELSE 0.0
                    END AS received_amount,

                    -- Counts
                    1 AS installment_count,

                    CASE
                        WHEN gi.status = 'overdue' THEN 1
                        ELSE 0
                    END AS overdue_count

                FROM guarantee_installment gi
                JOIN guarantee_request gr ON gr.id = gi.request_id
                JOIN res_company rc ON rc.id = gr.company_id
                WHERE gr.status IN ('in_progress', 'complete')
                  AND gi.planned_date IS NOT NULL
            )
        """ % self._table)


class GuaranteeForecastSummary(models.Model):
    """
    Non-SQL helper model that provides a method for generating
    the forecast summary used in the daily email and dashboard.
    """
    _name = 'report.guarantee.forecast.summary'
    _description = 'Guarantee Forecast Summary Helper'
    _auto = False  # No table needed

    @api.model
    def get_forecast_data(self, months_ahead=3, company_id=None):
        """
        Return a dict with forecast data for the next N months.

        Returns:
            {
                'months': [
                    {
                        'month': '2025-06-01',
                        'month_label': 'Jun 2025',
                        'expected': 45000.0,
                        'overdue': 12000.0,
                        'grace': 6000.0,
                        'confirmed': 0.0,
                        'installment_count': 12,
                        'overdue_count': 3,
                    },
                    ...
                ],
                'by_customer': [
                    {
                        'partner_id': 1,
                        'partner_name': 'Al-Noor Trading',
                        'months': {
                            '2025-06-01': 2000.0,
                            '2025-07-01': 2000.0,
                        },
                        'total': 4000.0,
                    },
                    ...
                ],
                'totals': {
                    'expected': 125000.0,
                    'overdue': 24000.0,
                    'grace': 6000.0,
                    'confirmed': 0.0,
                },
                'collection_rate_last_3m': 82.0,
            }
        """
        from dateutil.relativedelta import relativedelta

        today = fields.Date.today()
        start_month = today.replace(day=1)
        end_month = start_month + relativedelta(months=months_ahead)

        company = company_id or self.env.company.id

        # ── Monthly aggregates ────────────────────────────────────────────
        self.env.cr.execute("""
            SELECT
                DATE_TRUNC('month', gi.planned_date)::date AS month,
                SUM(CASE WHEN gi.status IN ('pending', 'grace', 'overdue', 'partial')
                    THEN gi.planned_amount - gi.received_amount ELSE 0 END) AS expected,
                SUM(CASE WHEN gi.status = 'overdue'
                    THEN gi.planned_amount - gi.received_amount ELSE 0 END) AS overdue,
                SUM(CASE WHEN gi.status = 'grace'
                    THEN gi.planned_amount - gi.received_amount ELSE 0 END) AS grace,
                SUM(CASE WHEN gi.status = 'received'
                    THEN gi.received_amount ELSE 0 END) AS confirmed,
                COUNT(*) AS installment_count,
                SUM(CASE WHEN gi.status = 'overdue' THEN 1 ELSE 0 END) AS overdue_count
            FROM guarantee_installment gi
            JOIN guarantee_request gr ON gr.id = gi.request_id
            WHERE gr.company_id = %s
              AND gr.status IN ('in_progress', 'complete')
              AND gi.planned_date >= %s
              AND gi.planned_date < %s
            GROUP BY DATE_TRUNC('month', gi.planned_date)
            ORDER BY month
        """, (company, start_month, end_month))

        months_data = []
        for row in self.env.cr.dictfetchall():
            months_data.append({
                'month': str(row['month']),
                'month_label': row['month'].strftime('%b %Y'),
                'expected': row['expected'] or 0.0,
                'overdue': row['overdue'] or 0.0,
                'grace': row['grace'] or 0.0,
                'confirmed': row['confirmed'] or 0.0,
                'installment_count': row['installment_count'] or 0,
                'overdue_count': row['overdue_count'] or 0,
            })

        # ── Per-customer breakdown ────────────────────────────────────────
        self.env.cr.execute("""
            SELECT
                gi.partner_id,
                rp.name AS partner_name,
                DATE_TRUNC('month', gi.planned_date)::date AS month,
                SUM(CASE WHEN gi.status IN ('pending', 'grace', 'overdue', 'partial')
                    THEN gi.planned_amount - gi.received_amount ELSE 0 END) AS expected
            FROM guarantee_installment gi
            JOIN guarantee_request gr ON gr.id = gi.request_id
            JOIN res_partner rp ON rp.id = gi.partner_id
            WHERE gr.company_id = %s
              AND gr.status IN ('in_progress', 'complete')
              AND gi.planned_date >= %s
              AND gi.planned_date < %s
              AND gi.status IN ('pending', 'grace', 'overdue', 'partial')
            GROUP BY gi.partner_id, rp.name, DATE_TRUNC('month', gi.planned_date)
            ORDER BY rp.name, month
        """, (company, start_month, end_month))

        customer_map = {}
        for row in self.env.cr.dictfetchall():
            pid = row['partner_id']
            if pid not in customer_map:
                customer_map[pid] = {
                    'partner_id': pid,
                    'partner_name': row['partner_name'],
                    'months': {},
                    'total': 0.0,
                }
            month_key = str(row['month'])
            customer_map[pid]['months'][month_key] = row['expected'] or 0.0
            customer_map[pid]['total'] += row['expected'] or 0.0

        by_customer = sorted(customer_map.values(), key=lambda c: -c['total'])

        # ── Collection rate (last 3 months) ───────────────────────────────
        three_months_ago = start_month - relativedelta(months=3)
        self.env.cr.execute("""
            SELECT
                COUNT(*) FILTER (WHERE gi.status = 'received') AS received_count,
                COUNT(*) AS total_count
            FROM guarantee_installment gi
            JOIN guarantee_request gr ON gr.id = gi.request_id
            WHERE gr.company_id = %s
              AND gr.status IN ('in_progress', 'complete')
              AND gi.planned_date >= %s
              AND gi.planned_date < %s
        """, (company, three_months_ago, start_month))

        rate_row = self.env.cr.dictfetchone()
        total_count = rate_row['total_count'] or 1
        received_count = rate_row['received_count'] or 0
        collection_rate = (received_count / total_count) * 100.0

        # ── Totals ────────────────────────────────────────────────────────
        totals = {
            'expected': sum(m['expected'] for m in months_data),
            'overdue': sum(m['overdue'] for m in months_data),
            'grace': sum(m['grace'] for m in months_data),
            'confirmed': sum(m['confirmed'] for m in months_data),
        }

        return {
            'months': months_data,
            'by_customer': by_customer,
            'totals': totals,
            'collection_rate_last_3m': round(collection_rate, 1),
        }
