import frappe
from frappe import _
from frappe.utils import flt

from euer.report_data import build_euer
from euer.report_utils import intro_html, only_values_on, resolve_period, warning_html

# Sum lines; 77 (Betriebsausgaben in the profit calculation) is shown as "abzüglich", i.e. negative.
NEGATIVE_LINES = ("77",)


def intro():
	return _(
		"Anlage EÜR on a cash basis: income and expenses count when they are paid, assigned to the form "
		"lines via EUER Account Mapping. Transfer the amounts to the lines of the Anlage EÜR (e.g. in "
		"WISO or ELSTER). Click an amount to see its bookings. Payments not allocated to an invoice are "
		"not counted (see notes)."
	)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	data = build_euer(company, from_date, to_date)
	only_values = only_values_on(filters)
	rows = get_rows(data["lines"], only_values, currency)
	by_no = {line["line_no"]: line["amount"] for line in data["lines"]}
	summary = [
		{
			"label": _("Operating Income"),
			"value": by_no.get("23", 0),
			"datatype": "Currency",
			"currency": currency,
		},
		{
			"label": _("Operating Expenses"),
			"value": by_no.get("75", 0),
			"datatype": "Currency",
			"currency": currency,
		},
		{
			"label": _("Profit / Loss"),
			"value": by_no.get("97", 0),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Green" if flt(by_no.get("97")) >= 0 else "Red",
		},
		{
			"label": _("Notes", context="EUER"),
			"value": len(data["warnings"]),
			"datatype": "Int",
			"indicator": "Orange" if data["warnings"] else "Green",
		},
	]
	message = intro_html(intro()) + warning_html(data["warnings"], currency)
	return get_columns(currency), rows, message, None, summary, True


def get_columns(currency):
	return [
		{"fieldname": "line_no", "label": _("Form Line"), "fieldtype": "Data", "width": 70},
		{"fieldname": "label", "label": _("Description"), "fieldtype": "Data", "width": 700},
		{"fieldname": "kennziffer", "label": _("Kennziffer"), "fieldtype": "Data", "width": 90},
		{
			"fieldname": "amount",
			"label": _("Amount"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 140,
		},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def get_rows(lines, only_values=True, currency=None):
	"""Section header rows (bold, no amount), value lines, sum lines (bold). With only_values, value
	lines without an amount are left out; sum lines are always shown, a section header only when a
	line of its section is shown."""
	rows, section, pending_header = [], None, None
	# a header is triggered by a shown value line; sections made only of sum lines always show theirs
	with_values = {line["section"] for line in lines if line["line_type"] != "sum"}
	for line in lines:
		if line["section"] != section:
			section = line["section"]
			pending_header = {"label": section, "bold": 1, "is_header": 1, "currency": currency}
		is_sum = line["line_type"] == "sum"
		if only_values and not is_sum and not line["amount"]:
			continue
		if pending_header and (not is_sum or line["section"] not in with_values or not only_values):
			rows.append(pending_header)
			pending_header = None
		amount = line["amount"]
		if line["line_no"] in NEGATIVE_LINES:
			amount = -amount
		rows.append(
			{
				"line_no": line["line_no"],
				"label": line["label"],
				"kennziffer": line["kennziffer"],
				"amount": amount,
				"euer_line": line["name"],
				"bold": 1 if is_sum else 0,
				"drill": 0 if is_sum else 1,
				"currency": currency,
			}
		)
	return rows
