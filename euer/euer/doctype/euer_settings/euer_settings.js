frappe.ui.form.on("EUER Settings", {
	setup(frm) {
		frm.set_query("account", "tax_accounts", () => ({ filters: { is_group: 0 } }));
	},
});
