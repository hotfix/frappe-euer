import frappe
from frappe import _
from frappe.utils import escape_html, flt

from euer.aveuer import GROUPS, LAYOUT, MOVABLE, ROW_LABELS, ROWS, load_assets, sums_by_group
from euer.report_data import build_euer
from euer.report_utils import intro_html, money, only_values_on, resolve_period

EUER_AFA_LINE = "33"
WARN_BOOK = "Depreciation of these assets is booked in another finance book and not counted: {0}"
WARN_AFA = (
	"AfA of movable assets ({0}) differs from EÜR line 33 ({1}): "
	"check the mapping of the depreciation expense accounts and the intangible assets."
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company, from_date, to_date = resolve_period(filters)
	currency = frappe.get_cached_value("Company", company, "default_currency")
	assets = load_assets(company, from_date, to_date)
	totals = sums_by_group(assets)

	rows = get_rows(assets, totals, currency)
	if only_values_on(filters):
		rows = prune_empty(rows)
	sonder_total = flt(sum(totals[g]["sonder"] for g in MOVABLE), 2)
	afa_total = flt(sum(totals[g]["afa"] for g in MOVABLE), 2)
	euer_afa = _euer_afa(company, from_date, to_date)
	message = intro_html(
		_(
			"Anlageverzeichnis (Anlage AVEÜR) for the EÜR: book values, additions, depreciation and "
			"disposals of the fixed assets per group, taken from the Asset module. Transfer the lines to "
			"the Anlage AVEÜR; the AfA sum (Kz 490) must match EÜR line 33."
		)
	)
	if not assets:
		message += intro_html(_("No fixed assets in this period."))
	message += warning_html(assets, afa_total, euer_afa, currency)
	summary = [
		{"label": _("Assets"), "value": len(assets), "datatype": "Int"},
		{
			"label": _("AfA movable assets (Kz 490)"),
			"value": afa_total,
			"datatype": "Currency",
			"currency": currency,
		},
		{
			"label": _("Special depreciation (Kz 480)"),
			"value": sonder_total,
			"datatype": "Currency",
			"currency": currency,
		},
		{
			"label": _("EÜR line 33"),
			"value": euer_afa,
			"datatype": "Currency",
			"currency": currency,
		},
	]
	return get_columns(currency), rows, message, None, summary, True


def _euer_afa(company, from_date, to_date) -> float:
	lines = build_euer(company, from_date, to_date)["lines"]
	return flt(next((line["amount"] for line in lines if line["line_no"] == EUER_AFA_LINE), 0), 2)


def get_columns(currency):
	def money_column(fieldname, label, width=120):
		return {
			"fieldname": fieldname,
			"label": label,
			"fieldtype": "Currency",
			"options": "currency",
			"width": width,
		}

	return [
		{"fieldname": "line_no", "label": _("Form Line"), "fieldtype": "Data", "width": 70},
		{"fieldname": "label", "label": _("Description"), "fieldtype": "Data", "width": 360},
		{"fieldname": "kennziffer", "label": _("Kennziffer"), "fieldtype": "Data", "width": 90},
		money_column("amount", _("Amount"), 130),
		{"fieldname": "info", "label": _("Information"), "fieldtype": "Data", "width": 90},
		{"fieldname": "acquired", "label": _("Purchase Date"), "fieldtype": "Date", "width": 110},
		money_column("start", _("Book Value Start")),
		money_column("additions", _("Additions")),
		money_column("afa", _("Depreciation")),
		money_column("disposals", _("Disposals")),
		money_column("end", _("Book Value End")),
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def get_rows(assets, totals, currency):
	rows = [{"label": _("Intangible Assets"), "bold": 1, "top": 1, "currency": currency}]
	for group in GROUPS:
		if group == "Kfz":
			rows.append({"label": _("Movable Assets"), "bold": 1, "top": 1, "currency": currency})
		first, kz = LAYOUT[group]
		if group != "Immaterielle Wirtschaftsgüter":
			rows.append({"label": group, "bold": 1, "currency": currency})
		line = first
		for key, code in zip(ROWS, kz, strict=True):
			if code is None:
				continue
			rows.append(
				{
					"line_no": str(line),
					"label": _(ROW_LABELS[key]),
					"kennziffer": str(code),
					"amount": totals[group][key],
					"currency": currency,
				}
			)
			line += 1
		if group == "Kfz":
			electric = any(a["electric"] for a in assets if a["group"] == "Kfz")
			rows.append(
				{
					"line_no": str(line),
					"label": _("Electric / hybrid vehicle"),
					"kennziffer": "407",
					"info": _("Yes") if electric else _("No"),
					"currency": currency,
				}
			)
	rows.append(
		{
			"line_no": "62",
			"label": _("Special depreciation, movable assets (Sum)"),
			"kennziffer": "480",
			"amount": flt(sum(totals[g]["sonder"] for g in MOVABLE), 2),
			"bold": 1,
			"currency": currency,
		}
	)
	rows.append(
		{
			"line_no": "63",
			"label": _("AfA movable assets (Sum), to EÜR line 33"),
			"kennziffer": "490",
			"amount": flt(sum(totals[g]["afa"] for g in MOVABLE), 2),
			"bold": 1,
			"currency": currency,
		}
	)
	rows.append({"label": _("Personal Asset Register"), "bold": 1, "top": 1, "currency": currency})
	for a in assets:
		rows.append(
			{
				# raw text, escaped by the report formatter (aveuer.js), so exports keep "&" etc.
				"label": f"{a['asset']} {a['asset_name'] or ''}".strip(),
				"is_asset": 1,
				"info": a["group"],
				"acquired": a["acquired"],
				"start": a["start"],
				"additions": a["additions"],
				"afa": flt(a["afa"] + a["sonder"], 2),
				"disposals": a["disposals"],
				"end": a["end"],
				"currency": currency,
			}
		)
	return rows


def prune_empty(rows):
	"""Only values: drop zero value lines, the "No" electric line and headers left without content
	(a header followed by a header of the same or a higher level, or by nothing)."""

	def level(r):
		if r.get("line_no") or not r.get("bold"):
			return None  # not a header
		return 0 if r.get("top") else 1

	rows = [
		r
		for r in rows
		if not r.get("line_no") or r.get("bold") or r.get("amount") or r.get("info") == _("Yes")
	]
	changed = True
	while changed:
		changed = False
		for i, r in enumerate(rows):
			lv = level(r)
			if lv is None:
				continue
			nxt = rows[i + 1] if i + 1 < len(rows) else None
			nlv = level(nxt) if nxt else 0
			if nxt is None or (nlv is not None and nlv <= lv):
				del rows[i]
				changed = True
				break
	return rows


def warning_html(assets, afa_total, euer_afa, currency) -> str:
	items = []
	categories = sorted({a["category"] for a in assets if a["uncategorised"]})
	if categories:
		items.append(
			_("Asset categories without AVEÜR group are counted as Andere: {0}").format(
				escape_html(", ".join(categories))
			)
		)
	mismatched = [a["asset"] for a in assets if a["book_mismatch"]]
	if mismatched:
		items.append(_(WARN_BOOK).format(escape_html(", ".join(mismatched))))
	if abs(afa_total - euer_afa) > 0.005:
		items.append(_(WARN_AFA).format(money(afa_total, currency), money(euer_afa, currency)))
	if not items:
		return ""
	title = escape_html(_("Notes ({0})").format(len(items)))
	return (
		'<div class="euer-warnings" style="margin-bottom: var(--margin-md)">'
		f"<b>{title}</b><ul>{''.join(f'<li>{i}</li>' for i in items)}</ul></div>"
	)
