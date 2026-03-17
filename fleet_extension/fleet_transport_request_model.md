# Fleet Transport Request — Final Model Structure

---

## 1. `fleet.transport.request` — Main Request Model

> Inherits: `mail.thread`, `mail.activity.mixin`

### Identity
| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Auto-generated reference e.g. SR/2026/0001 |
| `company_id` | Many2one → `res.company` | Multi-company support |
| `currency_id` | Many2one → `res.currency` | Related from company |

### Requester Info
| Field | Type | Description |
|-------|------|-------------|
| `requester_type` | Selection | Individual / Corporate / Internal Staff |
| `partner_id` | Many2one → `res.partner` | Customer / company contact / staff member |
| `agreement_id` | Many2one → `fleet.transport.agreement` | Auto-filled for Corporate requesters |

### Service Classification
| Field | Type | Description |
|-------|------|-------------|
| `service_type` | Selection | Passenger Only / Passenger + Luggage / Cargo / Mixed |
| `vehicle_category_id` | Many2one → `fleet.vehicle.model.category` | Preferred vehicle category (filtered by service_type) |
| `request_type` | Selection | One-time / Recurring |

### Passenger Info *(visible if service_type includes passengers)*
| Field | Type | Description |
|-------|------|-------------|
| `passenger_count` | Integer | Total number of passengers |
| `luggage_size` | Selection | None / Small / Medium / Large |

### Cargo Info *(visible if service_type includes cargo)*
| Field | Type | Description |
|-------|------|-------------|
| `cargo_description` | Char | What is being transported |
| `cargo_weight` | Float | Weight in kg |
| `cargo_volume` | Float | Volume in m³ |
| `cargo_handling` | Selection | Normal / Fragile / Perishable / Hazardous |
| `requires_refrigeration` | Boolean | For perishable/catering/medical cargo |

### Scheduling — One-time *(visible if request_type = One-time)*
| Field | Type | Description |
|-------|------|-------------|
| `pickup_datetime` | Datetime | Date + time of pickup |

### Scheduling — Recurring *(visible if request_type = Recurring)*
| Field | Type | Description |
|-------|------|-------------|
| `recurrence_pattern` | Selection | Daily / Weekly / Monthly |
| `recurrence_days` | Many2many | Mon / Tue / Wed / Thu / Fri / Sat / Sun |
| `recurrence_start_date` | Date | When the schedule begins |
| `recurrence_end_date` | Date | When the schedule ends |

### Approval & Assignment
| Field | Type | Description |
|-------|------|-------------|
| `manager_id` | Many2one → `res.users` | Who approved the request |
| `approved_date` | Datetime | When it was approved |

### Pricing
| Field | Type | Description |
|-------|------|-------------|
| `pricing_id` | Many2one → `fleet.transport.pricing` | Pricing rule applied |

### Cancellation
| Field | Type | Description |
|-------|------|-------------|
| `cancellation_reason` | Text | Reason filled if cancelled or rejected |
| `cancelled_by` | Selection | Customer / Manager |
| `cancellation_date` | Datetime | When it was cancelled |

### Status & Notes
| Field | Type | Description |
|-------|------|-------------|
| `state` | Selection | Submitted → Pending Approval → Confirmed → Driver Assigned → In Progress → Completed / Cancelled / Rejected |
| `notes` | Text | Special instructions from customer |

### Relationships
| Field | Type | Description |
|-------|------|-------------|
| `stop_ids` | One2many → `fleet.transport.request.stop` | All stops for this request |
| `allocation_ids` | One2many → `fleet.transport.request.allocation` | Vehicle + driver assignments |
| `trip_ids` | One2many → `fleet.transport.request.trip` | Generated trips (recurring only) |

### Calculated Fields
| Field | Type | Description |
|-------|------|-------------|
| `total_distance` | Float | Sum of distances between all stops |
| `estimated_duration` | Float | Estimated time for full trip (minutes) |
| `stop_count` | Integer | Number of stops |
| `vehicles_required` | Integer | Min vehicles needed (passenger_count ÷ seat capacity) |
| `allocated_vehicle_count` | Integer | Total vehicles assigned |
| `passenger_vehicle_count` | Integer | Passenger vehicles assigned |
| `cargo_vehicle_count` | Integer | Cargo vehicles assigned |
| `is_fully_allocated` | Boolean | True when allocated seats ≥ passenger_count |
| `remaining_passengers` | Integer | passenger_count minus allocated seats |
| `estimated_fare` | Monetary | Computed from pricing rule × distance + time + category |
| `actual_fare` | Monetary | Computed after trip completion |
| `fare_difference` | Monetary | actual_fare minus estimated_fare |
| `trip_count` | Integer | Total trips generated (recurring) |
| `next_trip_date` | Date | Next upcoming trip date (recurring) |
| `trips_completed` | Integer | How many trips completed so far |
| `duration_days` | Integer | Span from first to last trip (recurring) |
| `display_name` | Char | e.g. SR/2026/0001 - John Doe - Airport Transfer |
| `is_recurring` | Boolean | True if request_type = Recurring |
| `is_overdue` | Boolean | True if pickup_datetime passed and state not In Progress/Completed |

---

## 2. `fleet.transport.request.stop` — Unified Stop Model

| Field | Type | Description |
|-------|------|-------------|
| `request_id` | Many2one → `fleet.transport.request` | Parent request |
| `sequence` | Integer | Order of the stop (1, 2, 3...) |
| `location` | Char | Address / coordinates |
| `stop_type` | Many2many (Selection) | Pickup / Dropoff / Loading / Unloading / Waypoint |
| `expected_arrival` | Datetime | Planned arrival time at this stop |
| `actual_arrival` | Datetime | Logged by driver on execution |
| `contact_person` | Char | Who to meet at this stop |
| `contact_phone` | Char | Their phone number |
| `notes` | Text | Special instructions at this stop |

---

## 3. `fleet.transport.request.allocation` — Vehicle & Driver Assignment

| Field | Type | Description |
|-------|------|-------------|
| `request_id` | Many2one → `fleet.transport.request` | Parent request |
| `allocation_type` | Selection | Passenger / Cargo |
| `vehicle_id` | Many2one → `fleet.vehicle` | Assigned vehicle |
| `driver_id` | Many2one → `res.partner` | Assigned driver |
| `passenger_count` | Integer | Passengers in this vehicle (if type = Passenger) |
| `cargo_weight` | Float | Cargo weight in kg (if type = Cargo) |
| `cargo_volume` | Float | Cargo volume in m³ (if type = Cargo) |
| `state` | Selection | Assigned / Confirmed / En Route / Completed |

---

## 4. `fleet.transport.request.trip` — Generated Trip Occurrences *(Recurring only)*

| Field | Type | Description |
|-------|------|-------------|
| `request_id` | Many2one → `fleet.transport.request` | Parent recurring request |
| `name` | Char | Auto-generated e.g. SR/2026/0001/T001 |
| `trip_date` | Datetime | Scheduled date + time for this occurrence |
| `state` | Selection | Scheduled / In Progress / Completed / Cancelled / Reassigning |
| `vehicle_id` | Many2one → `fleet.vehicle` | Assigned vehicle for this occurrence |
| `driver_id` | Many2one → `res.partner` | Assigned driver for this occurrence |
| `cancellation_reason` | Text | If this occurrence is cancelled |
| `actual_fare` | Monetary | Actual fare for this occurrence |
| `notes` | Text | Notes specific to this occurrence |

---

## 5. `fleet.transport.agreement` — Corporate Client Agreement

| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Agreement reference e.g. AGR/2026/001 |
| `partner_id` | Many2one → `res.partner` | Corporate client (company) |
| `start_date` | Date | Agreement start date |
| `end_date` | Date | Agreement end date |
| `billing_cycle` | Selection | Weekly / Monthly / Quarterly |
| `payment_terms_id` | Many2one → `account.payment.term` | Odoo native payment terms |
| `pricelist_id` | Many2one → `product.pricelist` | Contract rates |
| `credit_limit` | Monetary | Maximum outstanding balance allowed |
| `state` | Selection | Draft / Active / Expired / Cancelled |
| `authorized_employee_ids` | Many2many → `res.partner` | Who can submit requests under this account |
| `notes` | Text | Agreement terms and conditions |

---

## 6. `fleet.transport.pricing` — Dynamic Pricing Rules

| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Pricing rule name e.g. Premium Weekday Rate |
| `vehicle_category_id` | Many2one → `fleet.vehicle.model.category` | Applicable vehicle category |
| `base_rate` | Monetary | Fixed base fare per trip |
| `rate_per_km` | Monetary | Price per kilometer |
| `rate_per_minute` | Monetary | Price per minute |
| `min_fare` | Monetary | Minimum fare regardless of distance/time |
| `active` | Boolean | Whether this rule is active |

---

## 7. `fleet.vehicle.model.category` — Extended *(existing model)*

> Extends existing Odoo model with one new field:

| Field | Type | Description |
|-------|------|-------------|
| `category_type` | Selection | Passenger / Cargo / Both |

---

## 8. `fleet.vehicle` — Extended *(existing model)*

> Extends existing Odoo model with cargo capability fields:

| Field | Type | Description |
|-------|------|-------------|
| `is_cargo_capable` | Boolean | Can this vehicle carry cargo |
| `cargo_capacity_weight` | Float | Max cargo weight in kg |
| `cargo_capacity_volume` | Float | Max cargo volume in m³ |
| `has_refrigeration` | Boolean | For perishable/catering/medical cargo |
| `cargo_handling_types` | Many2many (Selection) | Normal / Fragile / Perishable / Hazardous |

---

## Model Relationship Overview

```
fleet.transport.agreement (Corporate contracts)
        |
        ↓
fleet.transport.request (Core request)
        |
        ├──→ fleet.transport.request.stop (Stops/route)
        |
        ├──→ fleet.transport.request.allocation (Vehicle + driver assignments)
        |           |
        |           ↓
        |       fleet.vehicle (extended)
        |
        ├──→ fleet.transport.request.trip (Recurring occurrences)
        |
        └──→ fleet.transport.pricing (Fare calculation)
```

---

## State Flow

```
Submitted
    ↓
Pending Approval
    ↓         ↘
Confirmed    Rejected
    ↓
Driver Assigned
    ↓
In Progress
    ↓         ↘
Completed   Cancelled (anytime by customer)
```
