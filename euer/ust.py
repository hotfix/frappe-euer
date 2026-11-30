"""Figures for the annual VAT return (USt-Jahreserklärung).

Tax amounts come from the tax accounts listed in EUER Settings (account -> kind). Basis:

* Ist (default): the rows of the cash-basis engine, i.e. invoice tax lines pro rata at the payment
  date, plus own lines of payments/JEs (Skonto, payments to the tax office).
* Soll: GL entries by posting date.

Base amounts (Bemessungsgrundlage) are derived per voucher and settled invoice: the P&L lines of
that group are the net amount. Income lines go to the output-tax kinds of the group (USt 19 / 7),
expense lines to the input kinds (EU acquisition, § 13b, Vorsteuer). With one kind in the group it
gets the whole net amount; with several the net amount is split in proportion to tax / rate. Income
without any output tax in the group is reported as tax-free. Limits: an invoice mixing taxed and
tax-free lines puts its tax-free part into the taxed base; tax-free sales are not split into
intra-EU deliveries and other tax-free sales.
"""

from dataclasses import dataclass, field

import frappe
from frappe.utils import flt, getdate

from euer.engine import get_cash_amounts

RATES = {
	"USt 19": 0.19,
	"USt 7": 0.07,
	"Vorsteuer 19": 0.19,
	"Vorsteuer 7": 0.07,
	"EU-Erwerb USt 19": 0.19,
	"EU-Erwerb USt 7": 0.07,
	"13b USt": 0.19,
}
OUTPUT_KINDS = ("USt 19", "USt 7", "EU-Erwerb USt 19", "EU-Erwerb USt 7", "13b USt")
INPUT_KINDS = ("Vorsteuer 19", "Vorsteuer 7", "EU-Erwerb Vorsteuer", "13b Vorsteuer")
PREPAYMENT = "USt-Vorauszahlung"
# the base of these kinds is income, of the others expense
SALES_KINDS = ("USt 19", "USt 7")
PURCHASE_BASE_KINDS = ("EU-Erwerb USt 19", "EU-Erwerb USt 7", "13b USt", "Vorsteuer 19", "Vorsteuer 7")
TAX_FREE = "steuerfrei"


@dataclass
class UStResult:
	base: dict = field(default_factory=dict)  # kind -> net amount
	tax: dict = field(default_factory=dict)  # kind -> tax (output positive as owed, input positive)
	prepaid: float = 0.0
	tax_accounts: dict = field(default_factory=dict)


def load_tax_accounts(company: str) -> dict[str, str]:
	return {
		row.account: row.kind
		for row in frappe.get_all(
			"EUER Tax Account",
			filters={"parenttype": "EUER Settings"},
			fields=["account", "kind"],
		)
		if frappe.get_cached_value("Account", row.account, "company") == company
	}


def soll_default() -> bool:
	return bool(frappe.db.get_single_value("EUER Settings", "soll_versteuerung"))


def build_ust(company: str, from_date, to_date, soll: bool = False, tax_accounts=None, mapping=None):
	tax_accounts = load_tax_accounts(company) if tax_accounts is None else tax_accounts
	if soll:
		rows = _soll_rows(company, from_date, to_date, tax_accounts)
	else:
		rows = get_cash_amounts(company, from_date, to_date, mapping).rows
	return _aggregate(rows, tax_accounts)


def _soll_rows(company, from_date, to_date, tax_accounts) -> list[dict]:
	return frappe.db.sql(
		"""select g.account, g.posting_date, g.voucher_type, g.voucher_no,
			sum(g.debit - g.credit) as debit_credit, null as against_name
		from `tabGL Entry` g join `tabAccount` a on a.name = g.account
		where g.company = %(company)s and g.is_cancelled = 0
			and g.posting_date between %(from)s and %(to)s
			and g.voucher_type != 'Period Closing Voucher'
			and (a.report_type = 'Profit and Loss' or g.account in %(tax)s)
		group by g.account, g.posting_date, g.voucher_type, g.voucher_no""",
		{
			"company": company,
			"from": getdate(from_date),
			"to": getdate(to_date),
			"tax": tuple(tax_accounts) or ("",),
		},
		as_dict=True,
	)


def _aggregate(rows, tax_accounts) -> UStResult:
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
		income = expense = 0.0
		for r in group:
			raw = flt(r["debit_credit"], 2)
			kind = tax_accounts.get(r["account"])
			if kind == PREPAYMENT:
				res.prepaid += raw
			elif kind in OUTPUT_KINDS:
				tax[kind] = tax.get(kind, 0) - raw  # credit = owed
			elif kind in INPUT_KINDS:
				tax[kind] = tax.get(kind, 0) + raw
			elif root.get(r["account"]) == "Income":
				income -= raw
			elif root.get(r["account"]) == "Expense":
				expense += raw
		for kind, value in tax.items():
			res.tax[kind] = res.tax.get(kind, 0) + value
		_split(res, income, [k for k in SALES_KINDS if tax.get(k)], tax, TAX_FREE)
		# EU acquisition / § 13b carry the base; plain Vorsteuer only when there is neither
		purchase = [k for k in PURCHASE_BASE_KINDS if tax.get(k) and k not in ("Vorsteuer 19", "Vorsteuer 7")]
		purchase = purchase or [k for k in ("Vorsteuer 19", "Vorsteuer 7") if tax.get(k)]
		_split(res, expense, purchase, tax, None)

	res.base = {k: flt(v, 2) for k, v in res.base.items()}
	res.tax = {k: flt(v, 2) for k, v in res.tax.items()}
	res.prepaid = flt(res.prepaid, 2)
	return res


def _split(res, net, kinds, tax, fallback):
	net = flt(net, 2)
	if not net:
		return
	if not kinds:
		if fallback:
			res.base[fallback] = res.base.get(fallback, 0) + net
		return
	estimates = {k: abs(tax[k] / RATES[k]) for k in kinds}
	total = sum(estimates.values())
	for k in kinds:
		share = net * estimates[k] / total if total else net / len(kinds)
		res.base[k] = res.base.get(k, 0) + share


def form_rows(res: UStResult) -> list[dict]:
	"""Rows of the report: (Kennzahl, label, base, tax, bold)."""
	b, t = res.base, res.tax

	def row(kz, label, base=None, tax=None, bold=False, indent=0):
		return {
			"kennzahl": kz,
			"label": label,
			"base": flt(base, 2) if base is not None else None,
			"tax": flt(tax, 2) if tax is not None else None,
			"bold": bold,
			"indent": indent,
		}

	output = sum(t.get(k, 0) for k in OUTPUT_KINDS)
	inputs = sum(t.get(k, 0) for k in INPUT_KINDS)
	payable = flt(output - inputs, 2)
	return [
		row("", "Steuerpflichtige Umsätze", bold=True),
		row("81", "Umsätze zum Steuersatz von 19 %", b.get("USt 19", 0), t.get("USt 19", 0), indent=1),
		row("86", "Umsätze zum Steuersatz von 7 %", b.get("USt 7", 0), t.get("USt 7", 0), indent=1),
		row(
			"41/43",
			"Steuerfreie Umsätze (ohne USt-Konto; innergem. Lieferungen und Ausfuhren nicht unterschieden)",
			b.get(TAX_FREE, 0),
			indent=1,
		),
		row("", "Innergemeinschaftliche Erwerbe", bold=True),
		row(
			"89",
			"Erwerbe zum Steuersatz von 19 %",
			b.get("EU-Erwerb USt 19", 0),
			t.get("EU-Erwerb USt 19", 0),
			indent=1,
		),
		row(
			"93",
			"Erwerbe zum Steuersatz von 7 %",
			b.get("EU-Erwerb USt 7", 0),
			t.get("EU-Erwerb USt 7", 0),
			indent=1,
		),
		row("", "Leistungsempfänger als Steuerschuldner (§ 13b UStG)", bold=True),
		row("46/47", "Leistungen nach § 13b UStG", b.get("13b USt", 0), t.get("13b USt", 0), indent=1),
		row("", "Umsatzsteuer gesamt", tax=output, bold=True),
		row("", "Abziehbare Vorsteuer", bold=True),
		row(
			"66",
			"Vorsteuer aus Rechnungen anderer Unternehmer",
			tax=t.get("Vorsteuer 19", 0) + t.get("Vorsteuer 7", 0),
			indent=1,
		),
		row(
			"61",
			"Vorsteuer aus innergemeinschaftlichem Erwerb",
			tax=t.get("EU-Erwerb Vorsteuer", 0),
			indent=1,
		),
		row("67", "Vorsteuer aus Leistungen nach § 13b UStG", tax=t.get("13b Vorsteuer", 0), indent=1),
		row("", "Vorsteuer gesamt", tax=inputs, bold=True),
		row("", "Umsatzsteuer-Zahllast (negativ: Erstattung)", tax=payable, bold=True),
		row("", "abzüglich geleistete Vorauszahlungen", tax=-res.prepaid, indent=1),
		row("", "Verbleibender Betrag (negativ: Erstattung)", tax=flt(payable - res.prepaid, 2), bold=True),
	]
