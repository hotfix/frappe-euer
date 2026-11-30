import frappe

from euer.defaults import ensure_default_tax_accounts


def execute():
	"""1588 (EUSt) and 1790 (USt-Abschlusszahlung) were added to the SKR03 defaults: add them to
	companies that were initialised before. Only missing accounts are added."""
	for company in frappe.get_all("Company", pluck="name"):
		ensure_default_tax_accounts(company, force=True)
