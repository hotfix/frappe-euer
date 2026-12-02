import frappe
from frappe import _
from frappe.utils import add_months, escape_html, flt, formatdate, get_last_day, getdate

from euer.euer.report.vat_annual_return.vat_annual_return import warnings
from euer.report_utils import intro_html, resolve_period
from euer.ust import build_ust, soll_default, ustva_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	soll = filters.basis == "Soll" if filters.basis else soll_default()
	res = build_ust(company, from_date, to_date, soll=soll)
	last = is_last_period(from_date, to_date)
	valid = is_ustva_period(from_date, to_date)
	sv = flt(filters.sondervorauszahlung)
	rows = [
		{**r, "currency": currency, "accounts": tax_accounts_of(r, res, soll)}
		for r in ustva_rows(res, sv, last_period=last, valid_period=valid)
	]
	message = get_message(res, soll, currency, from_date, to_date, last, sv, valid)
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


def is_last_period(from_date, to_date) -> bool:
	"""The period is the calendar month December. The Sondervorauszahlung exists only for monthly filers
	with Dauerfristverlaengerung; a quarter never deducts it. The UStVA year is the calendar year
	(§ 18 UStG), whatever the fiscal year of the company."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	return (from_date.month, from_date.day, to_date.month, to_date.day) == (12, 1, 12, 31) and (
		from_date.year == to_date.year
	)


def is_ustva_period(from_date, to_date) -> bool:
	"""One calendar month or one calendar quarter."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	if from_date.day != 1 or to_date != getdate(get_last_day(to_date)):
		return False
	if to_date == getdate(get_last_day(from_date)):
		return True
	return from_date.month in (1, 4, 7, 10) and to_date == getdate(get_last_day(add_months(from_date, 2)))


def get_message(res, soll, currency, from_date, to_date, last, sv, valid=True) -> str:
	basis = _("Soll (invoice date)") if soll else _("Ist (payment date)")
	notes = [
		_("Basis: {0}").format(basis),
		_("Period: {0} to {1}").format(formatdate(from_date), formatdate(to_date)),
		_(
			"ELSTER takes the tax bases of Kz 41 to 89 in full euros (cents are cut off) and computes "
			"the tax of Kz 81 and 86 itself; small cent differences to the tax shown here are normal."
		),
	]
	if sv and last and valid:
		notes.append(_("Enter the Sondervorauszahlung in ELSTER as a positive amount in Kz 39."))
	if sv and not last:
		notes.append(
			_(
				"Kz 39 (Sondervorauszahlung) is only deducted in the December return of monthly filers; "
				"the value is ignored for this period."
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
	if not valid:
		warning = _(
			"A VAT advance return covers one calendar month or quarter. For this period Kz 39 and "
			"Kz 83 are not shown; choose a month or quarter."
		)
		html += f"<p><b>{escape_html(warning)}</b></p>"
	items = warnings(res, currency)
	if items:
		title = escape_html(_("Notes ({0})").format(len(items)))
		html += f"<div><b>{title}</b><ul>{''.join(f'<li>{i}</li>' for i in items)}</ul></div>"
	return html


def get_summary(rows, res, currency):
	final = next(r["tax"] for r in rows if r["kennzahl"] == "83") or 0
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
