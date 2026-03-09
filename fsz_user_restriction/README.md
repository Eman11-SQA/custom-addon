# FSZ User Restriction

Multi-level user access restriction on top of Odoo's native multi-company and access system.

## Where to find it

- **Menu:** **Settings** → **FSZ User Restrictions**
- If you don't see it, your user must have **Administration / Settings** rights (or be in **Restriction Administrator**). After installing/upgrading the module, administrators normally see the menu automatically.

## How to use

### 1. Create a Restriction Profile

1. Go to **Settings** → **FSZ User Restrictions** → **Restriction Profiles**.
2. Click **New**.
3. Enter a name (e.g. "Branch Manager").
4. **Allowed Companies (Level 1):** Choose the companies that will form the allowed company pool for this profile.
5. **Module Restrictions (Level 2):** Add the Odoo modules that must be restricted to that company pool. Only these modules will be limited to the chosen companies; other modules keep normal access.
6. **Menu Restrictions:** Optionally hide or block specific menu items for users on this profile.
7. **Assigned Users:** Assign users to this profile (or do it from the user form).
8. Save.

### 2. Assign a profile to users

- **From the profile:** In the profile form, open the **Assigned Users** tab and add users.
- **From the user:** Open **Settings** → **Users & Companies** → **Users**, open a user, set **Restriction Profile** to the desired profile.

### 3. Per-user overrides (optional)

1. Go to **FSZ User Restrictions** → **User Overrides**.
2. Create an override for a user who already has a profile.
3. Enable **Override** for Companies, Modules, or Menus and configure the override. These settings replace the profile for that user only.

### 4. Audit

Use **FSZ User Restrictions** → **Audit Log** to see who changed profiles, overrides, and user assignments.

## Levels

| Level | What it does |
|-------|----------------|
| **1 – Companies** | Pool of allowed companies. |
| **2 – Modules** | Only the listed modules are restricted to that company pool. |
| **4 – Menus** | Hide or block specific menu items for the profile/override. |

## If the menu is still hidden

1. Update the module: **Apps** → find **FSZ User Restriction** → **Upgrade**.
2. Ensure your user has **Administration / Settings** (or add the group **Restriction Administrator** in the user form).
3. Hard refresh the browser (Ctrl+F5) or clear cache and reload.
