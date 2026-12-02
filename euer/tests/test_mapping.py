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
		# The company was created in setUpClass: the Company on_update hook must have mapped it.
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
		self.assertEqual(defaults.ensure_default_mapping(COMPANY, force=True), 0)
		self.assertEqual(defaults.ensure_default_mapping(COMPANY, force=True), 0)
		self.assertEqual(frappe.db.count("EUER Account Mapping", {"company": COMPANY}), before)
		self.assertEqual(mapped_line("4910"), "60-183")

	def test_deleted_row_is_not_recreated(self):
		name = frappe.db.get_value("EUER Account Mapping", {"company": COMPANY, "account": account("4920")})
		frappe.delete_doc("EUER Account Mapping", name, force=True, ignore_permissions=True)
		self.assertEqual(defaults.ensure_default_mapping(COMPANY), 0)
		self.assertIsNone(mapped_line("4920"))
		# only an explicit force fills the gap again
		self.assertEqual(defaults.ensure_default_mapping(COMPANY, force=True), 1)
		self.assertEqual(mapped_line("4920"), "43-280")

	def test_more_defaults(self):
		expected = {
			"8195": None,  # not in the ERPNext chart; asserted below only where present
			"4635": "62-164",
			"4654": "63-165",
			"4665": "67-168",
			"4674": "64-171",
			"4831": "31-136",
			"8100": "16-103",
			"1774": "17-140",
			"4560": "69-145",
			"4850": "34-134",
			"4860": "37-137",
			"8900": "21-108",
			"3550": "27-100",
		}
		for number, line in expected.items():
			if not account(number) or line is None:
				continue
			self.assertEqual(mapped_line(number), line, number)
		self.assertEqual(defaults._line_for(8195), "12-111")
		self.assertEqual(defaults._line_for(4635), "62-164")
		self.assertEqual(defaults._line_for(4636), "62-174")
		self.assertEqual(defaults._line_for(4674), "64-171")
		self.assertEqual(defaults._line_for(4560), "69-145")
		self.assertEqual(defaults._line_for(8100), "16-103")

	def test_default_lines_exist_and_are_not_sums(self):
		for _first, _last, line in defaults.SKR03_MAPPING:
			self.assertEqual(frappe.db.get_value("EUER Line", line, "line_type"), "value", line)

	def test_sum_line_rejected(self):
		for line in ("23-159", "75-199", "76", "77", "97-219"):
			doc = frappe.get_doc(
				{
					"doctype": "EUER Account Mapping",
					"company": COMPANY,
					"account": account("1200"),
					"euer_line": line,
				}
			)
			self.assertRaises(frappe.ValidationError, doc.insert)

	def test_mapping_is_named_by_account(self):
		acc = account("8400")
		self.assertEqual(frappe.db.get_value("EUER Account Mapping", acc, "company"), COMPANY)

	def test_patch_renames_hash_names(self):
		from euer.patches.name_account_mappings_by_account import execute

		acc = account("8400")
		# an entry from before the rename: random name, same account
		frappe.db.set_value("EUER Account Mapping", acc, "name", "hash12345x", update_modified=False)
		execute()
		self.assertTrue(frappe.db.exists("EUER Account Mapping", acc))
		self.assertFalse(frappe.db.exists("EUER Account Mapping", "hash12345x"))

	def test_unique_index_exists(self):
		rows = frappe.db.sql(
			"select CONSTRAINT_NAME from information_schema.TABLE_CONSTRAINTS "
			"where table_name='tabEUER Account Mapping' and constraint_type='UNIQUE'"
		)
		self.assertTrue(rows)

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


class TestUninstallMarkers(IntegrationTestCase):
	def test_before_uninstall_removes_markers_so_reinstall_applies_defaults(self):
		from euer import install

		make_company()
		defaults.ensure_default_mapping(COMPANY)
		defaults.ensure_default_tax_accounts(COMPANY)
		self.assertTrue(frappe.db.get_default(defaults.MARKER, COMPANY))
		self.assertTrue(frappe.db.get_default(defaults.TAX_MARKER, COMPANY))
		install.before_uninstall()
		frappe.db.delete("EUER Account Mapping", {"company": COMPANY})
		frappe.clear_cache()
		self.assertFalse(frappe.db.get_default(defaults.MARKER, COMPANY))
		self.assertFalse(frappe.db.get_default(defaults.TAX_MARKER, COMPANY))
		defaults.ensure_all_companies()
		self.assertEqual(mapped_line("8400"), "15-112")
		self.assertTrue(frappe.db.get_default(defaults.MARKER, COMPANY))
