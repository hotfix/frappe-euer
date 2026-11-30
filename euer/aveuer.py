"""Anlage AVEÜR (Anlageverzeichnis) from ERPNext assets.

Per asset and period [from, to]:

* Anschaffungs-/Herstellungskosten: Asset.total_asset_cost (net purchase amount plus additional cost).
* Acquisition date: Asset.purchase_date (or available_for_use_date). Zugang when it lies in the period.
* Depreciation: rows of the active Depreciation Schedule whose Journal Entry is submitted, by the
  posting date of that entry. A depreciation entry whose debit account is mapped to EÜR line 34
  (Sonderabschreibungen) counts as Sonder-AfA, all others as AfA.
* Buchwert Beginn: AK - Asset.opening_accumulated_depreciation - depreciation booked before the period
  (assets acquired before the period only).
* Abgang: Asset.disposal_date in the period (sale or scrap): book value before disposal, Buchwert Ende 0.
  Assets disposed before the period are left out.

Limits: only the depreciation schedule of one finance book per asset counts (the book of its default
finance book row, else its first row; a warning is shown when booked depreciation exists elsewhere);
an asset acquired in the period with opening_accumulated_depreciation counts with its full cost as Zugang;
Sonder-AfA needs a depreciation expense account mapped to EÜR line 34 (default 4850); reversal entries
of depreciation (restore, or disposal before the schedule date) are not netted; Capital Work in
Progress is ignored.
"""

import frappe
from frappe.utils import flt, getdate

from euer.engine import load_mapping

GROUPS = ("Immaterielle Wirtschaftsgüter", "Kfz", "Büroausstattung", "Andere")
DEFAULT_GROUP = "Andere"
SONDER_LINE = "34-134"

# group -> first form line and Kennziffern of: AK, Beginn, Zugänge, Sonder-AfA, AfA, Abgänge, Ende
LAYOUT = {
	"Immaterielle Wirtschaftsgüter": (34, [320, 321, 322, None, 324, 325, 326]),
	"Kfz": (40, [400, 401, 402, 403, 404, 405, 406]),
	"Büroausstattung": (48, [410, 411, 412, 413, 414, 415, 416]),
	"Andere": (55, [420, 421, 422, 423, 424, 425, 426]),
}
ROWS = ("ak", "start", "additions", "sonder", "afa", "disposals", "end")
ROW_LABELS = {
	"ak": "Anschaffungs-/Herstellungskosten/Einlagewert",
	"start": "Buchwert zu Beginn des Wirtschaftsjahres",
	"additions": "Zugänge (+)",
	"sonder": "Sonderabschreibungen nach § 7g EStG (-)",
	"afa": "AfA / Auflösungsbetrag (-)",
	"disposals": "Abgänge (-)",
	"end": "Buchwert am Ende des Wirtschaftsjahres (=)",
}
MOVABLE = ("Kfz", "Büroausstattung", "Andere")


def ensure_custom_fields() -> None:
	"""Idempotent: custom fields on Asset Category and Asset."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{
			"Asset Category": [
				{
					"fieldname": "euer_aveuer_group",
					"label": "AVEÜR Group",
					"fieldtype": "Select",
					"options": "\n" + "\n".join(GROUPS),
					"insert_after": "asset_category_name",
					"description": "Row group in the Anlage AVEÜR. Empty counts as Andere.",
				}
			],
			"Asset": [
				{
					"fieldname": "euer_electric_vehicle",
					"label": "Electric / Hybrid Vehicle (AVEÜR Kz 407)",
					"fieldtype": "Check",
					"insert_after": "asset_category",
					"default": "0",
				}
			],
		},
		update=True,
	)


def remove_custom_fields() -> None:
	for name in ("Asset Category-euer_aveuer_group", "Asset-euer_electric_vehicle"):
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
	frappe.db.delete(
		"Property Setter", {"field_name": ("in", ("euer_aveuer_group", "euer_electric_vehicle"))}
	)
	frappe.clear_cache()


def load_assets(company: str, from_date, to_date) -> list[dict]:
	"""Asset figures of the period, one dict per asset (see the module docstring)."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	assets = frappe.get_all(
		"Asset",
		filters={"company": company, "docstatus": 1, "purchase_date": ("<=", to_date)},
		fields=[
			"name",
			"asset_name",
			"asset_category",
			"asset_type",
			"purchase_date",
			"available_for_use_date",
			"disposal_date",
			"total_asset_cost",
			"net_purchase_amount",
			"opening_accumulated_depreciation",
			"default_finance_book",
			"euer_electric_vehicle",
		],
		order_by="purchase_date asc, name asc",
	)
	assets = [
		a
		for a in assets
		if a.asset_type != "Capital Work in Progress"
		and not (a.disposal_date and getdate(a.disposal_date) < from_date)
	]
	if not assets:
		return []

	groups = dict(
		frappe.get_all(
			"Asset Category",
			filters={"name": ("in", list({a.asset_category for a in assets}))},
			fields=["name", "euer_aveuer_group"],
			as_list=True,
		)
	)
	depreciation, mismatched = _load_depreciation(company, assets, to_date)
	result = []
	for a in assets:
		acquired = getdate(a.purchase_date or a.available_for_use_date)
		ak = flt(a.total_asset_cost) or flt(a.net_purchase_amount)
		entries = depreciation.get(a.name, [])
		before = sum(e["amount"] for e in entries if e["date"] < from_date)
		in_period = [e for e in entries if from_date <= e["date"] <= to_date]
		sonder = sum(e["amount"] for e in in_period if e["sonder"])
		afa = sum(e["amount"] for e in in_period if not e["sonder"])
		new = acquired >= from_date
		start = 0 if new else ak - flt(a.opening_accumulated_depreciation) - before
		additions = ak if new else 0
		disposed = bool(a.disposal_date) and getdate(a.disposal_date) <= to_date
		disposal = start + additions - sonder - afa if disposed else 0
		group = groups.get(a.asset_category) or ""
		result.append(
			{
				"asset": a.name,
				"asset_name": a.asset_name,
				"category": a.asset_category,
				"group": group if group in GROUPS else DEFAULT_GROUP,
				"uncategorised": group not in GROUPS,
				"electric": bool(a.euer_electric_vehicle),
				"book_mismatch": a.name in mismatched,
				"acquired": acquired,
				"ak": flt(ak, 2),
				"start": flt(start, 2),
				"additions": flt(additions, 2),
				"sonder": flt(sonder, 2),
				"afa": flt(afa, 2),
				"disposals": flt(disposal, 2),
				"end": flt(start + additions - sonder - afa - disposal, 2),
			}
		)
	return result


def _asset_books(assets: list[dict]) -> dict[str, str]:
	"""asset -> finance book of its own finance_books rows ("" for a row without book): the row of
	default_finance_book, else the first row (default_finance_book can be set while the row has no book)."""
	rows = frappe.get_all(
		"Asset Finance Book",
		filters={"parent": ("in", [a.name for a in assets]), "parenttype": "Asset"},
		fields=["parent", "finance_book"],
		order_by="idx asc",
	)
	books: dict[str, list[str]] = {}
	for r in rows:
		books.setdefault(r.parent, []).append(r.finance_book or "")
	result = {}
	for a in assets:
		own = books.get(a.name, [])
		wanted = a.default_finance_book or ""
		result[a.name] = wanted if wanted in own else (own[0] if own else "")
	return result


def _load_depreciation(company: str, assets: list[dict], to_date) -> tuple[dict[str, list[dict]], set[str]]:
	"""(asset -> [{date, amount, sonder}] of booked depreciation up to to_date, assets that have booked
	depreciation but none in their finance book)."""
	book = _asset_books(assets)
	rows = frappe.db.sql(
		"""select ads.asset, ads.finance_book, d.depreciation_amount, d.journal_entry, je.posting_date
		from `tabDepreciation Schedule` d
		join `tabAsset Depreciation Schedule` ads on ads.name = d.parent
		join `tabJournal Entry` je on je.name = d.journal_entry
		where ads.asset in %(assets)s and ads.docstatus = 1 and ads.status = 'Active'
			and je.docstatus = 1 and je.posting_date <= %(to_date)s""",
		{"assets": list(book), "to_date": to_date},
		as_dict=True,
	)
	matched = [r for r in rows if (r.finance_book or "") == book.get(r.asset, "")]
	mismatched = {r.asset for r in rows} - {r.asset for r in matched}
	rows = matched
	mapping = load_mapping(company)
	debit_accounts: dict[str, list[str]] = {}
	if rows:
		for r in frappe.get_all(
			"Journal Entry Account",
			filters={"parent": ("in", list({r.journal_entry for r in rows})), "debit": (">", 0)},
			fields=["parent", "account"],
		):
			debit_accounts.setdefault(r.parent, []).append(r.account)
	result: dict[str, list[dict]] = {}
	for r in rows:
		sonder = any(
			mapping.get(account, (None,))[0] == SONDER_LINE
			for account in debit_accounts.get(r.journal_entry, [])
		)
		result.setdefault(r.asset, []).append(
			{"date": getdate(r.posting_date), "amount": flt(r.depreciation_amount), "sonder": sonder}
		)
	return result, mismatched


def sums_by_group(assets: list[dict]) -> dict[str, dict[str, float]]:
	totals = {g: dict.fromkeys(ROWS, 0.0) for g in GROUPS}
	for a in assets:
		for key in ROWS:
			totals[a["group"]][key] = flt(totals[a["group"]][key] + a[key], 2)
	return totals
