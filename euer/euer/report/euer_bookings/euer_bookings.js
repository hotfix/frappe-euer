// Period filters: public/js/euer_filters.js (shared by all EÜR reports).
frappe.query_reports["EUER Bookings"] = {
	filters: euer.period_filters().concat([
		{
			fieldname: "euer_line",
			label: __("EÜR Line"),
			fieldtype: "Link",
			options: "EUER Line",
			description: __("Empty: bookings of all lines.", null, "EUER"),
		},
	]),
	onload: euer.onload,
};
