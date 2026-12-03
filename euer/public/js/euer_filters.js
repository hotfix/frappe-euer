// Shared filters of the EÜR reports (EUER, EUER Bookings, VAT Annual Return, AVEUER).
// Loaded on every desk page via hooks.app_include_js.
//
// Fiscal year: a Select filled with the company's fiscal years (default: the current one, or the
// latest with bookings). Period: whole year, quarter or month inside the selected fiscal year.
// From/To are what the server uses; changing them by hand clears Period (and Fiscal Year when the
// dates leave it), so the filters never contradict each other.
frappe.provide("euer");

euer.MONTHS = [
	"January",
	"February",
	"March",
	"April",
	"May",
	"June",
	"July",
	"August",
	"September",
	"October",
	"November",
	"December",
];

euer.period_options = function () {
	const options = [
		{ value: "", label: __("Custom range", null, "EUER period") },
		{ value: "Year", label: __("Whole year", null, "EUER period") },
	];
	for (let q = 1; q <= 4; q++) {
		options.push({ value: `Q${q}`, label: __("Quarter {0}", [q], "EUER period") });
	}
	euer.MONTHS.forEach((m, i) => options.push({ value: String(i + 1).padStart(2, "0"), label: __(m) }));
	return options;
};

euer._fy = {}; // fiscal year name -> {from, to}, filled by load_fiscal_years

euer._iso = (d) =>
	`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

// [from, to] of a period inside a fiscal year (or calendar year when fy is unknown).
euer.period_range = function (period, fy_name, fallback_year) {
	const fy = euer._fy[fy_name];
	const start = fy ? frappe.datetime.str_to_obj(fy.from) : new Date(fallback_year, 0, 1);
	const end = fy ? frappe.datetime.str_to_obj(fy.to) : new Date(fallback_year, 11, 31);
	if (!period || period === "Year") return [euer._iso(start), euer._iso(end)];
	let first, months;
	if (period.startsWith("Q")) {
		// quarters count from the start of the fiscal year
		first = new Date(start.getFullYear(), start.getMonth() + (Number(period[1]) - 1) * 3, 1);
		months = 3;
	} else {
		// the calendar month inside the fiscal year
		const m = Number(period) - 1;
		const year = m >= start.getMonth() ? start.getFullYear() : start.getFullYear() + 1;
		first = new Date(year, m, 1);
		months = 1;
	}
	const last = new Date(first.getFullYear(), first.getMonth() + months, 0);
	return [euer._iso(first), euer._iso(last)];
};

euer.fy_of_date = function (date) {
	return Object.keys(euer._fy).find((n) => euer._fy[n].from <= date && date <= euer._fy[n].to);
};

euer._dates_changed = frappe.utils.debounce(function (report) {
	// runs once after From and To have both settled
	const from = report.get_filter_value("from_date");
	const to = report.get_filter_value("to_date");
	const fy = report.get_filter_value("fiscal_year", false);
	const period = report.get_filter_value("period", false);
	const values = {};
	if (fy && euer._fy[fy] && from && to) {
		const [pf, pt] = euer.period_range(period || "Year", fy);
		if (period && (pf !== from || pt !== to)) values.period = "";
		if (!period && (pf === from && pt === to) && report.get_filter("period", false)) values.period = "Year";
		if (from < euer._fy[fy].from || to > euer._fy[fy].to) values.fiscal_year = "";
	} else if (period && from && to) {
		values.period = "";
	}
	if (Object.keys(values).length) {
		// set silently: the values only describe From/To, they must not move them
		// and keep the last-seen state in step, so picking the old value again counts as a change
		for (const [k, v] of Object.entries(values)) {
			report.get_filter(k).set_input(v);
			euer._state[k] = v || "";
		}
	}
	report.refresh();
}, 300);

euer.period_filters = function ({ with_period = true } = {}) {
	const filters = [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
			on_change(report) {
				euer.load_fiscal_years(report, true).then(() => report.refresh());
			},
		},
		{
			fieldname: "fiscal_year",
			label: __("Fiscal Year"),
			fieldtype: "Select",
			options: [""],
			description: __("Sets From Date and To Date to the fiscal year.", null, "EUER"),
			on_change(report) {
				if (!euer._user_changed(report, "fiscal_year")) return;
				const fy = report.get_filter_value("fiscal_year");
				if (!fy || !euer._fy[fy]) return;
				const period = report.get_filter_value("period", false);
				euer.set_dates(report, euer.period_range(period || "Year", fy));
			},
		},
	];
	if (with_period) {
		filters.push({
			fieldname: "period",
			label: __("Period"),
			fieldtype: "Select",
			options: euer.period_options(),
			default: "Year",
			description: __("Whole year, quarter or month of the selected fiscal year.", null, "EUER"),
			on_change(report) {
				if (!euer._user_changed(report, "period")) return;
				const period = report.get_filter_value("period");
				if (!period) return;
				let fy = report.get_filter_value("fiscal_year");
				const from = report.get_filter_value("from_date") || frappe.datetime.get_today();
				if (!fy || !euer._fy[fy]) {
					fy = euer.fy_of_date(from);
					if (fy) report.get_filter("fiscal_year").set_input(fy);
				}
				euer.set_dates(report, euer.period_range(period, fy, Number(String(from).slice(0, 4))));
			},
		});
	}
	filters.push(
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.year_start(),
			on_change: (report) => euer._dates_changed(report),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.year_end(),
			on_change: (report) => euer._dates_changed(report),
		}
	);
	return filters;
};

// Dates passed in by the URL or a drill-down (read once per load, before any filter event).
euer._read_url_dates = function () {
	const params = new URLSearchParams(window.location.search);
	const route = frappe.route_options || {};
	const from = params.get("from_date") || route.from_date;
	const to = params.get("to_date") || route.to_date;
	return from && to ? [from, to] : null;
};

// Fiscal Year and Period change From/To only when the user changes them. Their change events during
// the load (default values, values set by load_fiscal_years) are ignored: until the load has finished
// no event counts, and afterwards only a value that differs from the last one seen does.
euer._state = { loaded: false, fiscal_year: null, period: null };

euer._user_changed = function (report, key) {
	const value = report.get_filter_value(key, false) || "";
	if (!euer._state.loaded || euer._state[key] === value) return false;
	euer._state[key] = value;
	return true;
};

euer.set_dates = function (report, [from, to]) {
	if (report.get_filter_value("from_date") === from && report.get_filter_value("to_date") === to) {
		report.refresh();
		return;
	}
	report.set_filter_value({ from_date: from, to_date: to });
};

// Fill the fiscal year select; keep the dates when they were passed in (drill-down, saved URL).
euer.load_fiscal_years = function (report, reset = false) {
	const company = report.get_filter_value("company");
	const field = report.get_filter("fiscal_year");
	if (!company || !field) return Promise.resolve();
	// dates from outside count only on the first load, not after a change of the company
	const url_dates = reset ? null : euer._url_dates;
	euer._state.loaded = false;
	return frappe
		.call({ method: "euer.report_utils.get_fiscal_years", args: { company } })
		.then(({ message }) => {
			euer._fy = {};
			(message.years || []).forEach((y) => (euer._fy[y.name] = { from: y.from_date, to: y.to_date }));
			const current = field.get_value();
			field.df.options = [""].concat(Object.keys(euer._fy));
			field.set_options ? field.set_options() : field.refresh();
			if (url_dates) {
				report.get_filter("from_date").set_input(url_dates[0]);
				report.get_filter("to_date").set_input(url_dates[1]);
			}
			const from = report.get_filter_value("from_date");
			const to = report.get_filter_value("to_date");
			let fy;
			if (url_dates) fy = euer.fy_of_date(from);
			else if (!reset && current && euer._fy[current]) fy = current;
			else fy = message.default;
			field.set_input(fy || "");
			if (fy && euer._fy[fy] && !url_dates) {
				const period = report.get_filter_value("period", false);
				const [pf, pt] = euer.period_range(period || "Year", fy);
				report.get_filter("from_date").set_input(pf);
				report.get_filter("to_date").set_input(pt);
			} else if (fy && euer._fy[fy]) {
				// dates came from outside: show the matching period, or none
				const period = report.get_filter("period", false);
				if (period) {
					const match = euer
						.period_options()
						.map((o) => o.value)
						.find((p) => {
							if (!p) return false;
							const [pf, pt] = euer.period_range(p, fy);
							return pf === from && pt === to;
						});
					period.set_input(match || "");
				}
			}
			euer._state = {
				loaded: true,
				fiscal_year: field.get_value() || "",
				period: report.get_filter_value("period", false) || "",
			};
		});
};

euer.onload = function (report) {
	euer._url_dates = euer._read_url_dates();
	return euer.load_fiscal_years(report);
};

// Link an amount cell to another report, with a tooltip.
euer.link = function (value, route, params, title) {
	const query = new URLSearchParams(params);
	return `<a href="/desk/query-report/${encodeURIComponent(route)}?${query}" title="${frappe.utils.escape_html(
		title
	)}">${value}</a>`;
};

// Cell of the VAT reports: a tax amount links to the General Ledger of its tax accounts, an output-VAT
// row under Ist to the bookings of the EÜR lines behind it.
euer.vat_cell = function (value, column, data) {
	const filters = frappe.query_report.get_filter_values();
	if (column.fieldname === "tax" && data.accounts && data.accounts.length && data.tax) {
		return euer.link(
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
	const line = column.fieldname === "tax" ? data.tax_line : column.fieldname === "base" ? data.base_line : null;
	if (line && data[column.fieldname]) {
		return euer.link(
			value,
			"EUER Bookings",
			{
				company: filters.company,
				from_date: filters.from_date,
				to_date: filters.to_date,
				euer_line: line,
			},
			__("Show the payments behind this amount", null, "EUER")
		);
	}
	return value;
};
