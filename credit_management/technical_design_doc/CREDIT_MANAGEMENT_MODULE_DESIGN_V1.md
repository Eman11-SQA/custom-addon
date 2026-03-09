# Credit Management Module — Technical Design Document
### New Odoo 19 Module: `credit_management`
### Version 1.0 — Credit Application, Evaluation, Approval & Assignment
### Companion Module to `guarantee_deposit`

---

## Table of Contents

**Part A — Business Design**
1. [Problem Statement & Module Purpose](#1-problem-statement--module-purpose)
2. [Complete Credit Lifecycle](#2-complete-credit-lifecycle)
3. [Credit Application Model](#3-credit-application-model)
4. [Credit Evaluation Criteria](#4-credit-evaluation-criteria)
5. [Approval Workflow — State Machine](#5-approval-workflow--state-machine)
6. [Auto-Chain on Approval — Guarantee Integration](#6-auto-chain-on-approval--guarantee-integration)
7. [Credit Review & Periodic Re-Evaluation](#7-credit-review--periodic-re-evaluation)
8. [Credit Suspension & Closure](#8-credit-suspension--closure)
9. [Retailer Classification & Tiering](#9-retailer-classification--tiering)
10. [Salesman Field Request](#10-salesman-field-request)
11. [Credit Committee Workflow](#11-credit-committee-workflow)

**Part B — Technical Implementation**
12. [Configuration Settings](#12-configuration-settings)
13. [Dashboard & Reporting](#13-dashboard--reporting)
14. [Security Groups & Access Control](#14-security-groups--access-control)
15. [Data Models Summary](#15-data-models-summary)
16. [Module Structure & File Layout](#16-module-structure--file-layout)
17. [Integration Points with Guarantee Module](#17-integration-points-with-guarantee-module)
18. [Mobile App API Endpoints](#18-mobile-app-api-endpoints)
19. [Implementation Phases](#19-implementation-phases)

---

# PART A — BUSINESS DESIGN

---

## 1. Problem Statement & Module Purpose

### Current Gap

The `guarantee_deposit` module starts **after** a credit limit already exists on the customer. There is no formal process for:

- Who decides a retailer deserves credit?
- How much credit and based on what justification?
- Who approves the initial credit assignment?
- What criteria were evaluated?
- How is the guarantee request linked to the credit decision?

Currently a Credit Manager simply edits the partner form, types a number in `credit_limit`, checks `is_credit_customer`, and then manually creates a guarantee request separately. This has problems:

| Problem | Impact |
|---|---|
| No formal request process | Anyone with partner write access can assign credit |
| No evaluation record | Why was 10 lakh chosen? No trail |
| Guarantee request disconnected | Could set limit and forget to create guarantee request |
| No approval for initial credit | Limit increase has workflow but the riskier initial assignment doesn't |
| No salesman involvement | The person who knows the retailer best has no formal input |
| No periodic review | Once assigned, credit is never formally re-evaluated |
| No credit closure process | No way to formally wind down a credit account |

### Module Purpose

The `credit_management` module provides the **formal starting point** for the entire credit-to-guarantee chain:

```
credit_management                    guarantee_deposit
┌──────────────────────┐            ┌──────────────────────┐
│ Credit Application   │            │                      │
│      ↓               │            │                      │
│ Evaluation           │            │                      │
│      ↓               │            │                      │
│ Approval             │──auto──→   │ Guarantee Request    │
│      ↓               │  chain     │      ↓               │
│ Credit Assigned      │            │ Installments         │
│      ↓               │            │      ↓               │
│ Periodic Review      │            │ First Payment        │
│      ↓               │            │      ↓               │
│ Suspension / Closure │            │ Credit Activated     │
└──────────────────────┘            └──────────────────────┘
```

### Dependency

```python
# __manifest__.py
'depends': ['base', 'account', 'sale', 'mail', 'guarantee_deposit'],
```

---

## 2. Complete Credit Lifecycle

### Real-World Flow

```
REAL WORLD                                SYSTEM

Akram buys cash for 6 months              res.partner exists (cash customer)
         ↓
Tariq (salesman) says:                    
"Give Akram credit"                →  credit.application (draft)
         ↓
Tariq fills justification:
  - monthly purchase estimate
  - shop size, CNIC, references
  - guarantor details                →  state: submitted
         ↓
Khalid (Credit Manager) evaluates:
  - cash purchase history
  - references verified
  - shop visit done                  →  credit.evaluation record created
         ↓
Khalid approves (or → CFO)          →  state: approved
                                         _finalize_approval():
                                         ├── partner.credit_limit = approved_limit
                                         ├── partner.is_credit_customer = True
                                         ├── partner.credit_tier = computed
                                         ├── guarantee.request created
                                         ├── installments generated
                                         ├── guarantee invoices created
                                         └── guarantee.history logged
         ↓
Bilal tells Akram:
"Approved. First 2 lakh jama karo"      active_credit_limit = 0 (gate locked)
         ↓
Akram pays first installment      →  active_credit_limit = approved limit
         ↓
Normal business cycle              →  SO confirmation with credit checks
         ↓
6 months later: periodic review    →  credit.review record
         ↓
If needed: suspension or closure   →  credit.suspension record
```

### Lifecycle States

```
┌─────────┐    ┌───────────┐    ┌──────────┐    ┌──────────┐
│  CASH   │───→│  APPLIED  │───→│ APPROVED │───→│  ACTIVE  │
│ CUSTOMER│    │           │    │          │    │          │
└─────────┘    └───────────┘    └──────────┘    └──────────┘
                    │                                 │
                    ▼                                 ▼
               ┌──────────┐                    ┌───────────┐
               │ REJECTED │                    │  REVIEW   │
               └──────────┘                    └───────────┘
                                                    │
                                          ┌─────────┼─────────┐
                                          ▼         ▼         ▼
                                    ┌──────────┐ ┌─────┐ ┌────────┐
                                    │SUSPENDED │ │RENEW│ │ CLOSED │
                                    └──────────┘ └─────┘ └────────┘
                                         │
                                         ▼
                                   ┌──────────┐
                                   │REINSTATED│
                                   └──────────┘
```

---

## 3. Credit Application Model

### Model: `credit.application`

```python
class CreditApplication(models.Model):
    _name = 'credit.application'
    _description = 'Credit Limit Application'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    # ── Identity ────────────────────────────────────────────
    name = fields.Char(
        default='New', readonly=True, copy=False,
        help='Auto-generated sequence: CA-XXXX'
    )
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company, required=True
    )
    currency_id = fields.Many2one(related='company_id.currency_id')

    # ── Who ─────────────────────────────────────────────────
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True,
        domain=[('is_company', '=', True)]
    )
    requested_by = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user
    )
    salesman_id = fields.Many2one(
        'res.users', string='Assigned Salesman'
    )

    # ── What ────────────────────────────────────────────────
    application_type = fields.Selection([
        ('new', 'New Credit Customer'),
        ('increase', 'Limit Increase'),
        ('reinstate', 'Reinstate Credit'),
    ], required=True, default='new')
    requested_limit = fields.Monetary(required=True)
    approved_limit = fields.Monetary(
        help='May differ from requested — Credit Manager decides'
    )
    current_limit = fields.Monetary(readonly=True)

    # ── Justification ───────────────────────────────────────
    monthly_purchase_estimate = fields.Monetary()
    cash_purchase_months = fields.Integer(string='Months as Cash Customer')
    cash_purchase_total = fields.Monetary(
        compute='_compute_cash_history', store=True
    )
    cash_purchase_avg_monthly = fields.Monetary(
        compute='_compute_cash_history', store=True
    )

    # ── Retailer Profile ────────────────────────────────────
    shop_address = fields.Text()
    shop_size = fields.Selection([
        ('small', 'Small — Single Counter'),
        ('medium', 'Medium — 2-3 Staff'),
        ('large', 'Large — Warehouse Level'),
    ])
    shop_ownership = fields.Selection([
        ('owned', 'Owned'), ('rented', 'Rented'),
    ])
    years_in_business = fields.Integer()
    cnic = fields.Char(string='CNIC Number')
    ntn = fields.Char(string='NTN Number')

    # ── References & Guarantor ──────────────────────────────
    reference_1_name = fields.Char()
    reference_1_relation = fields.Char()
    reference_1_phone = fields.Char()
    reference_1_verified = fields.Boolean()
    reference_2_name = fields.Char()
    reference_2_relation = fields.Char()
    reference_2_phone = fields.Char()
    reference_2_verified = fields.Boolean()
    guarantor_id = fields.Many2one('res.partner', string='Guarantor')
    guarantor_capacity = fields.Monetary()

    # ── Field Visit ─────────────────────────────────────────
    field_visit_done = fields.Boolean()
    field_visit_date = fields.Date()
    field_visit_by = fields.Many2one('res.users')
    field_visit_notes = fields.Text()
    field_visit_photos = fields.Many2many('ir.attachment')

    # ── Evaluation ──────────────────────────────────────────
    evaluation_id = fields.Many2one('credit.evaluation', readonly=True)
    evaluation_score = fields.Float(related='evaluation_id.total_score')
    risk_category = fields.Selection(related='evaluation_id.risk_category')

    # ── Approval ────────────────────────────────────────────
    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('evaluation', 'Under Evaluation'),
        ('pending_cm', 'Pending CM Approval'),
        ('pending_cfo', 'Pending CFO Approval'),
        ('pending_committee', 'Pending Committee'),
        ('approved', 'Approved'),
        ('activated', 'Activated'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ], default='draft', tracking=True)
    cm_approved_by = fields.Many2one('res.users')
    cm_approval_date = fields.Datetime()
    cm_notes = fields.Text()
    cfo_approved_by = fields.Many2one('res.users')
    cfo_approval_date = fields.Datetime()
    cfo_notes = fields.Text()
    rejection_reason = fields.Text()

    # ── Guarantee Link ──────────────────────────────────────
    collection_rate = fields.Float(
        help='Monthly guarantee collection %. 0 = use default from settings.'
    )
    guarantee_start_date = fields.Date()
    guarantee_request_id = fields.Many2one(
        'guarantee.request', readonly=True
    )

    # ── Notes ───────────────────────────────────────────────
    salesman_notes = fields.Text()
    internal_notes = fields.Text()

    # ── Computed ────────────────────────────────────────────
    requires_cfo = fields.Boolean(compute='_compute_requires_cfo', store=True)
    requires_committee = fields.Boolean(compute='_compute_requires_committee', store=True)
    guarantee_required = fields.Monetary(compute='_compute_guarantee_required', store=True)
    suggested_limit = fields.Monetary(compute='_compute_suggested_limit')
    days_since_submission = fields.Integer(compute='_compute_days_pending')
```

### Key Computed Methods

```python
@api.depends('partner_id')
def _compute_cash_history(self):
    """Pull historical cash purchase data from sale.order"""
    for rec in self:
        if not rec.partner_id:
            rec.cash_purchase_total = 0
            rec.cash_purchase_avg_monthly = 0
            continue
        orders = self.env['sale.order'].search([
            ('partner_id', '=', rec.partner_id.id),
            ('state', '=', 'sale'),
        ])
        rec.cash_purchase_total = sum(orders.mapped('amount_total'))
        months = max(len(set(
            o.date_order.strftime('%Y-%m') for o in orders if o.date_order
        )), 1)
        rec.cash_purchase_avg_monthly = rec.cash_purchase_total / months

@api.depends('requested_limit', 'approved_limit')
def _compute_guarantee_required(self):
    rate = float(self.env['ir.config_parameter'].sudo().get_param(
        'guarantee_deposit.guarantee_rate', default='100.0'
    ))
    for rec in self:
        limit = rec.approved_limit or rec.requested_limit
        rec.guarantee_required = limit * (rate / 100.0)

@api.depends('approved_limit', 'requested_limit')
def _compute_requires_cfo(self):
    ceiling = float(self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.cm_approval_ceiling', default='1000000'
    ))
    for rec in self:
        rec.requires_cfo = (rec.approved_limit or rec.requested_limit) > ceiling

@api.depends('approved_limit', 'requested_limit')
def _compute_requires_committee(self):
    threshold = float(self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.committee_threshold', default='5000000'
    ))
    for rec in self:
        rec.requires_committee = (rec.approved_limit or rec.requested_limit) > threshold

@api.depends('cash_purchase_avg_monthly')
def _compute_suggested_limit(self):
    multiplier = float(self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.suggested_limit_multiplier', default='2.0'
    ))
    for rec in self:
        rec.suggested_limit = rec.cash_purchase_avg_monthly * multiplier
```

### Mock Data — Akram General Store (CA-0001)

| Field | Value |
|---|---|
| Customer | Akram General Store |
| Requested By | Tariq (Salesman) |
| Application Type | New Credit Customer |
| Requested Limit | ₨ 10,00,000 |
| Monthly Purchase Estimate | ₨ 5,00,000 |
| Cash History | 6 months, ₨ 28,00,000 total, ₨ 4,67,000/month avg |
| Suggested Limit (system) | ₨ 9,34,000 (2× avg monthly) |
| Shop Size | Medium — 2-3 Staff |
| Shop Ownership | Owned |
| Years in Business | 8 |
| CNIC | 33100-XXXXXXX-X |
| Reference 1 | Haji Farooq (supplier, 10 years) ✅ Verified |
| Reference 2 | Malik Stores (existing credit customer) ✅ Verified |
| Guarantor | Ahmed Khan (capacity ₨ 50,00,000) |
| Field Visit | Done ✅ (28 Feb 2025, by Bilal) |
| Salesman Notes | "Regular cash customer 6 months. Never missed. Expanding shop." |

---

## 4. Credit Evaluation Criteria

### Model: `credit.evaluation`

A structured scorecard filled by the Credit Manager during review.

```python
class CreditEvaluation(models.Model):
    _name = 'credit.evaluation'
    _description = 'Credit Evaluation Scorecard'

    application_id = fields.Many2one('credit.application', required=True)
    partner_id = fields.Many2one(related='application_id.partner_id')
    evaluated_by = fields.Many2one(
        'res.users', default=lambda self: self.env.user
    )
    evaluation_date = fields.Date(default=fields.Date.context_today)

    # ── Scoring Criteria (each 0-10) ───────────────────────
    score_purchase_history = fields.Integer(string='Purchase History (0-10)')
    score_payment_punctuality = fields.Integer(string='Payment Punctuality (0-10)')
    score_business_stability = fields.Integer(string='Business Stability (0-10)')
    score_references = fields.Integer(string='References Quality (0-10)')
    score_guarantor_strength = fields.Integer(string='Guarantor Strength (0-10)')
    score_shop_assessment = fields.Integer(string='Shop Assessment (0-10)')
    score_market_reputation = fields.Integer(string='Market Reputation (0-10)')
    score_documentation = fields.Integer(string='Documentation (0-10)')

    # ── Weights (configurable per company) ─────────────────
    weight_purchase_history = fields.Float(default=20.0)
    weight_payment_punctuality = fields.Float(default=15.0)
    weight_business_stability = fields.Float(default=15.0)
    weight_references = fields.Float(default=10.0)
    weight_guarantor_strength = fields.Float(default=15.0)
    weight_shop_assessment = fields.Float(default=10.0)
    weight_market_reputation = fields.Float(default=10.0)
    weight_documentation = fields.Float(default=5.0)

    # ── Computed ───────────────────────────────────────────
    total_score = fields.Float(
        compute='_compute_total_score', store=True
    )
    risk_category = fields.Selection([
        ('low', 'Low Risk — Score ≥ 70'),
        ('medium', 'Medium Risk — Score 50-69'),
        ('high', 'High Risk — Score < 50'),
    ], compute='_compute_total_score', store=True)

    # ── Decision ───────────────────────────────────────────
    recommendation = fields.Selection([
        ('approve', 'Recommend Approval'),
        ('approve_reduced', 'Approve with Reduced Limit'),
        ('reject', 'Recommend Rejection'),
        ('defer', 'Defer — Need More Information'),
    ])
    recommended_limit = fields.Monetary()
    evaluator_notes = fields.Text()
```

### Scoring Logic

```python
@api.depends(
    'score_purchase_history', 'score_payment_punctuality',
    'score_business_stability', 'score_references',
    'score_guarantor_strength', 'score_shop_assessment',
    'score_market_reputation', 'score_documentation',
)
def _compute_total_score(self):
    for rec in self:
        pairs = [
            (rec.score_purchase_history, rec.weight_purchase_history),
            (rec.score_payment_punctuality, rec.weight_payment_punctuality),
            (rec.score_business_stability, rec.weight_business_stability),
            (rec.score_references, rec.weight_references),
            (rec.score_guarantor_strength, rec.weight_guarantor_strength),
            (rec.score_shop_assessment, rec.weight_shop_assessment),
            (rec.score_market_reputation, rec.weight_market_reputation),
            (rec.score_documentation, rec.weight_documentation),
        ]
        weighted_sum = sum(score * weight for score, weight in pairs)
        total_weight = sum(weight for _, weight in pairs)
        rec.total_score = (weighted_sum / (total_weight * 10)) * 100 if total_weight else 0

        if rec.total_score >= 70:
            rec.risk_category = 'low'
        elif rec.total_score >= 50:
            rec.risk_category = 'medium'
        else:
            rec.risk_category = 'high'
```

### Mock Evaluation — Akram

| Criterion | Weight | Score (0-10) | Weighted |
|---|---|---|---|
| Purchase History | 20% | 8 | 16.0 |
| Payment Punctuality | 15% | 9 | 13.5 |
| Business Stability | 15% | 7 | 10.5 |
| References Quality | 10% | 8 | 8.0 |
| Guarantor Strength | 15% | 7 | 10.5 |
| Shop Assessment | 10% | 6 | 6.0 |
| Market Reputation | 10% | 7 | 7.0 |
| Documentation | 5% | 8 | 4.0 |
| **Total** | **100%** | | **75.5/100 — 🟢 Low Risk** |

Recommendation: Approve | Recommended Limit: ₨ 10,00,000

---

## 5. Approval Workflow — State Machine

### State Flow

```
draft → submitted → evaluation → pending_cm ──→ pending_cfo ──→ approved → activated
                                    │    │            │
                                    │    │            ▼
                                    │    │       rejected
                                    │    ▼
                                    │  pending_committee → approved
                                    ▼                        │
                                rejected                rejected
```

### Transition Methods

```python
def action_submit(self):
    """Salesman submits for evaluation"""
    self.ensure_one()
    if not self.partner_id:
        raise UserError(_('Customer is required.'))
    if self.requested_limit <= 0:
        raise UserError(_('Requested limit must be greater than zero.'))
    if self.application_type == 'new' and self.partner_id.is_credit_customer:
        raise UserError(_(
            'This customer already has credit. Use "Limit Increase" type.'
        ))
    if self.application_type == 'increase' and not self.partner_id.is_credit_customer:
        raise UserError(_(
            'This customer has no credit. Use "New Credit Customer" type.'
        ))

    min_months = int(self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.min_cash_months', default='3'
    ))
    if self.application_type == 'new' and self.cash_purchase_months < min_months:
        raise UserError(_(
            'Customer must have at least %s months of cash purchase history.'
        ) % min_months)

    self.current_limit = self.partner_id.credit_limit or 0
    self.name = self.env['ir.sequence'].next_by_code('credit.application') or 'New'
    self.state = 'submitted'

    # Schedule activity for Credit Manager
    cm_user = self._get_credit_manager()
    if cm_user:
        self.activity_schedule(
            'mail.mail_activity_data_todo',
            user_id=cm_user.id,
            summary=_('Credit Application: %s — %s') % (
                self.partner_id.name, self.requested_limit
            ),
        )

def action_start_evaluation(self):
    """Credit Manager opens evaluation"""
    self.ensure_one()

    require_visit = self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.require_field_visit', default='True'
    )
    if require_visit == 'True' and not self.field_visit_done:
        raise UserError(_('Shop visit must be completed before evaluation.'))

    evaluation = self.env['credit.evaluation'].create({
        'application_id': self.id,
    })
    self.evaluation_id = evaluation.id
    self.state = 'evaluation'

def action_submit_for_approval(self):
    """Evaluation done, route to correct approver"""
    self.ensure_one()
    if not self.evaluation_id:
        raise UserError(_('Evaluation must be completed first.'))
    if self.evaluation_id.recommendation == 'defer':
        raise UserError(_(
            'Evaluation recommends deferral. Resolve outstanding items first.'
        ))
    if not self.approved_limit:
        self.approved_limit = (
            self.evaluation_id.recommended_limit or self.requested_limit
        )
    self.state = 'pending_cm'

def action_cm_approve(self):
    """Credit Manager approves"""
    self.ensure_one()
    self.cm_approved_by = self.env.user
    self.cm_approval_date = fields.Datetime.now()

    if self.requires_committee:
        self.state = 'pending_committee'
    elif self.requires_cfo:
        self.state = 'pending_cfo'
        cfo = self._get_cfo_user()
        if cfo:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=cfo.id,
                summary=_('CFO Approval: %s — %s') % (
                    self.partner_id.name, self.approved_limit
                ),
            )
    else:
        self._finalize_approval()

def action_cfo_approve(self):
    """CFO approves"""
    self.ensure_one()
    self.cfo_approved_by = self.env.user
    self.cfo_approval_date = fields.Datetime.now()
    self._finalize_approval()

def action_reject(self):
    """Reject at any approval stage"""
    self.ensure_one()
    if not self.rejection_reason:
        raise UserError(_('Please provide a rejection reason.'))
    self.state = 'rejected'
    self.partner_id.message_post(
        body=_('Credit application %s REJECTED. Reason: %s') % (
            self.name, self.rejection_reason
        ),
        message_type='comment',
        subtype_xmlid='mail.mt_note',
    )
```

### Approval Thresholds

| Limit Range | Approver Required |
|---|---|
| ≤ CM Ceiling (default ₨ 10,00,000) | Credit Manager alone |
| > CM Ceiling, ≤ Committee Threshold | Credit Manager + CFO |
| > Committee Threshold (default ₨ 50,00,000) | CM + CFO + Credit Committee |

---

## 6. Auto-Chain on Approval — Guarantee Integration

### The Critical Method: `_finalize_approval()`

When approved, the system creates the entire guarantee chain in one transaction:

```python
def _finalize_approval(self):
    self.ensure_one()
    partner = self.partner_id

    # ── 1. Update Partner ─────────────────────────────────
    partner_vals = {
        'is_credit_customer': True,
        'credit_limit': self.approved_limit,
    }
    if self.salesman_id:
        partner_vals['user_id'] = self.salesman_id.id
    if self.guarantor_id:
        partner_vals['guarantor_id'] = self.guarantor_id.id
    if self.cnic:
        partner_vals['cnic'] = self.cnic
    if self.ntn:
        partner_vals['ntn'] = self.ntn
    partner.write(partner_vals)

    # ── 2. Compute guarantee amount ───────────────────────
    guarantee_rate = float(self.env['ir.config_parameter'].sudo().get_param(
        'guarantee_deposit.guarantee_rate', default='100.0'
    ))
    if self.application_type == 'increase':
        guarantee_amount = (
            (self.approved_limit - self.current_limit) * (guarantee_rate / 100.0)
        )
        previous_limit = self.current_limit
        trigger = 'limit_increase'
    else:
        guarantee_amount = self.approved_limit * (guarantee_rate / 100.0)
        previous_limit = 0
        trigger = 'initial'

    # ── 3. Collection plan ────────────────────────────────
    collection_rate = self.collection_rate or float(
        self.env['ir.config_parameter'].sudo().get_param(
            'guarantee_deposit.collection_rate', default='20.0'
        )
    )
    from dateutil.relativedelta import relativedelta
    start_date = self.guarantee_start_date or (
        fields.Date.today() + relativedelta(months=1)
    ).replace(day=1)

    # ── 4. Create guarantee request ───────────────────────
    guarantee_request = self.env['guarantee.request'].create({
        'partner_id': partner.id,
        'trigger': trigger,
        'required_amount': guarantee_amount,
        'previous_limit': previous_limit,
        'guarantor_id': self.guarantor_id.id if self.guarantor_id else False,
        'collection_rate': collection_rate,
        'start_date': start_date,
        'credit_application_id': self.id,  # backlink
    })

    # ── 5. Generate installments ──────────────────────────
    guarantee_request.action_generate_installments()

    # ── 6. Confirm (creates guarantee invoices) ───────────
    guarantee_request.action_confirm()

    # ── 7. Link & finalize ────────────────────────────────
    self.guarantee_request_id = guarantee_request.id
    self.state = 'approved'

    # ── 8. Log ────────────────────────────────────────────
    self.env['guarantee.history'].create({
        'partner_id': partner.id,
        'event_type': 'credit_application_approved',
        'event_date': fields.Datetime.now(),
        'user_id': self.env.uid,
        'amount': self.approved_limit,
        'notes': (
            'Credit application %s approved.\n'
            'Limit: %s | Guarantee: %s | Plan: %s installments\n'
            'Evaluation score: %s | Risk: %s'
        ) % (
            self.name, self.approved_limit, guarantee_amount,
            guarantee_request.num_installments,
            self.evaluation_score, self.risk_category,
        ),
    })

    partner.message_post(
        body=_(
            '✅ Credit Application %s APPROVED\n'
            'Limit: %s | Guarantee: %s\n'
            'Plan: %s installments of %s/month\n'
            'First Installment Due: %s\n'
            'Evaluation: %s/100 (%s Risk)'
        ) % (
            self.name, self.approved_limit, guarantee_amount,
            guarantee_request.num_installments,
            guarantee_amount * collection_rate / 100.0,
            start_date,
            round(self.evaluation_score), self.risk_category or '',
        ),
        message_type='comment',
        subtype_xmlid='mail.mt_note',
    )
```

### After Approval — State

```
Akram General Store
├── Credit Limit: 10,00,000            ← set by _finalize_approval
├── Is Credit Customer: True ✅
├── Active Credit Limit: 0             ← gate locked, waiting 1st installment
├── Guarantee Request: GR-001          ← auto-created
├── Installments: 5 × 2,00,000        ← auto-generated
├── Guarantee Invoices: 5 drafts       ← auto-created
├── Application State: approved
└── Credit Tier: Silver (computed)
```

---

## 7. Credit Review & Periodic Re-Evaluation

### Model: `credit.review`

```python
class CreditReview(models.Model):
    _name = 'credit.review'
    _description = 'Periodic Credit Review'
    _inherit = ['mail.thread']

    partner_id = fields.Many2one('res.partner', required=True)
    review_date = fields.Date(default=fields.Date.context_today)
    next_review_date = fields.Date()
    reviewed_by = fields.Many2one(
        'res.users', default=lambda self: self.env.user
    )
    review_type = fields.Selection([
        ('scheduled', 'Scheduled Review'),
        ('triggered', 'Triggered by Event'),
        ('annual', 'Annual Review'),
    ])
    trigger_reason = fields.Text()

    # ── Snapshot at Review Time ─────────────────────────────
    current_limit = fields.Monetary()
    current_guarantee_held = fields.Monetary()
    current_receivables = fields.Monetary()
    current_credit_score = fields.Float()
    current_risk_rating = fields.Char()
    overdue_count_last_6m = fields.Integer()
    lock_count_last_12m = fields.Integer()
    average_payment_days = fields.Float()
    total_purchases_review_period = fields.Monetary()

    # ── Decision ────────────────────────────────────────────
    outcome = fields.Selection([
        ('maintain', 'Maintain Current Limit'),
        ('increase', 'Recommend Increase'),
        ('decrease', 'Decrease Limit'),
        ('suspend', 'Suspend Credit'),
        ('close', 'Close Credit Account'),
    ])
    new_limit = fields.Monetary()
    follow_up_application_id = fields.Many2one('credit.application')
    notes = fields.Text()
    state = fields.Selection([
        ('draft', 'Draft'), ('completed', 'Completed'),
    ], default='draft')
```

### Auto-Trigger Cron

```python
@api.model
def _cron_schedule_reviews(self):
    """Nightly: create review records for customers due"""
    today = fields.Date.today()
    from datetime import timedelta

    # 1. Scheduled reviews
    partners_due = self.env['res.partner'].search([
        ('is_credit_customer', '=', True),
        ('credit_next_review_date', '<=', today),
    ])

    # 2. Score dropped below 50
    partners_risk = self.env['res.partner'].search([
        ('is_credit_customer', '=', True),
        ('credit_risk_score', '<', 50),
        ('credit_last_review_date', '<', today - timedelta(days=30)),
    ])

    # 3. No review in 12 months
    partners_annual = self.env['res.partner'].search([
        ('is_credit_customer', '=', True),
        ('credit_last_review_date', '<', today - timedelta(days=365)),
    ])

    # 4. Inactive — no purchase in N months
    inactivity_months = int(self.env['ir.config_parameter'].sudo().get_param(
        'credit_management.inactivity_months', default='6'
    ))
    cutoff = today - timedelta(days=inactivity_months * 30)
    all_credit_partners = self.env['res.partner'].search([
        ('is_credit_customer', '=', True),
    ])
    partners_inactive = all_credit_partners.filtered(
        lambda p: not self.env['sale.order'].search_count([
            ('partner_id', '=', p.id),
            ('state', '=', 'sale'),
            ('date_order', '>=', cutoff),
        ])
    )

    all_partners = partners_due | partners_risk | partners_annual | partners_inactive

    for partner in all_partners:
        existing = self.search([
            ('partner_id', '=', partner.id),
            ('state', '=', 'draft'),
        ], limit=1)
        if existing:
            continue

        reasons = []
        if partner in partners_due:
            reasons.append('Scheduled review date reached')
        if partner in partners_risk:
            reasons.append('Credit score below 50 (%s)' % partner.credit_risk_score)
        if partner in partners_annual:
            reasons.append('Annual review due — no review in 12 months')
        if partner in partners_inactive:
            reasons.append('Inactive — no purchase in %s+ months' % inactivity_months)

        review_type = 'triggered' if partner in partners_risk else (
            'scheduled' if partner in partners_due else 'annual'
        )

        self.create({
            'partner_id': partner.id,
            'review_type': review_type,
            'trigger_reason': '; '.join(reasons),
            'current_limit': partner.credit_limit,
            'current_guarantee_held': partner.guarantee_deposit_amount,
            'current_receivables': partner.total_receivable,
            'current_credit_score': partner.credit_risk_score,
            'current_risk_rating': partner.credit_risk_rating,
        })
```

### Review Frequency by Tier

| Tier | Limit Range | Default Review Frequency |
|---|---|---|
| Platinum | ≥ ₨ 50,00,000 | Every 3 months |
| Gold | ₨ 20-50L | Every 6 months |
| Silver | ₨ 5-20L | Every 12 months |
| Bronze | < ₨ 5L | Every 12 months |
| Any (High Risk, score < 50) | — | Monthly |

---

## 8. Credit Suspension & Closure

### Model: `credit.suspension`

```python
class CreditSuspension(models.Model):
    _name = 'credit.suspension'
    _description = 'Credit Suspension / Closure'
    _inherit = ['mail.thread']

    partner_id = fields.Many2one('res.partner', required=True)
    action_type = fields.Selection([
        ('suspend', 'Temporary Suspension'),
        ('close', 'Permanent Closure'),
    ], required=True)
    reason = fields.Selection([
        ('review_outcome', 'Performance Decline'),
        ('fraud', 'Suspected Fraud'),
        ('default', 'Payment Default'),
        ('voluntary', 'Customer Request'),
        ('inactivity', 'Inactivity — No Purchase 6+ Months'),
        ('other', 'Other'),
    ])
    reason_details = fields.Text()
    effective_date = fields.Date(default=fields.Date.context_today)

    # ── Snapshot ────────────────────────────────────────────
    limit_before = fields.Monetary()
    guarantee_held = fields.Monetary()
    outstanding_receivables = fields.Monetary()
    credit_score = fields.Float()

    # ── Settlement ──────────────────────────────────────────
    settlement_plan = fields.Text()
    guarantee_action = fields.Selection([
        ('hold', 'Hold Until Receivables Cleared'),
        ('apply', 'Apply Against Receivables Now'),
        ('release', 'Refund — Receivables Already Zero'),
    ])

    # ── Reinstatement (suspension only) ─────────────────────
    reinstate_eligible_date = fields.Date()
    reinstatement_conditions = fields.Text()

    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('settled', 'Settled'),
        ('reinstated', 'Reinstated'),
    ], default='draft')
    approved_by = fields.Many2one('res.users')
```

### Suspension vs Closure

| Aspect | Suspension | Closure |
|---|---|---|
| credit_limit | Stays, but locked to 0 | Set to 0 |
| is_credit_customer | Still True | False |
| Guarantee | Held until resolved | Applied/released per decision |
| Reinstatement | Yes, after conditions met | Must re-apply via credit.application |
| Lock reason | `suspended` | `account_closed` |

### Confirm Action

```python
def action_confirm(self):
    self.ensure_one()
    partner = self.partner_id

    if self.action_type == 'close':
        if self.outstanding_receivables > 0 and self.guarantee_action == 'release':
            raise UserError(_(
                'Cannot release guarantee while receivables are outstanding.'
            ))
        if self.guarantee_action == 'apply':
            return partner.action_open_apply_wizard()
        if self.guarantee_action == 'release' and self.outstanding_receivables == 0:
            return partner.action_open_release_wizard()

        partner.write({
            'credit_limit': 0,
            'is_credit_customer': False,
        })
        partner._apply_credit_lock(
            reason='account_closed',
            notes='Closed: %s — %s' % (self.reason, self.reason_details or '')
        )

    elif self.action_type == 'suspend':
        partner._apply_credit_lock(
            reason='suspended',
            notes='Suspended: %s — %s. Conditions: %s' % (
                self.reason, self.reason_details or '',
                self.reinstatement_conditions or ''
            )
        )

    self.state = 'confirmed'
    self.approved_by = self.env.user

    # Log to guarantee history
    self.env['guarantee.history'].create({
        'partner_id': partner.id,
        'event_type': (
            'credit_closed' if self.action_type == 'close' else 'credit_suspended'
        ),
        'event_date': fields.Datetime.now(),
        'user_id': self.env.uid,
        'notes': '%s: %s' % (self.action_type, self.reason_details or self.reason),
    })
```

---

## 9. Retailer Classification & Tiering

### Tier Definition

| Tier | Limit Range | Review | Color |
|---|---|---|---|
| Bronze | < ₨ 5,00,000 | Annual | 🟤 |
| Silver | ₨ 5,00,000 — 19,99,999 | Annual | ⚪ |
| Gold | ₨ 20,00,000 — 49,99,999 | 6 months | 🟡 |
| Platinum | ≥ ₨ 50,00,000 | 3 months | 💎 |

### Implementation on `res.partner`

```python
credit_tier = fields.Selection([
    ('bronze', 'Bronze'),
    ('silver', 'Silver'),
    ('gold', 'Gold'),
    ('platinum', 'Platinum'),
], compute='_compute_credit_tier', store=True)

@api.depends('credit_limit')
def _compute_credit_tier(self):
    tiers = [
        (5000000, 'platinum'),
        (2000000, 'gold'),
        (500000, 'silver'),
    ]
    for partner in self:
        partner.credit_tier = 'bronze'
        for threshold, tier in tiers:
            if partner.credit_limit >= threshold:
                partner.credit_tier = tier
                break
```

---

## 10. Salesman Field Request

### Model: `credit.field.request`

Simplified pre-application from the field, later converted to full application.

```python
class CreditFieldRequest(models.Model):
    _name = 'credit.field.request'
    _description = 'Salesman Field Credit Request'
    _inherit = ['mail.thread']

    salesman_id = fields.Many2one(
        'res.users', default=lambda self: self.env.user, required=True
    )
    customer_name = fields.Char(required=True)
    customer_phone = fields.Char(required=True)
    customer_address = fields.Text()
    estimated_monthly_purchase = fields.Monetary()
    requested_limit = fields.Monetary(required=True)
    reason = fields.Text(string='Why Give Credit?', required=True)
    photo_ids = fields.Many2many('ir.attachment', string='Shop Photos')

    state = fields.Selection([
        ('new', 'New'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    ], default='new')

    partner_id = fields.Many2one('res.partner', string='Matched Customer')
    application_id = fields.Many2one('credit.application')

    def action_convert_to_application(self):
        """Back-office converts to full application"""
        self.ensure_one()
        if not self.partner_id:
            partner = self.env['res.partner'].create({
                'name': self.customer_name,
                'phone': self.customer_phone,
                'street': self.customer_address,
                'is_company': True,
            })
            self.partner_id = partner.id

        application = self.env['credit.application'].create({
            'partner_id': self.partner_id.id,
            'requested_by': self.salesman_id.id,
            'salesman_id': self.salesman_id.id,
            'application_type': 'new',
            'requested_limit': self.requested_limit,
            'monthly_purchase_estimate': self.estimated_monthly_purchase,
            'salesman_notes': self.reason,
            'shop_address': self.customer_address,
        })
        self.application_id = application.id
        self.state = 'accepted'
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'credit.application',
            'res_id': application.id,
            'view_mode': 'form',
        }
```

---

## 11. Credit Committee Workflow

### For Large Credit Limits (Above Committee Threshold)

```python
class CreditCommitteeMeeting(models.Model):
    _name = 'credit.committee.meeting'
    _description = 'Credit Committee Meeting'
    _inherit = ['mail.thread']

    name = fields.Char(default='New', readonly=True)
    meeting_date = fields.Datetime(required=True)
    chairperson_id = fields.Many2one('res.users')
    attendee_ids = fields.Many2many('res.users')
    application_ids = fields.Many2many('credit.application')
    minutes = fields.Html()
    state = fields.Selection([
        ('scheduled', 'Scheduled'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
    ], default='scheduled')
    decision_ids = fields.One2many('credit.committee.decision', 'meeting_id')


class CreditCommitteeDecision(models.Model):
    _name = 'credit.committee.decision'
    _description = 'Committee Decision per Application'

    meeting_id = fields.Many2one('credit.committee.meeting', required=True)
    application_id = fields.Many2one('credit.application', required=True)
    decision = fields.Selection([
        ('approved', 'Approved'),
        ('approved_reduced', 'Approved Reduced'),
        ('deferred', 'Deferred'),
        ('rejected', 'Rejected'),
    ])
    approved_limit = fields.Monetary()
    conditions = fields.Text()
    vote_for = fields.Integer()
    vote_against = fields.Integer()
    vote_abstain = fields.Integer()

    def action_apply_decision(self):
        """Apply committee decision to the application"""
        self.ensure_one()
        app = self.application_id
        if self.decision == 'approved':
            app.approved_limit = self.approved_limit or app.approved_limit
            app._finalize_approval()
        elif self.decision == 'approved_reduced':
            app.approved_limit = self.approved_limit
            app._finalize_approval()
        elif self.decision == 'rejected':
            app.rejection_reason = self.conditions or 'Rejected by committee'
            app.action_reject()
```

---

# PART B — TECHNICAL IMPLEMENTATION

---

## 12. Configuration Settings

```python
class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    cm_approval_ceiling = fields.Monetary(
        config_parameter='credit_management.cm_approval_ceiling',
        default=1000000
    )
    cfo_approval_ceiling = fields.Monetary(
        config_parameter='credit_management.cfo_approval_ceiling',
        default=5000000
    )
    committee_threshold = fields.Monetary(
        config_parameter='credit_management.committee_threshold',
        default=5000000
    )
    suggested_limit_multiplier = fields.Float(
        config_parameter='credit_management.suggested_limit_multiplier',
        default=2.0
    )
    default_review_months = fields.Integer(
        config_parameter='credit_management.default_review_months',
        default=12
    )
    require_field_visit = fields.Boolean(
        config_parameter='credit_management.require_field_visit',
        default=True
    )
    require_cnic = fields.Boolean(
        config_parameter='credit_management.require_cnic',
        default=True
    )
    require_guarantor = fields.Boolean(
        config_parameter='credit_management.require_guarantor',
        default=True
    )
    min_cash_months = fields.Integer(
        config_parameter='credit_management.min_cash_months',
        default=3
    )
    inactivity_months = fields.Integer(
        config_parameter='credit_management.inactivity_months',
        default=6
    )
```

---

## 13. Dashboard & Reporting

### Applications Pipeline (Kanban)

```
[ Draft: 3 ] → [ Submitted: 5 ] → [ Evaluation: 2 ] → [ CM: 4 ] → [ CFO: 1 ] → [ Approved: 8 ]
```

### Credit Portfolio Summary

| Metric | Value |
|---|---|
| Total Credit Customers | 187 |
| Total Credit Exposure | ₨ 8.5 Cr |
| Guarantee Coverage | 57.6% |
| By Tier | Platinum: 5, Gold: 22, Silver: 68, Bronze: 92 |
| Pending Applications | 15 |
| Pending Reviews | 8 |
| Suspended | 4 |

### Key Reports

| Report | Purpose |
|---|---|
| Application Aging | Pending > 7 days |
| Approval Turnaround | Avg days submission → approval |
| Evaluation Score Distribution | Bar chart of scores |
| Tier Distribution | Pie chart |
| Review Calendar | Upcoming reviews by date |
| Salesman Performance | Applications per salesman, approval rate |

---

## 14. Security Groups & Access Control

### Groups

| Group | Internal Name | Access |
|---|---|---|
| Salesman | `group_salesman` | Create field requests, view own apps |
| Credit Analyst | `group_analyst` | Create apps, do evaluations |
| Credit Manager | `group_cm` | Approve, review, suspend |
| CFO | `group_cfo` | High-value approvals, close accounts |
| Committee | `group_committee` | Committee meetings & decisions |

### Button Visibility

| Button | Visible To |
|---|---|
| Submit Application | Analyst, Salesman |
| Start Evaluation | CM |
| CM Approve | CM |
| CFO Approve | CFO |
| Reject | CM, CFO |
| Create Review | CM |
| Suspend / Close | CM, CFO |
| Convert Field Request | Analyst |
| Apply Committee Decision | Committee + CM |

---

## 15. Data Models Summary

| Model | Purpose |
|---|---|
| `credit.application` | Formal credit request with justification + approval |
| `credit.evaluation` | Weighted scorecard (8 criteria, 0-100 score) |
| `credit.review` | Periodic re-evaluation snapshot |
| `credit.suspension` | Suspension or closure with settlement plan |
| `credit.field.request` | Quick salesman field request → converts to app |
| `credit.committee.meeting` | Committee meeting with agenda |
| `credit.committee.decision` | Per-application vote + decision |
| `res.partner` (ext) | tier, CNIC, NTN, review dates, account status |
| `res.config.settings` (ext) | Module configuration |

---

## 16. Module Structure & File Layout

```
credit_management/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── credit_application.py
│   ├── credit_evaluation.py
│   ├── credit_review.py
│   ├── credit_suspension.py
│   ├── credit_field_request.py
│   ├── credit_committee.py
│   ├── res_partner.py
│   └── res_config_settings.py
├── views/
│   ├── credit_application_views.xml
│   ├── credit_evaluation_views.xml
│   ├── credit_review_views.xml
│   ├── credit_suspension_views.xml
│   ├── credit_field_request_views.xml
│   ├── credit_committee_views.xml
│   ├── credit_dashboard_views.xml
│   ├── res_partner_views.xml
│   ├── res_config_settings_views.xml
│   └── menu_views.xml
├── security/
│   ├── ir.model.access.csv
│   └── credit_security.xml
├── data/
│   ├── ir_sequence_data.xml
│   ├── ir_cron_data.xml
│   └── mail_template_data.xml
├── report/
│   ├── credit_application_report.xml
│   └── credit_evaluation_report.xml
├── controllers/
│   └── api.py
└── static/
    └── description/
        ├── icon.png
        └── index.html
```

---

## 17. Integration Points with Guarantee Module

### credit_management → guarantee_deposit

| Trigger | Action |
|---|---|
| Application approved | Auto-create `guarantee.request` + installments + invoices |
| Suspension with "apply" | Opens `guarantee.apply.wizard` |
| Closure with "release" | Opens `guarantee.release.wizard` |
| Review outcome = decrease | Updates `partner.credit_limit` |

### guarantee_deposit → credit_management

| Event | Action |
|---|---|
| First installment received | Application state → `activated` |
| Credit score drops < 50 | Auto-trigger `credit.review` |
| Consecutive lock event | Auto-trigger `credit.review` (type=triggered) |
| Post-release lock | Auto-trigger `credit.review` (type=triggered) |

### New Field on `guarantee.request`

```python
credit_application_id = fields.Many2one(
    'credit.application', string='Credit Application',
    readonly=True
)
```

### New Event Types on `guarantee.history`

```python
('credit_application_approved', 'Credit Application Approved'),
('credit_suspended', 'Credit Suspended'),
('credit_closed', 'Credit Account Closed'),
('credit_reinstated', 'Credit Reinstated'),
```

---

## 18. Mobile App API Endpoints

### Salesman Internal App

```python
POST /api/credit/field-request/create    → create field request
GET  /api/credit/field-request/list      → salesman's own requests
GET  /api/credit/application/list        → salesman's applications + statuses
```

### Retailer External App

```python
GET  /api/retailer/credit-status         → limit, active limit, tier, score, guarantee status
```

---

## 19. Implementation Phases

### Phase 1 — Core (Weeks 1-3)

| Item | Effort |
|---|---|
| credit.application + workflow | High |
| credit.evaluation scorecard | Medium |
| Auto-chain _finalize_approval | High |
| Partner extensions (tier, CNIC) | Low |
| Config settings | Low |
| Security groups | Low |
| Basic views | Medium |

### Phase 2 — Lifecycle (Weeks 4-5)

| Item | Effort |
|---|---|
| credit.review + cron | Medium |
| credit.suspension + closure | Medium |
| Tiering (computed) | Low |
| Guarantee module integration hooks | Medium |

### Phase 3 — Field & Committee (Weeks 6-7)

| Item | Effort |
|---|---|
| credit.field.request | Medium |
| credit.committee models | Medium |
| Pipeline kanban | Low |
| Dashboard + reports | Medium |
| PDF reports | Medium |

### Phase 4 — API (Weeks 8-9)

| Item | Effort |
|---|---|
| Salesman API endpoints | Medium |
| Retailer API endpoints | Medium |
| Push notification hooks | Medium |
| Full testing | High |

**Total: 8-9 Weeks**

---

*Version 1.0 — Credit Management Module Design*
*Companion to: Guarantee Deposit v2.0*
*Odoo 19 Community Edition*
