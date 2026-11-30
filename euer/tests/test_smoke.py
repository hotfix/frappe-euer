import frappe
from frappe.tests import IntegrationTestCase


class TestSmoke(IntegrationTestCase):
	def test_app_installed(self):
		self.assertIn("euer", frappe.get_installed_apps())

	def test_module_registered(self):
		self.assertTrue(frappe.db.exists("Module Def", "EUER"))
