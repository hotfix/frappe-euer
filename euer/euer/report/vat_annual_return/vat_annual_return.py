import frappe
from frappe import _
from frappe.utils import escape_html, flt

from euer.report_utils import money, resolve_period
from euer.ust import build_ust, form_rows, soll_default


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	soll = filters.basis == "Soll" if filters.basis else soll_default()
	res = build_ust(company, from_date, to_date, soll=soll, prepayment_soll=flt(filters.prepayment_soll))
	rows = [{**r, "currency": currency} for r in form_rows(res)]
	return get_columns(), rows, get_message(res, soll, currency), None, get_summary(rows, res, currency), True


def warnings(res, currency) -> list[str]:
	items = []
	for account, amount in sorted(res.unclassified.items()):
		items.append(
			_("Income account {0} has income without VAT ({1}): classify it in EUER Settings.").format(
				escape_html(account), money(amount, currency)
			)
		)
	for account, amount in sorted(res.unknown_tax_accounts.items()):
		items.append(
			_("Tax account {0} has bookings ({1}) but no tax kind in EUER Settings.").format(
				escape_html(account), money(amount, currency)
			)
		)
	if not res.tax_accounts:
		items.append(escape_html(_("No tax accounts for this company in EUER Settings.")))
	return items


def get_message(res, soll, currency) -> str:
	basis = _("Soll (invoice date)") if soll else _("Ist (payment date)")
	notes = [
		_("Basis: {0}").format(basis),
		_(
			"Kennzahlen follow Vordruck USt 2 A 2024/2025; compare them with the WISO mask. The form "
			"takes base amounts in whole euros."
		),
	]
	if not soll:
		notes.append(
			_(
				"Ist: only the VAT on own sales counts at payment date; input VAT, EU acquisition, § 13b "
				"and import VAT count at the invoice posting date (so input VAT can differ from EÜR line 57)."
			)
		)
	html = "<br>".join(escape_html(n) for n in notes)
	items = warnings(res, currency)
	if items:
		title = escape_html(_("Notes ({0})").format(len(items)))
		html += f"<div><b>{title}</b><ul>{''.join(f'<li>{i}</li>' for i in items)}</ul></div>"
	return html


def get_summary(rows, res, currency):
	final = next(r["tax"] for r in rows if r["kennzahl"] == "820")
	count = len(res.unclassified) + len(res.unknown_tax_accounts)
	return [
		{
			"label": _("Kz 820 Final Payment / Refund"),
			"value": final,
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Red" if final > 0 else "Green",
		},
		{"label": _("Notes"), "value": count, "datatype": "Int", "indicator": "Orange" if count else "Green"},
	]


def get_columns():
	return [
		{"fieldname": "kennzahl", "label": _("Kennzahl"), "fieldtype": "Data", "width": 80},
		{"fieldname": "form_line", "label": _("Form Line"), "fieldtype": "Data", "width": 60},
		{"fieldname": "label", "label": _("Description"), "fieldtype": "Data", "width": 460},
		{
			"fieldname": "base",
			"label": _("Tax Base"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 140,
		},
		{"fieldname": "tax", "label": _("Tax"), "fieldtype": "Currency", "options": "currency", "width": 140},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]
