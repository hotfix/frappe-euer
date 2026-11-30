import frappe
from frappe import _
from frappe.utils import escape_html

from euer.report_utils import resolve_period
from euer.ust import build_ust, form_rows, soll_default


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	soll = filters.basis == "Soll" if filters.basis else soll_default()
	res = build_ust(company, from_date, to_date, soll=soll)
	rows = [{**r, "currency": currency} for r in form_rows(res)]
	basis = _("Soll (invoice date)") if soll else _("Ist (payment date)")
	notes = [_("Basis: {0}").format(basis)]
	if not res.tax_accounts:
		notes.append(_("No tax accounts for this company in EUER Settings."))
	notes.append(
		_(
			"Kennzahlen as in the VAT return forms; check them against the current form before filing. "
			"Base amounts are derived from the income and expense lines of each settled invoice."
		)
	)
	message = "<br>".join(escape_html(n) for n in notes)
	payable = rows[-1]["tax"]
	summary = [
		{
			"label": _("Remaining Amount"),
			"value": payable,
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Red" if payable > 0 else "Green",
		}
	]
	return get_columns(), rows, message, None, summary, True


def get_columns():
	return [
		{"fieldname": "kennzahl", "label": _("Kennzahl"), "fieldtype": "Data", "width": 80},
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
