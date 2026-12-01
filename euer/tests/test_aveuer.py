"""AVEÜR report. Assets in 2047/2048/2049 (no other test posts there)."""

import frappe
from frappe.tests import IntegrationTestCase

from euer import aveuer
from euer.euer.report.aveuer.aveuer import execute as aveuer_report
from euer.tests.test_engine import acc, bank, cost_center, setup_masters
from euer.tests.test_mapping import COMPANY, make_company

CATEGORY = "EUER Büro"
ITEM = "EUER Anlagegut"


def filters(y):
	return {"company": COMPANY, "from_date": f"{y}-01-01", "to_date": f"{y}-12-31"}


def values(rows):
	"""Kennziffer -> amount of the form rows."""
	return {r["kennziffer"]: r.get("amount") for r in rows if r.get("kennziffer")}


def asset_account(name, account_type, root_type="Asset"):
	existing = frappe.db.get_value("Account", {"company": COMPANY, "account_name": name})
	if existing:
		return existing
	return (
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": COMPANY,
				"account_name": name,
				"parent_account": frappe.db.get_value("Account", bank(), "parent_account"),
				"root_type": root_type,
				"account_type": account_type,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_asset(name, date, cost, group="Büroausstattung", months=12, count=4, category=CATEGORY, submit=True):
	asset = frappe.get_doc(
		{
			"doctype": "Asset",
			"asset_name": name,
			"asset_category": category,
			"item_code": ITEM,
			"company": COMPANY,
			"purchase_date": date,
			"available_for_use_date": date,
			"net_purchase_amount": cost,
			"purchase_amount": cost,
			"asset_type": "Existing Asset",
			"asset_owner": "Company",
			"location": frappe.db.get_value("Location", {}) or make_location(),
			"calculate_depreciation": 1,
			"finance_books": [
				{
					"depreciation_method": "Straight Line",
					"frequency_of_depreciation": months,
					"total_number_of_depreciations": count,
					"depreciation_start_date": frappe.utils.add_months(date, months),
				}
			],
		}
	)
	asset.insert(ignore_permissions=True)
	if asset.asset_category != category:  # fetched from the item
		asset.db_set("asset_category", category)
	if submit:
		asset.submit()
	return asset


def asset_row(rows, asset):
	return next((r for r in rows if r.get("label", "").startswith(asset.name)), None)


def make_category(name, group, expense="4830"):
	if frappe.db.exists("Asset Category", name):
		frappe.delete_doc("Asset Category", name, force=True)
	frappe.get_doc(
		{
			"doctype": "Asset Category",
			"asset_category_name": name,
			"euer_aveuer_group": group,
			"accounts": [
				{
					"company_name": COMPANY,
					"fixed_asset_account": asset_account("EUER Anlagen", "Fixed Asset"),
					"accumulated_depreciation_account": asset_account(
						"EUER Kum AfA", "Accumulated Depreciation"
					),
					"depreciation_expense_account": acc(expense),
				}
			],
		}
	).insert(ignore_permissions=True)
	return name


YEARS = [*range(2020, 2031), *range(2047, 2051)]


def purge():
	"""ERPNext commits while booking depreciation, so assets and entries of earlier runs stay: remove
	everything this module posts (assets of the test company and journal entries in its years)."""
	entries = frappe.get_all(
		"Journal Entry",
		filters={"company": COMPANY},
		or_filters=[["posting_date", "between", [f"{y}-01-01", f"{y}-12-31"]] for y in YEARS],
		pluck="name",
	)
	if entries:
		for doctype in ("GL Entry", "Journal Entry Account"):
			frappe.db.delete(doctype, {"voucher_no" if doctype == "GL Entry" else "parent": ("in", entries)})
		frappe.db.delete("Journal Entry", {"name": ("in", entries)})
	assets = frappe.get_all("Asset", filters={"company": COMPANY}, pluck="name")
	if assets:
		schedules = frappe.get_all("Asset Depreciation Schedule", {"asset": ("in", assets)}, pluck="name")
		frappe.db.delete("Depreciation Schedule", {"parent": ("in", schedules)})
		frappe.db.delete("Asset Depreciation Schedule", {"name": ("in", schedules)})
		frappe.db.delete("Asset Finance Book", {"parent": ("in", assets)})
		frappe.db.delete("Asset Activity", {"asset": ("in", assets)})
		frappe.db.delete("Asset", {"name": ("in", assets)})
	frappe.db.commit()


def special_account():
	"""4850 Sonderabschreibungen (not in the ERPNext SKR03 chart), mapped to line 34."""
	if acc("4850"):
		frappe.db.set_value("Account", acc("4850"), "account_type", "Depreciation")
	else:
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": COMPANY,
				"account_name": "Sonderabschreibungen",
				"account_type": "Depreciation",
				"account_number": "4850",
				"parent_account": frappe.db.get_value("Account", acc("4830"), "parent_account"),
				"root_type": "Expense",
				"report_type": "Profit and Loss",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("EUER Account Mapping", {"account": acc("4850")}):
		frappe.get_doc(
			{
				"doctype": "EUER Account Mapping",
				"company": COMPANY,
				"account": acc("4850"),
				"euer_line": "34-134",
			}
		).insert(ignore_permissions=True)


def make_location():
	return frappe.get_doc({"doctype": "Location", "location_name": "EUER Ort"}).insert().name


def depreciate(asset, date):
	from erpnext.assets.doctype.asset.depreciation import make_depreciation_entry
	from erpnext.assets.doctype.asset_depreciation_schedule.asset_depreciation_schedule import (
		get_asset_depr_schedule_name,
	)

	schedule = get_asset_depr_schedule_name(asset.name, "Active", None)
	make_depreciation_entry(schedule, date)


class TestAveuer(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_company()
		purge()
		special_account()
		setup_masters()
		bank()
		aveuer.ensure_custom_fields()
		frappe.db.set_value(
			"Company",
			COMPANY,
			{
				"accumulated_depreciation_account": asset_account("EUER Kum AfA", "Accumulated Depreciation"),
				"depreciation_expense_account": acc("4830"),
				"depreciation_cost_center": cost_center(COMPANY),
				"disposal_account": acc("4970"),
			},
		)
		if not frappe.db.exists("Asset Category", CATEGORY):
			frappe.get_doc(
				{
					"doctype": "Asset Category",
					"asset_category_name": CATEGORY,
					"euer_aveuer_group": "Büroausstattung",
					"accounts": [
						{
							"company_name": COMPANY,
							"fixed_asset_account": asset_account("EUER Anlagen", "Fixed Asset"),
							"accumulated_depreciation_account": asset_account(
								"EUER Kum AfA", "Accumulated Depreciation"
							),
							"depreciation_expense_account": acc("4830"),
						}
					],
				}
			).insert(ignore_permissions=True)
		if not frappe.db.exists("Item", ITEM):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": ITEM,
					"item_group": frappe.db.get_value("Item", "EUER Test Item", "item_group"),
					"stock_uom": "Nos",
					"is_stock_item": 0,
					"is_fixed_asset": 1,
					"auto_create_assets": 0,
					"asset_category": CATEGORY,
				}
			).insert(ignore_permissions=True)

	@classmethod
	def tearDownClass(cls):
		purge()
		super().tearDownClass()

	def test_custom_fields_idempotent(self):
		aveuer.ensure_custom_fields()
		aveuer.ensure_custom_fields()
		self.assertTrue(frappe.db.exists("Custom Field", "Asset Category-euer_aveuer_group"))
		self.assertTrue(frappe.db.exists("Custom Field", "Asset-euer_electric_vehicle"))

	def test_no_assets_all_rows_zero(self):
		_columns, rows, message, _, summary, _ = aveuer_report(filters(2015))
		kz = values(rows)
		expected = (
			[str(k) for k in range(320, 327) if k != 323]
			+ [str(k) for k in range(400, 407)]
			+ [str(k) for k in range(410, 417)]
			+ [str(k) for k in range(420, 427)]
			+ ["480", "490"]
		)
		for code in expected:
			self.assertEqual(kz[code], 0, code)
		self.assertNotIn("323", kz)
		self.assertEqual(kz.get("407"), None)
		self.assertEqual([r["info"] for r in rows if r.get("kennziffer") == "407"], ["No"])
		self.assertNotIn("euer-warnings", message)
		self.assertEqual(summary[0]["value"], 0)

	def test_no_assets_only_values(self):
		_columns, rows, message, *_ = aveuer_report({**filters(2015), "only_values": 1})
		self.assertIn("euer-intro", message)
		self.assertFalse([r for r in rows if r.get("line_no") and not r.get("bold")])
		self.assertEqual({r.get("kennziffer") for r in rows if r.get("line_no")}, {"480", "490"})
		labels = [r["label"] for r in rows]
		self.assertNotIn("Personal Asset Register", labels)
		self.assertNotIn("Kfz", labels)

	def test_asset_with_depreciation_in_year(self):
		asset = make_asset("Regal 2047", "2047-03-01", 1000)  # 250 AfA per year
		depreciate(asset, "2049-12-31")
		_columns, rows, message, _, summary, _ = aveuer_report(filters(2048))
		kz = values(rows)
		self.assertEqual(kz["414"], 250)
		self.assertEqual(kz["490"], 250)
		self.assertEqual(kz["480"], 0)
		# EÜR line 33 sees the same amount (account 4830 is mapped to line 33)
		self.assertEqual(summary[3]["value"], 250)
		self.assertNotIn("euer-warnings", message)
		personal = [r for r in rows if r.get("label", "").startswith(asset.name)]
		self.assertEqual(len(personal), 1)
		self.assertEqual((personal[0]["start"], personal[0]["afa"], personal[0]["end"]), (1000, 250, 750))

		# following year: Buchwert Beginn after the prior depreciation
		row = asset_row(aveuer_report(filters(2049))[1], asset)
		self.assertEqual((row["start"], row["afa"], row["end"]), (750, 250, 500))

		# purchase year: Zugang, and no depreciation booked yet
		row = asset_row(aveuer_report(filters(2047))[1], asset)
		self.assertEqual((row["additions"], row["start"], row["afa"], row["end"]), (1000, 0, 0, 1000))

	def test_uncategorised_counts_as_andere_with_warning(self):
		frappe.db.set_value("Asset Category", CATEGORY, "euer_aveuer_group", "")
		try:
			asset = make_asset("Sonstiges 2049", "2049-05-01", 500)
			rows, message = (lambda r: (r[1], r[2]))(aveuer_report(filters(2049)))
			kz = values(rows)
			self.assertEqual(asset_row(rows, asset)["info"], "Andere")
			self.assertGreaterEqual(kz["422"], 500)
			self.assertIn(CATEGORY, message)
		finally:
			frappe.db.set_value("Asset Category", CATEGORY, "euer_aveuer_group", "Büroausstattung")

	def test_disposal_by_scrap(self):
		# 200 per month from 2020-02, scrapped in April; the depreciation up to then is booked on disposal.
		# A past date, because scrap_asset refuses future dates.
		asset = make_asset("Scrap 2020", "2020-01-01", 1200, months=1, count=6)
		from erpnext.assets.doctype.asset.depreciation import scrap_asset

		scrap_asset(asset.name, "2020-04-30")
		row = next(r for r in aveuer_report(filters(2020))[1] if r["label"].startswith(asset.name))
		self.assertEqual(row["additions"], 1200)
		self.assertTrue(0 < row["afa"] < 1200, row)
		self.assertAlmostEqual(row["disposals"], 1200 - row["afa"], places=2)
		self.assertEqual(row["end"], 0)
		# gone in the following year
		self.assertFalse(
			[r for r in aveuer_report(filters(2021))[1] if r.get("label", "").startswith(asset.name)]
		)

	def test_prior_year_depreciation_and_other_company(self):
		asset = make_asset("Alt 2021", "2021-01-01", 1000)
		depreciate(asset, "2023-12-31")
		row = asset_row(aveuer_report(filters(2023))[1], asset)
		self.assertEqual((row["start"], row["afa"], row["end"]), (750, 250, 500))
		self.assertEqual(row["additions"], 0)
		# another company sees none of it
		from euer.tests.test_engine import OTHER, make_company_other

		make_company_other()
		other = aveuer_report({**filters(2023), "company": OTHER})[1]
		self.assertIsNone(asset_row(other, asset))
		self.assertEqual(values(other)["490"], 0)

	def test_special_depreciation_split(self):
		category = make_category("EUER Sonder", "Büroausstattung", expense="4850")
		asset = make_asset("Sonder 2024", "2024-01-01", 1000, category=category)
		depreciate(asset, "2025-12-31")  # 250 booked on 4850 (mapped to line 34)
		rows = aveuer_report(filters(2025))[1]
		kz = values(rows)
		row = asset_row(rows, asset)
		self.assertEqual((kz["413"], kz["480"]), (250, 250))
		self.assertEqual(row["end"], 750)
		self.assertEqual(row["afa"], 250)  # Anlagespiegel shows AfA plus Sonder-AfA

	def test_excluded_assets_and_entries(self):
		cancelled = make_asset("Storniert 2026", "2026-01-01", 700)
		cancelled.cancel()
		pending = make_asset("Entwurf 2026", "2026-01-01", 700, submit=False)
		kept = make_asset("Storno-AfA 2026", "2026-01-01", 1000)
		depreciate(kept, "2027-12-31")
		rows = aveuer_report(filters(2027))[1]
		self.assertIsNone(asset_row(rows, cancelled))
		self.assertIsNone(asset_row(rows, pending))
		self.assertEqual(asset_row(rows, kept)["afa"], 250)
		# a cancelled depreciation entry does not count
		entry = frappe.db.sql(
			"""select d.journal_entry from `tabDepreciation Schedule` d
			join `tabAsset Depreciation Schedule` s on s.name = d.parent
			where s.asset = %s and d.journal_entry is not null""",
			kept.name,
		)[0][0]
		frappe.get_doc("Journal Entry", entry).cancel()
		row = asset_row(aveuer_report(filters(2027))[1], kept)
		self.assertEqual((row["afa"], row["end"]), (0, 1000))

	def test_partial_period(self):
		asset = make_asset("Quartal 2028", "2028-01-01", 1200, months=1, count=6)  # 200 from Feb
		depreciate(asset, "2028-12-31")
		q1 = asset_row(aveuer_report({**filters(2028), "to_date": "2028-03-31"})[1], asset)
		self.assertEqual((q1["additions"], q1["afa"], q1["end"]), (1200, 400, 800))
		q2 = asset_row(
			aveuer_report({**filters(2028), "from_date": "2028-04-01", "to_date": "2028-06-30"})[1], asset
		)
		self.assertEqual((q2["start"], q2["additions"], q2["afa"], q2["end"]), (800, 0, 600, 200))

	def test_vehicle_electric(self):
		category = make_category("EUER Fahrzeug", "Kfz")
		asset = make_asset("Auto 2029", "2029-06-01", 30000, category=category)
		frappe.db.set_value("Asset", asset.name, "euer_electric_vehicle", 1)
		_c, rows, *_ = aveuer_report(filters(2029))
		kz = values(rows)
		self.assertEqual((kz["400"], kz["402"], kz["406"]), (30000, 30000, 30000))
		self.assertEqual([r["info"] for r in rows if r.get("kennziffer") == "407"], ["Yes"])

	def test_uninstall_removes_custom_fields(self):
		try:
			aveuer.remove_custom_fields()
			self.assertFalse(frappe.db.exists("Custom Field", "Asset-euer_electric_vehicle"))
		finally:
			aveuer.ensure_custom_fields()

	def test_finance_book_taken_from_asset_rows(self):
		# default_finance_book set (company default) while the asset's own row has no book
		asset = make_asset("Buch 2029", "2029-01-01", 1000)
		depreciate(asset, "2030-12-31")
		frappe.db.set_value("Asset", asset.name, "default_finance_book", "Gibt es nicht")
		row = asset_row(aveuer_report(filters(2030))[1], asset)
		self.assertEqual(row["afa"], 250)
