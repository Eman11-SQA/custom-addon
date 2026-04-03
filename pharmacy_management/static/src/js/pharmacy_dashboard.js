/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

class PharmacyDashboard extends Component {
    static template = "pharmacy_management.PharmacyDashboard";

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");

        this.state = useState({
            loading: true,
            medicineCount: 0,
            vaccineCount: 0,
            salesToday: 0,
            salesMonth: 0,
            invoiceCount: 0,
            revenueMonth: 0,
            stockQty: 0,
            lowStockCount: 0,
            outOfStockCount: 0,
            currencySymbol: "Rs.",
            recentOrders: [],
            categoryStats: [],
            currentDate: new Date().toLocaleDateString("en-US", {
                weekday: "long",
                year: "numeric",
                month: "long",
                day: "numeric",
            }),
        });

        onWillStart(async () => {
            await this._loadData();
        });
    }

    async _loadData() {
        const data = await this.orm.call(
            "pharmacy.dashboard",
            "get_dashboard_data",
            [],
            {}
        );

        // Assign scalar values individually
        this.state.loading         = false;
        this.state.medicineCount   = data.medicine_count       || 0;
        this.state.vaccineCount    = data.vaccine_count        || 0;
        this.state.salesToday      = data.sales_today          || 0;
        this.state.salesMonth      = data.sales_month          || 0;
        this.state.invoiceCount    = data.invoice_count        || 0;
        this.state.revenueMonth    = data.revenue_month        || 0;
        this.state.stockQty        = data.total_stock_qty      || 0;
        this.state.lowStockCount   = data.low_stock_count      || 0;
        this.state.outOfStockCount = data.out_of_stock_count   || 0;
        this.state.currencySymbol  = data.currency_symbol      || "Rs.";

        // Mutate arrays in-place — splice triggers OWL 2 reactive proxy correctly
        const orders = data.recent_orders  || [];
        const cats   = data.category_stats || [];
        this.state.recentOrders.splice(0, this.state.recentOrders.length, ...orders);
        this.state.categoryStats.splice(0, this.state.categoryStats.length, ...cats);
    }

    formatAmount(amount) {
        return (
            this.state.currencySymbol +
            " " +
            Number(amount).toLocaleString("en-US", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
            })
        );
    }

    _go(model, domain, name) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: name,
            res_model: model,
            views: [[false, "list"], [false, "form"]],
            domain: domain,
        });
    }

    onMedicines()   { this._go("product.template", [["is_medicine","=",true]], "Medicines"); }
    onVaccines()    { this._go("product.template", [["is_vaccination","=",true]], "Vaccinations"); }
    onSalesToday()  { this._go("sale.order", [["state","in",["sale","done"]]], "Sales Today"); }
    onSalesMonth()  { this._go("sale.order", [["state","in",["sale","done"]]], "Sales This Month"); }
    onRevenue()     { this._go("account.move", [["move_type","=","out_invoice"],["state","=","posted"]], "Revenue"); }
    onInvoices()    { this._go("account.move", [["move_type","=","out_invoice"]], "Invoices"); }
    onStock()       { this._go("stock.quant", [["location_id.usage","=","internal"]], "Stock"); }
    onLowStock()    { this._go("product.template", [["is_medicine","=",true]], "Low Stock"); }
    onOutOfStock()  { this._go("product.template", [["is_medicine","=",true]], "Out of Stock"); }

    onOpenOrder(orderId) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Sale Order",
            res_model: "sale.order",
            views: [[false, "form"]],
            res_id: orderId,
        });
    }

    onCreateBill() {
        this.actionService.doAction(
            "pharmacy_management.action_pharmacy_bill_wizard"
        );
    }

    onNewSale() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "New Sale Order",
            res_model: "sale.order",
            views: [[false, "form"]],
            target: "current",
        });
    }

    onNewInvoice() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "New Invoice",
            res_model: "account.move",
            views: [[false, "form"]],
            context: { default_move_type: "out_invoice" },
            target: "current",
        });
    }

    onProductList() {
        this.actionService.doAction(
            "pharmacy_management.action_pharmacy_product_list"
        );
    }
}

registry
    .category("actions")
    .add("pharmacy_management.pharmacy_dashboard", PharmacyDashboard);
