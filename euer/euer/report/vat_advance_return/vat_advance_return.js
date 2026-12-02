// Period filters: public/js/euer_filters.js (shared by all EÜR reports); months and quarters
// come from its Period select. Unlike the other reports this one opens on the previous month.
frappe.provide("euer");

euer.ustva_default_period = function (report) {
	// keep dates passed in (drill-down, saved URL)
	if (new URLSearchParams(window.location.search).has("from_date")) return;
	const today = frappe.datetime.str_to_obj(frappe.datetime.get_today());
	const first = new Date(today.getFullYear(), today.getMonth() - 1, 1);
	const last = new Date(first.getFullYear(), first.getMonth() + 1, 0);
	const period = String(first.getMonth() + 1).padStart(2, "0");
	const fy = euer.fy_of_date(euer._iso(first));
	if (fy) report.get_filter("fiscal_year").set_input(fy);
	report.get_filter("period").set_input(period);
	report.get_filter("from_date").set_input(euer._iso(first));
	report.get_filter("to_date").set_input(euer._iso(last));
	report.refresh();
};
frappe.query_reports["VAT Advance Return"] = {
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
			fieldname: "sondervorauszahlung",
			label: __("Sondervorauszahlung (Kz 39)"),
			fieldtype: "Currency",
			default: 0,
			description: __("Deducted only in the December return of monthly filers (with Dauerfristverlängerung)"),
		},
	]),
	onload(report) {
		return euer.onload(report).then(() => euer.ustva_default_period(report));
	},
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
