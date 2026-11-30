"""Anlage EÜR figures from the cash-basis engine."""

import frappe
from frappe.utils import flt

from euer.engine import INCOME_SECTION, get_cash_amounts, load_mapping

EXPENSE_SECTIONS = (
	"Betriebsausgaben",
	"AfA",
	"Raumkosten",
	"Sonstige unbeschränkt abziehbare Betriebsausgaben",
	"Beschränkt abziehbare Betriebsausgaben",
	"Kfz",
)
# Line 58 (USt paid to the tax office) and 18 (USt refunded by the tax office) share accounts such as
# 1790: a net credit of a 58-mapped account within one voucher is a refund and goes to line 18.
PAID_TO_TAX_OFFICE = "58"
REFUND_FROM_TAX_OFFICE = "18"


def load_lines() -> list[dict]:
	return frappe.get_all(
		"EUER Line",
		fields=[
			"name",
			"line_no",
			"kennziffer",
			"label",
			"section",
			"sort",
			"line_type",
			"counts_in_total",
			"total_sign",
		],
		order_by="sort asc",
	)


def build_euer(
	company: str, from_date, to_date, mapping: dict | None = None, lines: list | None = None
) -> dict:
	mapping = load_mapping(company) if mapping is None else mapping
	lines = load_lines() if lines is None else lines
	by_no = {line["line_no"]: line for line in lines}
	result = get_cash_amounts(company, from_date, to_date, mapping)

	details: dict[str, list] = {line["name"]: [] for line in lines}
	unmapped: dict[str, float] = {}
	paid_line = by_no[PAID_TO_TAX_OFFICE]["name"]
	refund_line = by_no[REFUND_FROM_TAX_OFFICE]["name"]
	per_voucher_58: dict[tuple, list] = {}
	for row in result.rows:
		line = row["euer_line"]
		if line is None:
			unmapped[row["account"]] = flt(unmapped.get(row["account"], 0) + row["amount"], 2)
		elif line == paid_line:
			per_voucher_58.setdefault((row["voucher_type"], row["voucher_no"], row["account"]), []).append(
				row
			)
		elif line in details:
			details[line].append(row)
	for rows in per_voucher_58.values():
		net = sum(r["amount"] for r in rows)
		if net < 0:
			for r in rows:
				details[refund_line].append({**r, "euer_line": refund_line, "amount": -r["amount"]})
		else:
			details[paid_line].extend(rows)

	amounts = {name: flt(sum(r["amount"] for r in rows), 2) for name, rows in details.items()}

	def total(sections):
		return flt(
			sum(
				amounts[line["name"]] * (line["total_sign"] or 1)
				for line in lines
				if line["line_type"] == "value" and line["counts_in_total"] and line["section"] in sections
			),
			2,
		)

	income = total((INCOME_SECTION,))
	expenses = total(EXPENSE_SECTIONS)
	sums = {"23": income, "75": expenses, "76": income, "77": expenses, "97": flt(income - expenses, 2)}
	for no, value in sums.items():
		amounts[by_no[no]["name"]] = value

	out_lines = [
		{
			"name": line["name"],
			"line_no": line["line_no"],
			"kennziffer": line["kennziffer"],
			"label": line["label"],
			"section": line["section"],
			"line_type": line["line_type"],
			"amount": amounts[line["name"]],
			"details": details[line["name"]],
		}
		for line in sorted(lines, key=lambda x: x["sort"])
	]
	return {
		"lines": out_lines,
		"warnings": _warnings(company, unmapped, result),
		"unallocated": result.unallocated,
		"unmapped": unmapped,
		"skipped": result.skipped,
		"opening": result.opening,
	}


def _warnings(company, unmapped, result) -> list[dict]:
	warnings = []
	if unmapped:
		info = {
			a.name: a
			for a in frappe.get_all(
				"Account",
				filters={"name": ("in", list(unmapped))},
				fields=["name", "report_type", "account_type"],
			)
		}
		for account, amount in sorted(unmapped.items()):
			if not amount:
				continue
			acc = info.get(account) or frappe._dict()
			relevant = acc.report_type == "Profit and Loss" or acc.account_type == "Tax"
			warnings.append(
				{
					"kind": "unmapped" if relevant else "unmapped_balance",
					"account": account,
					"amount": amount,
				}
			)
	for row in result.unallocated:
		warnings.append({"kind": "unallocated", **row})
	for row in result.skipped:
		warnings.append({"kind": "skipped", **row})
	for row in result.opening:
		warnings.append(
			{
				"kind": "opening_invoice_payment",
				"message": "Zahlung auf Eröffnungsrechnung - nicht zugeordnet",
				**row,
			}
		)
	return warnings
