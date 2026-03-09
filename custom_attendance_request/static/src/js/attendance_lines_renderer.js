/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

console.log("attendance_lines_renderer.js – LOADED (Final Version)");

class AttendanceLinesRenderer extends ListRenderer {
    /**
     * Yeh hook "Add a line" button ke click ko pakadta hai Odoo 19 mein
     */
    async onAddClick(ev) {
        console.log("Add a line button CLICKED – checking date");

        const parent = this.env.model.root;

        if (!parent) {
            console.warn("Parent record not found");
            return super.onAddClick(...arguments);
        }

        const parentDate = parent.data.date;
        console.log("Parent date value:", parentDate);

        if (!parentDate) {
            console.log("DATE KHALI HAI – showing error message");
            this.env.services.notification.add(
                _t("Pehle Attendance Date select karen!\nNayi line add karne se pehle date zaroori hai."),
                {
                    type: "danger",      // red color for strong error look
                    sticky: true,        // message dismiss nahi hoga khud se
                }
            );

            // Line add rok do
            ev.stopPropagation();
            ev.preventDefault();
            return;
        }

        console.log("Date set hai – add allow kar rahe hain");
        return super.onAddClick(...arguments);
    }
}

// Register karo – yeh line zaroori hai
registry.category("views").add("attendance_lines_renderer", {
    ...registry.category("views").get("list"),
    Renderer: AttendanceLinesRenderer,
});

console.log("attendance_lines_renderer REGISTERED");