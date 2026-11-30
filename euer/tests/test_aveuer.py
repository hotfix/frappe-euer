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


def make_asset(name, date, cost, group="Büroausstattung", months=12, count=4, category=CATEGORY):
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
	asset.submit()
	return asset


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

	def test_custom_fields_idempotent(self):
		aveuer.ensure_custom_fields()
		aveuer.ensure_custom_fields()
		self.assertTrue(frappe.db.exists("Custom Field", "Asset Category-euer_aveuer_group"))
		self.assertTrue(frappe.db.exists("Custom Field", "Asset-euer_electric_vehicle"))

	def test_no_assets_all_rows_zero(self):
		_columns, rows, message, _, summary, _ = aveuer_report(filters(2040))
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
		self.assertEqual(message, "")
		self.assertEqual(summary[0]["value"], 0)

	def test_asset_with_depreciation_in_year(self):
		asset = make_asset("Regal 2047", "2047-03-01", 1000)  # 250 AfA per year
		depreciate(asset, "2048-12-31")
		self.assertEqual(
			frappe.db.count(
				"Journal Entry",
				{"company": COMPANY, "posting_date": ("between", ["2048-01-01", "2048-12-31"])},
			),
			1,
		)
		_columns, rows, message, _, summary, _ = aveuer_report(filters(2048))
		kz = values(rows)
		self.assertEqual(kz["410"], 1000)  # AK
		self.assertEqual(kz["411"], 1000)  # Buchwert Beginn: first depreciation is dated 2048
		self.assertEqual(kz["412"], 0)
		self.assertEqual(kz["414"], 250)
		self.assertEqual(kz["416"], 750)
		self.assertEqual(kz["490"], 250)
		self.assertEqual(kz["480"], 0)
		# EÜR line 33 sees the same amount (account 4830 is mapped to line 33)
		self.assertEqual(summary[3]["value"], 250)
		self.assertEqual(message, "")
		personal = [r for r in rows if r.get("label", "").startswith(asset.name)]
		self.assertEqual(len(personal), 1)
		self.assertEqual((personal[0]["start"], personal[0]["afa"], personal[0]["end"]), (1000, 250, 750))

		# purchase year: Zugang, and no depreciation booked yet
		kz = values(aveuer_report(filters(2047))[1])
		self.assertEqual((kz["412"], kz["411"], kz["414"], kz["416"]), (1000, 0, 0, 1000))

	def test_uncategorised_counts_as_andere_with_warning(self):
		frappe.db.set_value("Asset Category", CATEGORY, "euer_aveuer_group", "")
		try:
			make_asset("Sonstiges 2049", "2049-05-01", 500)
			rows, message = (lambda r: (r[1], r[2]))(aveuer_report(filters(2049)))
			kz = values(rows)
			self.assertEqual(kz["422"], 500)
			self.assertEqual(kz["412"], 0)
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
		kz = values(aveuer_report(filters(2020))[1])
		self.assertEqual(kz["415"], row["disposals"])
		# gone in the following year
		self.assertFalse(
			[r for r in aveuer_report(filters(2021))[1] if r.get("label", "").startswith(asset.name)]
		)
