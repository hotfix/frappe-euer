import frappe
from frappe import _
from frappe.utils import escape_html, flt, formatdate, getdate

from euer.euer.report.vat_annual_return.vat_annual_return import warnings
from euer.report_utils import intro_html, resolve_period
from euer.ust import build_ust, soll_default, ustva_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	soll = filters.basis == "Soll" if filters.basis else soll_default()
	res = build_ust(company, from_date, to_date, soll=soll)
	last = is_last_period(company, to_date)
	sv = flt(filters.sondervorauszahlung)
	rows = [
		{**r, "currency": currency, "accounts": tax_accounts_of(r, res, soll)}
		for r in ustva_rows(res, sv, last_period=last)
	]
	message = get_message(res, soll, currency, from_date, to_date, last, sv)
	return get_columns(), rows, message, None, get_summary(rows, res, currency), True


# UStVA Kennzahl -> tax kinds, for the link from a tax amount to the General Ledger of its tax accounts
KZ_KINDS = {
	"81": ("USt 19",),
	"86": ("USt 7",),
	"89": ("EU-Erwerb USt 19",),
	"93": ("EU-Erwerb USt 7",),
	"46/47": ("13b USt",),
	"66": ("Vorsteuer 19", "Vorsteuer 7"),
	"61": ("EU-Erwerb Vorsteuer",),
	"62": ("EUSt",),
	"67": ("13b Vorsteuer",),
}


def tax_accounts_of(row, res, soll) -> list[str]:
	"""Tax accounts behind a row; none for output VAT on sales under Ist (cash basis)."""
	kinds = KZ_KINDS.get(row["kennzahl"])
	if not kinds or (not soll and row["kennzahl"] in ("81", "86")):
		return []
	return sorted(a for a, k in res.tax_accounts.items() if k in kinds)


def fiscal_year_end(company, date):
	from erpnext.accounts.utils import get_fiscal_year

	try:
		fy = get_fiscal_year(date, company=company, verbose=0)
	except Exception:
		fy = None
	if fy:
		return getdate(fy[2])
	return getdate(f"{getdate(date).year}-12-31")


def is_last_period(company, to_date) -> bool:
	"""The period ends on the last day of the company's fiscal year (December / IV. quarter)."""
	return getdate(to_date) == fiscal_year_end(company, to_date)


def get_message(res, soll, currency, from_date, to_date, last, sv) -> str:
	basis = _("Soll (invoice date)") if soll else _("Ist (payment date)")
	notes = [
		_("Basis: {0}").format(basis),
		_("Period: {0} to {1}").format(formatdate(from_date), formatdate(to_date)),
		_(
			"ELSTER takes the tax bases of Kz 41 to 89 in full euros (cents are cut off) and computes "
			"the tax of Kz 81 and 86 itself; small cent differences to the tax shown here are normal."
		),
	]
	if sv and not last:
		notes.append(
			_(
				"Kz 39 (Sondervorauszahlung) is only deducted in the last advance return of the fiscal "
				"year (December or IV. quarter)."
			)
		)
	if not soll:
		notes.append(
			_(
				"Ist: only the VAT on own sales counts at payment date; input VAT, EU acquisition, § 13b "
				"and import VAT count at the invoice posting date."
			)
		)
	html = intro_html(
		_(
			"Figures for the VAT advance return (USt-Voranmeldung): transfer each Kennzahl to ELSTER / "
			"WISO. Click a tax amount to see the postings on its tax accounts."
		)
	)
	html += "<br>".join(escape_html(n) for n in notes)
	items = warnings(res, currency)
	if items:
		title = escape_html(_("Notes ({0})").format(len(items)))
		html += f"<div><b>{title}</b><ul>{''.join(f'<li>{i}</li>' for i in items)}</ul></div>"
	return html


def get_summary(rows, res, currency):
	final = next(r["tax"] for r in rows if r["kennzahl"] == "83")
	count = len(res.unclassified) + len(res.unknown_tax_accounts)
	return [
		{
			"label": _("Kz 83 Advance Payment / Surplus"),
			"value": final,
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Red" if final > 0 else "Green",
		},
		{
			"label": _("Notes", context="EUER"),
			"value": count,
			"datatype": "Int",
			"indicator": "Orange" if count else "Green",
		},
	]


def get_columns():
	return [
		{"fieldname": "kennzahl", "label": _("Kennzahl"), "fieldtype": "Data", "width": 80},
		{"fieldname": "label", "label": _("Description"), "fieldtype": "Data", "width": 520},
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
