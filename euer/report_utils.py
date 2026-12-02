"""Shared filter handling and HTML helpers of the EÜR reports."""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import date_diff, escape_html, fmt_money, formatdate, getdate, nowdate

MAX_DAYS = 3 * 366  # longer ranges load too many GL rows at once


def resolve_period(filters) -> tuple[str, object, object]:
	"""company, from_date, to_date; from/to win over the fiscal year (only its dates are used)."""
	filters = frappe._dict(filters or {})
	company = filters.company or frappe.defaults.get_user_default("Company")
	if not company:
		frappe.throw(_("Please select a company"))
	if not frappe.db.exists("Company", company):
		frappe.throw(_("Company {0} does not exist.").format(frappe.bold(company)), title=_("Invalid Filter"))
	frappe.has_permission("Company", "read", company, throw=True)
	from_date, to_date = filters.from_date, filters.to_date
	if filters.fiscal_year:
		start, end = fiscal_year_dates(filters.fiscal_year, company)
		from_date, to_date = from_date or start, to_date or end
	if not from_date or not to_date:
		frappe.throw(_("Please set From Date and To Date or a Fiscal Year"))
	from_date, to_date = getdate(from_date), getdate(to_date)
	if from_date > to_date:
		frappe.throw(
			_("From Date {0} is after To Date {1}. Please swap the dates.").format(
				formatdate(from_date), formatdate(to_date)
			),
			title=_("Invalid Filter"),
		)
	if date_diff(to_date, from_date) > MAX_DAYS:
		frappe.throw(_("The period is longer than three years. Please choose a shorter period."))
	return company, from_date, to_date


def fiscal_year_dates(fiscal_year: str, company: str) -> tuple:
	"""Start and end of a fiscal year; it must exist and be open to the company."""
	vals = frappe.db.get_value("Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"])
	if not vals:
		frappe.throw(
			_("Fiscal Year {0} does not exist. Please choose one from the list.").format(
				frappe.bold(fiscal_year)
			),
			title=_("Invalid Filter"),
		)
	companies = frappe.get_all(
		"Fiscal Year Company", filters={"parent": fiscal_year, "parenttype": "Fiscal Year"}, pluck="company"
	)
	if companies and company not in companies:
		frappe.throw(
			_("Fiscal Year {0} does not belong to company {1}.").format(
				frappe.bold(fiscal_year), frappe.bold(company)
			),
			title=_("Invalid Filter"),
		)
	return vals


@frappe.whitelist()
def get_fiscal_years(company: str) -> dict:
	"""Fiscal years of a company for the report filter (newest first) and the default: the year of
	today when it has bookings, else the latest year with bookings, else the year of today."""
	if not frappe.db.exists("Company", company):
		frappe.throw(_("Company {0} does not exist.").format(frappe.bold(company)), title=_("Invalid Filter"))
	frappe.has_permission("Company", "read", company, throw=True)
	fy = frappe.qb.DocType("Fiscal Year")
	fyc = frappe.qb.DocType("Fiscal Year Company")
	own = frappe.qb.from_(fyc).select(fyc.parent).where(fyc.company == company)
	anyc = frappe.qb.from_(fyc).select(fyc.parent)
	years = (
		frappe.qb.from_(fy)
		.select(fy.name, fy.year_start_date.as_("from_date"), fy.year_end_date.as_("to_date"))
		.where((fy.disabled == 0) & (fy.name.isin(own) | fy.name.notin(anyc)))
		.orderby(fy.year_start_date, order=frappe.qb.desc)
		.run(as_dict=True)
	)
	today = getdate(nowdate())
	current = next((y.name for y in years if y.from_date <= today <= y.to_date), None)
	gl = frappe.qb.DocType("GL Entry")
	last = (
		frappe.qb.from_(gl)
		.select(gl.posting_date)
		.where((gl.company == company) & (gl.is_cancelled == 0) & (gl.posting_date <= today))
		.orderby(gl.posting_date, order=frappe.qb.desc)
		.limit(1)
		.run()
	)
	with_data = None
	if last:
		with_data = next((y.name for y in years if y.from_date <= last[0][0] <= y.to_date), None)
	# the latest booking up to today lies in the current year whenever that year has bookings
	default = with_data or current
	return {"years": [dict(y) for y in years], "default": default or (years[0].name if years else None)}


def money(value, currency) -> str:
	return escape_html(fmt_money(abs(value or 0), currency=currency))


DIRECTION = {True: "Eingang", False: "Ausgang"}


def doc_link(doctype: str | None, name: str | None) -> str:
	"""Escaped link to a document's form; plain escaped text without doctype."""
	label = escape_html(name or "")
	if not doctype or not name:
		return label
	slug = frappe.scrub(doctype).replace("_", "-")
	return f'<a href="/desk/{slug}/{quote(name)}">{label}</a>'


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
				doc_link(w.get("voucher_type"), w.get("voucher_no")),
				escape_html(w.get("party") or ""),
				_(DIRECTION[amount > 0]),
				money(amount, currency),
			)
		elif kind == "opening_invoice_payment":
			text = _("Payment {0} settles opening invoice {1} ({2}) and is not counted.").format(
				doc_link(w.get("voucher_type"), w.get("voucher_no")),
				doc_link(w.get("against_doctype"), w.get("invoice") or w.get("against_name")),
				money(w.get("amount"), currency),
			)
		elif kind == "skipped":
			text = _("Journal entry {0} without payment was not counted.").format(
				doc_link(w.get("voucher_type"), w.get("voucher_no"))
			)
		else:
			text = escape_html(str(w))
		items.append(f"<li>{text}</li>")
	return items


WARNINGS_COLLAPSE_FROM = 4  # longer lists are folded, the title with the count stays visible


def warning_html(warnings: list[dict], currency: str) -> str:
	if not warnings:
		return ""
	title = escape_html(_("Notes ({0})").format(len(warnings)))
	items = "".join(warning_items(warnings, currency))
	if len(warnings) >= WARNINGS_COLLAPSE_FROM:
		return (
			'<details class="euer-warnings" style="margin-bottom: var(--margin-md)">'
			f"<summary><b>{title}</b></summary><ul>{items}</ul></details>"
		)
	return (
		'<div class="euer-warnings" style="margin-bottom: var(--margin-md)">'
		f"<b>{title}</b><ul>{items}</ul></div>"
	)


def intro_html(text: str) -> str:
	"""Short explanation shown above a report table."""
	return f'<p class="text-muted euer-intro" style="margin-bottom: var(--margin-sm)">{escape_html(text)}</p>'


def only_values_on(filters) -> bool:
	"""The desk drops unchecked (falsy) filters, so a missing key means "off"."""
	return frappe._dict(filters or {}).get("only_values") in (1, "1", True, "true")


def alert_html(text: str, items: list[str] | None = None) -> str:
	"""Prominent orange box above a report table. `items` are already escaped list items."""
	body = f"<b>{escape_html(text)}</b>"
	if items:
		body += f"<ul style='margin-bottom: 0'>{''.join(f'<li>{i}</li>' for i in items)}</ul>"
	return f'<div class="alert alert-warning euer-alert" style="margin-bottom: var(--margin-md)">{body}</div>'


def details_html(summary: str, lines: list[str]) -> str:
	"""Folded explanation: `summary` stays visible, the escaped `lines` open on a click."""
	body = "<br>".join(escape_html(line) for line in lines)
	return (
		'<details class="text-muted euer-details" style="margin-bottom: var(--margin-md)">'
		f"<summary>{escape_html(summary)}</summary>{body}</details>"
	)
