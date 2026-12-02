import frappe


def execute():
	"""EUER Account Mapping was named by a random hash; the account is its name now (readable in lists
	and on the form). Mappings that still have a hash name are renamed."""
	for row in frappe.get_all("EUER Account Mapping", fields=["name", "account"]):
		if row.name == row.account or frappe.db.exists("EUER Account Mapping", row.account):
			continue
		frappe.rename_doc("EUER Account Mapping", row.name, row.account, force=True, show_alert=False)
