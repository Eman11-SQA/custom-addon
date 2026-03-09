/** @odoo-module **/

import { ListRenderer } from "@web/views/list/list_renderer";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

console.log("attendance_lines_renderer.js – LOADED (Odoo 19 Final Fix)");

class AttendanceLinesRenderer extends ListRenderer {
    setup() {
        super.setup();
        this.notification = useService("notification");
    }

    async onAddClick(ev) {
        console.log("Add a line CLICKED – date validation start");

        const root = this.env.model.root;

        if (!root) {
            console.warn("Root record missing");
            return super.onAddClick(ev);
        }

        let dateValue = root.data.date || (root.evalContext?.date);

        console.log("Detected date:", dateValue);

        if (!dateValue) {
            console.log("DATE MISSING – blocking + showing notification");

            // Notification ko delay se show karo taake preventDefault ke baad render ho sake
            setTimeout(() => {
                this.notification.add(
                    _t("Pehle Attendance Date select karen!\nNayi line add karne se pehle date zaroori hai."),
                    {
                        type: "danger",
                        sticky: true,
                        title: _t("Error: Date Required"),
                    }
                );
            }, 100);  // 100ms delay – yeh key fix hai editable lists ke liye

            ev.preventDefault();
            ev.stopPropagation();
            return false;  // Explicit return false for safety
        }

        console.log("Date OK – proceeding to add line");
        return super.onAddClick(ev);
    }
}

registry.category("views").add("attendance_lines_renderer", {
    ...registry.category("views").get("list"),
    Renderer: AttendanceLinesRenderer,
});

console.log("attendance_lines_renderer REGISTERED");