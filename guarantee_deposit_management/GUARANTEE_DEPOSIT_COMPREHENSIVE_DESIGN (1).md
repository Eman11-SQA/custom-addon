# Credit Limit + Guarantee Deposit — Comprehensive System Design
### Complete Design Document: Policy, Accounting, Business Rules, UX, Enhancements & Odoo 19 Implementation
### Version 2.0 — Combined Core Design + Professional Enhancements

---

## Table of Contents

**Part A — Core Business Design**
1. [Original Policy Summary](#1-original-policy-summary)
2. [Accounting Approach](#2-accounting-approach)
3. [Installment Tracking](#3-installment-tracking)
4. [Limit Activation Gate](#4-limit-activation-gate)
5. [Consecutive Missed Installments — Lock Rule](#5-consecutive-missed-installments--lock-rule)
6. [Partial Apply Logic — FIFO with Override](#6-partial-apply-logic--fifo-with-override)
7. [Audit Trail & History Log](#7-audit-trail--history-log)
8. [Guarantee Shortfall & Limit Increase Approval Workflow](#8-guarantee-shortfall--limit-increase-approval-workflow)
9. [Release Wizard — Bank Account Confirmation](#9-release-wizard--bank-account-confirmation)
10. [Post-Release Lock Rule](#10-post-release-lock-rule)
11. [Reporting — Credit Limit vs Guarantee Dashboard](#11-reporting--credit-limit-vs-guarantee-dashboard)

**Part B — Professional Enhancements**
12. [Configuration Settings Panel](#12-configuration-settings-panel)
13. [Grace Period Before Overdue](#13-grace-period-before-overdue)
14. [Installment Payment Matching via Guarantee Invoices](#14-installment-payment-matching-via-guarantee-invoices)
15. [Customer Credit Scoring / Risk Rating](#15-customer-credit-scoring--risk-rating)
16. [Credit Override on Sale Order](#16-credit-override-on-sale-order)
17. [Aging Analysis Integration](#17-aging-analysis-integration)
18. [Smart Buttons & UX on Partner Form](#18-smart-buttons--ux-on-partner-form)
19. [Kanban View for Guarantee Requests](#19-kanban-view-for-guarantee-requests)
20. [Guarantee Certificate / Receipt PDF](#20-guarantee-certificate--receipt-pdf)
21. [Guarantor Module Integration](#21-guarantor-module-integration)
22. [WhatsApp / SMS Notifications](#22-whatsapp--sms-notifications)
23. [Customer Portal Access](#23-customer-portal-access)
24. [Bulk Operations](#24-bulk-operations)
25. [Guarantee Deposit Forecasting](#25-guarantee-deposit-forecasting)
26. [Multi-Currency Support](#26-multi-currency-support)

**Part C — Technical Implementation**
27. [Data Models Summary (Complete)](#27-data-models-summary-complete)
28. [Module Structure & File Layout](#28-module-structure--file-layout)
29. [Security Groups & Access Control](#29-security-groups--access-control)
30. [Implementation Phases & Priority](#30-implementation-phases--priority)

---

# PART A — CORE BUSINESS DESIGN

---

## 1. Original Policy Summary

### Scenario

| Step | What Happens |
|------|---|
| 1 | Retailer gets **credit limit 10,000** |
| 2 | **Guarantee required = 10,000** (100% of limit) |
| 3 | **Collection plan:** Customer pays **2,000/month** (20%) for 5 months |
| 4 | **Limit increase to 20,000:** Additional **10,000** guarantee required (collected in 20% monthly installments) |

### Core Rules

- **Guarantee = 100% of credit limit** at all times (configurable — see Section 12)
- **Collection plan = 20% per month** (configurable — see Section 12)
- The guarantee is a **refundable security deposit**, kept separate from goods invoice payments
- All **apply** and **release** actions require **human intervention** — no automation

### When to Apply Guarantee to Receivables

- **Condition:** Outstanding receivables exceed **70% of the credit limit** (configurable threshold)
- **Action:** Manual — user applies guarantee to settle receivable
- **Accounting:** Debit deposit liability, Credit receivable

### When to Release (Refund) Guarantee

- **Condition:** Outstanding receivables = **zero** AND guarantee balance ≥ 50% of credit limit will drop below threshold after release (see Section 10)
- **Action:** Manual — user confirms and executes release
- **No fixed time period** — conditions alone determine eligibility

### Human Intervention — Always Required

| Action | Automated? |
|---|---|
| Apply guarantee to receivables | ❌ No — human decision |
| Release (refund) guarantee | ❌ No — human decision |
| Lock on consecutive missed installments | ✅ System detects, locks automatically |
| Unlock after consecutive miss resolved | ❌ No — Credit Manager reviews manually |
| Limit increase approval | ❌ No — approval workflow |
| Credit override on blocked SO | ❌ No — Credit Manager approves (see Section 16) |

---

## 2. Accounting Approach

### Decision: Guarantee Invoice (not Journal Entry)

**Chosen approach: Guarantee Invoice.** This was selected over JEs because:
- Gives the customer a formal document
- Integrates naturally with Odoo's payment flow
- Makes the deposit balance queryable via standard AR/AP reports
- Easier to trace per-customer than JEs
- Enables auto-generation of one invoice per installment (see Section 14)

### Account Structure

| Account | Type | Purpose |
|---|---|---|
| Customer Guarantee Deposits | Current Liability | Holds all guarantee balances. One dedicated account. Configurable in Settings (see Section 12). |
| Accounts Receivable | Asset | Goods invoices — kept completely separate from guarantee |

### On Receipt of Guarantee Installment

A **guarantee invoice** is raised for the installment amount, posted to the "Customer Guarantee Deposits" liability account. Customer pays against this invoice. The payment **never** touches the goods invoice receivable.

**Enhancement:** Each installment gets its own pre-generated guarantee invoice in `draft` state at the time the guarantee request is confirmed. When the customer pays, they pay a specific invoice → that installment auto-marks as received. See Section 14 for full detail.

### When Customer Pays Mixed Amount (e.g. 12,000 = 10,000 goods + 2,000 guarantee)

- **10,000** → Reconciled against the goods invoice (receivable cleared)
- **2,000** → Recorded as payment against the guarantee invoice (stays as liability)

These are two separate documents. They are never mixed.

---

## 3. Installment Tracking

### The Problem Without It

Without installment tracking, you have no way to:
- Know which customers are behind on guarantee installment commitments
- Block limit activation until the first installment is confirmed
- Report total shortfall across all customers
- Send timely reminders before due dates (see Section 22)
- Forecast upcoming guarantee collections (see Section 25)

### The Model

```python
class GuaranteeRequest(models.Model):
    _name = 'guarantee.request'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name              = Char(default='New', readonly=True)
    partner_id        = Many2one('res.partner')
    guarantor_id      = Many2one('res.partner')  # Enhancement: Guarantor link (Section 21)
    trigger           = Selection([('initial', 'Initial Setup'),
                                   ('limit_increase', 'Limit Increase')])
    required_amount   = Monetary       # e.g. 10,000
    collected_amount  = Monetary       # computed from installment lines
    shortfall         = Monetary       # computed: required - collected
    previous_limit    = Monetary       # limit before this request (for gate logic)
    currency_id       = Many2one('res.currency')  # Enhancement: Multi-currency (Section 26)
    status            = Selection([('draft', 'Draft'),
                                   ('in_progress', 'In Progress'),
                                   ('complete', 'Complete')])
    installment_ids   = One2many('guarantee.installment', 'request_id')


class GuaranteeInstallment(models.Model):
    _name = 'guarantee.installment'

    request_id        = Many2one('guarantee.request')
    sequence          = Integer          # installment number (1 of 5, 2 of 5, etc.)
    planned_date      = Date
    planned_amount    = Monetary
    received_amount   = Monetary
    invoice_id        = Many2one('account.move')     # Enhancement: linked guarantee invoice (Section 14)
    payment_id        = Many2one('account.payment')  # links to actual deposit payment
    status            = Selection([('pending',  'Pending'),
                                   ('grace',    'Grace Period'),   # Enhancement: Grace period (Section 13)
                                   ('received', 'Received'),
                                   ('overdue',  'Overdue'),
                                   ('partial',  'Partial')])
    # status computed: pending → grace (if within grace days) → overdue (after grace expires)
```

### Mock Data — Al-Noor Trading

Customer: Al-Noor Trading | Credit Limit: 10,000 | Collection Plan: 2,000/month × 5

**Guarantee Request GR-001 (Initial Setup)**

| # | Planned Date | Planned Amount | Received | Status |
|---|---|---|---|---|
| 1 | 01 Mar 2025 | 2,000 | 2,000 | ✅ Received |
| 2 | 01 Apr 2025 | 2,000 | 2,000 | ✅ Received |
| 3 | 01 May 2025 | 2,000 | 2,000 | ✅ Received |
| 4 | 01 Jun 2025 | 2,000 | 0 | ⚠️ Overdue |
| 5 | 01 Jul 2025 | 2,000 | 0 | 🔵 Pending |
| | **Total** | **10,000** | **6,000** | |

**Partner Summary (as of 10 Jun 2025)**

| Field | Value |
|---|---|
| Required Guarantee | 10,000 |
| Guarantee Held | 6,000 |
| Shortfall | 4,000 |
| Next Installment Due | 01 Jul 2025 — 2,000 |
| Overdue Installments | 1 (2,000 overdue since 01 Jun) |
| Credit Risk Score | 62/100 — 🟡 Good (see Section 15) |

### On Limit Increase (10,000 → 20,000)

A new separate guarantee request is spawned for the additional 10,000. Each limit increase has its own installment schedule, independent of the original.

**Guarantee Request GR-002 (Limit Increase)**

| # | Planned Date | Planned Amount | Received | Status |
|---|---|---|---|---|
| 1 | 01 Aug 2025 | 2,000 | 2,000 | ✅ Received |
| 2 | 01 Sep 2025 | 2,000 | 0 | ⚠️ Overdue |
| 3 | 01 Oct 2025 | 2,000 | 0 | 🔵 Pending |
| 4 | 01 Nov 2025 | 2,000 | 0 | 🔵 Pending |
| 5 | 01 Dec 2025 | 2,000 | 0 | 🔵 Pending |

**Combined Partner Summary (10 Sep 2025)**

| Field | Value |
|---|---|
| Granted Limit | 20,000 |
| Total Required Guarantee | 20,000 |
| Guarantee Held | 12,000 (10k GR-001 + 2k GR-002) |
| Total Shortfall | 8,000 |
| Overdue Installments | 1 (across GR-002) |

---

## 4. Limit Activation Gate

### Decision: First Installment Received → Full Limit Activates

**Rule:** The credit limit is locked until the first guarantee installment is confirmed received. Once the first installment arrives, the full granted limit becomes active immediately.

### Mock Data — Al-Noor Trading

**Before any installment:**

| Field | Value |
|---|---|
| Guarantee Held | 0 |
| Active Limit | **0 — LOCKED** |
| Can confirm Sale Orders? | ❌ No |

System blocks SO confirmation with message: *"Credit limit not yet active. First guarantee installment of 2,000 must be received before limit is activated."*

**After first installment (01 Mar 2025 — 2,000 received):**

| Field | Value |
|---|---|
| Guarantee Held | 2,000 |
| Active Limit | **10,000 ✅ — Full limit now active** |
| Can confirm Sale Orders? | ✅ Yes, up to 10,000 |

Remaining installments 2–5 continue to be collected. They do not affect the active limit — the limit is already open. The only consequence of missing them is the consecutive-miss lock (see Section 5).

### On Limit Increase

The same gate applies to new guarantee requests. The additional limit from a limit increase is locked until the first installment of the new request is received.

| Situation | Active Limit |
|---|---|
| GR-002 created, 0 installments received | 10,000 (old limit only) |
| First installment of GR-002 received (2,000) | **20,000** (full new limit active) |

### Code Logic

```python
@api.depends('guarantee_request_ids.installment_ids.status')
def _compute_active_credit_limit(self):
    for partner in self:
        active_request = partner.guarantee_request_ids.filtered(
            lambda r: r.status == 'in_progress'
        )
        if not active_request:
            partner.active_credit_limit = partner.credit_limit
            continue

        first_installment_received = any(
            line.status == 'received'
            for line in active_request.installment_ids
        )

        if first_installment_received:
            partner.active_credit_limit = partner.credit_limit  # full limit
        else:
            partner.active_credit_limit = active_request.previous_limit  # locked
```

The SO confirmation check uses `active_credit_limit` instead of raw `credit_limit`. Credit override is available for exceptional cases (see Section 16).

---

## 5. Consecutive Missed Installments — Lock Rule

### Decision: 2 Consecutive Overdue Installments → Lock Credit Limit

**Rule:** If 2 or more consecutive installments are overdue (past grace period — see Section 13), the credit limit is locked automatically by nightly cron. Unlock requires manual Credit Manager review. The consecutive miss threshold is configurable (see Section 12).

### Mock Data

| # | Planned Date | Received | Status |
|---|---|---|---|
| 1 | 01 Mar 2025 | 2,000 | ✅ Received |
| 2 | 01 Apr 2025 | 2,000 | ✅ Received |
| 3 | 01 May 2025 | 0 | ⚠️ Overdue |
| 4 | 01 Jun 2025 | 0 | ⚠️ Overdue |
| 5 | 01 Jul 2025 | 0 | 🔵 Pending |

Today: 05 Jun 2025. Installments 3 and 4 both overdue → **2 consecutive misses.**

**System action (nightly cron, 05 Jun 2025 00:01):**

| Field | Before | After |
|---|---|---|
| Active Limit | 10,000 | **0 — LOCKED** |
| Lock Reason | — | 2 consecutive installments missed |
| Lock Date | — | 05 Jun 2025 |
| Can confirm SOs? | ✅ Yes | ❌ No |
| Credit Risk Score | 62 | 42 (-20 for lock event) |

Sales team tries to confirm SO → blocked: *"Credit limit locked. Customer has missed 2 consecutive guarantee installments (May and June). Limit will restore once overdue installments are cleared and reviewed by Credit Manager."*

**Note:** Sales Manager can request a Credit Override if urgent (see Section 16). Override is logged and audited.

### How the Lock Lifts

1. Customer pays overdue installments (both flip to ✅ Received)
2. Consecutive overdue count drops to 0
3. **Credit Manager manually reviews** and restores the limit — not automatic

Manual review is required here (not auto-unlock) because consecutive misses indicate a potential credit risk that a manager should consciously reassess before restoring.

### Code Logic

```python
def _check_consecutive_overdue(self):
    installments = self.installment_ids.sorted('planned_date')
    consecutive = 0
    max_consecutive = 0
    for line in installments:
        if line.status == 'overdue':
            consecutive += 1
            max_consecutive = max(max_consecutive, consecutive)
        else:
            consecutive = 0  # reset on any non-overdue line

    consecutive_threshold = int(self.env['ir.config_parameter'].sudo().get_param(
        'guarantee_deposit.consecutive_miss_lock', default='2'
    ))
    if max_consecutive >= consecutive_threshold:
        self.partner_id.active_credit_limit = self.previous_limit
        self.partner_id.limit_lock_reason = '2_consecutive_overdue'
```

---

## 6. Partial Apply Logic — FIFO with Override

### Decision: FIFO Default, User Can Override

**Rule:** When applying guarantee to receivables, the system suggests FIFO (oldest invoice first) as the default allocation. User can switch to Largest First or Manual.

### Context — When Apply is Eligible

Apply button is visible when: outstanding receivables > 70% of credit limit (configurable) AND guarantee balance > 0.

### Mock Data

**Al-Noor Trading — 15 Jun 2025**

| Field | Value |
|---|---|
| Guarantee Held | 6,000 |
| Credit Limit | 10,000 |
| Outstanding Receivables | 8,500 (85% of limit → over 70% → eligible) |

**Open Invoices:**

| Invoice | Invoice Date | Due Date | Outstanding | Age (days) |
|---|---|---|---|---|
| INV-001 | 01 Feb 2025 | 01 Mar 2025 | 3,000 | 106 |
| INV-002 | 15 Mar 2025 | 15 Apr 2025 | 2,500 | 61 |
| INV-003 | 01 May 2025 | 01 Jun 2025 | 3,000 | 14 |
| | | **Total** | **8,500** | |

### The Apply Wizard — FIFO Default

```
APPLY GUARANTEE TO RECEIVABLES

Customer:          Al-Noor Trading
Guarantee Balance: 6,000
Total Outstanding: 8,500  (85% of limit — eligible)
Credit Risk Score: 42/100 — 🟠 Moderate

Amount to Apply:  [ 6,000 ]  ← user can change

Allocation Method:
  (•) FIFO — Oldest First     ← default
  ( ) Largest First
  ( ) Manual

SUGGESTED ALLOCATION (FIFO):
  INV-001  |  Due: 01 Mar  |  Outstanding: 3,000  |  Age: 106d  |  Apply: 3,000  (full)
  INV-002  |  Due: 15 Apr  |  Outstanding: 2,500  |  Age: 61d   |  Apply: 2,500  (full)
  INV-003  |  Due: 01 Jun  |  Outstanding: 3,000  |  Age: 14d   |  Apply:   500  (partial)

Total Applying:              6,000
Guarantee Balance After:         0
Receivables After:           2,500
Receivables After % of Limit:  25%  ← under 70%

[ Cancel ]               [ Confirm & Post JE ]
```

### If User Switches to "Largest First"

| Invoice | Outstanding | Apply Amount |
|---|---|---|
| INV-001 | 3,000 | 3,000 |
| INV-003 | 3,000 | 3,000 |
| INV-002 | 2,500 | 0 (not touched) |
| **Total** | | **6,000** |

### If User Switches to "Manual"

All apply amounts become editable. System validates: total entered ≤ guarantee balance, and per-invoice amount ≤ invoice outstanding. Confirm button disabled until validation passes.

### Journal Entry Created on Confirm

```
Journal Entry: JE-2025-0044
Date: 15 Jun 2025

Dr  Customer Guarantee Deposits    6,000   (liability reduced)
    Cr  Accounts Receivable                6,000   (receivable reduced)

Narration: Guarantee applied — Al-Noor Trading
           Allocation: FIFO
           Invoices: INV-001 (3,000), INV-002 (2,500), INV-003 (500)
```

System individually reconciles each invoice. INV-001 and INV-002 marked Paid. INV-003 partially paid (2,500 remaining).

### Partner Summary After Apply

| Field | Before | After |
|---|---|---|
| Guarantee Held | 6,000 | 0 |
| Outstanding Receivables | 8,500 | 2,500 |
| Receivables as % of Limit | 85% | 25% |
| Over 70% threshold? | ✅ Yes | ❌ No |
| Apply button visible? | ✅ Yes | ❌ Hidden |
| Release button visible? | ❌ No | ❌ No (receivables not zero) |

---

## 7. Audit Trail & History Log

### Why It's Mandatory

Without a log, you cannot answer: "Who used the customer's deposit, when, and what were the receivables at that time?" This is essential for disputes and audits.

### Event Types Logged

| Event Type | Triggered When |
|---|---|
| `deposit_received` | A guarantee installment payment is recorded |
| `limit_activated` | First installment received, limit opens |
| `limit_locked` | 2 consecutive installments missed OR guarantee drops below 50% threshold |
| `limit_restored` | Credit Manager manually restores locked limit |
| `guarantee_applied` | User applies guarantee to receivables |
| `guarantee_released` | User releases (refunds) guarantee to customer |
| `credit_override` | **Enhancement:** SO confirmed via credit override (see Section 16) |
| `limit_increase_requested` | **Enhancement:** Limit increase submitted for approval |
| `limit_increase_approved` | **Enhancement:** Limit increase approved |
| `risk_rating_changed` | **Enhancement:** Credit risk rating changed bracket (see Section 15) |

### Al-Noor Trading — Full History Log (Mock Data)

**Entry 1 — Deposit Received**
```
Date:        01 Mar 2025, 10:23 AM
Event:       DEPOSIT RECEIVED
User:        Sara Ahmed (Accountant)
Amount:      2,000
Installment: #1 of 5 (GR-001)
Payment Ref: PAY-2025-0091
Invoice Ref: GUAR-INV-2025-0001 (auto-generated guarantee invoice)
Guarantee Balance Before:  0
Guarantee Balance After:   2,000
Outstanding Receivables:   0
```

**Entry 2 — Limit Activated**
```
Date:        01 Mar 2025, 10:25 AM
Event:       LIMIT ACTIVATED
User:        System (triggered by Sara Ahmed's payment entry)
Previous Active Limit:  0
New Active Limit:       10,000
Reason: First installment received on GR-001
```

**Entry 3 — Deposit Received**
```
Date:        01 Apr 2025, 09:45 AM
Event:       DEPOSIT RECEIVED
User:        Sara Ahmed (Accountant)
Amount:      2,000
Installment: #2 of 5 (GR-001)
Payment Ref: PAY-2025-0134
Invoice Ref: GUAR-INV-2025-0002
Guarantee Balance Before:  2,000
Guarantee Balance After:   4,000
Outstanding Receivables:   7,200
```

**Entry 4 — Limit Locked (Consecutive Misses)**
```
Date:        05 Jun 2025, 00:01 AM
Event:       LIMIT LOCKED
User:        System (Scheduled Action — nightly cron)
Reason:          2 consecutive overdue installments
Overdue Lines:   Installment #3 (due 01 May), Installment #4 (due 01 Jun)
Active Limit Before:  10,000
Active Limit After:   0
Credit Score Before:  62
Credit Score After:   42
Note:  Manual Credit Manager review required to restore
```

**Entry 5 — Deposit Received (catch-up payment)**
```
Date:        10 Jun 2025, 11:30 AM
Event:       DEPOSIT RECEIVED
User:        Sara Ahmed (Accountant)
Amount:      4,000  (covers installments #3 and #4)
Payment Ref: PAY-2025-0201
Guarantee Balance Before:  4,000
Guarantee Balance After:   8,000
Outstanding Receivables:   8,500
```

**Entry 6 — Limit Restored**
```
Date:        10 Jun 2025, 11:45 AM
Event:       LIMIT RESTORED
User:        Khalid Hassan (Credit Manager)
Active Limit Before:  0  (was locked)
Active Limit After:   10,000
Reason: Overdue installments cleared. Manual review completed.
Notes: "Customer explained delay due to Eid holidays. Acceptable."
```

**Entry 7 — Guarantee Applied**
```
Date:        15 Jun 2025, 02:15 PM
Event:       GUARANTEE APPLIED TO RECEIVABLES
User:        Khalid Hassan (Credit Manager)
Journal Entry: JE-2025-0044
Amount Applied:   6,000
Allocation Method: FIFO

Invoices Cleared:
  INV-001 (due 01 Mar 2025) → 3,000 fully cleared  [Age: 106 days]
  INV-002 (due 15 Apr 2025) → 2,500 fully cleared  [Age: 61 days]
  INV-003 (due 01 Jun 2025) → 500 partial (2,500 remains) [Age: 14 days]

Guarantee Balance Before:  8,000
Guarantee Balance After:   2,000
Receivables Before:        8,500  (85% of limit)
Receivables After:         2,500  (25% of limit)
70% Threshold Before:      ✅ Exceeded
70% Threshold After:       ❌ Not exceeded
```

**Entry 8 — Guarantee Released**
```
Date:        20 Aug 2025, 10:00 AM
Event:       GUARANTEE RELEASED (REFUND)
User:        Khalid Hassan (Credit Manager)
Journal Entry: JE-2025-0089
Amount Released:   2,000
Refund Method:     Bank Transfer
Bank Account:      Al-Noor — HBL Account ****4421
Payment Ref:       PAY-OUT-2025-0033

Guarantee Balance Before:  2,000
Guarantee Balance After:   0
Receivables at Release:    0.00  ✅ condition confirmed
Release Eligibility Check: ✅ Passed
```

### Implementation — Both Structured + Chatter

**Option A — Dedicated "Guarantee History" Tab (structured, queryable)**
Tree view on partner. Filterable by event type, date range, user. Auditor exports this.

**Option B — Chatter (mail.thread)**
Every event posts to chatter. Visible to internal team without switching tabs.

Both should be implemented together.

### The Model

```python
class GuaranteeHistory(models.Model):
    _name = 'guarantee.history'
    _order = 'event_date desc'

    partner_id             = Many2one('res.partner')
    event_date             = Datetime
    event_type             = Selection([
                               ('deposit_received',  'Deposit Received'),
                               ('limit_activated',   'Limit Activated'),
                               ('limit_locked',      'Limit Locked'),
                               ('limit_restored',    'Limit Restored'),
                               ('guarantee_applied', 'Guarantee Applied'),
                               ('guarantee_released','Guarantee Released'),
                               ('credit_override',   'Credit Override'),
                               ('limit_increase_requested', 'Limit Increase Requested'),
                               ('limit_increase_approved',  'Limit Increase Approved'),
                               ('risk_rating_changed',      'Risk Rating Changed'),
                             ])
    user_id                = Many2one('res.users')
    amount                 = Monetary
    guarantee_bal_before   = Monetary
    guarantee_bal_after    = Monetary
    receivable_before      = Monetary
    receivable_after       = Monetary
    credit_score_before    = Integer
    credit_score_after     = Integer
    move_id                = Many2one('account.move')     # JE reference
    payment_id             = Many2one('account.payment')  # payment reference
    notes                  = Text
    applied_invoice_ids    = Many2many('account.move')    # invoices touched
```

> **Important:** Both `guarantee_bal_before` and `receivable_before` are snapshot values captured at the exact moment of the event — not live computed values. This ensures the log is accurate 6 months later even as balances change.

---

## 8. Guarantee Shortfall & Limit Increase Approval Workflow

### Two Scenarios — Different Rules

| Scenario | Rule |
|---|---|
| Shortfall during normal installment collection | No block — this is expected and by design |
| Limit increase requested with shortfall | Approval workflow |

### Decision: Soft Warning + Approval Workflow with Hard Block for Zero Collection

**Full decision logic:**

```
No collection plan set up yet
  → Hard block (cannot submit request)

Plan exists, 0 installments received
  → Hard block (must collect first installment before submitting)

Plan exists, ≥1 installment received, shortfall ≤ 50% of increase
  → Soft warning, Credit Manager approval only
  → New limit activates after first installment of new request received

Plan exists, ≥1 installment received, shortfall > 50% of increase
  → Soft warning, Credit Manager + CFO approval required
  → New limit activates after first installment of new request received

Fully collected (shortfall = 0)
  → Auto-approve, no workflow, limit activates immediately
```

The 50% threshold for CM-only vs CFO approval is configurable (see Section 12).

### Mock Data — Limit Increase Request

**Al-Noor Trading — 15 Jul 2025**

| Field | Value |
|---|---|
| Current Limit | 10,000 |
| Guarantee Held | 10,000 (fully collected) |
| Outstanding Receivables | 4,000 (40% — healthy) |
| Requested New Limit | 20,000 |
| Additional Guarantee Needed | 10,000 |
| Additional Guarantee Held | 0 |
| Shortfall | 10,000 (100% of increase → CFO approval required) |
| Credit Risk Score | 72/100 — 🟡 Good |

**Step 1 — Tariq (Sales Manager) submits request**

The wizard shows:
```
REQUEST LIMIT INCREASE

Current Limit:      10,000
Requested Limit:    20,000
Increase:           10,000

Additional Guarantee Required:  10,000
Additional Guarantee Held:           0
Shortfall:                      10,000

Customer Risk Rating: 🟡 Good (72/100)
Guarantor:           Ahmed Khan (capacity: 50,000 available)

⚠️  WARNING: Additional guarantee not yet collected.
    Request will go for approval. New limit will only
    activate after first installment (2,000) is received.

Collection Plan: 2,000/month × 5 months
Notes: [ Al-Noor expanding to new branch ]

[ Cancel ]        [ Submit for Approval ]
```

**Step 2 — Approval Chain**

| Shortfall Amount | Approver Required |
|---|---|
| ≤ 50% of increase (≤ 5,000) | Credit Manager only |
| > 50% of increase (> 5,000) | Credit Manager + CFO both required |

Shortfall = 10,000 (100% of 10,000 increase) → **both Khalid (Credit Manager) and CFO required.**

Khalid receives notification with customer history: 8 months, no defaults, receivables healthy at 40%, credit score 72.

Khalid approves → CFO approves.

**Step 3 — Approved, waiting for first installment**

```
Limit Increase Request: APPROVED
Status: Waiting for first installment

Current Active Limit:  10,000  ← unchanged
Approved New Limit:    20,000  ← pending activation
First Installment Due: 01 Aug 2025 — 2,000
```

**Step 4 — First installment received (01 Aug 2025)**

Sara records 2,000 payment on GR-002. System detects: approved limit increase + first installment received → **limit activates automatically to 20,000.**

### Approval Audit Log

```
Entry: LIMIT INCREASE REQUESTED
Date: 15 Jul 2025, 09:10 AM | User: Tariq (Sales Manager)
Requested: 10,000 → 20,000 | Shortfall: 10,000 | Status: Pending Approval

Entry: LIMIT INCREASE APPROVED — Stage 1
Date: 15 Jul 2025, 11:30 AM | User: Khalid Hassan (Credit Manager)
Notes: "Good payment history, expansion justified"

Entry: LIMIT INCREASE APPROVED — Stage 2
Date: 16 Jul 2025, 09:00 AM | User: Ahmed Farooq (CFO)
Notes: "Approved. Monitor first 3 installments closely."

Entry: LIMIT ACTIVATED (INCREASE)
Date: 01 Aug 2025, 10:15 AM | User: System
Previous Active Limit: 10,000 | New Active Limit: 20,000
Trigger: First installment received on GR-002 (2,000)
```

---

## 9. Release Wizard — Bank Account Confirmation

### Decision: Guarantee Invoice Approach + Full Release Wizard with Bank Confirmation

The release wizard must require bank account selection and auto-generate all documents. No ambiguity about what gets created.

### Mock Data — Al-Noor Trading at Time of Release

| Field | Value |
|---|---|
| Guarantee Held | 8,000 |
| Outstanding Receivables | 0 ✅ |
| Credit Limit | 20,000 |
| Release Eligible | ✅ Yes |
| Credit Risk Score | 78/100 — 🟡 Good |

### The Release Wizard — Step by Step

**Section 1 — Summary (read only)**
```
RELEASE GUARANTEE DEPOSIT

Customer:                Al-Noor Trading
Guarantee Balance:       8,000
Outstanding Receivables: 0.00  ✅ Eligible
Credit Risk Score:       🟡 78/100

⚠️  Note: Releasing guarantee does NOT reduce credit limit.
    If you want to reduce the limit, do that separately.
```

**Section 2 — Amount to Release**
```
RELEASE AMOUNT

(•) Release full balance      8,000  ← default
( ) Release partial amount  [ _______ ]

Remaining guarantee after release: 0.00
```

**Section 3 — Payment Method & Bank Account**
```
REFUND METHOD

(•) Outgoing Bank Transfer  ← most common
( ) Cheque
( ) Adjustment against future invoices

Company Bank Account:
[ HBL Main Account ****1234  ▼ ]

Customer Bank Account:
[ Al-Noor — HBL ****4421     ▼ ]
+ Add new customer bank account

Payment Date:  [ 20 Aug 2025 ]
Reference:     [ Guarantee refund — Al-Noor — GR-001/002 ]
```

**Section 4 — Document Preview (before confirm)**
```
DOCUMENTS THAT WILL BE CREATED

1. Outgoing Payment
   Amount: 8,000 | From: HBL ****1234 | To: Al-Noor HBL ****4421
   Date: 20 Aug 2025

2. Journal Entry (auto-posted)
   Dr  Customer Guarantee Deposits  8,000
   Cr  HBL Main Account             8,000

3. Guarantee History Log Entry
   Event: GUARANTEE RELEASED | User: Khalid Hassan
   Amount: 8,000 | Receivables at release: 0.00

4. Guarantee Release Certificate (PDF) — downloadable

5. Chatter notification posted to Al-Noor partner record
```

### Documents Created on Confirm

**Outgoing Payment:**
```
PAY-OUT-2025-0033
Customer: Al-Noor Trading | Amount: 8,000
Method: Bank Transfer
From: HBL Main Account ****1234
To:   Al-Noor HBL ****4421
Date: 20 Aug 2025 | State: Posted
```

This sits in the bank reconciliation queue. When the bank statement arrives showing the 8,000 debit, accountant reconciles in one click.

**Journal Entry:**
```
JE-2025-0089 | Date: 20 Aug 2025

Dr  Customer Guarantee Deposits (Liability)  8,000
    Cr  HBL Main Account (Bank)                      8,000

Narration: Guarantee deposit refund — Al-Noor Trading
           Authorised by: Khalid Hassan (Credit Manager)
           Release condition verified: Receivables = 0
           Linked payment: PAY-OUT-2025-0033
```

### Partial Release

If Khalid releases only 5,000 (keeping 3,000):
- JE: Dr Deposit 5,000 / Cr Bank 5,000
- Guarantee balance: 3,000 remaining
- Release button stays visible (receivables still zero, balance still > 0)

### Credit Limit After Release

The credit limit does NOT change automatically on release. If management wants to reduce the limit, that is a separate manual action. However, if the released amount causes guarantee balance to drop below 50% of the credit limit, the limit locks (see Section 10).

---

## 10. Post-Release Lock Rule

### The Rule

**If guarantee balance drops below 50% of the current credit limit → limit is locked automatically.**
**Limit unlocks when guarantee balance is restored to ≥ 50% of credit limit, after Credit Manager manual review.**

The 50% threshold is configurable in Settings (see Section 12).

| Credit Limit | Minimum Guarantee Required |
|---|---|
| 10,000 | 5,000 |
| 20,000 | 10,000 |
| 15,000 | 7,500 |

### Warning in Release Wizard

Before confirming a release that will drop balance below threshold, the wizard shows:

```
⚠️  LIMIT LOCK WARNING

Current guarantee:        8,000
Amount to release:        8,000
Guarantee after release:  0

Minimum required to keep limit active:  10,000  (50% of 20,000)

CONSEQUENCE: Credit limit of 20,000 will be LOCKED immediately.
Limit will unlock when guarantee is restored to ≥ 10,000.

Do you still want to proceed?

[ Cancel ]      [ Proceed — I understand limit locks ]
```

If current guarantee is already below threshold before release (e.g. held is 8,000 but threshold is 10,000), the partner record shows a persistent warning before the wizard is even opened.

### How the Lock Lifts — Mock Data

After full release, Al-Noor rebuilds guarantee via top-up payments:

| Payment | Date | Guarantee Balance | Threshold | Status |
|---|---|---|---|---|
| Start | 20 Aug | 0 | 10,000 | 🔴 Locked |
| Top-up 1 | 01 Sep | 4,000 | 10,000 | 🔴 Locked |
| Top-up 2 | 01 Oct | 8,000 | 10,000 | 🔴 Locked |
| Top-up 3 | 01 Nov | 12,000 | 10,000 | ✅ Eligible to Unlock |

On 01 Nov when balance ≥ 10,000 → **Credit Manager manually reviews and restores limit to 20,000.**

Manual review is required (not auto-unlock) because a full release and rebuild is a significant credit event — a manager should consciously decide to restore before business resumes.

### Audit Log Entry for Post-Release Lock

```
Entry: CREDIT LIMIT LOCKED (post-release)
Date: 20 Aug 2025, 10:01 AM
User: System (triggered by Khalid Hassan's release action)

Trigger:             Guarantee balance fell below 50% threshold
Guarantee Balance:   0  (released 8,000)
50% Threshold:       10,000  (50% of limit 20,000)
Active Limit Before: 20,000
Active Limit After:  0
Warning Shown:       ✅ Yes — Khalid confirmed with full awareness
Unlock Condition:    Guarantee restored to ≥ 10,000
Unlock Method:       Manual Credit Manager review required
Credit Score Impact: -15 (post-release lock deduction)
```

---

## 11. Reporting — Credit Limit vs Guarantee Dashboard

### Status: Mandatory (Not Optional)

This is the daily operations dashboard for the credit and collections team. It replaces opening 20 partner records individually.

### Mock Data — 6 Customers

| Customer | Limit | Guarantee Held | Receivables | Situation |
|---|---|---|---|---|
| Al-Noor Trading | 20,000 | 8,000 | 0 | Post-release, limit locked |
| Malik Stores | 10,000 | 10,000 | 8,500 | Near 70% threshold |
| Crescent Goods | 15,000 | 5,000 | 14,200 | Danger zone |
| Hilal Traders | 10,000 | 0 | 0 | New, no installment yet |
| Sunrise Retail | 20,000 | 20,000 | 0 | Release eligible |
| Gulf Partners | 10,000 | 6,000 | 3,000 | Healthy |

### Daily Tree View (Enhanced with Aging + Risk Score)

| Customer | Score | Limit | Held | Shortfall | Receivables | 0-30d | 31-60d | 61-90d | 90+d | Util% | >70% | Release | Status | OD Inst. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 🔴 Crescent Goods | 🔴 35 | 15,000 | 5,000 | 10,000 | 14,200 | 3,000 | 5,000 | 4,200 | 2,000 | 94% | ✅ | ❌ | ACTIVE | 2 |
| 🔴 Al-Noor Trading | 🟠 42 | 20,000 | 8,000 | 12,000 | 0 | - | - | - | - | 0% | ❌ | ❌ | 🔴 LOCKED | 0 |
| ⚠️ Malik Stores | 🟡 68 | 10,000 | 10,000 | 0 | 8,500 | 8,500 | 0 | 0 | 0 | 85% | ✅ | ❌ | ACTIVE | 0 |
| ⚠️ Hilal Traders | 🟡 60 | 10,000 | 0 | 10,000 | 0 | - | - | - | - | 0% | ❌ | ❌ | 🔴 LOCKED | 0 |
| ✅ Gulf Partners | 🟢 85 | 10,000 | 6,000 | 4,000 | 3,000 | 3,000 | 0 | 0 | 0 | 30% | ❌ | ❌ | ACTIVE | 0 |
| ✅ Sunrise Retail | 🟢 92 | 20,000 | 20,000 | 0 | 0 | - | - | - | - | 0% | ❌ | ✅ | ACTIVE | 0 |
| **TOTALS** | | **85,000** | **49,000** | **36,000** | **25,700** | | | | | | | | | **2** |

**Util% color coding:** Green < 50% | Amber 50–70% | Red > 70%

### Column Definitions

| Column | What It Shows | Who Acts On It |
|---|---|---|
| Score | Credit risk score (0-100) with color | Everyone — instant risk assessment |
| Limit | Granted credit limit | Reference |
| Req. Guarantee | Always = Limit (100% policy) | Reference |
| Held | Live guarantee balance from accounting | Reference |
| Shortfall | Req minus Held | Collections team — follow up calls |
| Receivables | Live outstanding invoices | Credit manager |
| 0-30d / 31-60d / 61-90d / 90+d | Aging buckets | Credit manager — urgency assessment |
| Util% | Receivables ÷ Limit | Credit manager — monitor |
| >70% Flag | Apply button eligible | Credit manager — decide whether to apply |
| Release Eligible | Receivables = 0, balance > 0 | Accountant — prepare release |
| Limit Status | ACTIVE or LOCKED | Sales team — know before taking orders |
| Overdue Installments | Count of missed payments | Collections team — call today |

### Row-by-Row — Action Required

**🔴 Crescent Goods — Most Urgent**
94% utilization, 10,000 shortfall, 2 overdue installments. Credit score 35 (High Risk). Has 2,000 in 90+ day bucket — extremely dangerous. Apply available 5,000 guarantee immediately. Collections team calls about overdue installments. Should be top of every morning meeting. Guarantor should be notified.

**🔴 Al-Noor Trading — Locked**
Locked because guarantee (8,000) < 50% threshold (10,000). Receivables are zero — good. Credit score dropped to 42 due to lock event. Needs new guarantee collection plan. No SOs can be confirmed until unlocked.

**⚠️ Malik Stores — Watch**
Fully covered guarantee, zero shortfall. But 85% utilization means Apply button is active. All receivables are 0-30 days — not yet critical. Credit manager decides whether to apply or wait.

**⚠️ Hilal Traders — New, Locked**
No installment received yet. First installment needed to activate limit. Collections team follows up on first 2,000.

**✅ Gulf Partners — No Action**
No flags. Installments on track. Score 85 (Excellent). Zero attention needed today.

**✅ Sunrise Retail — Release Opportunity**
Perfect state. Score 92 (Excellent). Accountant may reach out — customer may be entitled to refund and unaware. Good relationship moment.

### Quick Filters

```
[ All Customers ] [ All Statuses ] [ Flags ] [ Search ]

Quick Filters:
[ 🔴 Locked Only ] [ ⚠️ >70% Flag ] [ Release Eligible ]
[ Shortfall > 0  ] [ Overdue Installments ] [ Utilization > 80% ]
[ 🔴 High Risk   ] [ 🟠 Moderate Risk     ] [ Has 90+ Receivables ]
```

**Credit Manager morning routine:**
1. ">70% Flag" filter → decide whether to apply guarantee on flagged customers
2. "Locked Only" filter → check installment status → call if needed
3. "Has 90+ Receivables" filter → aging-based urgency check

**Collections team morning routine:**
1. "Overdue Installments" filter → call customers
2. "Shortfall > 0" filter → prioritize guarantee collection calls
3. Check WhatsApp/SMS delivery status for reminders sent yesterday

**Accountant morning routine:**
1. "Release Eligible" filter → prepare release wizards → get Credit Manager sign-off
2. Process any incoming guarantee payments against pre-generated invoices

### Management Pivot View (Weekly)

| Category | Count | Total Limit | Total Held | Total Shortfall | Total Receivables | Avg Score |
|---|---|---|---|---|---|---|
| 🔴 Locked | 2 | 30,000 | 8,000 | 22,000 | 0 | 51 |
| ⚠️ >70% Flag | 2 | 25,000 | 15,000 | 10,000 | 22,700 | 52 |
| ✅ Healthy | 2 | 30,000 | 26,000 | 4,000 | 3,000 | 89 |
| **TOTAL** | **6** | **85,000** | **49,000** | **36,000** | **25,700** | **64** |

Portfolio Guarantee Coverage: 49,000 / 85,000 = **57.6%**
Portfolio Receivables as % of Total Limit: 25,700 / 85,000 = **30.2%**

### Automated Daily Email (08:00 AM)

```
Subject: Daily Credit & Guarantee Report — [Date]

🔴 URGENT (action needed today)
  • Crescent Goods — Score 35, 94% utilization, >70% flag, 2 overdue installments, PKR 2,000 in 90+ bucket
  • Al-Noor Trading — Score 42, Limit LOCKED, shortfall 12,000

⚠️  WATCH LIST
  • Malik Stores — 85% utilization, apply guarantee eligible
  • Hilal Traders — Limit LOCKED, awaiting first installment

✅  RELEASE ELIGIBLE
  • Sunrise Retail — 20,000 guarantee, zero receivables, Score 92

📊 PORTFOLIO SUMMARY
  Total Exposure:      85,000
  Guarantee Coverage:  57.6%
  Total Shortfall:     36,000
  Customers Locked:    2
  Avg Credit Score:    64
  Customers High Risk: 1

📈 3-MONTH FORECAST
  Expected Collections:  125,000
  At Risk:                24,000

[ Open Full Report in Odoo ]
```

Recipients: Credit Manager, Collections Team, Accountant (configurable in Settings — Section 12)

---

# PART B — PROFESSIONAL ENHANCEMENTS

---

## 12. Configuration Settings Panel

### Why This Matters

The core design hardcodes business rules (100% guarantee rate, 20% monthly collection, 70% apply threshold, 50% post-release lock, 2 consecutive misses). In real life, management will want to tweak these without code changes. A settings panel makes the module truly configurable and reusable across different companies.

### Settings Layout

```
Settings > Accounting > Guarantee Deposit Configuration

┌──────────────────────────────────────────────────────────┐
│  GUARANTEE DEPOSIT SETTINGS                              │
├──────────────────────────────────────────────────────────┤
│                                                          │
│  Policy Rules                                            │
│  ├─ Guarantee Rate (%):             [ 100 ] %            │
│  ├─ Default Collection Rate (%):    [ 20  ] % per month  │
│  ├─ Apply Threshold (%):            [ 70  ] % of limit   │
│  ├─ Post-Release Lock Threshold:    [ 50  ] % of limit   │
│  ├─ Consecutive Misses to Lock:     [ 2   ]              │
│  ├─ Grace Period (Days):            [ 7   ]              │
│  │                                                       │
│  Approval Thresholds                                     │
│  ├─ CM-Only Approval Ceiling (%):   [ 50  ] % shortfall  │
│  ├─ CFO Required Above (%):        [ 50  ] % shortfall  │
│  │                                                       │
│  Accounts                                                │
│  ├─ Guarantee Deposit Account:      [ 2300 - Cust. Guar.]│
│  ├─ Guarantee Journal:              [ Miscellaneous     ]│
│  │                                                       │
│  Notifications                                           │
│  ├─ Daily Report Time:              [ 08:00 AM ]         │
│  ├─ Credit Manager:                 [ Khalid Hassan     ]│
│  ├─ Collections Team:               [ Collections Group ]│
│  ├─ Accountant:                     [ Sara Ahmed        ]│
│  ├─ Enable SMS Reminders:           [x]                  │
│  ├─ SMS Reminder Days Before Due:   [ 3 ]                │
│  └─ Enable WhatsApp Notifications:  [ ]                  │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### Implementation

Extend `res.config.settings` with `config_parameter` stored fields. All business rule computations read from `ir.config_parameter` instead of hardcoded values.

```python
class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    guarantee_rate = fields.Float(
        config_parameter='guarantee_deposit.guarantee_rate', default=100.0)
    collection_rate = fields.Float(
        config_parameter='guarantee_deposit.collection_rate', default=20.0)
    apply_threshold = fields.Float(
        config_parameter='guarantee_deposit.apply_threshold', default=70.0)
    post_release_lock_threshold = fields.Float(
        config_parameter='guarantee_deposit.post_release_lock_threshold', default=50.0)
    consecutive_miss_lock = fields.Integer(
        config_parameter='guarantee_deposit.consecutive_miss_lock', default=2)
    grace_period_days = fields.Integer(
        config_parameter='guarantee_deposit.grace_period_days', default=7)
    guarantee_deposit_account_id = fields.Many2one('account.account',
        config_parameter='guarantee_deposit.deposit_account_id')
    guarantee_journal_id = fields.Many2one('account.journal',
        config_parameter='guarantee_deposit.journal_id')
```

---

## 13. Grace Period Before Overdue

### Why This Matters

The current design marks installments overdue the day after `planned_date`. In Pakistani business culture, payments often come 3-7 days late without it being a real problem. A hard cutoff creates noise and makes the collections team ignore alerts — the "boy who cried wolf" problem.

### Status Timeline

```
Planned Date          Planned Date + Grace Days
    │                         │
    ▼                         ▼
 [ PENDING ] ──→ [ GRACE PERIOD ] ──→ [ OVERDUE ]
                   (amber)              (red)
```

### Rules

- `grace_period_days` configurable in Settings (default: 7)
- Installment status transitions: `pending → grace → overdue → partial`
- Grace period installments show as **amber** (not red) in dashboard
- **Consecutive miss lock only counts actual `overdue`, not `grace`** — this is critical
- SMS reminder fires on day 1 of grace period (see Section 22)
- Grace period gives the collections team time to call before it becomes a formal overdue

### Mock Data — With Grace Period

**Installment #4 — Planned Date: 01 Jun 2025, Grace: 7 days**

| Date | Status | Color | Lock Impact |
|---|---|---|---|
| 31 May 2025 | Pending | Blue | None |
| 01 Jun 2025 | Pending (due today) | Blue | None |
| 02 Jun 2025 | Grace Period | Amber | None |
| 07 Jun 2025 | Grace Period (day 6) | Amber | None |
| 08 Jun 2025 | **Overdue** | Red | Now counts for consecutive lock |

### Code Logic (Cron)

```python
def _cron_update_installment_status(self):
    today = fields.Date.today()
    grace_days = int(self.env['ir.config_parameter'].sudo().get_param(
        'guarantee_deposit.grace_period_days', default='7'
    ))

    pending = self.env['guarantee.installment'].search([
        ('status', 'in', ['pending', 'grace']),
        ('received_amount', '<', planned_amount_field),
    ])
    for inst in pending:
        if today > inst.planned_date + timedelta(days=grace_days):
            inst.status = 'overdue'
        elif today > inst.planned_date:
            inst.status = 'grace'
```

---

## 14. Installment Payment Matching via Guarantee Invoices

### Why This Matters

The original design links installments to `account.payment`, but the matching is manual. When Sara records a payment, how does she know which installment to mark as received? The cleanest solution: **auto-generate one guarantee invoice per installment** at the time the request is confirmed.

### How It Works

1. Guarantee Request GR-001 is confirmed with 5 installments
2. System auto-creates 5 invoices in `draft` state:
   - `GUAR-INV-2025-0001` — PKR 2,000 — Due: 01 Mar 2025
   - `GUAR-INV-2025-0002` — PKR 2,000 — Due: 01 Apr 2025
   - `GUAR-INV-2025-0003` — PKR 2,000 — Due: 01 May 2025
   - `GUAR-INV-2025-0004` — PKR 2,000 — Due: 01 Jun 2025
   - `GUAR-INV-2025-0005` — PKR 2,000 — Due: 01 Jul 2025
3. Each invoice posts to the **Guarantee Deposit (Liability)** account — not income
4. When customer pays → they pay against a specific guarantee invoice
5. Odoo's native payment reconciliation marks the invoice as paid
6. An `_onchange` or override on payment confirmation auto-updates the linked installment to `received`

### Benefits

- Sara never has to manually match payments to installments
- Customer gets a proper invoice document for each installment
- Odoo's payment matching screen works naturally
- Guarantee Receipts (Section 20) can be generated from these invoices
- Portal shows each installment invoice for the customer (Section 23)

### Code

```python
# On guarantee request confirmation:
def action_confirm(self):
    guarantee_account = self.env['ir.config_parameter'].sudo().get_param(
        'guarantee_deposit.deposit_account_id')
    for installment in self.installment_ids:
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'invoice_date_due': installment.planned_date,
            'invoice_line_ids': [(0, 0, {
                'name': f'Guarantee Deposit - {self.name} #{installment.sequence}',
                'quantity': 1,
                'price_unit': installment.planned_amount,
                'account_id': int(guarantee_account),
                'tax_ids': [(5, 0, 0)],  # No taxes on deposits
            })],
        })
        installment.invoice_id = invoice.id
    self.status = 'in_progress'
```

### Fallback: Manual Matching Button

For edge cases (partial payments, advance payments), the installment form also has a "Match Payment" button that opens a wizard showing unreconciled payments for this customer → user selects → links.

---

## 15. Customer Credit Scoring / Risk Rating

### Why This Matters

The design tracks events (missed installments, overdue, locks) but doesn't aggregate them into a single **risk profile**. A credit score lets the sales team, credit manager, and management instantly assess a customer's reliability without reading through history logs.

### Scoring Formula

```
Rating Calculation (Internal Score 0-100):
─────────────────────────────────────────
+30  Base score (everyone starts here)
+20  All installments on time (no overdue ever)
+15  Guarantee fully collected (shortfall = 0)
+10  Utilization consistently < 50%
+10  Account age > 12 months
+15  No locks in last 6 months

Deductions:
-10  Per overdue installment in last 6 months
-20  Per consecutive-miss lock event
-15  Per post-release lock event
-5   Per late payment (goods invoices) in last 6 months
```

### Rating Brackets

| Range | Rating | Color | Widget |
|---|---|---|---|
| 80-100 | Excellent | 🟢 Green | Progress bar green |
| 60-79 | Good | 🟡 Yellow | Progress bar yellow |
| 40-59 | Moderate | 🟠 Orange | Progress bar orange |
| 0-39 | High Risk | 🔴 Red | Progress bar red |

### Display on Partner Form

```
Partner Form — Header Area (statusbar_tags or widget):

┌──────────────────────────────────────┐
│  Al-Noor Trading                     │
│  Credit Score: ██████████░░  72/100  │
│  Risk Rating:  🟡 GOOD              │
└──────────────────────────────────────┘
```

### Usage Across the System

- Dashboard tree view: "Score" column with color coding
- Limit Increase wizard: Shows score to approver
- Apply Wizard: Shows score for context
- Daily email: Includes score for each customer
- Kanban cards: Color-coded by risk bracket

### Score Change Logging

Every time a score crosses a bracket boundary (e.g. Good → Moderate), a `risk_rating_changed` event is logged in `guarantee.history`.

---

## 16. Credit Override on Sale Order

### Why This Matters

In real operations, sometimes a sales manager needs to push an order through even when the credit limit is locked or exceeded — with management approval. The current design is a hard block with no escape valve. This creates friction between sales and credit teams.

### Override Flow

```
Sale Order — Credit Check Failed:

┌─────────────────────────────────────────────────────┐
│  ⚠️ CREDIT CHECK FAILED                            │
│                                                     │
│  Customer: Al-Noor Trading                          │
│  Active Limit: 0 (LOCKED - 2 consecutive misses)   │
│  Order Total: 5,000                                 │
│  Credit Score: 🟠 42/100                            │
│                                                     │
│  [ Cancel Order ]                                   │
│                                                     │
│  ── Credit Manager Override ──                      │
│  Reason: [________________________________]         │
│  [ Request Override ]  (sends to Credit Manager)    │
└─────────────────────────────────────────────────────┘
```

### Fields on Sale Order

| Field | Type | Visibility |
|---|---|---|
| `credit_check_passed` | Boolean, computed | When partner has credit limit |
| `credit_override` | Boolean | Only writable by `credit_manager` group |
| `credit_override_reason` | Text (required) | When override = True |
| `credit_override_by` | Many2one (res.users, auto) | When override = True |
| `credit_override_date` | Datetime (auto) | When override = True |

### Audit Trail

Every override creates:
1. A `credit_override` entry in `guarantee.history`
2. A chatter message on the partner record
3. An entry in the monthly "Credit Override Report"

### Monthly Override Report

Management receives a monthly summary:
```
CREDIT OVERRIDE REPORT — July 2025

| Date       | Customer       | Order   | Amount | Reason              | Approved By    |
|------------|----------------|---------|--------|---------------------|----------------|
| 05 Jul     | Al-Noor Trading| SO-0234 | 5,000  | Eid rush, temp lock | Khalid Hassan  |
| 18 Jul     | Crescent Goods | SO-0289 | 3,000  | Installment in mail | Khalid Hassan  |

Total Overrides: 2
Total Override Amount: 8,000
```

---

## 17. Aging Analysis Integration

### Why This Matters

The dashboard shows receivables as a single number, but credit managers need to see **how old** those receivables are. A customer with 8,500 in receivables that's 30 days old is very different from 8,500 that's 120 days old.

### Enhanced Dashboard Columns

The daily tree view (Section 11) adds aging buckets:

| Column | What It Shows | Color Coding |
|---|---|---|
| 0-30d | Receivables aged 0-30 days | Green |
| 31-60d | Receivables aged 31-60 days | Yellow |
| 61-90d | Receivables aged 61-90 days | Orange |
| 90+d | Receivables aged 90+ days | Red |

### Implementation

Pull from Odoo's native `account.aged.receivable` report data or compute directly from `account.move.line`:

```python
def _compute_aging_buckets(self):
    today = fields.Date.today()
    for partner in self:
        lines = self.env['account.move.line'].search([
            ('partner_id', '=', partner.id),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
        ])
        partner.aging_0_30 = sum(l.amount_residual for l in lines
            if (today - l.date_maturity).days <= 30)
        partner.aging_31_60 = sum(l.amount_residual for l in lines
            if 30 < (today - l.date_maturity).days <= 60)
        partner.aging_61_90 = sum(l.amount_residual for l in lines
            if 60 < (today - l.date_maturity).days <= 90)
        partner.aging_90_plus = sum(l.amount_residual for l in lines
            if (today - l.date_maturity).days > 90)
```

### Decision Support

The 90+ column in red tells the credit manager everything:
- **90+ > 0** → Apply guarantee immediately, don't wait
- **90+ > 50% of total receivables** → Escalate to management
- **All in 0-30d** → Healthy, can wait before applying

---

## 18. Smart Buttons & UX on Partner Form

### Why This Matters

Odoo users expect **smart buttons** at the top of the form for quick navigation. Without them, users must scroll through tabs to find guarantee information. Smart buttons provide one-click access from the partner header.

### Smart Button Layout

```
Partner Form — Smart Button Bar:

[ 🔒 Credit Limit   ]  [ 📋 Guarantee    ]  [ 📊 Installments ]
[    20,000 ACTIVE   ]  [    8,000 Held   ]  [   2 Overdue     ]

[ 📜 History  ]  [ 💰 Apply     ]  [ 🔓 Release   ]
[   12 Events ]  [  Eligible ✅ ]  [  Not Eligible ]
```

### Button Details

| Button | Shows | Click Action | Visibility |
|---|---|---|---|
| Credit Limit | Active limit + status | Opens credit detail popup | Always (if credit customer) |
| Guarantee | Total held amount | Opens guarantee requests tree | Always (if credit customer) |
| Installments | Count of overdue | Opens installments with overdue filter | Always (if has requests) |
| History | Event count | Opens audit log for this partner | Always |
| Apply | "Eligible ✅" or hidden | Opens Apply wizard directly | Only when receivables > 70% AND balance > 0 |
| Release | "Eligible ✅" or hidden | Opens Release wizard directly | Only when receivables = 0 AND balance > 0 |

### Partner Form Tab — Guarantee Summary

In addition to smart buttons, add a "Guarantee" tab on the partner form:

```
Tab: Guarantee

┌─ Summary ─────────────────────────────────────┐
│  Credit Limit:        20,000                  │
│  Active Limit:        20,000 ✅               │
│  Guarantee Required:  20,000                  │
│  Guarantee Held:      12,000                  │
│  Shortfall:            8,000                  │
│  Credit Score:        72/100 🟡 Good          │
│  Guarantor:           Ahmed Khan              │
├─ Guarantee Requests ──────────────────────────┤
│  [Tree view of guarantee.request records]     │
├─ Installment Schedule ────────────────────────┤
│  [Tree view of guarantee.installment records] │
├─ History Log ─────────────────────────────────┤
│  [Tree view of guarantee.history records]     │
└───────────────────────────────────────────────┘
```

---

## 19. Kanban View for Guarantee Requests

### Why This Matters

A **Kanban board** for guarantee requests gives the collections team a visual pipeline of where each customer stands. Instead of scanning numbers in a tree view, they see cards moving through stages.

### Kanban Columns

```
│ 📋 DRAFT      │ 🔄 IN PROGRESS   │ ⚠️ HAS OVERDUE   │ ✅ COMPLETE    │
│               │                   │                   │               │
│ ┌───────────┐ │ ┌───────────────┐ │ ┌───────────────┐ │ ┌───────────┐ │
│ │Hilal Trad.│ │ │Al-Noor GR-001│ │ │Crescent GR-001│ │ │Gulf Ptnrs │ │
│ │Req: 10,000│ │ │Req: 10,000   │ │ │Req: 15,000   │ │ │Req: 10,000│ │
│ │Held: 0    │ │ │Held: 6,000   │ │ │Held: 5,000   │ │ │Held:10,000│ │
│ │████░░░░░░ │ │ │██████░░░░    │ │ │████░░░░░░░   │ │ │██████████ │ │
│ │  0%       │ │ │  60%         │ │ │  33% ⚠️ 2 OD │ │ │  100% ✅  │ │
│ │Score: 🟡60│ │ │Score: 🟡 72  │ │ │Score: 🔴 35  │ │ │Score: 🟢85│ │
│ └───────────┘ │ └───────────────┘ │ └───────────────┘ │ └───────────┘ │
```

### Kanban Card Fields

- Customer name
- Request reference
- Required amount / Collected amount
- Progress bar (collected/required %)
- Overdue installment count (badge)
- Credit risk score (color dot)
- Next installment due date

---

## 20. Guarantee Certificate / Receipt PDF

### Why This Matters

When a customer pays a guarantee installment, they deserve a formal receipt. When their guarantee is fully collected, they should get a certificate. This builds trust and professionalism — especially important in Pakistani wholesale markets where trust is everything.

### Guarantee Installment Receipt

Generated from the guarantee invoice when paid. QWeb PDF report:

```
┌─────────────────────────────────────────────┐
│  [COMPANY LOGO]                             │
│                                             │
│  GUARANTEE DEPOSIT RECEIPT                  │
│  Receipt No: GDR-2025-0091                  │
│  Date: 01 Mar 2025                          │
│                                             │
│  Received from: Al-Noor Trading             │
│  CNIC/NTN: 42101-XXXXXXX-X                 │
│  Amount: PKR 2,000                          │
│  Amount in Words: Two Thousand Rupees Only  │
│  Purpose: Security deposit installment      │
│           (1 of 5) — Ref: GR-001           │
│                                             │
│  Payment Method: Bank Transfer              │
│  Reference: PAY-2025-0091                   │
│                                             │
│  Total Collected to Date: PKR 2,000         │
│  Remaining Balance:       PKR 8,000         │
│                                             │
│  This deposit is refundable as per the      │
│  agreed terms and conditions.               │
│                                             │
│  Authorized Signature: _______________      │
│  Received by: Sara Ahmed (Accountant)       │
│  Stamp: [COMPANY STAMP]                     │
└─────────────────────────────────────────────┘
```

### Guarantee Completion Certificate

Auto-generated when a guarantee request status changes to `complete`:

```
┌─────────────────────────────────────────────┐
│  [COMPANY LOGO]                             │
│                                             │
│  GUARANTEE DEPOSIT CERTIFICATE              │
│  Certificate No: GDC-2025-0012              │
│                                             │
│  This certifies that:                       │
│  Al-Noor Trading                            │
│  Address: Shop 12, Johar Town, Lahore       │
│                                             │
│  Has deposited a total guarantee of:        │
│  PKR 10,000 (Ten Thousand Rupees Only)      │
│                                             │
│  Against credit limit of: PKR 10,000        │
│  Request Reference: GR-001                  │
│  First Installment: 01 Mar 2025             │
│  Completion Date:   01 Jul 2025             │
│                                             │
│  This deposit is held as refundable         │
│  security and shall be returned as per      │
│  the agreed terms and conditions.           │
│                                             │
│  ________________    ________________       │
│  Khalid Hassan        Sara Ahmed            │
│  Credit Manager       Accountant            │
│  Date: ___________    Date: ___________     │
│                                             │
│  [COMPANY STAMP]                            │
└─────────────────────────────────────────────┘
```

### Implementation

Standard Odoo QWeb PDF reports. Two report actions:
- `action_print_guarantee_receipt` — on `guarantee.installment` (when status = received)
- `action_print_guarantee_certificate` — on `guarantee.request` (when status = complete)

Both available via Print button on the form and can be emailed to customer.

---

## 21. Guarantor Module Integration

### Why This Matters

A separate Guarantor system has already been designed (partner.guarantor module). The guarantee deposit should **link to the guarantor** — when a retailer defaults, the guarantor should be aware and accountable.

### Integration Points

| Event | Action on Guarantor |
|---|---|
| Guarantee Request created | Link `guarantor_id` on request. Show guarantor's available capacity. |
| Installment overdue | Create `mail.activity` on guarantor: "Retailer [X] has overdue installments" |
| Credit limit locked | Flag guarantor record: "Guaranteed retailer [X] is locked" |
| Guarantee applied to receivables | Notify guarantor: "PKR [X] guarantee applied for [retailer]" |
| Limit increase requested | Show guarantor in approval wizard for context |

### Fields Added

```python
class GuaranteeRequest(models.Model):
    _inherit = 'guarantee.request'

    guarantor_id = fields.Many2one('res.partner',
        domain=[('is_guarantor', '=', True)],
        string='Guarantor')
    guarantor_capacity = fields.Monetary(
        related='guarantor_id.guarantor_available_limit',
        string='Guarantor Available Capacity')
```

### Dashboard Enhancement

Add "Guarantor" column to the daily tree view. Credit manager can see:
- Which guarantor is backing each customer
- Total exposure per guarantor across all their guaranteed retailers
- Guarantors whose guaranteed retailers are in danger zone

### Guarantor Exposure Report

```
GUARANTOR EXPOSURE REPORT

| Guarantor     | Capacity | Total Guaranteed | Active | Locked | >70% | Exposure |
|---------------|----------|------------------|--------|--------|------|----------|
| Ahmed Khan    | 100,000  | 45,000           | 2      | 1      | 1    | 🟠 High  |
| Farooq Shah   | 200,000  | 30,000           | 3      | 0      | 0    | 🟢 Low   |
| Bilal Traders | 50,000   | 50,000           | 1      | 0      | 1    | 🔴 Full  |
```

---

## 22. WhatsApp / SMS Notifications

### Why This Matters

This is Pakistan. Automated WhatsApp/SMS reminders are the most effective tool for getting installments on time. Every serious distributor uses this. A 3-day-before reminder alone can improve on-time collection by 40-50%.

### Notification Triggers

| Trigger | Timing | Message |
|---|---|---|
| Installment reminder | N days before due (configurable) | "Reminder: Guarantee installment of PKR 2,000 due on 01 Mar. Please arrange payment." |
| Grace period started | Day after planned_date | "Your guarantee installment of PKR 2,000 was due yesterday. Please pay within grace period to avoid overdue status." |
| Installment overdue | After grace expires | "Your guarantee installment is now overdue. Please pay immediately to avoid credit lock." |
| Credit locked | On lock event | "Your credit limit has been locked due to missed installments. Contact [company] to resolve." |
| Installment received | On payment confirmation | "Thank you! PKR 2,000 guarantee installment received. Total collected: PKR 6,000 / 10,000." |
| Guarantee complete | On request completion | "Congratulations! Your guarantee deposit of PKR 10,000 is now complete. Certificate available." |
| Release processed | On release confirmation | "PKR 8,000 guarantee deposit has been refunded to your account [****4421]." |

### Implementation Options

1. **Odoo `sms.sms` module** — Available in Community, basic SMS sending
2. **Pakistani SMS Gateways** — Jazznow, Zong API, Mobilink Micronet
3. **WhatsApp Business API** — via Twilio, WATI, or direct Meta API

### Message Template Management

Templates stored in `mail.template` with placeholders:
- `{{partner_name}}` — Customer name
- `{{amount}}` — Installment amount
- `{{due_date}}` — Due date
- `{{total_collected}}` — Total collected so far
- `{{total_required}}` — Total required
- `{{company_name}}` — Company name
- `{{company_phone}}` — Company contact

---

## 23. Customer Portal Access

### Why This Matters

Let customers see their own guarantee status without calling your office. This is a professional touch that large distributors offer. Reduces inbound calls from customers asking "how much have I paid?".

### Portal Page

```
My Guarantee Status
───────────────────

Credit Limit:         PKR 10,000
Guarantee Required:   PKR 10,000
Guarantee Paid:       PKR 6,000
Remaining:            PKR 4,000

Progress: ██████░░░░ 60%

Installment Schedule:
─────────────────────
  #1  01 Mar 2025    PKR 2,000    ✅ Received    [ Download Receipt ]
  #2  01 Apr 2025    PKR 2,000    ✅ Received    [ Download Receipt ]
  #3  01 May 2025    PKR 2,000    ✅ Received    [ Download Receipt ]
  #4  01 Jun 2025    PKR 2,000    ⚠️ Overdue     [ Pay Now ]
  #5  01 Jul 2025    PKR 2,000    🔵 Upcoming

[ Download Guarantee Certificate ]  (visible when complete)
[ Download Full Payment History ]
```

### Implementation

- `portal.mixin` on `guarantee.request`
- Website controllers for portal pages
- Access rules: customer can only see their own records
- Guarantee invoices visible in standard portal invoice list
- "Pay Now" links to the guarantee invoice for online payment (if payment acquirers configured)

---

## 24. Bulk Operations

### Why This Matters

When the collections team has 50+ customers, doing things one by one is painful. Bulk operations save hours of repetitive work.

### Bulk Actions Available

| Action | Where | How |
|---|---|---|
| **Bulk Invoice Generation** | Guarantee Request list | Server action: "Generate All Pending Invoices" — creates guarantee invoices for all pending installments due this month |
| **Bulk Reminder Send** | Dashboard tree view | Select multiple customers → Server action: "Send Installment Reminder" — sends SMS/WhatsApp to all selected |
| **Bulk Payment Import** | Installment list | Wizard: Upload CSV of payments → auto-match to installments by customer + amount |
| **Bulk Status Update** | Installment list | Server action: "Mark as Received" for multiple installments (with payment reference) |
| **Bulk Export** | Dashboard tree view | Export to Excel for management meetings — includes all columns + aging |
| **Bulk Certificate Print** | Guarantee Request list | Select completed requests → batch print all certificates |

### Bulk Payment Import CSV Format

```
Customer Name, Amount, Payment Date, Payment Reference, Bank Reference
Al-Noor Trading, 2000, 2025-06-01, PAY-0201, HBL-TXN-12345
Malik Stores, 2000, 2025-06-01, PAY-0202, HBL-TXN-12346
Gulf Partners, 2000, 2025-06-02, PAY-0203, HBL-TXN-12347
```

Wizard matches by customer name + amount to the next pending/overdue installment, creates payment, links to installment, updates status.

---

## 25. Guarantee Deposit Forecasting

### Why This Matters

Management wants to know: "How much guarantee deposit money will we collect over the next 3 months?" This helps cash flow planning and identifies collection risk early.

### Forecast Report

```
GUARANTEE DEPOSIT FORECAST (as of 01 Jun 2025)

                    Jun 2025    Jul 2025    Aug 2025    Total
──────────────────────────────────────────────────────────────
Expected            45,000      42,000      38,000      125,000
At Risk (overdue)   12,000       8,000       4,000       24,000
In Grace Period      6,000       0           0            6,000
Confirmed            0           0           0            0
──────────────────────────────────────────────────────────────

Breakdown by Customer:
  Al-Noor Trading     2,000      2,000       -          4,000
  Crescent Goods      2,000      2,000      2,000       6,000
  Malik Stores         -          -          -           0  (complete)
  Hilal Traders       2,000      2,000      2,000       6,000
  Gulf Partners       2,000       -          -          2,000
  Sunrise Retail       -          -          -           0  (complete)
  ...

Collection Rate Trends:
  Last 3 months avg:  82% on-time
  This month so far:  75% on-time
  Trend:              ↘ Declining (investigate)
```

### Implementation

SQL view report (`report.guarantee.forecast`) using `pending` and `grace` installment data grouped by month:

```python
class GuaranteeForecastReport(models.Model):
    _name = 'report.guarantee.forecast'
    _auto = False  # SQL view

    partner_id = fields.Many2one('res.partner')
    month = fields.Date()
    expected_amount = fields.Monetary()
    at_risk_amount = fields.Monetary()
    confirmed_amount = fields.Monetary()
```

---

## 26. Multi-Currency Support

### Why This Matters

If you ever deal with customers who transact in USD or AED (Gulf partners, for example), the guarantee system should handle it natively.

### Implementation

- `currency_id` field on `guarantee.request` (defaults to company currency)
- All monetary fields use `fields.Monetary` with proper `currency_id`
- Exchange rate handling on Apply/Release operations (Odoo handles this natively)
- Guarantee invoices created in the request's currency
- Dashboard shows amounts in company currency for aggregation

This is mostly automatic if `fields.Monetary` is used consistently with the correct `currency_id` relationship — Odoo's accounting framework handles the rest.

---

# PART C — TECHNICAL IMPLEMENTATION

---

## 27. Data Models Summary (Complete)

### Partner Fields Added (res.partner)

| Field | Type | Purpose |
|---|---|---|
| `credit_guarantee_rate` | Float | Monthly collection rate % (e.g. 20%) |
| `required_guarantee_amount` | Monetary, computed | = credit_limit × guarantee_rate |
| `guarantee_deposit_amount` | Monetary, computed | Live balance from accounting |
| `guarantee_shortfall` | Monetary, computed | required − held |
| `active_credit_limit` | Monetary, computed | Actual usable limit (respects all locks) |
| `limit_lock_reason` | Selection | Why limit is locked |
| `limit_lock_date` | Datetime | When lock was applied |
| `receivable_over_70_threshold` | Boolean, computed | Receivables > configurable % of limit |
| `release_eligible` | Boolean, computed | Receivables = 0 AND balance > 0 |
| `credit_risk_score` | Integer, computed | 0-100 risk score |
| `credit_risk_rating` | Selection, computed | excellent/good/moderate/high_risk |
| `aging_0_30` | Monetary, computed | Receivables aged 0-30 days |
| `aging_31_60` | Monetary, computed | Receivables aged 31-60 days |
| `aging_61_90` | Monetary, computed | Receivables aged 61-90 days |
| `aging_90_plus` | Monetary, computed | Receivables aged 90+ days |
| `guarantee_request_ids` | One2many | All guarantee requests for this partner |
| `guarantee_history_ids` | One2many | Full audit log |

### Models

| Model | Purpose |
|---|---|
| `guarantee.request` | One per limit event (initial setup or limit increase). Contains installment schedule. Links to guarantor. |
| `guarantee.installment` | Individual installment line. Tracks planned vs received. Links to auto-generated guarantee invoice. |
| `guarantee.history` | Audit log. One entry per event. Snapshots balance, receivables, and credit score before/after. |
| `guarantee.limit.increase.request` | Approval workflow model for limit increase requests. State machine with group-restricted transitions. |
| `guarantee.apply.wizard` | TransientModel. Apply guarantee to receivables with FIFO/Largest/Manual allocation. |
| `guarantee.release.wizard` | TransientModel. Release/refund guarantee with bank account confirmation and lock warning. |
| `guarantee.bulk.import.wizard` | TransientModel. CSV upload for bulk payment matching. |
| `report.guarantee.forecast` | SQL view. Forecast report for expected collections. |
| `res.config.settings` (extended) | All configurable thresholds and account settings. |
| `sale.order` (extended) | Credit check override with `active_credit_limit` and credit override fields. |

### Key Business Rules in Code

- `active_credit_limit` computed from: granted limit, first-installment gate, consecutive-miss lock, post-release 50% threshold lock
- SO confirmation checks `active_credit_limit` (not raw `credit_limit`), with credit override option
- Apply button visible only when: receivables > configurable% of limit AND guarantee balance > 0
- Release button visible only when: receivables = 0 AND guarantee balance > 0
- Release wizard shows lock warning when: (guarantee held − release amount) < configurable% of limit
- Grace period: installments transition pending → grace → overdue based on configurable grace days
- Nightly cron: updates installment statuses, checks consecutive count, fires lock, sends reminders
- Credit score: recalculated on every guarantee event, bracket change logged
- Auto-generate guarantee invoices per installment on request confirmation
- All thresholds read from `ir.config_parameter` — never hardcoded

---

## 28. Module Structure & File Layout

```
guarantee_deposit/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── res_partner.py              # Extended partner (credit score, aging, thresholds)
│   ├── res_config_settings.py      # Configuration settings panel
│   ├── guarantee_request.py        # Request + auto-invoice generation
│   ├── guarantee_installment.py    # Installment with grace period logic
│   ├── guarantee_history.py        # Audit trail with score snapshots
│   ├── limit_increase_request.py   # Approval workflow (state machine)
│   ├── sale_order.py               # SO confirmation override + credit override
│   ├── account_payment.py          # Hook payment to mark installments received
│   └── guarantee_forecast.py       # SQL view for forecasting report
├── wizards/
│   ├── __init__.py
│   ├── guarantee_apply_wizard.py   # Apply to receivables (FIFO/Largest/Manual)
│   ├── guarantee_release_wizard.py # Release/refund with bank confirmation
│   └── guarantee_bulk_import.py    # CSV bulk payment import
├── views/
│   ├── res_partner_views.xml       # Smart buttons, guarantee tab, score widget
│   ├── res_config_settings_views.xml # Settings panel
│   ├── guarantee_request_views.xml # Form, tree, kanban views
│   ├── guarantee_installment_views.xml
│   ├── guarantee_history_views.xml
│   ├── limit_increase_views.xml
│   ├── guarantee_dashboard_views.xml  # Daily tree view + filters
│   ├── sale_order_views.xml        # Credit override fields
│   ├── wizard_views.xml            # Apply, release, bulk import wizards
│   └── guarantee_forecast_views.xml
├── controllers/
│   ├── __init__.py
│   └── portal.py                   # Customer portal controllers
├── security/
│   ├── ir.model.access.csv
│   └── guarantee_security.xml      # Groups + record rules
├── data/
│   ├── ir_sequence_data.xml        # GR-XXX, GDR-XXX sequences
│   ├── ir_cron_data.xml            # Nightly jobs (overdue, lock, reminders)
│   ├── mail_template_data.xml      # Daily email + SMS templates
│   └── account_data.xml            # Default guarantee deposit account
├── report/
│   ├── guarantee_receipt_template.xml    # QWeb: installment receipt PDF
│   ├── guarantee_certificate_template.xml # QWeb: completion certificate PDF
│   └── guarantee_forecast_report.xml     # QWeb: forecast report
├── static/
│   └── description/
│       ├── icon.png
│       └── index.html              # Module description for app store
└── views/
    └── portal_templates.xml         # Customer portal pages
```

---

## 29. Security Groups & Access Control

### Groups

| Group | Internal Name | Access |
|---|---|---|
| Credit User | `guarantee_deposit.group_credit_user` | View dashboard, view partner guarantee info |
| Collections Officer | `guarantee_deposit.group_collections` | Above + manage installments, send reminders |
| Accountant | `guarantee_deposit.group_accountant` | Above + record payments, process releases, generate invoices |
| Credit Manager | `guarantee_deposit.group_credit_manager` | Full access: apply, release, approve, override, restore locks |
| CFO | `guarantee_deposit.group_cfo` | Above + approve high-value limit increases |

### Record Rules

- Partners: All groups can read credit customers in their company
- Guarantee Requests: Collections + above can write
- History: Read-only for all; write only by system (automated)
- Limit Increase: Draft by sales, approve by CM/CFO
- Credit Override: Only writable by `group_credit_manager`

### Button Visibility

| Button/Action | Visible To |
|---|---|
| Apply Wizard | `group_credit_manager` |
| Release Wizard | `group_credit_manager` + `group_accountant` |
| Restore Lock | `group_credit_manager` only |
| Credit Override | `group_credit_manager` only |
| Approve Limit Increase (CM) | `group_credit_manager` |
| Approve Limit Increase (CFO) | `group_cfo` |
| Bulk Import | `group_accountant` |
| Send Reminder | `group_collections` + above |

---

## 30. Implementation Phases & Priority

### Phase 1 — Core Foundation (Weeks 1-3)

| # | Item | Source | Effort |
|---|---|---|---|
| 1 | Models: guarantee.request, guarantee.installment, guarantee.history | Core | High |
| 2 | Partner fields: limits, thresholds, lock logic | Core | Medium |
| 3 | Configuration Settings panel | Enhancement 12 | Low |
| 4 | Grace Period logic | Enhancement 13 | Low |
| 5 | Auto-generate guarantee invoices per installment | Enhancement 14 | Medium |
| 6 | Smart Buttons on partner form | Enhancement 18 | Low |
| 7 | Basic tree/form views for all models | Core | Medium |
| 8 | Security groups + access control | Core | Low |
| 9 | IR Sequences (GR-XXX, GDR-XXX) | Core | Low |

### Phase 2 — Business Logic (Weeks 4-6)

| # | Item | Source | Effort |
|---|---|---|---|
| 10 | Limit Activation Gate (first installment) | Core (Section 4) | Medium |
| 11 | Consecutive Miss Lock + nightly cron | Core (Section 5) | Medium |
| 12 | Apply Wizard (FIFO/Largest/Manual) + JE creation | Core (Section 6) | High |
| 13 | Release Wizard + bank confirmation + lock warning | Core (Section 9) | High |
| 14 | Post-Release Lock Rule | Core (Section 10) | Medium |
| 15 | SO confirmation override | Core | Medium |
| 16 | Credit Override on SO | Enhancement 16 | Medium |
| 17 | Audit trail logging for all events | Core (Section 7) | Medium |
| 18 | Limit Increase approval workflow (state machine) | Core (Section 8) | High |

### Phase 3 — Intelligence & UX (Weeks 7-9)

| # | Item | Source | Effort |
|---|---|---|---|
| 19 | Credit Risk Scoring | Enhancement 15 | Medium |
| 20 | Aging Analysis integration | Enhancement 17 | Medium |
| 21 | Kanban View for guarantee requests | Enhancement 19 | Low |
| 22 | Dashboard tree view + all filters | Core (Section 11) | Medium |
| 23 | Daily automated email report | Core (Section 11) | Medium |
| 24 | Guarantee Receipt PDF (QWeb) | Enhancement 20 | Medium |
| 25 | Guarantee Certificate PDF (QWeb) | Enhancement 20 | Medium |
| 26 | Guarantor Module integration | Enhancement 21 | Medium |

### Phase 4 — Communication & Scale (Weeks 10-12)

| # | Item | Source | Effort |
|---|---|---|---|
| 27 | WhatsApp/SMS notification system | Enhancement 22 | Medium |
| 28 | Customer Portal access | Enhancement 23 | Medium |
| 29 | Bulk Operations (import, reminders, invoices) | Enhancement 24 | Medium |
| 30 | Forecasting Report (SQL view) | Enhancement 25 | Medium |
| 31 | Multi-Currency support | Enhancement 26 | Low |
| 32 | Full testing with mock data scenarios | All | High |

### Total Estimated Timeline: 10-12 Weeks

---

*Document Version: 2.0 — Combined Core Design + Professional Enhancements*
*Generated from design discussions. Last updated: February 2026.*
*All mock data uses Al-Noor Trading as the primary example customer.*
*Module targets Odoo 19 Community Edition.*
