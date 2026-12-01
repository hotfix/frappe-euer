// Period filters: public/js/euer_filters.js (shared by all EÜR reports).
frappe.query_reports["EUER"] = {
	filters: euer.period_filters().concat([
		{
			fieldname: "only_values",
			label: __("Only Lines with Values"),
			fieldtype: "Check",
			default: 1,
			description: __("Off: show every line of the form, including empty ones.", null, "EUER"),
		},
	]),
	onload: euer.onload,
	formatter(value, row, column, data, default_formatter) {
		if (data && data.is_header && column.fieldname === "amount") return "";
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (column.fieldname === "amount" && data.drill && data.amount) {
			const filters = frappe.query_report.get_filter_values();
			const params = {
				company: filters.company,
				from_date: filters.from_date,
				to_date: filters.to_date,
				euer_line: data.euer_line,
			};
			if (filters.fiscal_year) params.fiscal_year = filters.fiscal_year;
			value = euer.link(value, "EUER Bookings", params, __("Show bookings", null, "EUER"));
		}
		if (data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
