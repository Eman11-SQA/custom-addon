/** @odoo-module **/

import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useRef, onMounted } from "@odoo/owl";

class NominatimAutocomplete extends Component {
    static template = "your_module.NominatimAutocomplete";
    static props = { ...standardFieldProps };

    setup() {
        this.inputRef = useRef("input");

        onMounted(() => {
            this.inputRef.el.addEventListener("input", this.onInput.bind(this));
        });
    }

    async onInput(ev) {
        const query = ev.target.value;
        if (query.length < 3) return;

        try {
            const response = await fetch(`https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(query)}&format=json&limit=5&countrycodes=pk`);
            const data = await response.json();
            // Yeh dropdown banao ya first select karo
            if (data.length > 0) {
                this.props.record.update({ [this.props.name]: data[0].display_name });
            }
        } catch (e) {
            console.error(e);
        }
    }
}

registry.category("fields").add("nominatim_autocomplete", NominatimAutocomplete);