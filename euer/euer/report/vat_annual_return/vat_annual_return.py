import frappe
from frappe import _
from frappe.utils import escape_html, flt, getdate

from euer.report_data import build_euer
from euer.report_utils import alert_html, details_html, intro_html, money, resolve_period, warning_items
from euer.ust import build_ust, form_rows, soll_default


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	soll = filters.basis == "Soll" if filters.basis else soll_default()
	res = build_ust(company, from_date, to_date, soll=soll, prepayment_soll=flt(filters.prepayment_soll))
	rows = [
		{**r, "currency": currency, "accounts": tax_accounts_of(r, res, soll), **bookings_of(r, soll)}
		for r in form_rows(res)
	]
	valid = is_whole_year(from_date, to_date)
	if not valid:
		# not an annual return: no result row, as in the advance return
		for r in rows:
			if r["kennzahl"] == "820":
				r["tax"] = None
	payments = payment_items(company, from_date, to_date, currency, soll)
	message = get_message(res, soll, currency, valid, payments)
	return get_columns(), rows, message, None, get_summary(rows, res, currency, valid, len(payments)), True


# Output VAT on sales under Ist has no tax account to show: the bookings behind it are the payments
# of EÜR line 15 (taxable income) and 17 (received VAT).
SALES_KENNZAHLEN = ("177", "275")
BASE_LINE = "15-112"
TAX_LINE = "17-140"


def bookings_of(row, soll, kennzahlen=SALES_KENNZAHLEN) -> dict:
	"""EÜR lines whose bookings stand behind the base and the tax of a sales row (Ist only)."""
	if soll or row["kennzahl"] not in kennzahlen:
		return {}
	return {"base_line": BASE_LINE, "tax_line": TAX_LINE}


def is_whole_year(from_date, to_date) -> bool:
	"""One calendar year, 1 January to 31 December."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	return (from_date.month, from_date.day, to_date.month, to_date.day) == (1, 1, 12, 31) and (
		from_date.year == to_date.year
	)


def payment_items(company, from_date, to_date, currency, soll) -> list[str]:
	"""Customer payments without invoice: under Ist they are missing in Kz 81 / 86. Payments to
	suppliers and payments of purchase invoices do not touch the output VAT and are left out (the
	EÜR report lists them)."""
	if soll:
		return []
	data = build_euer(company, from_date, to_date)
	found = [
		w
		for w in data["warnings"]
		if (w.get("kind") == "unallocated" and (w.get("amount") or 0) > 0)
		or (w.get("kind") == "opening_invoice_payment" and w.get("against_doctype") == "Sales Invoice")
	]
	return [i.removeprefix("<li>").removesuffix("</li>") for i in warning_items(found, currency)]


# Kennzahl -> tax kinds, for the link from a tax amount to the General Ledger of its tax accounts
KZ_KINDS = {
	"177": ("USt 19",),
	"275": ("USt 7",),
	"781": ("EU-Erwerb USt 19",),
	"793": ("EU-Erwerb USt 7",),
	"846/847": ("13b USt",),
	"320": ("Vorsteuer 19", "Vorsteuer 7"),
	"761": ("EU-Erwerb Vorsteuer",),
	"762": ("EUSt",),
	"467": ("13b Vorsteuer",),
}


def tax_accounts_of(row, res, soll) -> list[str]:
	"""Tax accounts behind a row; none for output VAT on sales under Ist (cash basis, the GL by
	posting date would not match)."""
	kinds = KZ_KINDS.get(row["kennzahl"])
	if not kinds or (not soll and row["kennzahl"] in ("177", "275")):
		return []
	return sorted(a for a, k in res.tax_accounts.items() if k in kinds)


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


def get_message(res, soll, currency, valid=True, payments=()) -> str:
	basis = _("Soll (invoice date)") if soll else _("Ist (payment date)")
	details = [
		_(
			"Kennzahlen follow Vordruck USt 2 A 2024/2025; compare them with the WISO mask. The form "
			"takes base amounts in whole euros."
		),
	]
	if not soll:
		details.append(
			_(
				"Ist: only the VAT on own sales counts at payment date; input VAT, EU acquisition, § 13b "
				"and import VAT count at the invoice posting date (so input VAT can differ from EÜR line 57)."
			)
		)
		details.append(_("Ist: click Kz 177 / 275 to see the payments behind them (EÜR lines 15 and 17)."))
	html = ""
	if not valid:
		html += alert_html(
			_(
				"An annual return covers one calendar year. For this period the figures are not an annual "
				"return and the Kz 820 card is blank; choose a fiscal year."
			)
		)
	if payments:
		html += alert_html(
			_("Payments without invoice ({0}) are not counted in the VAT on sales:").format(len(payments)),
			list(payments),
		)
	html += intro_html(
		_(
			"Figures for the annual VAT return (USt-Jahreserklärung): transfer each Kennzahl to the "
			"form (WISO / ELSTER). Click a tax amount to see the postings behind it."
		)
	)
	html += intro_html(_("Basis: {0}").format(basis))
	html += details_html(_("Notes on the calculation"), details)
	items = warnings(res, currency)
	if items:
		title = escape_html(_("Notes ({0})").format(len(items)))
		html += f"<div><b>{title}</b><ul>{''.join(f'<li>{i}</li>' for i in items)}</ul></div>"
	return html


def get_summary(rows, res, currency, valid=True, payments=0):
	final = next(r["tax"] for r in rows if r["kennzahl"] == "820") or 0
	count = len(res.unclassified) + len(res.unknown_tax_accounts) + payments
	if valid:
		card = {
			"label": _("Kz 820 Final Payment / Refund (-)"),
			"value": final,
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Red" if final > 0 else "Green",
		}
	else:
		card = {
			"label": _("Kz 820 Final Payment / Refund (-)"),
			"value": "-",
			"datatype": "Data",
			"indicator": "Orange",
		}
	return [
		card,
		{
			"label": _("Notes", context="EUER"),
			"value": count,
			"datatype": "Int",
			"indicator": "Orange" if count else "Green",
		},
	]


def get_columns():
	return [
		{"fieldname": "kennzahl", "label": _("Kennzahl"), "fieldtype": "Data", "width": 100},
		{"fieldname": "form_line", "label": _("Line in Form"), "fieldtype": "Data", "width": 90},
		{"fieldname": "label", "label": _("Description"), "fieldtype": "Data", "width": 620},
		{
			"fieldname": "base",
			"label": _("Tax Base"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 160,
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
