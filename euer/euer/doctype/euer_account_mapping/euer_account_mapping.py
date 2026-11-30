import frappe
from frappe import _
from frappe.model.document import Document


class EUERAccountMapping(Document):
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
