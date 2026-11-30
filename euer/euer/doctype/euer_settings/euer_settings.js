frappe.ui.form.on("EUER Settings", {
	setup(frm) {
		frm.set_query("account", "tax_accounts", () => ({ filters: { is_group: 0 } }));
		frm.set_query("account", "income_classes", () => ({
			filters: { is_group: 0, root_type: "Income" },
		}));
	},
});
