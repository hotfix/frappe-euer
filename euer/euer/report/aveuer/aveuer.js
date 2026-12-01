// Period filters: public/js/euer_filters.js (shared by all EÜR reports).
frappe.query_reports["AVEUER"] = {
	filters: euer.period_filters({ with_period: false }).concat([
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
		// labels are plain text (asset names): escape here, so exports keep the raw name
		if (column.fieldname === "label" && typeof value === "string") value = frappe.utils.escape_html(value);
		value = default_formatter(value, row, column, data);
		if (data && data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
