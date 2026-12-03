import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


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
			if not 1000 <= cint(row.year) <= 9999:
				frappe.throw(_("Year {0} must have four digits").format(row.year))
			if flt(row.amount) < 0:
				frappe.throw(_("The Sondervorauszahlung of {0} must not be negative").format(row.year))
			if (row.company, row.year) in seen:
				frappe.throw(_("Year {0} is listed twice for company {1}").format(row.year, row.company))
			seen.add((row.company, row.year))
