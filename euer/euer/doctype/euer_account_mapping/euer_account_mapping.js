frappe.ui.form.on("EUER Account Mapping", {
	setup(frm) {
		frm.set_query("account", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
	},
	company(frm) {
		frm.set_value("account", null);
	},
});
