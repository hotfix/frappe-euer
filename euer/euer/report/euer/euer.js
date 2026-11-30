// Period presets: year, quarters, months of the year of "From Date" (or the fiscal year).
function euer_period_filters() {
	const periods = ["", "Year", "Q1", "Q2", "Q3", "Q4"].concat(
		Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"))
	);
	return [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "fiscal_year",
			label: __("Fiscal Year"),
			fieldtype: "Link",
			options: "Fiscal Year",
			on_change(report) {
				const fy = report.get_filter_value("fiscal_year");
				if (!fy) return;
				frappe.db
					.get_value("Fiscal Year", fy, ["year_start_date", "year_end_date"])
					.then(({ message }) => {
						if (!message) return;
						report.set_filter_value({
							from_date: message.year_start_date,
							to_date: message.year_end_date,
						});
					});
			},
		},
		{
			fieldname: "period",
			label: __("Period"),
			fieldtype: "Select",
			options: periods.map((p) => ({ value: p, label: p === "Year" ? __("Year", null, "EUER period") : p })),
			on_change(report) {
				const p = report.get_filter_value("period");
				if (!p) return;
				const from = report.get_filter_value("from_date") || frappe.datetime.get_today();
				const year = Number(String(from).slice(0, 4));
				let m1 = 1,
					m2 = 12;
				if (p.startsWith("Q")) {
					m1 = (Number(p[1]) - 1) * 3 + 1;
					m2 = m1 + 2;
				} else if (p !== "Year") {
					m1 = m2 = Number(p);
				}
				const pad = (n) => String(n).padStart(2, "0");
				const last = new Date(year, m2, 0).getDate();
				report.set_filter_value({
					from_date: `${year}-${pad(m1)}-01`,
					to_date: `${year}-${pad(m2)}-${pad(last)}`,
				});
			},
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.year_start(),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.year_end(),
		},
	];
}

frappe.query_reports["EUER"] = {
	filters: euer_period_filters().concat([
		{
			fieldname: "only_values",
			label: __("Only Lines with Values"),
			fieldtype: "Check",
			default: 1,
		},
	]),
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;
		if (column.fieldname === "amount" && data.drill && data.amount) {
			const filters = frappe.query_report.get_filter_values();
			const params = new URLSearchParams({
				company: filters.company,
				from_date: filters.from_date,
				to_date: filters.to_date,
				euer_line: data.euer_line,
			});
			value = `<a href="/desk/query-report/EUER%20Bookings?${params}">${value}</a>`;
		}
		if (data.bold) value = `<b>${value}</b>`;
		return value;
	},
};
