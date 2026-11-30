import frappe
from frappe.tests import IntegrationTestCase

from euer import defaults

COMPANY = "EUER Map Test GmbH"
ABBR = "EMT"


def make_company(chart: str = "SKR03 mit Kontonummern") -> str:
	"""Company with the SKR03 chart; skipped (not created) when it already exists."""
	if not frappe.db.exists("Company", COMPANY):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": COMPANY,
				"abbr": ABBR,
				"default_currency": "EUR",
				"country": "Germany",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": chart,
			}
		).insert(ignore_permissions=True)
	return COMPANY


def account(number: str) -> str:
	return frappe.db.get_value("Account", {"company": COMPANY, "account_number": number}, "name")


def mapped_line(number: str) -> str | None:
	return frappe.db.get_value(
		"EUER Account Mapping", {"company": COMPANY, "account": account(number)}, "euer_line"
	)


class TestMapping(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()

	def test_company_insert_creates_default_mapping(self):
		# The company was created in setUpClass: the Company hook must have mapped it already.
		self.assertEqual(mapped_line("8400"), "15-112")
		self.assertEqual(mapped_line("1776"), "17-140")

	def test_spec_defaults(self):
		expected = {
			"8300": "15-112",
			"3200": "27-100",
			"3100": "29-110",
			"4120": "30-120",
			"4210": "39-150",
			"4390": "49-223",
			"4360": "49-223",
			"4910": "51-229",
			"4930": "51-229",
			"4940": "51-229",
			"4920": "43-280",
			"4955": "46-194",
			"4970": "60-183",
			"1576": "57-185",
			"1571": "57-185",
			"1780": "58-186",
			"1790": "58-186",
			"4830": "33-130",
			"4855": "36-132",
			"1800": "106-122",
			"1890": "107-123",
		}
		actual = {number: mapped_line(number) for number in expected}
		self.assertEqual(actual, expected)

	def test_unmapped_accounts_stay_unmapped(self):
		self.assertIsNone(mapped_line("1200"))  # bank
		self.assertIsNone(mapped_line("3980"))  # stock account

	def test_never_overwrites_user_rows(self):
		name = frappe.db.get_value("EUER Account Mapping", {"company": COMPANY, "account": account("4910")})
		frappe.db.set_value("EUER Account Mapping", name, "euer_line", "60-183")
		self.addCleanup(frappe.db.set_value, "EUER Account Mapping", name, "euer_line", "51-229")
		before = frappe.db.count("EUER Account Mapping", {"company": COMPANY})
		self.assertEqual(defaults.ensure_default_mapping(COMPANY), 0)
		self.assertEqual(defaults.ensure_default_mapping(COMPANY), 0)
		self.assertEqual(frappe.db.count("EUER Account Mapping", {"company": COMPANY}), before)
		self.assertEqual(mapped_line("4910"), "60-183")

	def test_deleted_row_is_recreated_only_for_missing(self):
		name = frappe.db.get_value("EUER Account Mapping", {"company": COMPANY, "account": account("4920")})
		frappe.delete_doc("EUER Account Mapping", name, force=True, ignore_permissions=True)
		self.assertEqual(defaults.ensure_default_mapping(COMPANY), 1)
		self.assertEqual(mapped_line("4920"), "43-280")

	def test_unique_company_account(self):
		doc = frappe.get_doc(
			{
				"doctype": "EUER Account Mapping",
				"company": COMPANY,
				"account": account("8400"),
				"euer_line": "16-103",
			}
		)
		self.assertRaises(frappe.DuplicateEntryError, doc.insert)

	def test_account_must_belong_to_company(self):
		other = frappe.db.get_value("Account", {"company": ("!=", COMPANY), "is_group": 0}, "name")
		doc = frappe.get_doc(
			{"doctype": "EUER Account Mapping", "company": COMPANY, "account": other, "euer_line": "16-103"}
		)
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_group_account_rejected(self):
		group = frappe.db.get_value("Account", {"company": COMPANY, "is_group": 1}, "name")
		doc = frappe.get_doc(
			{"doctype": "EUER Account Mapping", "company": COMPANY, "account": group, "euer_line": "16-103"}
		)
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_non_skr03_company_gets_nothing(self):
		other = frappe.db.get_value("Company", {"name": ("!=", COMPANY)}, "name")
		if not other or defaults.is_skr03(other):
			self.skipTest("no non-SKR03 company on this site")
		self.assertEqual(defaults.ensure_default_mapping(other), 0)
