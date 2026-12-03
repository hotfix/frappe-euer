import frappe
from frappe import _
from frappe.model.document import Document


class EUERAccountMapping(Document):
	def autoname(self):
		"""The account is the name (readable in lists and links). Account names are unique over all
		companies; a second mapping of the same account is rejected here, before the name is taken."""
		if not self.account:
			frappe.throw(_("Please select an account"))
		company = frappe.db.get_value("EUER Account Mapping", {"account": self.account}, "company")
		if company:
			frappe.throw(
				_("Account {0} is already mapped for company {1}").format(self.account, company),
				exc=frappe.DuplicateEntryError,
			)
		self.name = self.account

	def validate(self):
		account = frappe.db.get_value("Account", self.account, ["company", "is_group"], as_dict=True)
		if account.company != self.company:
			frappe.throw(_("Account {0} does not belong to company {1}").format(self.account, self.company))
		if account.is_group:
			frappe.throw(_("Group account {0} cannot be mapped").format(self.account))
		if frappe.db.get_value("EUER Line", self.euer_line, "line_type") == "sum":
			frappe.throw(_("Line {0} is a sum line and cannot be mapped").format(self.euer_line))
		duplicate = frappe.db.exists(
			"EUER Account Mapping",
			{"company": self.company, "account": self.account, "name": ("!=", self.name)},
		)
		if duplicate:
			frappe.throw(
				_("Account {0} is already mapped for company {1}").format(self.account, self.company),
				exc=frappe.DuplicateEntryError,
			)
