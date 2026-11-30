"""Shared filter handling and HTML helpers of the EÜR reports."""

import frappe
from frappe import _
from frappe.utils import escape_html, fmt_money, getdate


def resolve_period(filters) -> tuple[str, object, object]:
	"""company, from_date, to_date; from/to win over the fiscal year."""
	filters = frappe._dict(filters or {})
	company = filters.company or frappe.defaults.get_user_default("Company")
	if not company:
		frappe.throw(_("Please select a company"))
	frappe.has_permission("Company", "read", company, throw=True)
	from_date, to_date = filters.from_date, filters.to_date
	if (not from_date or not to_date) and filters.fiscal_year:
		start, end = frappe.db.get_value(
			"Fiscal Year", filters.fiscal_year, ["year_start_date", "year_end_date"]
		)
		from_date, to_date = from_date or start, to_date or end
	if not from_date or not to_date:
		frappe.throw(_("Please set From Date and To Date or a Fiscal Year"))
	from_date, to_date = getdate(from_date), getdate(to_date)
	if from_date > to_date:
		frappe.throw(_("From Date must be before To Date"))
	return company, from_date, to_date


def money(value, currency) -> str:
	return escape_html(fmt_money(abs(value or 0), currency=currency))


DIRECTION = {True: "Eingang", False: "Ausgang"}


def warning_items(warnings: list[dict], currency: str) -> list[str]:
	"""One escaped HTML list item per warning."""
	items = []
	for w in warnings:
		kind = w.get("kind")
		if kind in ("unmapped", "unmapped_balance"):
			text = _("Account {0} has no EÜR line ({1}).").format(
				escape_html(w["account"]), money(w["amount"], currency)
			)
			if kind == "unmapped_balance":
				text += " " + _("Balance sheet account, usually without effect.")
		elif kind == "unallocated":
			amount = w.get("amount") or 0
			text = _("Payment {0} ({1}, {2} {3}) is not allocated to an invoice and not counted.").format(
				escape_html(w.get("voucher_no") or ""),
				escape_html(w.get("party") or ""),
				_(DIRECTION[amount > 0]),
				money(amount, currency),
			)
		elif kind == "opening_invoice_payment":
			text = _("Payment {0} settles opening invoice {1} ({2}) and is not counted.").format(
				escape_html(w.get("voucher_no") or ""),
				escape_html(w.get("invoice") or w.get("against_name") or ""),
				money(w.get("amount"), currency),
			)
		elif kind == "skipped":
			text = _("Journal entry {0} without payment was not counted.").format(
				escape_html(w.get("voucher_no") or "")
			)
		else:
			text = escape_html(str(w))
		items.append(f"<li>{text}</li>")
	return items


def warning_html(warnings: list[dict], currency: str) -> str:
	if not warnings:
		return ""
	title = escape_html(_("Notes ({0})").format(len(warnings)))
	return (
		'<div class="euer-warnings" style="margin-bottom: var(--margin-md)">'
		f"<b>{title}</b><ul>{''.join(warning_items(warnings, currency))}</ul></div>"
	)
