import frappe
from frappe import _
from frappe.model.document import Document


class EUERSettings(Document):
	def validate(self):
		seen = set()
		for row in self.income_classes:
			if row.account in seen:
				frappe.throw(_("Account {0} is listed twice").format(row.account))
			seen.add(row.account)
		seen = set()
		for row in self.tax_accounts:
			if row.account in seen:
				frappe.throw(_("Tax account {0} is listed twice").format(row.account))
			seen.add(row.account)
		seen = set()
		for row in self.special_prepayments:
			if row.year in seen:
				frappe.throw(_("Year {0} is listed twice").format(row.year))
			seen.add(row.year)
