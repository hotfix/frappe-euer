// Period filters: public/js/euer_filters.js (shared by all EÜR reports). An annual return has no
// period presets: choose the fiscal year.
frappe.query_reports["VAT Annual Return"] = {
	filters: euer.period_filters({ with_period: false }).concat([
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
		value = euer.vat_cell(value, column, data);
		if (column.fieldname === "label" && data.level) {
			value = `<span style="padding-left: ${data.level * 1.5}em">${value}</span>`;
		}
		if (data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
