import json

import frappe
from frappe.tests import IntegrationTestCase

from euer import lines
from euer.lines import load_lines, sync_lines

EXPECTED_LINE_NOS = (
	{12, 13, 15, 16, 17, 18, 19, 20, 21, 23}
	| {27, 29, 30}
	| set(range(31, 39))
	| set(range(39, 43))
	| set(range(43, 59))
	| {60}
	| set(range(62, 68))
	| set(range(68, 76))
	| {76, 77, 97, 106, 107}
)


class TestLines(IntegrationTestCase):
	def test_all_lines_installed(self):
		names = {r.name for r in frappe.get_all("EUER Line", fields=["name"])}
		self.assertEqual(names, {r["name"] for r in load_lines()})
		line_nos = {int(r.line_no) for r in frappe.get_all("EUER Line", fields=["line_no"])}
		self.assertEqual(line_nos, EXPECTED_LINE_NOS)

	def test_duplicated_line_numbers_have_distinct_names(self):
		for no in ("62", "63", "65", "67"):
			self.assertEqual(frappe.db.count("EUER Line", {"line_no": no}), 2)
		self.assertTrue(frappe.db.exists("EUER Line", "62-164"))
		self.assertTrue(frappe.db.exists("EUER Line", "62-174"))

	def test_kennziffer_samples(self):
		get = lambda name: frappe.db.get_value("EUER Line", name, ["kennziffer", "line_type", "section"])  # noqa: E731
		self.assertEqual(get("15-112"), ("112", "value", "Betriebseinnahmen"))
		self.assertEqual(get("75-199"), ("199", "sum", "Kfz"))
		self.assertEqual(get("97-219")[1], "sum")
		self.assertEqual(frappe.db.get_value("EUER Line", "76", "kennziffer"), "")
		self.assertEqual(frappe.db.get_value("EUER Line", "77", "line_type"), "sum")

	def test_counts_in_total_flags(self):
		flags = {
			r.name: (r.counts_in_total, r.total_sign)
			for r in frappe.get_all("EUER Line", fields=["name", "counts_in_total", "total_sign"])
		}
		for name in ("62-164", "63-165", "65-162", "67-168", "13-119", "42-153", "73-176"):
			self.assertEqual(flags[name][0], 0, name)
		for name in ("23-159", "75-199", "76", "77", "97-219"):
			self.assertEqual(flags[name][0], 0, name)
		self.assertEqual(flags["74-139"], (1, -1))
		self.assertEqual(flags["62-174"], (1, 1))
		self.assertEqual(flags["27-100"], (1, 1))

	def test_sync_is_idempotent_and_repairs(self):
		before = frappe.db.count("EUER Line")
		frappe.db.set_value("EUER Line", "27-100", {"label": "geaendert", "sort": 999})
		sync_lines()
		sync_lines()
		self.assertEqual(frappe.db.count("EUER Line"), before)
		expected = next(r for r in load_lines() if r["name"] == "27-100")
		self.assertEqual(frappe.db.get_value("EUER Line", "27-100", "label"), expected["label"])
		self.assertEqual(frappe.db.get_value("EUER Line", "27-100", "sort"), expected["sort"])

	def test_sync_creates_missing_line(self):
		frappe.delete_doc("EUER Line", "60-183", force=True, ignore_permissions=True)
		sync_lines()
		self.assertTrue(frappe.db.exists("EUER Line", "60-183"))

	def test_data_file_fields_valid(self):
		with open(lines.DATA_FILE, encoding="utf-8") as f:
			rows = json.load(f)
		self.assertEqual(len({r["name"] for r in rows}), len(rows))
		for r in rows:
			self.assertEqual(set(r), {"name", *lines.FIELDS})
