"""Cash-basis engine: GL amounts per account, counted when money moves (§ 4 Abs. 3 EStG).

Rules (see the spec, section 3):

* A voucher "settles" an invoice when one of its party lines (GL Entry with a party) points to a
  Sales/Purchase Invoice via against_voucher and reduces that invoice's outstanding amount. Payment
  Entries, Journal Entries (bank or not, e.g. a Skonto JE) and credit notes (return against an
  invoice) settle this way; a POS / "is paid" invoice settles itself.
* Each settlement contributes the invoice's own non-party, non-bank GL lines pro rata
  `settled / invoice total`, dated at the settling voucher. Shares are computed from the cumulative
  settled amount (round(line * cum_k / total) - round(line * cum_k-1 / total)), so once the invoice is
  fully settled the shares add up to the invoice lines exactly, to the cent.
* The settling voucher's own lines (Payment Entry deductions, exchange differences, the 3700/1576
  lines of a Skonto JE, the lines of a credit note) count directly at its date. Bank/cash lines and
  party lines never count. This also covers Journal Entries that touch a bank account without a party
  (fees, payments to the tax office, private withdrawals).
* A Journal Entry without bank and without settlement counts only when all of its lines are mapped
  accounts (reclassification, expense paid privately via 1890); otherwise it is reported as skipped.
* Any GL line on an account mapped to an AfA line counts at its posting date, whatever the voucher
  (depreciation is not a cash movement). Such lines are left out of invoice shares.
* Party lines of bank vouchers that settle no invoice (advances, payments for invoices that do not
  exist in the system) are not counted and are returned in `unallocated`.

* Payments of opening invoices (is_opening) are not counted but returned in `opening`.
* Known simplifications: a write-off on an invoice settles at the invoice date (revenue share of the
  written-off part counts then; totals are right once settled). A credit note with
  update_outstanding_for_self = 0 against a partly paid invoice counts at its date. A non-bank JE
  moving amounts between mapped tax accounts (1576 -> 1780) shifts amounts between 57 and 58.

Amounts follow the mapped line's section: Betriebseinnahmen lines (and 107 Einlagen) are credit minus
debit, all other lines debit minus credit (Vorsteuer and payments to the tax office are expenses).
Unmapped accounts get debit minus credit and euer_line None.
"""

from dataclasses import dataclass, field

import frappe
from frappe.utils import flt, getdate

INVOICE_TYPES = ("Sales Invoice", "Purchase Invoice")
INCOME_SECTION = "Betriebseinnahmen"
# Lines outside Betriebseinnahmen whose natural side is credit: 107 Einlagen (credit on 1890).
CREDIT_LINE_NOS = ("107",)
NOT_SKIPPED = ("Period Closing Voucher", "Exchange Rate Revaluation")
AFA_SECTION = "AfA"


@dataclass
class CashResult:
	rows: list[dict] = field(default_factory=list)
	unallocated: list[dict] = field(default_factory=list)
	skipped: list[dict] = field(default_factory=list)
	opening: list[dict] = field(default_factory=list)


def load_mapping(company: str) -> dict[str, tuple[str, str]]:
	"""account -> (EUER Line name, section)."""
	rows = frappe.db.sql(
		"""select m.account, m.euer_line, l.section
		from `tabEUER Account Mapping` m join `tabEUER Line` l on l.name = m.euer_line
		where m.company = %s""",
		company,
	)
	return {account: (line, section) for account, line, section in rows}


def get_cash_amounts(company: str, from_date, to_date, mapping: dict | None = None) -> CashResult:
	from_date, to_date = getdate(from_date), getdate(to_date)
	mapping = load_mapping(company) if mapping is None else mapping
	return _Engine(company, from_date, to_date, mapping).run()


class _Engine:
	def __init__(self, company, from_date, to_date, mapping):
		self.company = company
		self.from_date = from_date
		self.to_date = to_date
		self.mapping = mapping
		self.bank_accounts = set(
			frappe.get_all(
				"Account",
				filters={"company": company, "account_type": ("in", ("Bank", "Cash"))},
				pluck="name",
			)
		)
		self.result = CashResult()

	# -- helpers ------------------------------------------------------------------------------
	def is_afa(self, account) -> bool:
		return account in self.mapping and self.mapping[account][1] == AFA_SECTION

	def emit(self, account, raw, gl, against_doctype=None, against_name=None):
		"""raw = debit - credit; converted to the line's sign convention."""
		raw = flt(raw, 2)
		if not raw:
			return
		line, section = self.mapping.get(account, (None, None))
		credit_side = section == INCOME_SECTION or (line or "").split("-")[0] in CREDIT_LINE_NOS
		amount = -raw if credit_side else raw
		self.result.rows.append(
			{
				"account": account,
				"euer_line": line,
				"amount": amount,
				"debit_credit": raw,
				"posting_date": gl.posting_date,
				"voucher_type": gl.voucher_type,
				"voucher_no": gl.voucher_no,
				"against_doctype": against_doctype,
				"against_name": against_name,
			}
		)

	def gl_rows(self, condition: str, values: dict) -> list:
		return frappe.db.sql(
			f"""select name, account, debit, credit, posting_date, creation, voucher_type, voucher_no,
				against_voucher_type, against_voucher, party_type, party
			from `tabGL Entry`
			where company = %(company)s and is_cancelled = 0 and {condition}
			order by posting_date, creation, name""",
			{"company": self.company, **values},
			as_dict=True,
		)

	# -- main ---------------------------------------------------------------------------------
	def run(self) -> CashResult:
		rows = self.gl_rows(
			"posting_date between %(from)s and %(to)s", {"from": self.from_date, "to": self.to_date}
		)
		by_voucher: dict[tuple, list] = {}
		for gl in rows:
			by_voucher.setdefault((gl.voucher_type, gl.voucher_no), []).append(gl)

		invoices = self.invoices = self.load_invoices(rows)
		# settlements in range: (gl, invoice) for party lines that reduce an invoice
		settling_vouchers = set()
		in_range_settlements = []
		for gl in rows:
			inv = self.settled_invoice(gl, invoices)
			if inv:
				in_range_settlements.append(gl)
				if gl.voucher_no != inv:
					settling_vouchers.add((gl.voucher_type, gl.voucher_no))

		# AfA lines count at posting date, whatever the voucher
		for gl in rows:
			if self.is_afa(gl.account):
				self.emit(gl.account, gl.debit - gl.credit, gl)

		for key, lines in by_voucher.items():
			self.own_lines(key, lines, key in settling_vouchers)

		self.invoice_shares(in_range_settlements, invoices)
		return self.result

	def load_invoices(self, rows) -> dict[str, frappe._dict]:
		names = {doctype: set() for doctype in INVOICE_TYPES}
		for gl in rows:
			if gl.party and gl.against_voucher_type in INVOICE_TYPES and gl.against_voucher:
				names[gl.against_voucher_type].add(gl.against_voucher)
			if gl.voucher_type in INVOICE_TYPES:
				names[gl.voucher_type].add(gl.voucher_no)
		invoices = {}
		for doctype, docs in names.items():
			if not docs:
				continue
			for d in frappe.get_all(
				doctype,
				filters={"name": ("in", list(docs)), "docstatus": 1, "company": self.company},
				fields=["name", "base_grand_total", "base_rounded_total", "is_return", "is_opening"],
			):
				d.doctype = doctype
				d.total = flt(d.base_rounded_total or d.base_grand_total, 2)
				# natural sign of the invoice's party line: receivable debit / payable credit
				d.n = 1 if doctype == "Sales Invoice" else -1
				invoices[d.name] = d
		return invoices

	def settled_amount(self, gl, inv) -> float:
		return -inv.n * flt(gl.debit - gl.credit, 2)

	def settled_invoice(self, gl, invoices) -> str | None:
		"""Invoice name if this GL line is a settlement of an invoice, else None."""
		if not gl.party or gl.against_voucher_type not in INVOICE_TYPES:
			return None
		inv = invoices.get(gl.against_voucher)
		if not inv or not inv.total:
			return None
		if gl.voucher_no == inv.name:
			# the invoice's own lines: only those reducing it (POS payment, write-off) settle
			s = self.settled_amount(gl, inv)
			return inv.name if s and (s > 0) == (inv.total > 0) else None
		return inv.name

	def own_lines(self, key, lines, settles: bool):
		voucher_type, voucher_no = key
		touches_bank = any(gl.account in self.bank_accounts for gl in lines)
		if voucher_type in INVOICE_TYPES and not settles:
			return  # counted through invoice shares
		counted = settles or (touches_bank and voucher_type in ("Payment Entry", "Journal Entry"))
		if not counted and voucher_type == "Journal Entry":
			counted = all(not gl.party and gl.account in self.mapping for gl in lines)
		if not counted:
			if voucher_type not in NOT_SKIPPED and any(
				gl.account in self.mapping and not self.is_afa(gl.account) for gl in lines
			):
				self.result.skipped.append(
					{
						"voucher_type": voucher_type,
						"voucher_no": voucher_no,
						"posting_date": lines[0].posting_date,
					}
				)
			return
		for gl in lines:
			if gl.account in self.bank_accounts or self.is_afa(gl.account):
				continue
			if gl.party:
				is_settlement = gl.against_voucher in self.invoices
				if not is_settlement and touches_bank:
					self.result.unallocated.append(
						{
							"voucher_type": voucher_type,
							"voucher_no": voucher_no,
							"posting_date": gl.posting_date,
							"party_type": gl.party_type,
							"party": gl.party,
							"account": gl.account,
							"amount": flt(gl.credit - gl.debit, 2),
						}
					)
				continue
			self.emit(gl.account, gl.debit - gl.credit, gl)

	def invoice_shares(self, in_range_settlements, invoices):
		names = sorted({gl.against_voucher for gl in in_range_settlements})
		if not names:
			return
		# all settlements up to to_date, for the cumulative amount
		history = self.gl_rows(
			"against_voucher in %(names)s and posting_date <= %(to)s and ifnull(party, '') != ''",
			{"names": names, "to": self.to_date},
		)
		inv_lines = self.gl_rows("voucher_no in %(names)s", {"names": names})
		lines_by_inv: dict[str, list] = {}
		for gl in inv_lines:
			if gl.party or gl.account in self.bank_accounts or self.is_afa(gl.account):
				continue
			if gl.voucher_type not in INVOICE_TYPES:
				continue
			lines_by_inv.setdefault(gl.voucher_no, []).append(gl)
		cum: dict[str, float] = {}
		for gl in history:
			inv_name = self.settled_invoice(gl, invoices)
			if not inv_name:
				continue
			inv = invoices[inv_name]
			s = self.settled_amount(gl, inv)
			before = cum.get(inv_name, 0.0)
			after = before + s
			cum[inv_name] = after
			if gl.posting_date < self.from_date:
				continue
			if inv.is_opening == "Yes":
				# opening invoices post on "Temporary Opening": the payment cannot be assigned to
				# EÜR lines, so it is reported instead of counted
				self.result.opening.append(
					{
						"voucher_type": gl.voucher_type,
						"voucher_no": gl.voucher_no,
						"posting_date": gl.posting_date,
						"party_type": gl.party_type,
						"party": gl.party,
						"against_doctype": inv.doctype,
						"against_name": inv.name,
						"amount": flt(s, 2),
					}
				)
				continue
			# cap at the invoice total: an overpayment is not income/expense of this invoice
			r_before = _ratio(before, inv.total)
			r_after = _ratio(after, inv.total)
			if r_after == r_before:
				continue
			for line in lines_by_inv.get(inv_name, []):
				value = flt(line.debit - line.credit, 2)
				share = flt(value * r_after, 2) - flt(value * r_before, 2)
				self.emit(line.account, share, gl, inv.doctype, inv.name)


def _ratio(amount: float, total: float) -> float:
	r = amount / total
	return min(max(r, 0.0), 1.0)
