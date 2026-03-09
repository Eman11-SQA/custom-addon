# FSZ User Restriction — Technical Design Document

**Module Name:** `fsz_user_restriction`
**Odoo Version:** 19
**Author:** Faisalabad Software Zone
**Document Version:** 1.0
**Date:** February 26, 2026

---

## 1. Executive Summary

`fsz_user_restriction` is a multi-level access control module that sits **on top of** Odoo's native multi-company access system. It provides a secondary restriction layer that allows super admins to narrow down user access at the company and module level, with future extensibility for record-level filtering (Phase 2).

**Core Principle:** When restrictions are **not enabled** for a user, Odoo's native access applies as-is. When enabled, this module **overrides and narrows** access without modifying Odoo's native settings.

---

## 2. Restriction Hierarchy — How It Works

The restriction system uses a **paired top-down approach** across four levels:

### Level 1 — Company Restriction
Defines a **pool of allowed companies** for a user.

### Level 2 — Module Restriction
Defines **which modules** are affected by the Level 1 company pool. Level 1 and Level 2 work **together as a pair**.

### Level 3 — Record Restriction *(Phase 2 — Not in scope)*
Will allow filtering records within a module by fields like Department, Job Position, Tags, etc.

### Level 4 — Menu/Feature Restriction
Hides or blocks specific menu items for a user, with configurable behavior per item (hide completely or show with "Access Denied").

### Behavior Matrix

| Scenario | Behavior |
|----------|----------|
| No restriction profile assigned | Odoo native access (all allowed companies, all modules, all menus) |
| Level 1 only (companies defined, no modules listed) | No effect — companies pool is defined but not applied to any module |
| Level 1 + Level 2 (companies + modules listed) | Listed modules → restricted to Level 1 companies only. Unlisted modules → full Odoo native access (all companies) |
| Level 4 (menu restriction) | Independent of Level 1/2 — applies regardless |

### Walkthrough Example

**User:** Ahmed
**Odoo Native Access:** Companies A, B, C, D

**Restriction Configuration:**
- Level 1 (Companies): A, B
- Level 2 (Modules): Attendance, Inventory
- Level 4 (Menus): Hide "Attendance → Overtime"

**Resulting Access:**

| Module | Companies Available | Reason |
|--------|-------------------|--------|
| Attendance | A, B | Listed in Level 2 → Level 1 companies apply |
| Inventory | A, B | Listed in Level 2 → Level 1 companies apply |
| Sales | A, B, C, D | NOT listed in Level 2 → Odoo native access |
| Accounting | A, B, C, D | NOT listed in Level 2 → Odoo native access |
| Attendance → Overtime menu | Hidden | Level 4 restriction |

---

## 3. Assignment Model — Profiles + Per-User Overrides

Restrictions are assigned via a **dual system**:

### 3.1 Restriction Profiles (Templates)
A reusable configuration that can be assigned to multiple users at once. Useful for role-based bulk assignment (e.g., "Field Worker Profile", "Branch Manager Profile").

A profile contains:
- Allowed companies (Level 1)
- Restricted modules (Level 2)
- Menu restrictions (Level 4)

### 3.2 Per-User Overrides
Individual users can have overrides on top of their assigned profile. Overrides take **precedence** over the profile.

### Override Resolution Logic

```
For each restriction level:
  if user has a per-user override for this level:
      use the override
  elif user has an assigned profile:
      use the profile's configuration
  else:
      fall back to Odoo native access (no restriction)
```

**Important:** Overrides are at the **level** granularity, not individual field. If a user has a company-level override, the **entire** company list comes from the override (it does not merge with the profile's company list).

---

## 4. Data Models

### 4.1 `fsz.restriction.profile` — Restriction Profile (Template)

| Field | Type | Description |
|-------|------|-------------|
| `name` | Char | Profile name (e.g., "Branch Manager") |
| `active` | Boolean | Archive/unarchive support |
| `company_ids` | Many2many → `res.company` | Level 1: Allowed companies pool |
| `module_restriction_ids` | One2many → `fsz.restriction.module.line` | Level 2: Which modules are restricted |
| `menu_restriction_ids` | One2many → `fsz.restriction.menu.line` | Level 4: Menu visibility rules |
| `user_ids` | Many2many → `res.users` | Users assigned to this profile |
| `notes` | Html | Internal notes for admin reference |

### 4.2 `fsz.restriction.module.line` — Module Restriction Line

| Field | Type | Description |
|-------|------|-------------|
| `profile_id` | Many2one → `fsz.restriction.profile` | Parent profile |
| `user_override_id` | Many2one → `fsz.user.restriction.override` | Or parent user override |
| `module_id` | Many2one → `ir.module.module` | The Odoo module being restricted |
| `model_ids` | Many2many → `ir.model` | Models belonging to this module (auto-populated) |

**Note:** When a module is selected, the system auto-populates `model_ids` with all models registered by that module. This is used to generate `ir.rule` domains.

### 4.3 `fsz.restriction.menu.line` — Menu Restriction Line

| Field | Type | Description |
|-------|------|-------------|
| `profile_id` | Many2one → `fsz.restriction.profile` | Parent profile |
| `user_override_id` | Many2one → `fsz.user.restriction.override` | Or parent user override |
| `menu_id` | Many2one → `ir.ui.menu` | The menu item to restrict |
| `restriction_type` | Selection: `hide` / `block` | `hide` = remove from UI entirely; `block` = show but display "Access Denied" on click |

### 4.4 `fsz.user.restriction.override` — Per-User Override

| Field | Type | Description |
|-------|------|-------------|
| `user_id` | Many2one → `res.users` | The user being overridden |
| `override_company` | Boolean | Whether to override company-level |
| `company_ids` | Many2many → `res.company` | Override company pool (only if `override_company` is True) |
| `override_modules` | Boolean | Whether to override module-level |
| `module_restriction_ids` | One2many → `fsz.restriction.module.line` | Override module restrictions |
| `override_menus` | Boolean | Whether to override menu-level |
| `menu_restriction_ids` | One2many → `fsz.restriction.menu.line` | Override menu restrictions |

### 4.5 `fsz.restriction.audit.log` — Audit Log

| Field | Type | Description |
|-------|------|-------------|
| `timestamp` | Datetime | When the change occurred |
| `admin_user_id` | Many2one → `res.users` | Who made the change |
| `target_user_id` | Many2one → `res.users` | Whose restrictions were changed |
| `action` | Selection: `create` / `write` / `unlink` | Action type |
| `level` | Selection: `company` / `module` / `menu` / `profile` / `override` | Which level was changed |
| `old_value` | Text | JSON snapshot of previous state |
| `new_value` | Text | JSON snapshot of new state |
| `description` | Char | Human-readable summary (e.g., "Removed Company B from Attendance restriction") |

### 4.6 Extensions to Existing Models

**`res.users` (inherited):**

| Field | Type | Description |
|-------|------|-------------|
| `restriction_profile_id` | Many2one → `fsz.restriction.profile` | Assigned restriction profile |
| `restriction_override_id` | Many2one → `fsz.user.restriction.override` | Per-user override (if any) |
| `is_restriction_active` | Boolean (computed) | Whether any restriction is in effect |

---

## 5. Security Enforcement

### 5.1 Company Restriction (Level 1 + Level 2) — `ir.rule` Based

This is the core enforcement mechanism. Dynamic `ir.rule` records are generated/updated whenever a profile or override is saved.

**Enforcement Strategy:**

For each user with an active restriction, and for each model belonging to a restricted module:

```python
# Pseudocode for ir.rule domain generation
def _get_restriction_domain(user, model):
    config = _resolve_user_config(user)  # profile + override resolution

    if not config:
        return []  # No restriction, Odoo native applies

    restricted_modules = config.module_restriction_ids.mapped('module_id')
    model_module = _get_model_module(model)

    if model_module not in restricted_modules:
        return []  # This model's module is not restricted

    allowed_companies = config.company_ids
    return [('company_id', 'in', allowed_companies.ids)]
```

**Implementation Approach:**
- Use **global `ir.rule`** records with domain expressions that reference the current user's restriction config.
- Rules are of type `domain_force` to ensure they apply via ORM (covers both UI and API/RPC).
- Rules are created in a dedicated **rule group** (`fsz_user_restriction`) for easy identification and management.
- A `_compute` method on the rule dynamically resolves the domain per-user using `env.user`.

### 5.2 Menu Restriction (Level 4) — `ir.ui.menu` Override

**For `hide` type:**
- Override `ir.ui.menu._visible_menu_ids()` to exclude hidden menus for the user.
- This is a server-side enforcement — menus won't appear in the webclient at all.

**For `block` type:**
- Menus remain visible but the associated action is intercepted.
- Override the menu's action to redirect to a custom "Access Denied" view.
- A controller or JS handler displays a user-friendly message.

### 5.3 API/RPC Enforcement

Since `ir.rule` domains are enforced at the ORM level, **all access paths are covered**:
- Web UI (webclient)
- XML-RPC / JSON-RPC calls
- External API integrations
- Scheduled actions running as the restricted user

No additional enforcement layer is needed for API security — `ir.rule` handles it natively.

---

## 6. Admin Interface (UI)

### 6.1 Menu Structure

```
Settings
└── FSZ User Restrictions
    ├── Restriction Profiles
    ├── User Overrides
    ├── Audit Log
    └── Configuration
        └── Restricted Module Registry
```

**Access:** Only users in the `base.group_system` (Administration / Settings) group can access this menu. This enforces the "Super admin only" requirement.

### 6.2 Key Views

**Restriction Profile Form:**
- Header: Profile name, active toggle
- Tab 1 — Companies: Many2many widget for selecting allowed companies
- Tab 2 — Modules: One2many list of restricted modules with auto-populated model list
- Tab 3 — Menus: One2many list of menu restrictions with hide/block selection
- Tab 4 — Users: Many2many of assigned users (with "Add Users" wizard)
- Chatter: For internal notes and tracking

**User Override Form:**
- Accessible from the user form (a smart button: "Restriction Override")
- Toggle checkboxes for each override level
- Conditional tabs that appear only when the corresponding toggle is enabled

**User Form Extension:**
- Smart button showing restriction status (e.g., "Restricted: Profile X + 2 Overrides")
- Quick-view popup showing effective restrictions (resolved profile + overrides)

**Audit Log List:**
- Filterable by admin user, target user, level, date range
- Read-only — no editing allowed

### 6.3 Effective Restriction Preview

A computed **"Preview" panel** on both Profile and User Override forms that shows:
- For a selected user (or sample user), display a table:
  - Module → Allowed Companies → Source (Profile / Override)
  - Hidden Menus → Behavior (Hide / Block) → Source

This helps admins understand the **resolved** access before saving.

---

## 7. Core Logic — Resolution Engine

The central function that resolves effective restrictions for any user:

```python
class FszRestrictionEngine:

    def get_effective_config(self, user):
        """
        Returns the resolved restriction configuration for a user.
        Override takes precedence over profile at each level.
        """
        profile = user.restriction_profile_id
        override = user.restriction_override_id
        result = {
            'active': False,
            'company_ids': [],
            'module_restrictions': [],
            'menu_restrictions': [],
        }

        # --- Company Level ---
        if override and override.override_company:
            result['company_ids'] = override.company_ids
            result['active'] = True
        elif profile and profile.company_ids:
            result['company_ids'] = profile.company_ids
            result['active'] = True

        # --- Module Level ---
        if override and override.override_modules:
            result['module_restrictions'] = override.module_restriction_ids
            result['active'] = True
        elif profile and profile.module_restriction_ids:
            result['module_restrictions'] = profile.module_restriction_ids
            result['active'] = True

        # --- Menu Level ---
        if override and override.override_menus:
            result['menu_restrictions'] = override.menu_restriction_ids
            result['active'] = True
        elif profile and profile.menu_restriction_ids:
            result['menu_restrictions'] = profile.menu_restriction_ids
            result['active'] = True

        return result

    def is_model_restricted(self, user, model_name):
        """Check if a specific model falls under module restriction."""
        config = self.get_effective_config(user)
        if not config['active'] or not config['module_restrictions']:
            return False, []

        for line in config['module_restrictions']:
            if model_name in line.model_ids.mapped('model'):
                return True, config['company_ids']

        return False, []
```

---

## 8. Audit Logging

### Tracked Events

| Event | Trigger |
|-------|---------|
| Profile created | `create()` on `fsz.restriction.profile` |
| Profile modified | `write()` on `fsz.restriction.profile` |
| Profile deleted | `unlink()` on `fsz.restriction.profile` |
| Profile assigned to user | `write()` on `res.users.restriction_profile_id` |
| Override created | `create()` on `fsz.user.restriction.override` |
| Override modified | `write()` on `fsz.user.restriction.override` |
| Override deleted | `unlink()` on `fsz.user.restriction.override` |

### Implementation

Override `create()`, `write()`, and `unlink()` on all restriction models. On each operation:

1. Snapshot the old state (for `write` and `unlink`)
2. Perform the operation
3. Snapshot the new state (for `create` and `write`)
4. Create an `fsz.restriction.audit.log` record with both snapshots as JSON

Snapshots are stored as JSON for flexibility and to avoid foreign key issues with deleted records.

---

## 9. Performance Considerations

### Caching
- The resolved restriction config per user should be **cached** using `@tools.ormcache` and invalidated when profiles/overrides change.
- Module-to-model mappings should be cached and only refreshed on module install/upgrade.

### ir.rule Optimization
- Instead of creating one `ir.rule` per user per model, use **global rules** with dynamic domain expressions that reference `env.user`.
- This keeps the rule count minimal and avoids rule table bloat.

### Menu Visibility
- Override `_visible_menu_ids` with an early-exit check: if user has no menu restrictions, skip the custom logic entirely.

---

## 10. Dependencies

```python
{
    'depends': [
        'base',       # For res.users, res.company, ir.rule, ir.ui.menu, ir.module.module
        'mail',       # For chatter on profiles
    ],
}
```

No dependency on specific functional modules (hr, sale, account, etc.). The restriction system is **module-agnostic** — it discovers modules dynamically from `ir.module.module`.

---

## 11. Security Groups & Access Rights

### Groups

| Group XML ID | Name | Description |
|-------------|------|-------------|
| `group_restriction_admin` | Restriction Administrator | Full CRUD on all restriction models. Inherits `base.group_system`. |

### Access Rights (ir.model.access)

| Model | Group | Read | Write | Create | Unlink |
|-------|-------|------|-------|--------|--------|
| `fsz.restriction.profile` | `group_restriction_admin` | ✅ | ✅ | ✅ | ✅ |
| `fsz.restriction.module.line` | `group_restriction_admin` | ✅ | ✅ | ✅ | ✅ |
| `fsz.restriction.menu.line` | `group_restriction_admin` | ✅ | ✅ | ✅ | ✅ |
| `fsz.user.restriction.override` | `group_restriction_admin` | ✅ | ✅ | ✅ | ✅ |
| `fsz.restriction.audit.log` | `group_restriction_admin` | ✅ | ❌ | ❌ | ❌ |

**Audit log is read-only** — no one can edit or delete audit records.

---

## 12. Phase 2 — Record-Level Restriction (Future Scope)

**Not in current scope.** Planned features for Phase 2:

- Level 3: Record-level filtering within a restricted module
- Filter by fields like Department, Job Position, Employee Tags, etc.
- New model: `fsz.restriction.record.filter` with dynamic domain builder
- Integration with the existing profile and override system
- Additional `ir.rule` generation for record-level domains

---

## 13. File Structure

```
fsz_user_restriction/
├── __init__.py
├── __manifest__.py
├── security/
│   ├── security_groups.xml
│   ├── ir.model.access.csv
│   └── ir_rules.xml
├── models/
│   ├── __init__.py
│   ├── restriction_profile.py
│   ├── restriction_module_line.py
│   ├── restriction_menu_line.py
│   ├── user_restriction_override.py
│   ├── restriction_audit_log.py
│   ├── restriction_engine.py
│   ├── res_users.py              # Inherited
│   └── ir_ui_menu.py             # Inherited
├── views/
│   ├── restriction_profile_views.xml
│   ├── user_override_views.xml
│   ├── audit_log_views.xml
│   ├── res_users_views.xml       # Inherited
│   └── menu.xml
├── wizards/
│   ├── __init__.py
│   └── assign_profile_wizard.py
├── data/
│   └── default_data.xml
└── static/
    └── description/
        └── icon.png
```

---

## 14. Summary of Confirmed Requirements

| Requirement | Decision |
|-------------|----------|
| Restriction hierarchy | Top-down: Company → Module (paired), Menu (independent) |
| When not enabled | Fall back to Odoo native access |
| Restriction levels (Phase 1) | Company, Module, Menu/Feature |
| Record-level restriction | Phase 2 |
| Module-level behavior | Listed modules use Level 1 companies; unlisted modules get full Odoo native access |
| Assignment model | Profiles (templates) + per-user overrides |
| Override precedence | Per-user override replaces profile at each level (no merging) |
| Menu restriction behavior | Configurable per item: hide completely OR show with "Access Denied" |
| Configuration access | Super admin only (`base.group_system`) |
| Security enforcement | UI + API/RPC (via `ir.rule` ORM enforcement) |
| Audit logging | Full change tracking with JSON snapshots |

---

*End of Technical Design Document*
