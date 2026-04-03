/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class PharmacyProductList extends Component {
    static template = "pharmacy_management.PharmacyProductList";

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");

        this.state = useState({
            loading: true,
            total: 0,
            lowStock: 0,
            outOfStock: 0,
            categories: [],
            products: [],
            selectedCategory: null,
            search: "",
        });

        onWillStart(async () => {
            await this._load();
        });
    }

    async _load() {
        this.state.loading = true;
        const data = await this.orm.call(
            "pharmacy.product.list",
            "get_product_list_data",
            [],
            {
                search: this.state.search,
                category_id: this.state.selectedCategory,
            }
        );
        Object.assign(this.state, {
            loading: false,
            total:        data.total        || 0,
            lowStock:     data.low_stock    || 0,
            outOfStock:   data.out_of_stock || 0,
            categories:   data.categories   || [],
            products:     data.products     || [],
        });
    }

    async onCategoryClick(catId) {
        this.state.selectedCategory = this.state.selectedCategory === catId ? null : catId;
        await this._load();
    }

    async onSearchInput(ev) {
        this.state.search = ev.target.value;
        clearTimeout(this._searchTimer);
        this._searchTimer = setTimeout(() => this._load(), 400);
    }

    async onClearSearch() {
        this.state.search = "";
        this.state.selectedCategory = null;
        await this._load();
    }

    onAddProduct() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "New Medicine",
            res_model: "product.template",
            views: [[false, "form"]],
            context: { default_is_medicine: true },
        });
    }

    onOpenProduct(productId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Medicine",
            res_model: "product.template",
            views: [[false, "form"]],
            res_id: productId,
        });
    }

    onViewAll() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Medicines",
            res_model: "product.template",
            views: [[false, "list"], [false, "form"]],
            domain: [["is_medicine", "=", true]],
        });
    }
}

registry
    .category("actions")
    .add("pharmacy_management.pharmacy_product_list", PharmacyProductList);
