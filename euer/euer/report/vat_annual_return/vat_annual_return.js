// Period filters: public/js/euer_filters.js (shared by all EÜR reports).
frappe.query_reports["VAT Annual Return"] = {
	filters: euer.period_filters().concat([
		{
			fieldname: "basis",
			label: __("Basis", null, "EUER VAT"),
			fieldtype: "Select",
			description: __("Ist: VAT on sales when paid. Soll: by invoice date.", null, "EUER"),
			options: [
				{ value: "", label: __("Default (EUER Settings)") },
				{ value: "Ist", label: __("Ist (payment date)") },
				{ value: "Soll", label: __("Soll (invoice date)") },
			],
		},
		{
			fieldname: "prepayment_soll",
			label: __("Vorauszahlungssoll"),
			fieldtype: "Currency",
			default: 0,
			description: __("Advance payments assessed for the year (UStVA incl. Sondervorauszahlung)"),
		},
	]),
	onload: euer.onload,
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (column.fieldname === "tax" && data.accounts && data.accounts.length && data.tax) {
			const filters = frappe.query_report.get_filter_values();
			value = euer.link(
				value,
				"General Ledger",
				{
					company: filters.company,
					from_date: filters.from_date,
					to_date: filters.to_date,
					account: JSON.stringify(data.accounts),
					categorize_by: "Categorize by Voucher (Consolidated)",
				},
				__("Show postings on the tax accounts", null, "EUER")
			);
		}
		if (column.fieldname === "label" && data.level) {
			value = `<span style="padding-left: ${data.level * 1.5}em">${value}</span>`;
		}
		if (data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
