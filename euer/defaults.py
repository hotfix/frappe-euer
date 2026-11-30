"""Default account mapping for companies with the SKR03 chart of accounts."""

import frappe

# (first account number, last account number, EUER Line name). Exact numbers take precedence over
# ranges, then the narrower range wins.
SKR03_MAPPING: tuple[tuple[int, int, str], ...] = (
	# Betriebseinnahmen
	(8100, 8194, "16-103"),  # steuerfreie Umsaetze
	(8195, 8195, "12-111"),  # Kleinunternehmer
	(8196, 8199, "16-103"),
	(8200, 8299, "15-112"),
	(8300, 8499, "15-112"),  # 7 % / 19 %
	(8700, 8799, "15-112"),  # Erloesschmaelerungen (Skonti, Rabatte)
	(8800, 8829, "19-102"),  # Verkauf Anlagevermoegen
	(1770, 1771, "17-140"),
	(1775, 1776, "17-140"),
	# Betriebsausgaben
	(3100, 3199, "29-110"),
	(3200, 3499, "27-100"),
	(3700, 3899, "27-100"),
	(4100, 4199, "30-120"),
	(4200, 4299, "41-151"),
	(4210, 4210, "39-150"),
	(4360, 4399, "49-223"),
	(4600, 4619, "54-224"),
	(4630, 4639, "62-174"),
	(4640, 4649, "67-177"),
	(4650, 4653, "63-175"),
	(4654, 4654, "63-165"),
	(4660, 4663, "44-221"),
	(4664, 4664, "64-171"),
	(4670, 4679, "44-221"),
	(4910, 4919, "51-229"),
	(4920, 4929, "43-280"),
	(4930, 4944, "51-229"),
	(4945, 4949, "45-281"),
	(4950, 4959, "46-194"),
	(4970, 4970, "60-183"),
	(2150, 2150, "60-183"),
	# Kfz
	(4510, 4529, "69-145"),
	(4530, 4599, "70-146"),
	# Vorsteuer / Zahlungen ans Finanzamt
	(1570, 1579, "57-185"),
	(1780, 1790, "58-186"),
	# AfA
	(4820, 4829, "32-131"),
	(4830, 4830, "33-130"),
	(4831, 4831, "31-136"),
	(4832, 4849, "33-130"),
	(4855, 4855, "36-132"),
	# Entnahmen / Einlagen
	(1800, 1800, "106-122"),
	(1890, 1890, "107-123"),
)
# A company counts as SKR03 when these (non-group) accounts exist; other charts use the numbers
# differently and get no defaults.
ANCHOR_ACCOUNTS = ("1776", "8400")


def _line_for(number: int) -> str | None:
	best = None
	for first, last, line in SKR03_MAPPING:
		if first <= number <= last and (best is None or last - first < best[0]):
			best = (last - first, line)
	return best[1] if best else None


def is_skr03(company: str) -> bool:
	return all(
		frappe.db.exists("Account", {"company": company, "account_number": n, "is_group": 0})
		for n in ANCHOR_ACCOUNTS
	)


def ensure_default_mapping(company: str) -> int:
	"""Map the SKR03 accounts of the company. Only adds rows for accounts that have none yet, so
	user changes (including a deliberately different line) are never overwritten. Returns the
	number of created rows."""
	if not frappe.db.exists("Company", company) or not is_skr03(company):
		return 0
	if not frappe.db.exists("DocType", "EUER Account Mapping"):
		return 0

	mapped = set(frappe.get_all("EUER Account Mapping", {"company": company}, pluck="account"))
	accounts = frappe.get_all(
		"Account",
		filters={"company": company, "is_group": 0, "account_number": ("!=", "")},
		fields=["name", "account_number"],
	)
	created = 0
	for account in accounts:
		if account.name in mapped or not str(account.account_number).isdigit():
			continue
		line = _line_for(int(account.account_number))
		if not line or not frappe.db.exists("EUER Line", line):
			continue
		frappe.get_doc(
			{
				"doctype": "EUER Account Mapping",
				"company": company,
				"account": account.name,
				"euer_line": line,
			}
		).insert(ignore_permissions=True)
		created += 1
	return created


def ensure_all_companies() -> None:
	for company in frappe.get_all("Company", pluck="name"):
		ensure_default_mapping(company)


def on_company_update(doc, method=None) -> None:
	"""Company hook. Runs on update, not after_insert: ERPNext creates the chart of accounts in
	Company.on_update, i.e. after after_insert has fired."""
	ensure_default_mapping(doc.name)
