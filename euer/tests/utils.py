import frappe
from frappe.utils import getdate


def before_tests() -> None:
	"""Complete the setup wizard on a fresh site, as a person would before using the app.

	Without it ERPNext's base records are missing (root groups such as "All Customer Groups",
	warehouse types, UOMs, ...). A site that went through the wizard is left untouched. Fiscal years for
	the test years are added on every run."""
	frappe.clear_cache()
	if not frappe.is_setup_complete():
		_complete_setup()
	_ensure_fiscal_years(2020, 2049)
	frappe.db.commit()


def _ensure_fiscal_years(first: int, last: int) -> None:
	"""The tests post in far-off years (one year per test class, so they never see each other's
	vouchers). ERPNext needs a fiscal year for every posting date: add global ones where missing."""
	for year in range(first, last + 1):
		start = f"{year}-01-01"
		covering = {"year_start_date": ("<=", start), "year_end_date": (">=", start)}
		if frappe.db.exists("Fiscal Year", covering):
			continue
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": f"EUER Test {year}",
				"year_start_date": start,
				"year_end_date": f"{year}-12-31",
			}
		).insert(ignore_permissions=True)


def _complete_setup() -> None:
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = getdate().year
	setup_complete(
		{
			"language": "English",
			"country": "Germany",
			"timezone": "Europe/Berlin",
			"currency": "EUR",
			"company_name": "EUER CI GmbH",
			"company_abbr": "ECI",
			"chart_of_accounts": "Standard",
			"fy_start_date": f"{year}-01-01",
			"fy_end_date": f"{year}-12-31",
		}
	)
