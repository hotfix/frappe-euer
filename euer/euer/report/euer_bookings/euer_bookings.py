import frappe
from frappe import _
from frappe.utils import flt

from euer.report_data import build_euer
from euer.report_utils import intro_html, resolve_period, warning_html


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	data = build_euer(company, from_date, to_date)
	rows = []
	for line in data["lines"]:
		if filters.euer_line and line["name"] != filters.euer_line:
			continue
		for d in line["details"]:
			rows.append(
				{
					"posting_date": d["posting_date"],
					"line_no": line["line_no"],
					"kennziffer": line["kennziffer"],
					"voucher_type": d["voucher_type"],
					"voucher_no": d["voucher_no"],
					"against_doctype": d.get("against_doctype"),
					"against_name": d.get("against_name"),
					"account": d["account"],
					"amount": d["amount"],
					"currency": currency,
				}
			)
	rows.sort(key=lambda r: (r["posting_date"], r["voucher_no"], r["account"]))
	message = intro_html(
		_(
			"Bookings behind the amounts of the EÜR report (cash basis): each payment with the invoice "
			"it settles and the account. With an EÜR line chosen, the total must match the amount of "
			"that line."
		)
	)
	if not filters.euer_line:
		message += warning_html(data["warnings"], currency)
	summary = [{"label": _("Bookings", context="EUER"), "value": len(rows), "datatype": "Int"}]
	if filters.euer_line:
		summary.insert(
			0,
			{
				"label": _("Total"),
				"value": flt(sum(r["amount"] for r in rows), 2),
				"datatype": "Currency",
				"currency": currency,
			},
		)
	else:
		# income, expenses and VAT lines of all EÜR lines would add up to a meaningless number
		summary.insert(0, {"label": _("Total"), "value": _("Choose an EÜR line"), "datatype": "Data"})
	return get_columns(), rows, message, None, summary, True


def get_columns():
	return [
		{"fieldname": "posting_date", "label": _("Posting Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "line_no", "label": _("Form Line"), "fieldtype": "Data", "width": 70},
		{"fieldname": "kennziffer", "label": _("Kennziffer"), "fieldtype": "Data", "width": 90},
		{"fieldname": "voucher_type", "label": _("Voucher Type"), "fieldtype": "Data", "width": 120},
		{
			"fieldname": "voucher_no",
			"label": _("Voucher No"),
			"fieldtype": "Dynamic Link",
			"options": "voucher_type",
			"width": 200,
		},
		{"fieldname": "against_doctype", "label": _("Invoice Type"), "fieldtype": "Data", "hidden": 1},
		{
			"fieldname": "against_name",
			"label": _("Invoice"),
			"fieldtype": "Dynamic Link",
			"options": "against_doctype",
			"width": 200,
		},
		{
			"fieldname": "account",
			"label": _("Account"),
			"fieldtype": "Link",
			"options": "Account",
			"width": 280,
		},
		{
			"fieldname": "amount",
			"label": _("Amount"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 120,
		},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
