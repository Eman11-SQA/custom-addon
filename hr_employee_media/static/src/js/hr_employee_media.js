/** @odoo-module **/

console.log("HR Employee Media Loaded (Odoo 19)");

import { registry } from "@web/core/registry";

registry.category("actions").add("hr_employee_media_log", {
    setup() {
        console.log("Custom action ready");
    },
});
