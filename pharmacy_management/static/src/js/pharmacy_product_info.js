/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const FIELDS = ['name', 'generic_name', 'drug_category', 'list_price',
                'qty_available', 'is_medicine', 'is_vaccination',
                'prescription_required', 'manufacturer_id', 'categ_id'];

class PharmacyProductInfo extends Component {
    static template = "pharmacy_management.PharmacyProductInfo";

    setup() {
        this.orm           = useService("orm");
        this.actionService = useService("action");

        this.state = useState({
            search:   "",
            products: [],
            loading:  true,
            total:    0,
        });

        onWillStart(() => this._load(""));
    }

    async _load(query) {
        this.state.loading = true;
        const domain = [["sale_ok", "=", true]];
        if (query.trim()) {
            domain.push("|",
                ["name",         "ilike", query],
                ["generic_name", "ilike", query]
            );
        }
        const results = await this.orm.searchRead(
            "product.template",
            domain,
            FIELDS,
            { limit: 80, order: "name asc" }
        );
        this.state.products = results;
        this.state.total    = results.length;
        this.state.loading  = false;
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
        if (!this.state.search.trim()) {
            this._load("");
        }
    }

    onKeyDown(ev) {
        if (ev.key === "Enter") this.onSearch();
    }

    onSearch() {
        this._load(this.state.search);
    }

    onClear() {
        this.state.search = "";
        this._load("");
    }

    onOpenProduct(id) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Product",
            res_model: "product.template",
            views: [[false, "form"]],
            res_id: id,
        });
    }

    stockStatus(qty) {
        if (qty <= 0)  return { label: "Out of Stock", cls: "ppi_pill_out" };
        if (qty <= 10) return { label: "Low Stock",    cls: "ppi_pill_low" };
        return             { label: "In Stock",        cls: "ppi_pill_in"  };
    }

    drugLabel(key) {
        const map = {
            tablet: "Tablet", syrup: "Syrup", injection: "Injection",
            capsule: "Capsule", ointment: "Ointment", drops: "Drops", other: "Other",
        };
        return map[key] || key || "—";
    }
}

registry.category("actions").add(
    "pharmacy_management.pharmacy_product_info",
    PharmacyProductInfo
);
