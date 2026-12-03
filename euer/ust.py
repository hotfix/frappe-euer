"""Figures for the annual VAT return (USt-Jahreserklärung, Vordruck USt 2 A 2024/2025).

Tax amounts come from the tax accounts listed in EUER Settings (account -> kind).

* Ist (§ 20 UStG): only the output tax on own sales (USt 19 / 7) and the income it belongs to are
  counted when the money comes in (rows of the cash-basis engine). Vorsteuer, EU acquisition, § 13b
  and import VAT arise with the invoice / posting and are always taken by GL posting date. EÜR line
  57 stays cash-based, so both reports can differ legitimately.
* Soll: everything by GL posting date.

Base amounts (Bemessungsgrundlage):

* Sales: per voucher and settled invoice, income on accounts classified in EUER Settings (tax-free /
  not taxable) goes to its class; the remaining income goes to the output-tax kind(s) of the group
  (one kind: all of it; several: split in proportion to tax / rate). Remaining income with no output
  tax in the group is unclassified and becomes a warning.
* EU acquisition and § 13b: tax / rate of the tax row itself (19 % / 7 %; § 13b assumes 19 %).
  Vorsteuer (Kz 320), EU-Vorsteuer, § 13b-Vorsteuer and EUSt have no base on the form.

The Vorauszahlungssoll (line 118) is an input: the assessed advance payments of the year, not the cash
on 1780. Bookings on USt-Vorauszahlung / USt-Abschlusszahlung accounts are information only.
"""

from dataclasses import dataclass, field

import frappe
from frappe.utils import flt, getdate

from euer.engine import get_cash_amounts

RATES = {
	"USt 19": 0.19,
	"USt 7": 0.07,
	"EU-Erwerb USt 19": 0.19,
	"EU-Erwerb USt 7": 0.07,
	"13b USt": 0.19,
}
SALES_KINDS = ("USt 19", "USt 7")
ACCRUAL_OUTPUT_KINDS = ("EU-Erwerb USt 19", "EU-Erwerb USt 7", "13b USt")
OUTPUT_KINDS = SALES_KINDS + ACCRUAL_OUTPUT_KINDS
INPUT_KINDS = ("Vorsteuer 19", "Vorsteuer 7", "EU-Erwerb Vorsteuer", "13b Vorsteuer", "EUSt")
INFO_KINDS = ("USt-Vorauszahlung", "USt-Abschlusszahlung")
ACCRUAL_KINDS = ACCRUAL_OUTPUT_KINDS + INPUT_KINDS + INFO_KINDS

# income classes (EUER Settings, table income_classes)
IGL = "steuerfreie innergem. Lieferung"
EXPORT = "steuerfreie Ausfuhrlieferung"
TAX_FREE_NO_INPUT = "steuerfrei ohne Vorsteuerabzug"
NOT_TAXABLE = "nicht steuerbar"
INCOME_CLASSES = (IGL, EXPORT, TAX_FREE_NO_INPUT, NOT_TAXABLE)
# account numbers that look like tax accounts in SKR03 (warning when they move without a kind)
TAX_NUMBER_RANGES = ((1570, 1589), (1770, 1799))


@dataclass
class UStResult:
	base: dict = field(default_factory=dict)  # kind / income class -> net amount
	tax: dict = field(default_factory=dict)  # kind -> tax (output positive as owed, input positive)
	info: dict = field(default_factory=dict)  # info kind -> booked amount (debit - credit)
	unclassified: dict = field(default_factory=dict)  # income account -> net without output tax
	unknown_tax_accounts: dict = field(default_factory=dict)  # account -> movement, no kind
	tax_accounts: dict = field(default_factory=dict)
	soll: bool = False
	prepayment_soll: float = 0.0


def _company_rows(doctype, company):
	return {
		row.account: row.kind
		for row in frappe.get_all(
			doctype, filters={"parenttype": "EUER Settings"}, fields=["account", "kind"]
		)
		if frappe.get_cached_value("Account", row.account, "company") == company
	}


def load_tax_accounts(company: str) -> dict[str, str]:
	return _company_rows("EUER Tax Account", company)


def load_income_classes(company: str) -> dict[str, str]:
	return _company_rows("EUER Income Tax Class", company)


def soll_default() -> bool:
	return bool(frappe.db.get_single_value("EUER Settings", "soll_versteuerung"))


def dauerfrist_enabled() -> bool:
	return bool(frappe.db.get_single_value("EUER Settings", "dauerfristverlaengerung"))


def special_prepayment_of(company: str, year: int) -> float:
	"""Sondervorauszahlung (Kz 39) stored in EUER Settings for a company and calendar year; 0 without
	Dauerfristverlaengerung or without an entry for the year."""
	if not dauerfrist_enabled():
		return 0.0
	rows = frappe.get_all(
		"EUER Special Prepayment",
		filters={
			"parent": "EUER Settings",
			"parenttype": "EUER Settings",
			"company": company,
			"year": int(year),
		},
		pluck="amount",
	)
	return flt(sum(rows), 2)


def build_ust(
	company: str,
	from_date,
	to_date,
	soll: bool = False,
	tax_accounts=None,
	mapping=None,
	income_classes=None,
	prepayment_soll: float = 0,
) -> UStResult:
	tax_accounts = load_tax_accounts(company) if tax_accounts is None else tax_accounts
	income_classes = load_income_classes(company) if income_classes is None else income_classes
	gl = _gl_rows(company, from_date, to_date)
	if soll:
		rows = gl
	else:
		accrual = [r for r in gl if tax_accounts.get(r["account"]) in ACCRUAL_KINDS]
		cash = [
			r
			for r in get_cash_amounts(company, from_date, to_date, mapping).rows
			if tax_accounts.get(r["account"]) not in ACCRUAL_KINDS
		]
		rows = cash + accrual
	res = _aggregate(rows, tax_accounts, income_classes)
	res.soll = soll
	res.prepayment_soll = flt(prepayment_soll, 2)
	res.unknown_tax_accounts = _unknown_tax_accounts(gl, tax_accounts)
	return res


def _gl_rows(company, from_date, to_date) -> list[dict]:
	return frappe.db.sql(
		"""select g.account, g.posting_date, g.voucher_type, g.voucher_no,
			sum(g.debit - g.credit) as debit_credit, null as against_name,
			a.account_number, a.account_type
		from `tabGL Entry` g join `tabAccount` a on a.name = g.account
		where g.company = %(company)s and g.is_cancelled = 0
			and g.posting_date between %(from)s and %(to)s
			and g.voucher_type != 'Period Closing Voucher'
		group by g.account, g.posting_date, g.voucher_type, g.voucher_no""",
		{"company": company, "from": getdate(from_date), "to": getdate(to_date)},
		as_dict=True,
	)


def _looks_like_tax(row) -> bool:
	if row.get("account_type") == "Tax":
		return True
	number = str(row.get("account_number") or "")
	return number.isdigit() and any(a <= int(number) <= b for a, b in TAX_NUMBER_RANGES)


def _unknown_tax_accounts(gl, tax_accounts) -> dict:
	out: dict[str, float] = {}
	for r in gl:
		if r["account"] not in tax_accounts and _looks_like_tax(r) and r["debit_credit"]:
			out[r["account"]] = flt(out.get(r["account"], 0) + r["debit_credit"], 2)
	return {k: v for k, v in out.items() if v}


def _add(d, k, v):
	d[k] = d.get(k, 0) + v


def _aggregate(rows, tax_accounts, income_classes) -> UStResult:
	accounts = {r["account"] for r in rows}
	root = dict(
		frappe.get_all(
			"Account",
			filters={"name": ("in", list(accounts) or [""]), "report_type": "Profit and Loss"},
			fields=["name", "root_type"],
			as_list=True,
		)
	)
	res = UStResult(tax_accounts=tax_accounts)
	groups: dict[tuple, list] = {}
	for r in rows:
		groups.setdefault((r["voucher_type"], r["voucher_no"], r.get("against_name")), []).append(r)

	for group in groups.values():
		tax: dict[str, float] = {}
		income: dict[str, float] = {}  # account -> net (credit - debit) of unclassified income
		for r in group:
			raw = flt(r["debit_credit"], 2)
			account = r["account"]
			kind = tax_accounts.get(account)
			if kind in INFO_KINDS:
				_add(res.info, kind, raw)
			elif kind in OUTPUT_KINDS:
				_add(tax, kind, -raw)  # credit = owed
			elif kind in INPUT_KINDS:
				_add(tax, kind, raw)
			elif income_classes.get(account) in INCOME_CLASSES:
				_add(res.base, income_classes[account], -raw)
			elif root.get(account) == "Income":
				_add(income, account, -raw)
		for kind, value in tax.items():
			_add(res.tax, kind, value)
			if kind in ACCRUAL_OUTPUT_KINDS:
				_add(res.base, kind, value / RATES[kind])
		sales = [k for k in SALES_KINDS if tax.get(k)]
		if sales:
			net = sum(income.values())
			estimates = {k: abs(tax[k] / RATES[k]) for k in sales}
			total = sum(estimates.values())
			for k in sales:
				_add(res.base, k, net * estimates[k] / total)
		else:
			for account, value in income.items():
				_add(res.unclassified, account, value)

	res.base = {k: flt(v, 2) for k, v in res.base.items()}
	res.tax = {k: flt(v, 2) for k, v in res.tax.items()}
	res.info = {k: flt(v, 2) for k, v in res.info.items()}
	res.unclassified = {k: flt(v, 2) for k, v in res.unclassified.items() if flt(v, 2)}
	return res


def _row(kz, label, base=None, tax=None, bold=False, indent=0, line=""):
	return {
		"kennzahl": kz,
		"form_line": line,
		"label": label,
		"base": flt(base, 2) if base is not None else None,
		"tax": flt(tax, 2) if tax is not None else None,
		"bold": bold,
		# not "indent": Frappe turns reports with an indent key into a collapsible tree ("Set Level")
		"level": indent,
	}


def form_rows(res: UStResult) -> list[dict]:
	"""Report rows with the Kennzahlen of USt 2 A (Vordruck 2024/2025)."""
	b, t, row = res.base, res.tax, _row
	output = flt(sum(t.get(k, 0) for k in OUTPUT_KINDS), 2)
	inputs = flt(sum(t.get(k, 0) for k in INPUT_KINDS), 2)
	remaining = flt(output - inputs, 2)
	unclassified = flt(sum(res.unclassified.values()), 2)
	basis = (
		"Besteuerung nach vereinbarten Entgelten (Soll): 1 eintragen"
		if res.soll
		else "Besteuerung nach vereinnahmten Entgelten (Ist): 2 eintragen"
	)
	rows = [
		row("133", basis, line="17"),
		row("", "Steuerpflichtige Lieferungen und sonstige Leistungen", bold=True),
		row("177", "zum Steuersatz von 19 %", b.get("USt 19", 0), t.get("USt 19", 0), indent=1, line="22"),
		row("275", "zum Steuersatz von 7 %", b.get("USt 7", 0), t.get("USt 7", 0), indent=1, line="25"),
		row("", "Steuerfreie und nicht steuerbare Umsätze", bold=True),
		row(
			"741",
			"Innergemeinschaftliche Lieferungen an Abnehmer mit USt-IdNr.",
			b.get(IGL, 0),
			indent=1,
			line="38",
		),
		row(
			"",
			"Ausfuhrlieferungen (§ 4 Nr. 1 Buchst. a UStG), Summe in Kz 237",
			b.get(EXPORT, 0),
			indent=1,
			line="41",
		),
		row(
			"",
			"Steuerfreie Umsätze ohne Vorsteuerabzug (Kennzahl je nach Befreiung, siehe Formular)",
			b.get(TAX_FREE_NO_INPUT, 0),
			indent=1,
		),
		row(
			"",
			"Nicht steuerbare Umsätze (z. B. OSS Kz 213, § 18b Kz 721; nur Information)",
			b.get(NOT_TAXABLE, 0),
			indent=1,
		),
	]
	if unclassified:
		rows.append(
			row("", "Nicht zugeordnete Erlöse ohne Umsatzsteuer (siehe Hinweise)", unclassified, indent=1)
		)
	rows += [
		row("", "Innergemeinschaftliche Erwerbe", bold=True),
		row(
			"781",
			"zum Steuersatz von 19 %",
			b.get("EU-Erwerb USt 19", 0),
			t.get("EU-Erwerb USt 19", 0),
			indent=1,
			line="51",
		),
		row(
			"793",
			"zum Steuersatz von 7 %",
			b.get("EU-Erwerb USt 7", 0),
			t.get("EU-Erwerb USt 7", 0),
			indent=1,
			line="52",
		),
		row("", "Leistungsempfänger als Steuerschuldner (§ 13b UStG)", bold=True),
		row(
			"846/847",
			"Sonstige Leistungen von im übrigen Gemeinschaftsgebiet ansässigen Unternehmern (§ 13b Abs. 1)",
			b.get("13b USt", 0),
			t.get("13b USt", 0),
			indent=1,
			line="65",
		),
		row("", "Umsatzsteuer", tax=output, bold=True),
		row("", "Abziehbare Vorsteuerbeträge", bold=True),
		row(
			"320",
			"Vorsteuer aus Rechnungen von anderen Unternehmern",
			tax=t.get("Vorsteuer 19", 0) + t.get("Vorsteuer 7", 0),
			indent=1,
			line="79",
		),
		row(
			"761",
			"Vorsteuer aus innergemeinschaftlichem Erwerb",
			tax=t.get("EU-Erwerb Vorsteuer", 0),
			indent=1,
			line="80",
		),
		row("762", "Entstandene Einfuhrumsatzsteuer", tax=t.get("EUSt", 0), indent=1, line="81"),
		row(
			"467",
			"Vorsteuer aus Leistungen im Sinne des § 13b UStG",
			tax=t.get("13b Vorsteuer", 0),
			indent=1,
			line="83",
		),
		row("", "Vorsteuerbeträge", tax=inputs, bold=True),
		row(
			"816",
			"Verbleibende Umsatzsteuer / verbleibender Überschuss (-)",
			tax=remaining,
			bold=True,
			line="117",
		),
		row("", "abzüglich Vorauszahlungssoll", tax=-res.prepayment_soll, indent=1, line="118"),
		row(
			"820",
			"Abschlusszahlung / Erstattung (-)",
			tax=flt(remaining - res.prepayment_soll, 2),
			bold=True,
			line="119",
		),
	]
	paid = res.info.get("USt-Vorauszahlung", 0)
	final = res.info.get("USt-Abschlusszahlung", 0)
	if paid or final:
		rows += [
			row("", "Information (nicht Teil der Erklärung)", bold=True),
			row(
				"",
				"Im Zeitraum gebuchte USt-Vorauszahlungen (zum Abgleich mit dem Vorauszahlungssoll)",
				tax=paid,
				indent=1,
			),
			row(
				"",
				"Im Zeitraum gebuchte USt-Abschlusszahlungen / Erstattungen "
				"(meist für Vorjahre, nicht Teil von Kz 820)",
				tax=final,
				indent=1,
			),
		]
	return rows


def ustva_rows(
	res: UStResult, sondervorauszahlung: float = 0, last_period: bool = False, valid_period: bool = True
) -> list[dict]:
	"""Report rows with the Kennzahlen of the USt-Voranmeldung (UStVA).

	Kz 39 (Sondervorauszahlung) is subtracted only in the December return of a monthly filer
	(last_period); in all other periods, quarters included, it is shown as 0. When the range is
	no UStVA period (one month or quarter), Kz 39 and Kz 83 stay empty.
	"""
	b, t, row = res.base, res.tax, _row
	output = flt(sum(t.get(k, 0) for k in OUTPUT_KINDS), 2)
	inputs = flt(sum(t.get(k, 0) for k in INPUT_KINDS), 2)
	remaining = flt(output - inputs, 2)
	sv = flt(sondervorauszahlung, 2) if last_period and valid_period else 0.0
	unclassified = flt(sum(res.unclassified.values()), 2)
	basis = (
		"Besteuerung nach vereinbarten Entgelten (Soll)"
		if res.soll
		else "Besteuerung nach vereinnahmten Entgelten (Ist)"
	)
	rows = [
		row("", basis, bold=True),
		row("", "Lieferungen und sonstige Leistungen", bold=True),
		row(
			"41",
			"Steuerfreie innergemeinschaftliche Lieferungen an Abnehmer mit USt-IdNr.",
			b.get(IGL, 0),
			indent=1,
		),
		row(
			"43",
			"Weitere steuerfreie Umsätze mit Vorsteuerabzug (z. B. Ausfuhrlieferungen)",
			b.get(EXPORT, 0),
			indent=1,
		),
		row("48", "Steuerfreie Umsätze ohne Vorsteuerabzug", b.get(TAX_FREE_NO_INPUT, 0), indent=1),
		row(
			"81",
			"Steuerpflichtige Umsätze zum Steuersatz von 19 %",
			b.get("USt 19", 0),
			t.get("USt 19", 0),
			indent=1,
		),
		row(
			"86",
			"Steuerpflichtige Umsätze zum Steuersatz von 7 %",
			b.get("USt 7", 0),
			t.get("USt 7", 0),
			indent=1,
		),
	]
	if unclassified:
		rows.append(
			row("", "Nicht zugeordnete Erlöse ohne Umsatzsteuer (siehe Hinweise)", unclassified, indent=1)
		)
	rows += [
		row("", "Innergemeinschaftliche Erwerbe", bold=True),
		row(
			"89",
			"Steuerpflichtige innergemeinschaftliche Erwerbe zum Steuersatz von 19 %",
			b.get("EU-Erwerb USt 19", 0),
			t.get("EU-Erwerb USt 19", 0),
			indent=1,
		),
		row(
			"93",
			"Steuerpflichtige innergemeinschaftliche Erwerbe zum Steuersatz von 7 %",
			b.get("EU-Erwerb USt 7", 0),
			t.get("EU-Erwerb USt 7", 0),
			indent=1,
		),
		row("", "Ergänzende Angaben zu Umsätzen", bold=True),
		row(
			"45",
			"Übrige nicht steuerbare Umsätze (Leistungsort nicht im Inland)",
			b.get(NOT_TAXABLE, 0),
			indent=1,
		),
		row("", "Leistungsempfänger als Steuerschuldner (§ 13b UStG)", bold=True),
		row(
			"46/47",
			"Sonstige Leistungen nach § 13b Abs. 1 UStG eines im übrigen Gemeinschaftsgebiet "
			"ansässigen Unternehmers",
			b.get("13b USt", 0),
			t.get("13b USt", 0),
			indent=1,
		),
		row("", "Umsatzsteuer", tax=output, bold=True),
		row("", "Abziehbare Vorsteuerbeträge", bold=True),
		row(
			"66",
			"Vorsteuerbeträge aus Rechnungen von anderen Unternehmern",
			tax=t.get("Vorsteuer 19", 0) + t.get("Vorsteuer 7", 0),
			indent=1,
		),
		row(
			"61",
			"Vorsteuerbeträge aus dem innergemeinschaftlichen Erwerb von Gegenständen",
			tax=t.get("EU-Erwerb Vorsteuer", 0),
			indent=1,
		),
		row("62", "Entstandene Einfuhrumsatzsteuer", tax=t.get("EUSt", 0), indent=1),
		row(
			"67",
			"Vorsteuerbeträge aus Leistungen im Sinne des § 13b UStG",
			tax=t.get("13b Vorsteuer", 0),
			indent=1,
		),
		row("", "Vorsteuerbeträge", tax=inputs, bold=True),
		row("", "Verbleibender Betrag", tax=remaining, bold=True),
		row(
			"39",
			"abzüglich Sondervorauszahlung (nur in der letzten Voranmeldung des Jahres)",
			tax=-sv if valid_period else None,
			indent=1,
		),
		row(
			"83",
			"Verbleibende Umsatzsteuer-Vorauszahlung / Überschuss (-)",
			tax=flt(remaining - sv, 2) if valid_period else None,
			bold=True,
		),
	]
	return rows
